"""Runs scenarios.json through both companions, the JavaScript one (sim/companion.js) and the C# one (Runtime/LinchangCompanion.cs, compiled with
Unity's own compiler and run on its Mono, no Unity licence needed). Each is checked against the expected events, and the two against each other,
times and end positions included. Run: python3 mr_plugin/companion_test/run.py"""
import json, os, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent; SDK = HERE.parent / 'sdk' / 'com.linchang.sdk' / 'Runtime' / 'LinchangCompanion.cs'
S = Path('/Applications/Unity/Hub/Editor/6000.6.0f1/Unity.app/Contents/Resources/Scripting')
data = json.load(open(HERE / 'scenarios.json', encoding='utf-8')); q = lambda v: json.dumps(v, ensure_ascii=False)
steps = lambda l: 'null' if l is None else 'new List<CompanionStep> { ' + ', '.join(f'new CompanionStep {{ @do = {q(p["do"])}, thing = {q(p.get("thing", ""))}, at = {q(p.get("at", ""))}, seconds = {p.get("seconds", 0)}f }}' for p in l) + ' }'
answer = lambda a: 'null' if a is None else f'new CompanionAnswer {{ kind = {q(a["kind"])}, thought = {q(a.get("thought", ""))}, say = {q(a.get("say", ""))}, more = {str(a.get("more", False)).lower()}, steps = {steps(a.get("steps", []))} }}'
def code(s):
    what, a, b = s[1], s[2] if len(s) > 2 else None, s[3] if len(s) > 3 else None
    return {'hear': lambda: f'w.C.Hear({q(a)}, n, {steps(b or None)})', 'answer': lambda: f'w.C.Reply({"w.C.Serial" if a == "last" else a}, {answer(b)}, n)', 'player': lambda: f'w.Now.player = new Spot({a}, 0, {b})', 'reach': lambda: f'w.Now.Find({q(a)}).reached = {str(b).lower()}',
            'takes': lambda: f'{{ var t = w.Now.Find({q(a)}); bool mine = t.held == "me"; t.held = "player"; t.on = "player"; if (mine) w.C.Taken({q(a)}, n); }}', 'drops': lambda: f'{{ var t = w.Now.Find({q(a)}); t.held = ""; t.on = "surface:floor_1"; t.x = {b}; t.y = t.half; t.z = 1.5; }}',
            'remove': lambda: f'w.Now.things.Remove(w.Now.Find({q(a)}))', 'freeze': lambda: f'w.Now.Find({q(a)}).frozen = {str(b).lower()}', 'stop': lambda: 'w.C.Stop(n)', 'prop': lambda: f'w.Add({q(a)}, "苹果", "prop", {b}, 0.15, 0.6, "surface:floor_1", 0.15)'}[what]()
main = 'using System; using System.Collections.Generic; using Linchang;\nstatic class T { static KeyValuePair<double, Action<World, double>> At(double t, Action<World, double> a) => new KeyValuePair<double, Action<World, double>>(t, a);\n  static void Main() {\n' + '\n'.join(
    f'    World.Run({q(sc["name"])}, {sc["seconds"]}, new[] {{ ' + ', '.join(f'At({s[0]}, (w, n) => {code(s) if code(s).startswith("{") else "{ " + code(s) + "; }"})' for s in sc['steps']) + ' });' for sc in data['scenarios']) + '\n  }\n}\n'
def lines(text):
    got = {}
    for l in text.splitlines():
        if '\t' in l: n, r = l.split('\t', 1); got.setdefault(n, []).append(r)
    return got
js = lines(subprocess.run(['node', str(HERE / 'run_js.mjs')], capture_output=True, text=True, env={**os.environ, 'NODE_NO_WARNINGS': '1'}, check=True).stdout)
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / 'Main.cs'; src.write_text(main, encoding='utf-8'); exe = Path(tmp) / 't.exe'; mono = str(S / 'MonoBleedingEdge/bin/mono')
    refs = [f'-r:{S}/UnityReferenceAssemblies/unity-4.8-api/{n}' for n in ('mscorlib.dll', 'System.dll', 'System.Core.dll', 'Facades/netstandard.dll')]
    b = subprocess.run([mono, str(S / 'MonoBleedingEdge/lib/mono/4.5/csc.exe'), '-nologo', '-nostdlib', '-langversion:9', '-target:exe', f'-out:{exe}', *refs, str(SDK), str(SDK.with_name("LinchangPowers.cs")), str(HERE / 'World.cs'), str(src)], capture_output=True, text=True)
    if b.returncode: print('C# build failed:\n' + '\n'.join([l for l in (b.stdout + b.stderr).splitlines() if 'error' in l][:12] or [b.stdout + b.stderr])); sys.exit(1)
    cs = lines(subprocess.run([mono, str(exe)], capture_output=True, text=True, check=True).stdout)
bad = 0
for sc in data['scenarios']:
    a, b = js.get(sc['name'], []), cs.get(sc['name'], [])
    good = lambda g: bool(g) and [x.split('|', 1)[1] for x in g[:-1]] == sc['expect'] and all(e in g[-1] for e in sc['end']) and 'INSIDE' not in g[-1]
    ok = good(a) and good(b) and a == b; bad += not ok; print('PASS' if ok else 'FAIL', f"js {'ok' if good(a) else 'WRONG'}  c# {'ok' if good(b) else 'WRONG'}  {'same' if a == b else 'DIFFERENT'} |", sc['name'])
    if not ok: print('   expected', sc['expect'], sc['end'], '\n   js', a, '\n   c#', b)
print(f"{len(data['scenarios']) - bad} of {len(data['scenarios'])} scenarios agree in both companions"); sys.exit(bool(bad))
