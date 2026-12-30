"""Compares ways of making a rule, as planned in docs/rule_latency_plan_2026-12-28.md. Calls the service's own plan() in this process.
Run with nothing else using the GPU:  python3 mr_plugin/rules_test/latency.py [--set fresh|old] [--arms ABCD]"""
import hashlib, json, random, statistics, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent / 'service'))
import linchang_service as S, mock_rules as M, rules
ARMS = {'A': dict(fixed=False, short=False, why=True), 'B': dict(fixed=False, short=False, why=False),
        'C': dict(fixed=False, short=True, why=False), 'D': dict(fixed=True, short=False, why=True)}
arg = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
names = arg('--arms', 'ABC'); which = arg('--set', 'fresh')
cases = [('fresh', *c) for c in M.FRESH] if which == 'fresh' else [(s, *c) for s in ('DEV', 'HELDOUT', 'HELDOUT2', 'HELDOUT3') for c in getattr(M, s)]
code = hashlib.sha1(b''.join((HERE.parent / 'service' / f).read_bytes() for f in ('rules.py', 'fixed_rules.py', 'quick.py', 'linchang_service.py'))).hexdigest()[:10]
def one(arm, text, pointing, active):
    rules.WAY.update(ARMS[arm]); rules.CALLS.clear(); t = time.perf_counter()
    result, timing = S.plan(text, M.MANIFEST, {'props_alive': 1}, pointing, M.SURFACES, M.NONE, False, active, True)
    return result, timing, round((time.perf_counter() - t) * 1000, 1), [dict(c) for c in rules.CALLS]
random.seed(20261228); random.shuffle(cases); rows = []
for arm in names:
    for w in ('每次捡到石头就让我跳一下', '来一个石头，捡到以后我跳得很高'): one(arm, w, M.NONE, [])
for i, (group, text, pointing, active, ok) in enumerate(cases):
    order = names[i % len(names):] + names[:i % len(names)]
    for arm in order:
        result, timing, ms, calls = one(arm, text, pointing, active)
        path = 'quick' if timing.get('fast') else 'fixed' if timing.get('fixed') else 'model' if timing.get('rule') else 'usual'
        rows.append(dict(arm=arm, group=group, text=text, outcome=M.outcome(ok, result), path=path, ms=ms, calls=calls, commands=result['commands'], say=result['say']))
out = Path(S.LOCAL) / f'rule_latency_{which}_{names}_{int(time.time())}.json'
json.dump(dict(code=code, arms={a: ARMS[a] for a in names}, options=rules.OPTIONS, model=rules.MODEL, rows=rows), open(out, 'w'), ensure_ascii=False, indent=1)
made = {r['text'] for r in rows if r['path'] in ('fixed', 'model') and any(c['op'] in ('rule_add', 'rule_offer') for c in r['commands'])}
print(f'{len(cases)} sentences, code {code}, saved to {out.name}')
for a in names:
    mine = [r for r in rows if r['arm'] == a]; n = lambda o: sum(r['outcome'] == o for r in mine)
    timed = [r['ms'] for r in mine if r['text'] in made]; q = sorted(timed)
    fixed = [r['ms'] for r in mine if r['path'] == 'fixed']; words = [c['eval_count'] for r in mine if r['path'] == 'model' for c in r['calls']]
    print(f"{a}: right {n('PASS')}, offered {n('OFFER')}, wrong {n('FAIL')} | {len(timed)} rule sentences: median {statistics.median(timed):.0f} ms, 90% under {q[int(.9 * (len(q) - 1))]:.0f}, slowest {q[-1]:.0f} | read by fixed forms {len(fixed)}" + (f' (median {statistics.median(fixed):.1f} ms)' if fixed else '') + (f" | output words per call {statistics.mean(words):.0f}" if words else ''))
for text in dict.fromkeys(r['text'] for r in rows):
    o = {r['arm']: r for r in rows if r['text'] == text}
    if any(r['outcome'] != 'PASS' for r in o.values()): print(' ', ' '.join(f"{a}:{o[a]['outcome']}" for a in names), text, '|', next(r['say'] for r in o.values() if r['outcome'] != 'PASS')[:90])
