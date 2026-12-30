"""Plays the kept worlds of every kind, every way, through both sets of engines: sim/playtest.js and Runtime/LinchangMade.cs with the C# rules, story, powers, quest
and route (compiled with Unity's own compiler, run on its Mono). Both have to reach the same endings in the same number of moments. The C# side reads the JSON of
the service into the classes that the headset uses, so a field that is missing or misspelt shows here. Run: python3 mr_plugin/world_test/run.py [more.json]"""
import json, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent; RT = HERE.parent / 'sdk/com.linchang.sdk/Runtime'; S = Path('/Applications/Unity/Hub/Editor/6000.6.0f1/Unity.app/Contents/Resources/Scripting')
worlds = json.load(open(HERE / 'kept_kinds.json', encoding='utf-8')) + json.load(open(HERE / 'kept.json', encoding='utf-8')) + [json.load(open(HERE.parent / 'sim/worlds/pirate.json', encoding='utf-8'))] + [w for f in sys.argv[1:] for w in json.load(open(f, encoding='utf-8'))]
MAIN = r'''using System; using System.Collections; using System.Collections.Generic; using System.Globalization; using System.IO; using System.Text; using Linchang;
static class T {
  // A small JSON reader that fills public fields by name, as Unity's JsonUtility does: what is missing keeps its default, what is unknown is counted.
  static string s; static int i; static readonly SortedSet<string> unknown = new SortedSet<string>();
  static void Ws() { while (i < s.Length && char.IsWhiteSpace(s[i])) i++; }
  static object Any() { Ws(); char c = s[i]; if (c == '{') { i++; var d = new Dictionary<string, object>(); for (;;) { Ws(); if (s[i] == '}') { i++; return d; } if (s[i] == ',') { i++; continue; } var k = (string)Any(); Ws(); i++; d[k] = Any(); } }
    if (c == '[') { i++; var l = new List<object>(); for (;;) { Ws(); if (s[i] == ']') { i++; return l; } if (s[i] == ',') { i++; continue; } l.Add(Any()); } }
    if (c == '"') { i++; var b = new StringBuilder(); while (s[i] != '"') { if (s[i] == '\\') { i++; if (s[i] == 'u') { b.Append((char)Convert.ToInt32(s.Substring(i + 1, 4), 16)); i += 5; continue; } b.Append(s[i] == 'n' ? '\n' : s[i] == 't' ? '\t' : s[i]); i++; } else b.Append(s[i++]); } i++; return b.ToString(); }
    int a = i; while (i < s.Length && ",]} \n\r\t".IndexOf(s[i]) < 0) i++; var w = s.Substring(a, i - a); return w == "true" ? true : w == "false" ? false : w == "null" ? null : (object)double.Parse(w, CultureInfo.InvariantCulture); }
  static object As(object v, Type t, object old) {
    if (v == null) return old; if (t == typeof(string)) return v as string ?? old; if (t == typeof(bool)) return v is bool ? v : old; if (t == typeof(int)) return Convert.ToInt32(v); if (t == typeof(float)) return Convert.ToSingle(v); if (t == typeof(double)) return Convert.ToDouble(v);
    if (typeof(IList).IsAssignableFrom(t)) { var l = (IList)Activator.CreateInstance(t); foreach (var x in (List<object>)v) l.Add(As(x, t.GetGenericArguments()[0], null)); return l; }
    var o = Activator.CreateInstance(t); foreach (var p in (Dictionary<string, object>)v) { var f = t.GetField(p.Key); if (f == null) unknown.Add(t.Name + "." + p.Key); else f.SetValue(o, As(p.Value, f.FieldType, f.GetValue(o))); } return o; }
  static void Main(string[] a) {
    s = File.ReadAllText(a[0]); Console.OutputEncoding = Encoding.UTF8; foreach (var x in (List<object>)Any()) { var w = (MadeWorld)As(x, typeof(MadeWorld), null); var t = System.Diagnostics.Stopwatch.StartNew(); var r = WorldPlay.Try(w); r.endings.Sort(StringComparer.Ordinal); Console.WriteLine((r.ok ? "ok" : "bad") + "|" + r.paths + "|" + string.Join(",", r.endings) + "|" + string.Join(",", r.unseen) + "\t" + t.ElapsedMilliseconds + "\t" + r.why); }
    Console.WriteLine("unknown\t" + string.Join(" ", unknown)); } }
'''
JS = '''import { readFileSync } from 'node:fs'; import { playWorld } from '%s/sim/playtest.js'; import { Powers } from '%s/sim/powers.js'; import { Quest } from '%s/sim/quest.js';
for (const w of JSON.parse(readFileSync(process.argv[2]))) { const t = performance.now(), r = playWorld(w, Powers, Quest); console.log([r.ok ? 'ok' : 'bad', r.paths, r.endings.sort().join(), r.unseen.join()].join('|') + '\\t' + Math.round(performance.now() - t) + '\\t' + r.why); }'''
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp); (d / 'w.json').write_text(json.dumps(worlds), encoding='utf-8'); (d / 'Main.cs').write_text(MAIN, encoding='utf-8'); (d / 'm.mjs').write_text(JS % ((HERE.parent.as_uri(),) * 3), encoding='utf-8'); mono = str(S / 'MonoBleedingEdge/bin/mono'); refs = [f'-r:{S}/UnityReferenceAssemblies/unity-4.8-api/{n}' for n in ('mscorlib.dll', 'System.dll', 'System.Core.dll', 'Facades/netstandard.dll')]
    b = subprocess.run([mono, str(S / 'MonoBleedingEdge/lib/mono/4.5/csc.exe'), '-nologo', '-nostdlib', '-langversion:9', '-target:exe', f'-out:{d}/t.exe', *refs, *(str(RT / f'Linchang{n}.cs') for n in ('Companion', 'Powers', 'Rules', 'Story', 'Quest', 'Made')), str(d / 'Main.cs')], capture_output=True, text=True)
    if b.returncode: print('C# build failed:\n' + '\n'.join([l for l in (b.stdout + b.stderr).splitlines() if 'error' in l][:10])); sys.exit(1)
    js = subprocess.run(['node', '--no-warnings', str(d / 'm.mjs'), str(d / 'w.json')], capture_output=True, text=True); cs = subprocess.run([mono, str(d / 't.exe'), str(d / 'w.json')], capture_output=True, text=True)
    if js.returncode or cs.returncode: print(js.stderr[-800:], cs.stderr[-800:]); sys.exit(1)
*rows, unknown = cs.stdout.strip('\ufeff\n').split('\n'); good = 0; js = js.stdout.strip('\n').split('\n')
for w, a, b in zip(worlds, js, rows):
    a, b = a.split('\t'), b.split('\t'); ok = a[0] == b[0] and a[0].startswith('ok'); good += ok; print('PASS' if ok else 'FAIL', w.get('kind', 'wish'), w['title'], '|', a[0], f'js {a[1]} ms, c# {b[1]} ms' if ok else f'\n   js {a}\n   c# {b}')
print('fields the headset does not read:', unknown.split('\t')[1]); print(f'{good} of {len(worlds)} worlds play alike in both sets of engines'); sys.exit(good != len(worlds))
