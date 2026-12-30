"""Runs cases.json through both playtests, sim/playtest.js and Runtime/LinchangPlaytest.cs (compiled with Unity's own compiler, run on its Mono), and checks
each against what is expected and against the other, seconds and counts included. Run: python3 mr_plugin/playtest_test/run.py"""
import json, os, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent; RT = HERE.parent / 'sdk' / 'com.linchang.sdk' / 'Runtime'; S = Path('/Applications/Unity/Hub/Editor/6000.6.0f1/Unity.app/Contents/Resources/Scripting')
data = json.load(open(HERE / 'cases.json', encoding='utf-8')); story = json.load(open(HERE.parent / 'sim' / 'story_gate.json', encoding='utf-8')); q = lambda v: json.dumps(v, ensure_ascii=False); f = lambda v: f'{v}f'
cond = lambda cs: 'new List<RuleCondition> { ' + ', '.join(f'new RuleCondition {{ left = {q(c["left"])}, cmp = {q(c["cmp"])}, right = {f(c["right"])} }}' for c in cs) + ' }'
acts = lambda l: 'new List<RuleAction> { ' + ', '.join('new RuleAction { ' + ', '.join(f'{k} = {q(a[k]) if isinstance(a[k], str) else a[k] if k == "count" else f(a[k])}' for k in ('op', 'effect', 'target', 'model', 'kind', 'count', 'amount', 'seconds') if k in a) + ' }' for a in l) + ' }'
rule = lambda r: f'new Rule {{ id = {q(r["id"])}, name = {q(r["name"])}, when = new RuleWhen {{ @event = {q(r["when"]["event"])}, kind = {q(r["when"].get("kind", ""))}, seconds = {f(r["when"].get("seconds", 0))}, repeat = {str(r["when"].get("repeat", False)).lower()} }}, conditions = {cond(r["conditions"])}, actions = {acts(r["actions"])} }}'
beat = lambda b: f'new StoryBeat {{ id = {q(b["id"])}, title = {q(b["title"])}, end = {str(b.get("end", False)).lower()}, actions = {acts(b.get("actions", []))}, next = new List<StoryNext> {{ ' + ', '.join(f'new StoryNext {{ to = {q(n["to"])}, conditions = {cond(n["conditions"])} }}' for n in b.get('next', [])) + ' } }'
main = f'''using System; using System.Collections.Generic; using Linchang;
static class T {{
  static string Meaning(string e, bool target, float amount) => e == "freeze" ? "guard_weak" : e == "grow" ? (amount < 1 ? "guard_weak" : "guard_strong") : "";
  static void Case(string name, string beat, double score, string[] props, params Rule[] rules) {{
    var story = new Story {{ start = {q(story["start"])}, beats = new List<StoryBeat> {{ {", ".join(beat(b) for b in story["beats"])} }} }};
    var r = Playtest.Run(new PlaytestGame {{ rules = new List<Rule>(rules), story = story, beat = beat, meaning = Meaning, props = new List<string>(props), models = new List<string> {{ "apple", "star", "coin" }}, states = new Dictionary<string, double> {{ {{ "score", score }} }},
      changesOn = new Dictionary<string, string> {{ {{ "score", "collect" }} }}, events = new List<string> {{ "collect", "spawn", "timer", "touch_dummy", "take_cube", "gesture_clap" }} }});
    var parts = new List<string>(); foreach (var x in r.runs) {{ var n = new List<string>(); foreach (var v in x.fired.Values) n.Add(v.ToString()); parts.Add(x.who + " " + (x.end != "" ? x.end : "-") + " " + x.seconds + " " + x.got + " " + (x.full ? "full" : "") + " " + string.Join(",", n)); }}
    Console.WriteLine(name + "\\t" + (r.ok ? "ok" : "no") + "|" + r.text + "|" + string.Join(";", parts));
  }}
  static void Main() {{
''' + '\n'.join(f'    Case({q(c["name"])}, {q(c.get("beat", ""))}, {c.get("score", 0)}, new string[] {{ {", ".join(q(p) for p in c.get("props", []))} }}' + ''.join(', ' + rule(data['rules'][r]) for r in c['rules']) + ');' for c in data['cases']) + '\n  }\n}\n'
lines = lambda t: dict(l.split('\t', 1) for l in t.splitlines() if '\t' in l)
p = subprocess.run(['node', str(HERE / 'run_js.mjs')], capture_output=True, text=True, env={**os.environ, 'NODE_NO_WARNINGS': '1'}, check=True); js = lines(p.stdout)
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / 'Main.cs'; src.write_text(main, encoding='utf-8'); exe = Path(tmp) / 't.exe'; mono = str(S / 'MonoBleedingEdge/bin/mono'); refs = [f'-r:{S}/UnityReferenceAssemblies/unity-4.8-api/{n}' for n in ('mscorlib.dll', 'System.dll', 'System.Core.dll', 'Facades/netstandard.dll')]
    b = subprocess.run([mono, str(S / 'MonoBleedingEdge/lib/mono/4.5/csc.exe'), '-nologo', '-nostdlib', '-langversion:9', '-target:exe', f'-out:{exe}', *refs, *(str(RT / n) for n in ('LinchangRules.cs', 'LinchangStory.cs', 'LinchangPlaytest.cs')), str(src)], capture_output=True, text=True)
    if b.returncode: print('C# build failed:\n' + '\n'.join([l for l in (b.stdout + b.stderr).splitlines() if 'error' in l][:10])); sys.exit(1)
    cs = lines(subprocess.run([mono, str(exe)], capture_output=True, text=True, check=True).stdout)
bad = 0
for c in data['cases']:
    a, b = js.get(c['name'], ''), cs.get(c['name'], ''); good = a.startswith('ok' if c['ok'] else 'no') and c['has'] in a and ('end' not in c or c['end'] in a) and (not c.get('quiet') or 'quiet -' not in a); bad += not (good and a == b)
    print('PASS' if good and a == b else 'FAIL', c['name'], '|', a if a == b else f'\n   js {a}\n   c# {b}')
print(f"{len(data['cases']) - bad} of {len(data['cases'])} cases agree in both playtests; {p.stderr.strip()} in JavaScript"); sys.exit(bool(bad))
