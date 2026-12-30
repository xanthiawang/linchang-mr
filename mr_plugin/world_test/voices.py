"""Can the spoken lines be understood? Every line of the kept worlds is read aloud by service/voice.py in the voice of its character and then written down again by
the speech recognition of the service. Counted are the characters that come back. Needs a Mac and the speech model. Run: .asr/bin/python mr_plugin/world_test/voices.py [every nth line]"""
import difflib, io, json, re, subprocess, sys, tempfile, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path[:0] = [str(ROOT / 'mr_plugin/service'), str(ROOT / 'codeworld')]
import asr, voice
nth = int(sys.argv[1]) if len(sys.argv) > 1 else 3; asr.load(); bare = lambda t: re.sub(r'[^\u4e00-\u9fff]', '', t); same = total = 0; ms = []; by = {}
for w in json.load(open(Path(__file__).with_name('kept_kinds.json'), encoding='utf-8')):
    for b in w['story']['beats'][::nth]:
        t = time.perf_counter(); wav = voice.speak(b['text'], w['speaker']['name'], w['speaker']['look']); ms.append((time.perf_counter() - t) * 1000)
        pcm = subprocess.run(['ffmpeg', '-v', 'error', '-i', '-', '-ar', '16000', '-ac', '1', '-f', 's16le', '-'], input=wav, capture_output=True, check=True).stdout
        with tempfile.TemporaryDirectory() as d: got, _ = asr.recognize(pcm, '', True, Path(d) / 'x.wav')
        a, g = bare(b['text']), bare(got); n = sum(m.size for m in difflib.SequenceMatcher(None, a, g, autojunk=False).get_matching_blocks()); same += n; total += len(a); v = voice.pick(w['speaker']['name'], w['speaker']['look'])[0]; by.setdefault(v, []).append(n / len(a))
        if n / len(a) < .85: print(f'  {v}: {b["text"]} -> {got}')
print(f'{same} of {total} characters come back, {100 * same / total:.0f}%, {len(ms)} lines;', ', '.join(f'{v} {100 * sum(x) / len(x):.0f}%' for v, x in by.items()), f'; reading a line takes {sorted(ms)[len(ms) // 2]:.0f} ms')
