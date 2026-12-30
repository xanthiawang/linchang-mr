"""Runs scenarios.json through both rule interpreters, the JavaScript one (sim/rules.js) and the C# one
(sdk/.../Runtime/LinchangRules.cs, compiled with Unity's own compiler and run on its Mono, no Unity licence needed),
and checks each against the expected list and against the other. Run: python3 mr_plugin/rules_test/run.py"""
import json, os, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent; SDK = HERE.parent / 'sdk' / 'com.linchang.sdk' / 'Runtime' / 'LinchangRules.cs'
S = Path('/Applications/Unity/Hub/Editor/6000.6.0f1/Unity.app/Contents/Resources/Scripting')
data = json.load(open(HERE / 'scenarios.json', encoding='utf-8'))

def lit(v):
    if isinstance(v, bool): return 'true' if v else 'false'
    if isinstance(v, (int, float)): return f'{v}f'
    return json.dumps(v, ensure_ascii=False)
def rule_code(r):
    conds = ', '.join(f'new RuleCondition {{ left = {lit(c["left"])}, cmp = {lit(c["cmp"])}, right = {lit(c["right"])} }}' for c in r['conditions'])
    acts = ', '.join('new RuleAction { ' + ', '.join(f'{k} = {lit(a.get(k, ""))}' for k in ('op', 'effect', 'target', 'model', 'kind', 'text')) + ' }' for a in r['actions'])
    w = r['when']
    return (f'new Rule {{ id = {lit(r["id"])}, when = new RuleWhen {{ @event = {lit(w["event"])}, kind = {lit(w["kind"])}, seconds = {lit(w["seconds"])}, repeat = {lit(w["repeat"])} }}, '
            f'conditions = new List<RuleCondition> {{ {conds} }}, actions = new List<RuleAction> {{ {acts} }}, once = {lit(r["once"])}, cooldown = {lit(r["cooldown"])} }}')
def steps_code(sc):
    out = []
    for step in sc['steps']:
        t, what, args = step[0], step[1], step[2:]
        out.append(f'now = {t};')
        if what == 'add': out.append(f'engine.Add({rule_code(data["rules"][args[0]])}, now);')
        elif what == 'raise': out.append(f'engine.Raise({lit(args[0])}, {lit(args[1])}, now);')
        elif what == 'tick': out.append('engine.Tick(now);')
        elif what == 'set_alive': out.append(f'alive[{lit(args[0])}] = {int(args[1])};')
        elif what == 'set_state': out.append(f'state[{lit(args[0])}] = {lit(args[1])};')
        elif what == 'undo': out.append('engine.Undo();')
        elif what == 'clear': out.append('engine.Clear();')
        elif what == 'offer': out.append(f'engine.Offer({rule_code(data["rules"][args[0]])});')
        elif what == 'confirm': out.append('engine.Confirm(now);')
        elif what == 'decline': out.append('engine.Decline();')
        elif what == 'burst': out.append(f'for (int i = 0; i < {int(args[2])}; i++) {{ now = {t} + i * 0.01; engine.Raise({lit(args[0])}, {lit(args[1])}, now); }}')
    return '\n            '.join(out)
CS = '''using System; using System.Collections.Generic; using System.Globalization; using Linchang;
static class RulesTest {
    static Dictionary<string, int> alive; static Dictionary<string, float> state; static double now; static RuleEngine engine; static string sc;
    static void Act(RuleAction a, Rule r) {
        string d = a.op == "effect" ? a.effect + (a.target != "" ? ">" + a.target : "") : a.op == "spawn" ? a.model : a.op == "remove" ? a.kind : a.op == "say" ? a.text : a.op == "reraise" ? a.kind : "";
        Console.WriteLine(sc + "\\t" + Math.Round(now, 3).ToString("0.###", CultureInfo.InvariantCulture) + "|" + r.id + "|" + a.op + "|" + d);
        if (a.op == "throw") throw new Exception("boom");
        if (a.op == "reraise") engine.Raise("collect", a.kind, now);
    }
    static void Start(string name) {
        sc = name; now = 0; alive = new Dictionary<string, int>(); state = new Dictionary<string, float>();
        engine = new RuleEngine { MaxRules = 8, Act = Act, Alive = k => { alive.TryGetValue(k, out var v); return v; }, State = k => { state.TryGetValue(k, out var v); return v; } };
    }
    static void Main() {
%s
    }
}
''' % '\n'.join(f'        {{ Start({lit(sc["name"])});\n            {steps_code(sc)} }}' for sc in data['scenarios'])

def lines(text):
    got = {}
    for line in text.splitlines():
        if '\t' in line: name, rec = line.split('\t', 1); got.setdefault(name, []).append(rec)
    return got
js = lines(subprocess.run(['node', str(HERE / 'run_js.mjs')], capture_output=True, text=True, env={**os.environ, 'NODE_NO_WARNINGS': '1'}, check=True).stdout)
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / 'RulesTest.cs'; src.write_text(CS, encoding='utf-8'); exe = Path(tmp) / 'rules_test.exe'
    refs = [f'-r:{S}/UnityReferenceAssemblies/unity-4.8-api/{n}' for n in ('mscorlib.dll', 'System.dll', 'System.Core.dll', 'Facades/netstandard.dll')]
    build = subprocess.run([str(S / 'MonoBleedingEdge/bin/mono'), str(S / 'MonoBleedingEdge/lib/mono/4.5/csc.exe'), '-nologo', '-nostdlib', '-langversion:9', '-target:exe', f'-out:{exe}', *refs, str(SDK), str(src)],
                           capture_output=True, text=True)
    problems = [l for l in (build.stdout + build.stderr).splitlines() if 'error' in l]
    if build.returncode or problems: print('C# build failed:\n' + '\n'.join(problems or [build.stdout + build.stderr])); sys.exit(1)
    cs = lines(subprocess.run([str(S / 'MonoBleedingEdge/bin/mono'), str(exe)], capture_output=True, text=True, check=True).stdout)
bad = 0
for sc in data['scenarios']:
    a, b = js.get(sc['name'], []), cs.get(sc['name'], [])
    want = (lambda got: len(got) == sc['expect_count']) if 'expect_count' in sc else (lambda got: got == sc['expect'])
    ok_js, ok_cs, same = want(a), want(b), a == b; bad += not (ok_js and ok_cs and same)
    print('PASS' if ok_js and ok_cs and same else 'FAIL', f"js {'ok' if ok_js else 'WRONG'}  c# {'ok' if ok_cs else 'WRONG'}  {'same' if same else 'DIFFERENT'} |", sc['name'])
    if not (ok_js and ok_cs and same): print('   expected', sc.get('expect', sc.get('expect_count')), '\n   js', a, '\n   c#', b)
print(f"{len(data['scenarios']) - bad} of {len(data['scenarios'])} scenarios agree in both interpreters"); sys.exit(1 if bad else 0)
