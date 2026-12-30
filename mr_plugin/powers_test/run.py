"""Runs scenarios.json through both engines for what props can do, sim/powers.js and Runtime/LinchangPowers.cs (compiled with Unity's own compiler,
run on its Mono), and checks each against what is expected and against the other, times included. Run: python3 mr_plugin/powers_test/run.py"""
import json, os, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent; RT = HERE.parent / 'sdk' / 'com.linchang.sdk' / 'Runtime'; S = Path('/Applications/Unity/Hub/Editor/6000.6.0f1/Unity.app/Contents/Resources/Scripting')
data = json.load(open(HERE / 'scenarios.json')); q = json.dumps
def fields(d, cls, skip=()): return f'new {cls} {{ ' + ', '.join(f'{k} = {q(v) if isinstance(v, str) else v if k in ("count", "uses") else str(v) + "f"}' for k, v in d.items() if k not in skip) + ' }'
power = lambda p: fields(p, 'Power', ('what',))[:-2] + ', what = new List<PowerWhat> { ' + ', '.join(fields(w, 'PowerWhat') for w in p['what']) + ' } }'
def card(c):
    if not c: return 'null'
    if isinstance(c, str): c = {'id': c, 'powers': data['cards'][c]}
    lock = f', @lock = new CardLock {{ key = {q(c["lock"]["key"])} }}' if c.get('lock') else ''
    return f'new PropCard {{ id = {q(c["id"])}, powers = new List<Power> {{ ' + ', '.join(power(p) for p in c.get('powers', [])) + f' }}{lock} }}'
v = lambda l: f'new Spot({l[0]}, {l[1]}, {l[2]})'
step = {'use': lambda a: f'w.Use({q(a[0])}, t, {v(a[1])}, {v(a[2])})', 'land': lambda a: f'w.Land({q(a[0])}, t)', 'touch': lambda a: f'w.Touch({q(a[0])}, {q(a[1])}, t)', 'give': lambda a: f'w.Give({q(a[0])}, {q(a[1])})', 'took': lambda a: f'w.Took({q(a[0])})',
        'held': lambda a: f'Held({q(a[0])}, true)', 'hold': lambda a: f'Held({q(a[0])}, false)', 'place': lambda a: f'Place({q(a[0])}, {v(a[1])})', 'end': lambda a: 'Nothing()'}
main = '''using System; using System.Collections.Generic; using System.Globalization; using Linchang;
static class T {
  static SceneNow s; static Powers w; static double t; static List<string> log, held;
  static void Nothing() { } static void Held(string id, bool on) { s.Find(id).held = "player"; if (on) held.Add(id); } static void Place(string id, Spot p) { var o = s.Find(id); o.x = p.x; o.y = p.y; o.z = p.z; }
  static void Case(string name, double end, SceneThing[] things, params KeyValuePair<double, Action>[] steps) {
    s = new SceneNow { x0 = -3, x1 = 3, z0 = -3, z1 = 3, things = new List<SceneThing>(things) }; log = new List<string>(); held = new List<string>(); string At() => t.ToString("F2", CultureInfo.InvariantCulture) + " ";
    w = new Powers { Scene = () => s, Fx = (k, id, a, b, c, n) => { if (k == "light" || k == "fizzle" || k == "empty") log.Add(At() + k); }, Apply = (a, id, c, p, from) => { var parts = new List<string> { a.op }; if (a.effect != "") parts.Add(a.effect); else if (a.model != "") parts.Add(a.model); if (id != "") parts.Add(id); log.Add(At() + string.Join(" ", parts)); if (a.op == "remove") s.things.Remove(s.Find(id)); if (a.op == "unlock") s.Find(id).open = true; } };
    int k0 = 0; for (int n = 0; n * 0.02 <= end + 1e-9; n++) { t = n * 0.02; for (; k0 < steps.Length && steps[k0].Key <= t + 1e-9; k0++) steps[k0].Value(); w.Tick(t, 0.02, held); }
    var c2 = new List<string>(); foreach (var c in w.Counts) c2.Add(c.Key + "=" + c.Value); c2.Sort(string.CompareOrdinal); Console.WriteLine(name + "\\t" + string.Join("; ", log) + "|" + string.Join(" ", c2));
  }
  static KeyValuePair<double, Action> A(double at, Action a) => new KeyValuePair<double, Action>(at, a);
  static void Main() {
''' + '\n'.join(f'    Case({q(c["name"])}, {c["steps"][-1][0]}, new[] {{ ' + ', '.join(f'new SceneThing {{ id = {q(i)}, card = {card(cd)}, kind = {q(kind)}, x = {x}, y = {y}, z = {z}, half = {h} }}' for i, cd, kind, x, y, z, h in c['things']) + ' }, ' + ', '.join(f'A({x[0]}, () => {step[x[1]](x[2:])})' for x in c['steps']) + ');' for c in data['scenarios']) + '\n  }\n}\n'
lines = lambda t: dict(l.split('\t', 1) for l in t.splitlines() if '\t' in l)
js = lines(subprocess.run(['node', str(HERE / 'run_js.mjs')], capture_output=True, text=True, env={**os.environ, 'NODE_NO_WARNINGS': '1'}, check=True).stdout)
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / 'Main.cs'; src.write_text(main); exe = Path(tmp) / 't.exe'; mono = str(S / 'MonoBleedingEdge/bin/mono'); refs = [f'-r:{S}/UnityReferenceAssemblies/unity-4.8-api/{n}' for n in ('mscorlib.dll', 'System.dll', 'System.Core.dll', 'Facades/netstandard.dll')]
    b = subprocess.run([mono, str(S / 'MonoBleedingEdge/lib/mono/4.5/csc.exe'), '-nologo', '-nostdlib', '-langversion:9', '-target:exe', f'-out:{exe}', *refs, str(RT / 'LinchangCompanion.cs'), str(RT / 'LinchangPowers.cs'), str(src)], capture_output=True, text=True)
    if b.returncode: print('C# build failed:\n' + '\n'.join([l for l in (b.stdout + b.stderr).splitlines() if 'error' in l][:10])); sys.exit(1)
    cs = lines(subprocess.run([mono, str(exe)], capture_output=True, text=True, check=True).stdout)
bad = 0
for c in data['scenarios']:
    a, b = js.get(c['name'], '|'), cs.get(c['name'], '|'); ev, n = a.split('|'); got = [e.split(' ', 1)[1] for e in ev.split('; ') if e]; ok = got == c['expect'] and n == ' '.join(sorted(f'{k}={v}' for k, v in c['counts'].items())); bad += not (ok and a == b)
    print('PASS' if ok and a == b else 'FAIL', c['name'], '' if ok and a == b else f'\n   expected {c["expect"]} {c["counts"]}\n   js {a}\n   c# {b}')
print(f"{len(data['scenarios']) - bad} of {len(data['scenarios'])} scenarios agree in both engines"); sys.exit(bool(bad))
