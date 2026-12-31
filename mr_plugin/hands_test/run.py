"""Runs made-up hand motions through both hand readers, sim/hands.js and Runtime/LinchangHands.cs (compiled with Unity's own
compiler, run on its Mono), and checks each against the expected events and against the other.
The motions are computed from a simple model of a hand with 2 mm of tracking noise. They test the logic, not a real headset.
Run: python3 mr_plugin/hands_test/run.py"""
import math, random, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent; SDK = HERE.parent / 'sdk/com.linchang.sdk/Runtime/LinchangHands.cs'
S = Path('/Applications/Unity/Hub/Editor/6000.6.0f1/Unity.app/Contents/Resources/Scripting')
rng = random.Random(7)
BASE = {'index': (-.024, .092), 'middle': (0, .095), 'ring': (.021, .09), 'little': (.04, .08)}

def hand(shape, at=(0, 1.2, -.4), side='right', scale=1.0, noise=.002, turn=0.0):
    """15 joints in metres. shape gives each finger 'out', 'curl' or 'half', and the thumb a place."""
    f = {'open': ('out',) * 4 + ('side',), 'fist': ('curl',) * 4 + ('across',), 'thumbs_up': ('curl',) * 4 + ('side',), 'thumbs_down': ('curl',) * 4 + ('side',),
         'victory': ('out', 'out', 'curl', 'curl', 'across'), 'point': ('out', 'curl', 'curl', 'curl', 'across'), 'relaxed': ('half',) * 4 + ('near',),
         'around': ('wrap',) * 4 + ('side',), 'trigger': ('out', 'wrap', 'wrap', 'wrap', 'side'), 'trigger_fist': ('out', 'curl', 'curl', 'curl', 'across'), 'pinch': ('pinch', 'out', 'out', 'out', 'pinch'), 'pinch_closed': ('pinch', 'curl', 'curl', 'curl', 'pinch')}[shape]
    p = [(0, 0, 0), (-.03, .035, .005), {'side': (-.09, .05, .005), 'across': (.0, .062, .048), 'near': (-.045, .085, .02), 'pinch': (-.028, .098, .056)}[f[4]]]
    fan = {'index': -.25, 'middle': -.03, 'ring': .1, 'little': .25} if shape != 'fist' else dict.fromkeys(BASE, 0)
    for name, state in zip(BASE, f):
        x, y = BASE[name]; a = fan[name]
        if state == 'out': m, t = (x + .04 * a, y + .04, 0), (x + .085 * a, y + .085, 0)
        elif state == 'curl': m, t = (x, y + .018, .036), (x, y - .028, .034)
        elif state == 'wrap': m, t = (x + .02 * a, y + .03, .024), (x, y + .005, .062)          # fingers around a cup or the edge of a cube
        elif state == 'half': m, t = (x, y + .032, .024), (x, y + .03, .062)
        else: m, t = (x - .002, y + .03, .03), (-.024, .1, .062)
        p += [(x, y, 0), m, t]
    angle = {'thumbs_up': -math.pi / 2, 'thumbs_down': math.pi / 2}.get(shape, 0) + turn          # turns the thumb to point up or down
    c, s = math.cos(angle), math.sin(angle); out = []
    for x, y, z in p:
        x, y = x * c - y * s, x * s + y * c
        if side == 'left': x = -x
        out.append([scale * v + o + rng.gauss(0, noise) for v, o in zip((x, y, z), at)])
    return out

def blend(a, b, k): return [[u + (v - u) * k for u, v in zip(p, q)] for p, q in zip(a, b)]
def play(keys, side='right', fps=30, **more):
    """keys: (seconds, shape or None, position). Returns one hand or None per frame, moving smoothly between keys over 0.12 s."""
    frames = []; prev = None
    for length, shape, at in keys:
        for i in range(round(length * fps)):
            now = hand(shape, at, side, **more) if shape else None
            k = min(1, (i + 1) / (.12 * fps))
            frames.append(blend(prev, now, k) if now and prev and k < 1 else now)
        prev = now if shape else None
    return frames
A, B = (0.1, 1.2, -.4), (.35, 1.0, -.5)
def approach(seconds, start, end, lose=False, side='left', hold=.3):
    n = round(seconds * 30); sign = -1 if side == 'left' else 1
    f = [hand('open', (sign * (start + (end - start) * i / n), 1.2, -.4), side) for i in range(n + 1)]
    return [hand('open', (sign * start, 1.2, -.4), side) for _ in range(12)] + f + [None if lose else hand('open', (sign * end, 1.2, -.4), side) for _ in range(round(hold * 30))]
PINCH_AT = (A[0] - .026, A[1] + .099, A[2] + .059)                     # where the pinch of a hand at A is
def grip_at(shape, at):                                                 # the middle of the space a hand of this shape closes around
    j = hand(shape, at, noise=0); palm = [(a + b) / 2 for a, b in zip(j[0], j[6])]; return tuple((p + sum(j[k][i] for k in (5, 8, 11, 14)) / 4) / 2 for i, p in enumerate(palm))
CUBE = grip_at('around', A); FAR = (.1, 1.2, .1); C = (A[0] + .02, A[1], A[2]); PASS = (A[0] - .01, A[1] + .01, A[2] + .01)
CASES = [
 ('walk up, reach, close the hand around the cube, carry it, let go', None, play([(.5, 'relaxed', FAR), (.4, 'open', FAR), (.4, 'open', A), (.8, 'around', A), (.8, 'around', B), (.6, 'open', B)]), CUBE, ['pose right palm', 'grab right p1', 'carry right p1', 'swing right p1', 'carry right p1', 'drop right p1 put']),
 ('a full fist takes it too', None, play([(.4, 'relaxed', FAR), (.4, 'open', A), (.8, 'fist', A), (.6, 'open', A)]), CUBE, ['pose right palm', 'grab right p1', 'carry right p1', 'drop right p1 put']),
 ('taken with a tight fist and then held loosely it stays in the hand', None, play([(.4, 'relaxed', FAR), (.4, 'open', A), (.6, 'fist', A), (.25, 'around', B), (.8, 'around', B)]), CUBE, ['pose right palm', 'grab right p1', 'carry right p1', 'swing right p1', 'carry right p1']),
 ('closing the hand far from the cube takes nothing', None, play([(.4, 'relaxed', B), (.2, 'open', B), (.8, 'around', B), (.5, 'relaxed', B)]), CUBE, []),
 ('a fist that passes through the cube takes nothing', None, play([(.8, 'fist', FAR), (.5, 'fist', A), (.8, 'fist', B)]), CUBE, ['pose right fist']),
 ('a relaxed hand beside the cube takes nothing', None, play([(.4, 'relaxed', FAR), (2, 'relaxed', A)]), CUBE, []),
 ('losing the hand for a moment keeps the cube in it', None, play([(.4, 'relaxed', FAR), (.4, 'open', A), (.6, 'around', A), (.25, None, A), (.6, 'around', A), (.5, 'open', A)]), CUBE, ['pose right palm', 'grab right p1', 'carry right p1', 'drop right p1 put']),
 ('a camera that loses the hand for three seconds does not make it drop the thing', None, play([(.4, 'relaxed', FAR), (.4, 'open', A), (.6, 'around', A), (3, None, A), (.6, 'around', A)]), CUBE, ['pose right palm', 'grab right p1', 'carry right p1']),
 ('losing the hand for very long gives it up', None, play([(.4, 'relaxed', FAR), (.4, 'open', A), (.6, 'around', A), (5.6, None, A)]), CUBE, ['pose right palm', 'grab right p1', 'carry right p1', 'drop right p1 lost']),
 # Kept in the hand, thrown away, put down.
 ('the hand opens for an instant: it stays', None, play([(.4, 'relaxed', FAR), (.4, 'open', A), (.6, 'fist', A), (.22, 'open', A), (.6, 'fist', A)]), CUBE, ['pose right palm', 'grab right p1', 'carry right p1', 'squeeze right p1', 'carry right p1']),
 ('opening the hand in a quick movement throws it away', None, play([(.4, 'relaxed', FAR), (.4, 'open', A), (.6, 'fist', A)]) + [hand('fist' if i < 5 else 'open', (A[0] + .05 * i, A[1] + .02 * i, A[2]), noise=.001) for i in range(12)], CUBE, ['pose right palm', 'grab right p1', 'carry right p1', 'drop right p1 thrown']),
 ('opening the hand and then taking it away quickly is letting go, not throwing', None, play([(.4, 'relaxed', FAR), (.4, 'open', A), (.6, 'fist', A), (.16, 'open', A)]) + [hand('open', (A[0], A[1] - .05 * i, A[2]), noise=.001) for i in range(1, 9)], CUBE, ['pose right palm', 'grab right p1', 'carry right p1', 'drop right p1 left']),
 ('an open hand that moves on carries it on the palm', None, play([(.4, 'relaxed', FAR), (.4, 'open', A), (.6, 'fist', A)]) + [hand('open', (A[0] + .016 * i, A[1], A[2]), noise=.001) for i in range(20)] + play([(.6, 'fist', (A[0] + .32, A[1], A[2]))]), CUBE, ['pose right palm', 'grab right p1', 'carry right p1', 'squeeze right p1', 'carry right p1']),
 ('shaken to and fro', None, play([(.4, 'relaxed', FAR), (.4, 'open', A), (.6, 'fist', A)]) + [hand('fist', (A[0] + .035 * math.sin(i * 2 * math.pi / 12), A[1], A[2])) for i in range(30)] + play([(.3, 'fist', A)]), CUBE, ['pose right palm', 'grab right p1', 'carry right p1', 'shake right p1', 'carry right p1']),
 ('swung once', None, play([(.4, 'relaxed', FAR), (.4, 'open', A), (.8, 'fist', A)]) + [hand('fist', (A[0] - .3 * min(1, max(0, (i - 1) / 6)), A[1], A[2])) for i in range(9)] + play([(.5, 'fist', (A[0] - .3, A[1], A[2]))]), CUBE, ['pose right palm', 'grab right p1', 'carry right p1', 'swing right p1', 'carry right p1']),
 ('moved calmly it is neither shaken nor swung', None, play([(.4, 'relaxed', FAR), (.4, 'open', A), (.6, 'fist', A)]) + [hand('fist', (A[0] + .25 * i / 30, A[1], A[2])) for i in range(31)] + [hand('fist', (A[0] + .25 - .25 * i / 30, A[1], A[2])) for i in range(31)], CUBE, ['pose right palm', 'grab right p1', 'carry right p1']),
 ('the finger is already out when it is taken, then pulls', None, play([(.4, 'relaxed', FAR), (.4, 'open', A), (.7, 'trigger_fist', A), (.5, 'fist', A)]), CUBE, ['pose right palm', 'grab right p1', 'carry right p1', 'use right p1', 'carry right p1']),
 ('with a thing in the hand, a pinch with the other fingers open talks and drops nothing', None, play([(.4, 'relaxed', FAR), (.4, 'open', A), (.6, 'around', A), (1, 'pinch', A), (.6, 'around', A)]), CUBE, ['pose right palm', 'grab right p1', 'carry right p1', 'talk_start right', 'carry right p1', 'talk_end right', 'carry right p1']),
 ('the other hand takes it over', play([(1.6, 'relaxed', FAR), (.4, 'open', PASS), (.8, 'around', PASS), (.5, 'open', PASS)], 'left'), play([(.4, 'relaxed', FAR), (.4, 'open', A), (1.6, 'around', A), (.8, 'open', A)]), CUBE,
  ['pose right palm', 'grab right p1', 'carry right p1', 'pose left palm', 'carry right p1', 'pass left p1', 'carry left p1', 'pose right palm', 'carry left p1', 'drop left p1 put']),
 ('holding a thing, the index finger pulls twice like a trigger', None, play([(.4, 'relaxed', FAR), (.4, 'open', A), (.6, 'around', A), (.3, 'trigger', A), (.3, 'around', A), (.3, 'trigger', A), (.4, 'around', A), (.5, 'open', A)]), CUBE,
  ['pose right palm', 'grab right p1', 'carry right p1', 'use right p1', 'carry right p1', 'use right p1', 'carry right p1', 'drop right p1 put']),
 ('the same around a thin handle', None, play([(.4, 'relaxed', FAR), (.4, 'open', A), (.6, 'fist', A), (.3, 'trigger_fist', A), (.4, 'fist', A), (.5, 'open', A)]), CUBE, ['pose right palm', 'grab right p1', 'carry right p1', 'use right p1', 'carry right p1', 'drop right p1 put']),
 ('the other fingers loosen while the index finger is out', None, play([(.4, 'relaxed', FAR), (.4, 'open', A), (.6, 'fist', A)]) + [blend(hand('fist', A), blend(hand('trigger_fist', A), hand('trigger', A), .62), min(1, i / 4)) for i in range(12)] + [blend(hand('fist', A), hand('around', A), .3) for i in range(12)] + play([(.5, 'open', A)]), CUBE, ['pose right palm', 'grab right p1', 'carry right p1', 'use right p1', 'carry right p1', 'drop right p1 put']),
 ('opening the whole hand with the index finger first lets go and uses nothing', None, play([(.4, 'relaxed', FAR), (.4, 'open', A), (.6, 'around', A), (.12, 'trigger', A), (.6, 'open', A)]), CUBE, ['pose right palm', 'grab right p1', 'carry right p1', 'drop right p1 put']),
 ('pinch and hold talks, release sends', None, play([(.5, 'relaxed', A), (2, 'pinch', A), (.6, 'relaxed', A)]), None, ['talk_start right', 'talk_end right']),
 ('the same with the other fingers closed', None, play([(.5, 'relaxed', A), (2, 'pinch_closed', A), (.6, 'relaxed', A)]), None, ['talk_start right', 'talk_end right']),
 ('a quick pinch is a tap', None, play([(.5, 'relaxed', A), (.2, 'pinch', A), (.6, 'relaxed', A)]), None, ['talk_start right', 'talk_cancel right', 'tap right']),
 ('left hand works too', play([(.5, 'relaxed', A), (1, 'pinch', A), (.6, 'relaxed', A)], 'left'), None, None, ['talk_start left', 'talk_end left']),
 ('pinch a prop, carry it, put it down', None, play([(.5, 'relaxed', A), (.6, 'pinch', A), (.8, 'pinch', B), (.6, 'relaxed', B)]), PINCH_AT, ['grab right p1', 'carry right p1', 'swing right p1', 'carry right p1', 'drop right p1 put']),
 ('pinch a prop and let go at once picks it up', None, play([(.5, 'relaxed', A), (.2, 'pinch', A), (.6, 'relaxed', A)]), PINCH_AT, ['grab right p1', 'pick right p1']),
 ('thumbs up', None, play([(.4, 'relaxed', A), (.8, 'thumbs_up', A), (.4, 'relaxed', A)]), None, ['pose right thumbs_up']),
 ('thumbs down', None, play([(.4, 'relaxed', A), (.8, 'thumbs_down', A), (.4, 'relaxed', A)]), None, ['pose right thumbs_down']),
 ('a fist is a fist and never a pinch', None, play([(.4, 'relaxed', A), (1.2, 'fist', A), (.4, 'relaxed', A)]), None, ['pose right fist']),
 ('V sign', play([(.4, 'relaxed', A), (.8, 'victory', A), (.4, 'relaxed', A)], 'left'), None, None, ['pose left victory']),
 ('open palm', None, play([(.4, 'relaxed', A), (.8, 'open', A), (.4, 'relaxed', A)]), None, ['pose right palm']),
 ('pointing alone does nothing', None, play([(.4, 'relaxed', A), (1.2, 'point', A), (.4, 'relaxed', A)]), None, []),
 ('a relaxed hand does nothing', play([(2, 'relaxed', A)], 'left'), play([(2, 'relaxed', B)]), None, []),
 ('a pose shown for a moment is ignored', None, play([(.4, 'relaxed', A), (.2, 'victory', A), (.6, 'relaxed', A)]), None, []),
 ('clap', approach(.2, .3, .03), approach(.2, .3, .03, side='right'), None, ['pose left palm', 'pose right palm', 'pose both clap']),
 ('clap when the headset loses one hand', approach(.2, .3, .07, True), approach(.2, .3, .07, side='right'), None, ['pose left palm', 'pose right palm', 'pose both clap']),
 ('bringing the hands together slowly is no clap', approach(2, .3, .03), approach(2, .3, .03, side='right'), None, ['pose left palm', 'pose right palm']),
 ('losing the hand for a moment does not cut the sentence', None, play([(.5, 'relaxed', A), (1, 'pinch', A), (.25, None, A), (1, 'pinch', A), (.5, 'relaxed', A)]), None, ['talk_start right', 'talk_end right']),
 ('losing the hand for long ends the sentence', None, play([(.5, 'relaxed', A), (1, 'pinch', A), (1, None, A)]), None, ['talk_start right', 'talk_end right']),
 ('a second pinch while talking changes nothing', play([(1.2, 'relaxed', B), (.6, 'pinch', B), (1.2, 'relaxed', B)], 'left'), play([(.5, 'relaxed', A), (2, 'pinch', A), (.5, 'relaxed', A)]), None, ['talk_start right', 'talk_end right']),
 ("a child's hand", None, play([(.5, 'relaxed', A), (1, 'pinch', A), (.6, 'relaxed', A), (.8, 'thumbs_up', A)], scale=.65), None, ['talk_start right', 'talk_end right', 'pose right thumbs_up']),
 # Things seen from afar, one behind the other: p1 where the open hand is, p2 all round it. Only the whole hand asks for them.
 ('closing the hand over a far thing takes it, not the one behind that comes under the closing hand', None, play([(.4, 'relaxed', FAR), (.6, 'open', A), (.8, 'fist', A), (.6, 'open', A)]), (*grip_at('open', A), 1), ['pose right palm', 'grab right p1', 'carry right p1', 'drop right p1 put']),
 ('slowly closing it as well', None, play([(.6, 'open', A)]) + [blend(hand('open', A), hand('fist', A), i / 14) for i in range(15)] + play([(.5, 'fist', A), (.6, 'open', A)]), (*grip_at('open', A), 1), ['pose right palm', 'grab right p1', 'carry right p1', 'drop right p1 put']),
 ('a pinch over a far thing is still talking', None, play([(.5, 'relaxed', A), (1, 'pinch', A), (.6, 'relaxed', A)]), (*grip_at('open', A), 1), ['talk_start right', 'talk_end right']),
 ('a tilted hand', None, play([(.5, 'relaxed', A), (1, 'pinch', A), (.6, 'relaxed', A)], turn=.9), None, ['talk_start right', 'talk_end right']),
]
lines = []
for name, l, r, prop, _ in CASES:
    lines.append('# ' + name); lines.append('P ' + ' '.join(f'{v:.6f}' for v in prop) if prop else 'P -')
    for i in range(max(len(l or []), len(r or []))):
        lines.append(f'F {i / 30:.6f}')
        for tag, h in (('L', l), ('R', r)):
            j = h[i] if h and i < len(h) else None
            if j: lines.append(tag + ' ' + ' '.join(f'{v:.6f}' for p in j for v in p))
JS = """import { readFileSync } from 'fs'; import { HandReader } from '%s';
let r, prop, t = null, hands, out = [];
const flush = () => { if (t === null) return; for (const e of r.update(t, hands, (p, grasp) => { const d = prop ? Math.hypot(p[0]-prop[0], p[1]-prop[1], p[2]-prop[2]) : 9; return prop && prop[3] ? !grasp ? '' : d < 0.03 ? 'p1' : d < 0.4 ? 'p2' : '' : d < 0.08 ? 'p1' : ''; })) { const s = [e.type, e.side, e.id, e.name].filter(Boolean).join(' '); if (!(e.type === 'carry' && out[out.length-1] === s)) out.push(s); } };
const vec = a => { const o = []; for (let i = 0; i < a.length; i += 3) o.push(a.slice(i, i + 3)); return o; };
for (const l of readFileSync(process.argv[2], 'utf8').split('\\n')) { const a = l.slice(2).split(' ').map(Number);
  if (l[0] === '#') { flush(); t = null; if (r) console.log(out.join(',')); r = new HandReader(); out = []; }
  else if (l[0] === 'P') prop = l === 'P -' ? null : a; else if (l[0] === 'F') { flush(); t = a[0]; hands = { left: null, right: null }; }
  else if (l[0] === 'L') hands.left = vec(a); else if (l[0] === 'R') hands.right = vec(a); }
flush(); console.log(out.join(','));"""
CS = """using System; using System.Collections.Generic; using System.Globalization; using System.IO; using Linchang;
class T { static HandReader r; static P3? prop; static bool far; static double t = -1; static P3[] l, h; static List<string> o = new List<string>();
 static float[] Nums(string s) { var a = s.Substring(2).Split(' '); var f = new float[a.Length]; for (int i = 0; i < a.Length; i++) f[i] = float.Parse(a[i], CultureInfo.InvariantCulture); return f; }
 static P3[] Vec(float[] a) { var p = new P3[a.Length / 3]; for (int i = 0; i < p.Length; i++) p[i] = new P3(a[3*i], a[3*i+1], a[3*i+2]); return p; }
 static void Flush() { if (t < 0) return; foreach (var e in r.Update(t, l, h, (p, grasp) => { float d = prop.HasValue ? P3.Dist(p, prop.Value) : 9; return far ? !grasp ? "" : d < 0.03f ? "p1" : d < 0.4f ? "p2" : "" : d < 0.08f ? "p1" : ""; })) { var s = e.type + " " + e.side + (string.IsNullOrEmpty(e.id) ? "" : " " + e.id) + (string.IsNullOrEmpty(e.name) ? "" : " " + e.name); if (!(e.type == "carry" && o.Count > 0 && o[o.Count-1] == s)) o.Add(s); } }
 static void Main(string[] args) { foreach (var x in File.ReadAllLines(args[0])) { if (x[0] == '#') { Flush(); t = -1; if (r != null) Console.WriteLine(string.Join(",", o)); r = new HandReader(); o.Clear(); }
  else if (x[0] == 'P') { far = false; if (x == "P -") prop = null; else { var n = Nums(x); prop = new P3(n[0], n[1], n[2]); far = n.Length > 3; } } else if (x[0] == 'F') { Flush(); t = double.Parse(x.Substring(2), CultureInfo.InvariantCulture); l = h = null; }
  else if (x[0] == 'L') l = Vec(Nums(x)); else if (x[0] == 'R') h = Vec(Nums(x)); } Flush(); Console.WriteLine(string.Join(",", o)); } }"""
with tempfile.TemporaryDirectory() as d:
    d = Path(d); (d / 'motions.txt').write_text('\n'.join(lines)); (d / 'run.mjs').write_text(JS % (HERE.parent / 'sim/hands.js').as_uri()); (d / 'T.cs').write_text(CS)
    js = subprocess.run(['node', d / 'run.mjs', d / 'motions.txt'], capture_output=True, text=True)
    mono = S / 'MonoBleedingEdge/bin/mono'
    c = subprocess.run([mono, S / 'MonoBleedingEdge/lib/mono/4.5/csc.exe', '-nologo', '-langversion:9', f'-out:{d}/t.exe', d / 'T.cs', SDK], capture_output=True, text=True)
    if c.returncode: sys.exit('C# did not compile:\n' + c.stdout)
    cs = subprocess.run([mono, d / 't.exe', d / 'motions.txt'], capture_output=True, text=True)
if js.returncode or cs.returncode: sys.exit(js.stderr + cs.stderr)
a, b = js.stdout.rstrip('\n').split('\n'), cs.stdout.rstrip('\n').split('\n'); good = 0
assert len(a) == len(b) == len(CASES), (len(a), len(b), len(CASES))
for (name, *_, want), x, y in zip(CASES, a, b):
    ok = x == y == ','.join(want); good += ok
    print('PASS' if ok else 'FAIL', name, '' if ok else f'\n     want {",".join(want)}\n     js   {x}\n     c#   {y}')
print(f'{good} of {len(CASES)} motions read as expected by both readers'); sys.exit(good != len(CASES))
