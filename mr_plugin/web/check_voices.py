"""Listens to a sample of the lines spoken for the web page with the speech recognition of the service and counts the characters that come back.
Run: .asr/bin/python mr_plugin/web/check_voices.py [how many]"""
import difflib, hashlib, json, random, re, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]; sys.path[:0] = [str(HERE.parent / 'service'), str(ROOT / 'codeworld')]; import asr, voice
lines = json.loads(subprocess.run(['node', '--no-warnings', HERE / 'lines.mjs', ROOT / 'local/site'], capture_output=True, text=True, check=True).stdout); random.Random(3).shuffle(lines); lines = [l for l in lines if len(l['text']) > 5][:int(sys.argv[1]) if len(sys.argv) > 1 else 60]
asr.load(); bare = lambda t: re.sub(r'[^\u4e00-\u9fff]', '', t); same = total = 0; bad = []
for l in lines:
    f = ROOT / 'local/site/voice' / (hashlib.sha1(f"{l['name']}|{voice.plain(l['text'])}".encode()).hexdigest()[:16] + '.mp3'); pcm = subprocess.run(['ffmpeg', '-v', 'error', '-i', f, '-ar', '16000', '-ac', '1', '-f', 's16le', '-'], capture_output=True, check=True).stdout
    try: got, _ = asr.recognize(pcm, '', True, None)
    except ValueError as e: got = ''
    a, g = bare(l['text']), bare(got); n = sum(m.size for m in difflib.SequenceMatcher(None, a, g, autojunk=False).get_matching_blocks()); same += n; total += len(a); bad += [(round(n / len(a), 2), l['name'], l['text'], got)] if n / len(a) < .75 else []
print(f'{same} of {total} characters come back, {100 * same / total:.0f}%, {len(lines)} lines'); [print(' ', *b) for b in sorted(bad)[:8]]
