"""Runs scenarios.json through both quest engines, sim/quest.js and Runtime/LinchangQuest.cs (compiled with Unity's own compiler, run on its Mono), and checks
each against what is expected and against the other, times and places included. Run: python3 mr_plugin/quest_test/run.py"""
import json, os, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent; RT = HERE.parent / 'sdk' / 'com.linchang.sdk' / 'Runtime'; S = Path('/Applications/Unity/Hub/Editor/6000.6.0f1/Unity.app/Contents/Resources/Scripting')
data = json.load(open(HERE / 'scenarios.json', encoding='utf-8')); q = lambda v: json.dumps(v, ensure_ascii=False)
def task(t):
    o = []
    for k, v in t.items(): o.append(f'{k} = ' + (f'new QuestGoal {{ x = {v["x"]}, z = {v["z"]} }}' if k == 'goal' else 'new List<string> { ' + ', '.join(q(x) for x in v) + ' }' if k == 'places' else 'new List<QuestClue> { ' + ', '.join(f'new QuestClue {{ id = {q(x["id"])}, text = {q(x["text"])} }}' for x in v) + ' }' if k == 'clues' else q(v)))
    return 'new QuestTask { ' + ', '.join(o) + ' }'
step = {'start': lambda a: f'q.Start({task(a[0])}, now)', 'defend': lambda a: f'defend = {a[0]}', 'feed': lambda a: 'q.Feed(now)', 'player': lambda a: f's.player = new Spot({a[0]}, 0, {a[1]})', 'look': lambda a: f'q.Look({q(a[0])}, now)', 'open': lambda a: f'q.Open({q(a[0])}, now)', 'stop': lambda a: 'q.Stop()'}
main = '''using System; using System.Collections.Generic; using System.Globalization; using Linchang;
static class T {
  static SceneNow s; static Quest q; static double now, defend; static Spot c, gem; static SortedDictionary<string, int> n; static List<string> log;
  static string F(double v) => (Math.Floor(v * 100 + 0.5) / 100 + 0.0).ToString("F2", CultureInfo.InvariantCulture).Replace("-0.00", "0.00");
  static void Case(string name, double seconds, double x, double z, params KeyValuePair<double, Action>[] steps) {
    s = new SceneNow { player = new Spot(0, 0, 1.6), solids = new List<SceneSolid> { new SceneSolid { x = 0.6, z = -0.9, w = 1.2, d = 0.6 }, new SceneSolid { x = -1.1, z = -1.55, w = 1.6, d = 0.85 } }, x0 = -1.8, x1 = 1.8, z0 = -1.8, z1 = 2.8 }; c = new Spot(x, .5, z); gem = new Spot(0, .3, .4); n = new SortedDictionary<string, int>(StringComparer.Ordinal); log = new List<string>(); defend = 0;
    q = new Quest { Scene = () => s, Where = id => id == "character" ? c : id == "gem" ? gem : null, Move = (a, b) => { c.x = a; c.z = b; }, Count = k => { n.TryGetValue(k, out var v); n[k] = v + 1; log.Add(F(now) + " " + k); }, Fx = (e, f, t) => log.Add(F(now) + " " + e + (f != null ? " " + f.id + " " + F(f.x) + " " + F(f.z) : t != "" ? " " + t : "")) };
    int k0 = 0; for (int i = 0; i * .05 <= seconds + 1e-9; i++) {
      now = i * .05; for (; k0 < steps.Length && steps[k0].Key <= now + 1e-9; k0++) steps[k0].Value(); var to = q.Task != null && q.Task.kind == "escort" ? c : gem;
      if (defend > 0) foreach (var f in q.Foes.ToArray()) if (f.state == "come" && CompanionRoute.Dist(f.x, f.z, to.x, to.z) < defend) q.Hit(f.id, now); q.Tick(now, .05); }
    var parts = new List<string>(); foreach (var v in n) parts.Add(v.Key + "=" + v.Value); Console.WriteLine(name + "\\t" + string.Join("; ", log) + "|" + string.Join(" ", parts) + "|" + F(c.x) + " " + F(c.z) + " foes " + q.Foes.Count);
  }
  static KeyValuePair<double, Action> A(double t, Action a) => new KeyValuePair<double, Action>(t, a);
  static void Main() {
''' + '\n'.join(f'    Case({q(c["name"])}, {c["seconds"]}, {c["at"][0]}, {c["at"][1]}, ' + ', '.join(f'A({x[0]}, () => {step[x[1]](x[2:])})' for x in c['steps']) + ');' for c in data) + '\n  }\n}\n'
lines = lambda t: dict(l.split('\t', 1) for l in t.splitlines() if '\t' in l)
js = lines(subprocess.run(['node', str(HERE / 'run_js.mjs')], capture_output=True, text=True, env={**os.environ, 'NODE_NO_WARNINGS': '1'}, check=True).stdout)
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / 'Main.cs'; src.write_text(main, encoding='utf-8'); exe = Path(tmp) / 't.exe'; mono = str(S / 'MonoBleedingEdge/bin/mono'); refs = [f'-r:{S}/UnityReferenceAssemblies/unity-4.8-api/{n}' for n in ('mscorlib.dll', 'System.dll', 'System.Core.dll', 'Facades/netstandard.dll')]
    b = subprocess.run([mono, str(S / 'MonoBleedingEdge/lib/mono/4.5/csc.exe'), '-nologo', '-nostdlib', '-langversion:9', '-target:exe', f'-out:{exe}', *refs, *(str(RT / f'Linchang{n}.cs') for n in ('Companion', 'Powers', 'Rules', 'Story', 'Quest')), str(src)], capture_output=True, text=True)
    if b.returncode: print('C# build failed:\n' + '\n'.join([l for l in (b.stdout + b.stderr).splitlines() if 'error' in l][:10])); sys.exit(1)
    cs = lines(subprocess.run([mono, str(exe)], capture_output=True, text=True, check=True).stdout)
bad = 0
for c in data:
    a, b = js.get(c['name'], '||'), cs.get(c['name'], '||'); ev, n, end = a.split('|'); names = [e.split(' ', 1)[1] for e in ev.split('; ') if e]; count = {k: int(v) for k, v in (x.split('=') for x in n.split()) if k != 'task:stopped'}
    seen = [x for x in names if any(x == e or x == 'task:' + e for e in c['ends'])]; ok = count == c['counts'] and all(e in names or 'task:' + e in names for e in c['ends']) and (c['name'][:8] != 'stopping' or 'foes 0' in end) and (not c['ends'] or len(seen) >= len(c['ends'])); bad += not (ok and a == b)
    print('PASS' if ok and a == b else 'FAIL', c['name'], '|', n, '|', end, '' if ok and a == b else f'\n   js {a}\n   c# {b}')
print(f'{len(data) - bad} of {len(data)} scenarios agree in both engines'); sys.exit(bool(bad))
