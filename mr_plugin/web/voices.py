"""Has the lines of lines.mjs spoken by the voice model on this Mac and keeps them as MP3 for the web page. Goes on where it stopped; what is there is not made again.
Run: .asr/bin/python mr_plugin/web/voices.py"""
import hashlib, json, subprocess, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]; OUT = ROOT / 'local/site/voice'; sys.path.insert(0, str(HERE.parent / 'service')); import voice
lines = json.loads(subprocess.run(['node', '--no-warnings', HERE / 'lines.mjs', ROOT / 'local/site'], capture_output=True, text=True, check=True).stdout); key = lambda l: hashlib.sha1(f"{l['name']}|{voice.plain(l['text'])}".encode()).hexdigest()[:16]
want = {key(l): l for l in lines}; todo = [(k, l) for k, l in want.items() if not (OUT / f'{k}.mp3').is_file()]; print(len(want), 'lines,', len(todo), 'to be spoken', flush=True); t0 = time.time()
for f in OUT.glob('*.mp3'):
    if f.stem not in want: f.unlink()
for turn in range(2):
    if not todo: break
    jobs = [{'key': k, 'text': voice.plain(l['text']), 'speaker': (r := voice.role(l['name'], l.get('look', ''), l.get('temper', '')))[0], 'instruct': r[1]} for k, l in todo]
    p = subprocess.run([voice.PYTHON, '-u', HERE / 'speak_many.py', voice.MODEL, OUT], input=json.dumps(jobs, ensure_ascii=False), stdout=subprocess.PIPE, text=True, check=True); again = set(json.loads(p.stdout.strip().splitlines()[-1])); todo = [(k, l) for k, l in todo if k in again]; print(len(again), 'went wrong', [l['text'][:20] for _, l in todo[:6]], flush=True)
have = sorted(f.stem for f in OUT.glob('*.mp3')); (OUT / 'list.json').write_text(json.dumps(have)); print(len(have), 'lines,', round(sum(f.stat().st_size for f in OUT.glob('*.mp3')) / 1e6, 1), f'MB, {time.time() - t0:.0f} s')
