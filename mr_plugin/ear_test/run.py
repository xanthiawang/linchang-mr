"""Runs loudness curves through both ears, sim/ear.js and Runtime/LinchangEar.cs. The curves of speech are taken from sentences read by macOS, with room noise added.
Run: python3 mr_plugin/ear_test/run.py"""
import json, math, random, subprocess, sys, tempfile, wave, struct
from pathlib import Path
HERE = Path(__file__).resolve().parent; RT = HERE.parent / 'sdk/com.linchang.sdk/Runtime'; S = Path('/Applications/Unity/Hub/Editor/6000.6.0f1/Unity.app/Contents/Resources/Scripting'); rng = random.Random(5); STEP = .02
def speech(text, gain=1.0):
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(['say', '-v', 'Tingting', '-o', f'{d}/a.wav', '--data-format=LEI16@16000', text], check=True); w = wave.open(f'{d}/a.wav'); x = struct.unpack(f'<{w.getnframes()}h', w.readframes(w.getnframes()))
    n = int(16000 * STEP); return [gain * math.sqrt(sum(v * v for v in x[i:i + n]) / n) / 32768 for i in range(0, len(x) - n, n)]
room = lambda s, level=.003: [level * rng.uniform(.6, 1.4) for _ in range(round(s / STEP))]; add = lambda a, level=.003: [math.hypot(v, level * rng.uniform(.6, 1.4)) for v in a]; knock = lambda: [.2, .12, .05, .02]
SAY = speech('我想要一把手枪'); TWO = speech('把红色方块放到沙发上')
CASES = [('one sentence in a quiet room', room(1.5) + add(SAY) + room(1.5), False, ['start', 'stop']), ('two sentences with a pause between them', room(1) + add(SAY) + room(1.4) + add(TWO) + room(1.4), False, ['start', 'stop', 'start', 'stop']),
         ('a soft voice', room(1) + add([v * .3 for v in SAY]) + room(1.4), False, ['start', 'stop']), ('a room with a fan', room(4, .012) + add(SAY, .012) + room(1.6, .012), False, ['start', 'stop']), ('a quiet room for ten seconds', room(10), False, []),
         ('a knock on the table', room(1) + knock() + room(2), False, []), ('the game itself talks and the microphone hears a little of it', room(1) + add([v * .15 for v in TWO]) + room(1), True, []), ('the player talks over the game', room(1) + add([v * 1.3 for v in TWO]) + room(1.4), True, ['start', 'stop']),
         ('a short breath between two halves of a sentence', room(1) + add(SAY) + room(.35) + add(TWO) + room(1.4), False, ['start', 'stop'])]
JS = f"import {{ Ear }} from '{(HERE.parent / 'sim/ear.js').as_uri()}'; import {{ readFileSync }} from 'fs'; for (const [l, e] of JSON.parse(readFileSync(process.argv[2]))) {{ const r = new Ear(); console.log(l.map((v, i) => [r.hear(v, {STEP}, e), i]).filter(x => x[0]).map(x => x.join('@')).join(',')); }}"
CS = 'using System; using System.IO; using System.Collections.Generic; using System.Globalization; using Linchang; class T { static void Main(string[] a) { foreach (var l in File.ReadAllLines(a[0])) { var p = l.Split(\' \'); var r = new Ear(); var o = new List<string>(); for (int i = 1; i < p.Length; i++) { var s = r.Hear(double.Parse(p[i], CultureInfo.InvariantCulture), ' + str(STEP) + ', p[0] == "1"); if (s != "") o.Add(s + "@" + (i - 1)); } Console.WriteLine(string.Join(",", o)); } } }'
with tempfile.TemporaryDirectory() as d:
    d = Path(d); (d / 'c.json').write_text(json.dumps([[l, e] for _, l, e, _ in CASES])); (d / 'c.txt').write_text('\n'.join(('1' if e else '0') + ' ' + ' '.join(repr(v) for v in l) for _, l, e, _ in CASES)); (d / 'm.mjs').write_text(JS); (d / 'T.cs').write_text(CS); mono = S / 'MonoBleedingEdge/bin/mono'
    js = subprocess.run(['node', '--no-warnings', d / 'm.mjs', d / 'c.json'], capture_output=True, text=True, check=True).stdout.split('\n'); b = subprocess.run([mono, S / 'MonoBleedingEdge/lib/mono/4.5/csc.exe', '-nologo', '-langversion:9', f'-out:{d}/t.exe', d / 'T.cs', RT / 'LinchangEar.cs'], capture_output=True, text=True)
    if b.returncode: sys.exit(b.stdout)
    cs = subprocess.run([mono, d / 't.exe', d / 'c.txt'], capture_output=True, text=True, check=True).stdout.split('\n')
good = 0
for (name, l, _, want), x, y in zip(CASES, js, cs): ok = x == y and [v.split('@')[0] for v in x.split(',') if v] == want; good += ok; print('PASS' if ok else 'FAIL', name, '|', ', '.join(f"{v.split('@')[0]} {int(v.split('@')[1]) * STEP:.1f} s" for v in x.split(',') if v), '' if x == y else f'| C# {y}')
print(f'{good} of {len(CASES)} sounds are heard alike and as expected'); sys.exit(good != len(CASES))
