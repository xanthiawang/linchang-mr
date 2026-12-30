"""Runs scenarios.json through both story engines, sim/story.js and Runtime/LinchangStory.cs, on the story of sim/story_gate.json,
and checks each against the expected beats and against the other. Also checks the story itself. Run: python3 mr_plugin/story_test/run.py"""
import json, os, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent; SDK = HERE.parent / 'sdk/com.linchang.sdk/Runtime'
S = Path('/Applications/Unity/Hub/Editor/6000.6.0f1/Unity.app/Contents/Resources/Scripting')
data = json.load(open(HERE / 'scenarios.json', encoding='utf-8')); story = json.load(open(HERE.parent / 'sim/story_gate.json', encoding='utf-8'))
ids = {b['id'] for b in story['beats']}; reached = {story['start']}
for _ in ids: reached |= {n['to'] for b in story['beats'] if b['id'] in reached for n in b['next']}
wrong = [f"{b['id']} leads to unknown {n['to']}" for b in story['beats'] for n in b['next'] if n['to'] not in ids] + [f'{i} is never reached' for i in ids - reached] + [f"{b['id']} is a dead end" for b in story['beats'] if not b['next'] and not b.get('end')]
lit = lambda v: ('true' if v else 'false') if isinstance(v, bool) else f'{v}f' if isinstance(v, (int, float)) else json.dumps(v, ensure_ascii=False)
def act(a): return 'new RuleAction { ' + ', '.join(f'{k} = {int(v) if k == "count" else lit(v)}' for k, v in a.items()) + ' }'
def beat(b):
    nexts = ', '.join('new StoryNext { to = %s, conditions = new List<RuleCondition> { %s } }' % (lit(n['to']), ', '.join(f'new RuleCondition {{ left = {lit(c["left"])}, cmp = {lit(c["cmp"])}, right = {lit(c["right"])} }}' for c in n['conditions'])) for n in b['next'])
    return f'new StoryBeat {{ id = {lit(b["id"])}, end = {lit(b.get("end", False))}, next = new List<StoryNext> {{ {nexts} }}, actions = new List<RuleAction> {{ {", ".join(map(act, b["actions"]))} }} }}'
def rule(n):
    r = data['rules'][n]; return f'new Rule {{ id = {lit(n)}, when = new RuleWhen {{ @event = {lit(r["when"])} }}, actions = new List<RuleAction> {{ ' + ', '.join(act(dict(zip(('op', 'effect', 'target', 'amount'), a))) for a in r['actions']) + ' } }'
def step(s):
    t, what, *a = s
    return {'start': lambda: f'e.Start({t});', 'rules': lambda: f'e.RulesChanged(new List<Rule> {{ {", ".join(map(rule, a))} }}, {t});', 'fire': lambda: f'e.RuleFired({rule(a[0])}, {t});',
            'tick': lambda: f'e.Tick({t});', 'value': lambda: f'values[{lit(a[0])}] = {a[1]};'}[what]()
CS = '''using System; using System.Collections.Generic; using Linchang;
static class T { static Dictionary<string, double> values; static string sc; static void Say(string s) { Console.WriteLine(sc + "\\t" + s); }
 static StoryEngine New(string name) { sc = name; values = new Dictionary<string, double>(); var st = new Story { start = %s, beats = new List<StoryBeat> { %s } };
  return new StoryEngine(st) { Value = l => values.TryGetValue(l, out var v) ? v : 0, Act = (a, b) => Say("act|" + a.op), OnBeat = (b, f, why) => Say(b.id + "|" + why),
   Meaning = (id, target, amount) => id == "freeze" ? "guard_weak" : id == "grow" ? (amount < 1 ? "guard_weak" : "guard_strong") : "" }; }
 static void Main() { %s } }''' % (lit(story['start']), ', '.join(map(beat, story['beats'])), '\n'.join(f'{{ var e = New({lit(sc["name"])}); {" ".join(map(step, sc["steps"]))} }}' for sc in data['scenarios']))
def lines(text):
    got = {}
    for l in text.splitlines():
        if '\t' in l: n, r = l.split('\t', 1); got.setdefault(n, []).append(r)
    return got
js = lines(subprocess.run(['node', HERE / 'run_js.mjs'], capture_output=True, text=True, env={**os.environ, 'NODE_NO_WARNINGS': '1'}, check=True).stdout)
with tempfile.TemporaryDirectory() as d:
    (Path(d) / 'T.cs').write_text(CS, encoding='utf-8'); mono = S / 'MonoBleedingEdge/bin/mono'
    b = subprocess.run([mono, S / 'MonoBleedingEdge/lib/mono/4.5/csc.exe', '-nologo', '-langversion:9', f'-out:{d}/t.exe', f'{d}/T.cs', SDK / 'LinchangStory.cs', SDK / 'LinchangRules.cs'], capture_output=True, text=True)
    if b.returncode: sys.exit('C# did not compile:\n' + b.stdout)
    cs = lines(subprocess.run([mono, f'{d}/t.exe'], capture_output=True, text=True, check=True).stdout)
good = 0
for sc in data['scenarios']:
    a, b = js.get(sc['name'], []), cs.get(sc['name'], []); ok = a == b == sc['expect']; good += ok
    print('PASS' if ok else 'FAIL', sc['name'], '' if ok else f"\n    want {sc['expect']}\n    js   {a}\n    c#   {b}")
print('\n'.join(wrong) or f'story: {len(ids)} beats, all reached, no dead ends'); print(f"{good} of {len(data['scenarios'])} scenarios agree in both engines"); sys.exit(1 if wrong or good < len(data['scenarios']) else 0)
