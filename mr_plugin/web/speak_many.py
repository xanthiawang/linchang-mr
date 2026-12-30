"""Speaks many lines at once, a dozen side by side, which is several times faster than one after another. Run by voices.py with the Python of .tts.
stdin: JSON [{key, text, speaker, instruct}]. Usage: speak_many.py MODEL OUT_FOLDER"""
import json, subprocess, sys, time
import numpy as np
from mlx_audio.tts.utils import load_model
import mlx.core as mx
model = load_model(sys.argv[1]); out = sys.argv[2]; rate = int(getattr(model, 'sample_rate', 24000)); jobs = sorted(json.load(sys.stdin), key=lambda j: len(j['text'])); t0 = time.time(); bad = []; SIZE = 12
for n in range(0, len(jobs), SIZE):
    part = jobs[n:n + SIZE]; sound = [[] for _ in part]
    try:
        for r in model.batch_generate(texts=[j['text'] for j in part], voices=[j['speaker'] for j in part], instructs=[j['instruct'] for j in part], lang_code='chinese', max_tokens=int(60 + 6 * len(part[-1]['text']))): sound[r.sequence_idx].append(np.array(r.audio).reshape(-1))
    except Exception as e: print('batch failed', type(e).__name__, str(e)[:200], file=sys.stderr, flush=True); bad += part; continue
    for j, s in zip(part, sound):
        x = np.concatenate(s).astype(np.float32) if s else np.zeros(0, np.float32); loud = np.abs(x) > .01; x = x[:len(x) - int(np.argmax(loud[::-1])) + int(rate * .12)] if loud.any() else x[:0]; seconds = len(x) / rate
        # Far too long or too short for its text: something went wrong. It is tried once more by itself.
        if not .07 * len(j['text']) < seconds < 2.2 + .4 * len(j['text']): bad.append(j); continue
        x = np.clip(x * min(4.0, .85 / float(np.abs(x).max())), -1, 1); subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 's16le', '-ar', str(rate), '-ac', '1', '-i', '-', '-b:a', '48k', f"{out}/{j['key']}.mp3"], input=(x * 32767).astype('<i2').tobytes(), check=True)
    if n // SIZE % 10 == 0: print(f'{n + len(part)} of {len(jobs)}, {time.time() - t0:.0f} s, {len(bad)} to repeat', file=sys.stderr, flush=True); mx.clear_cache()
print(json.dumps([j['key'] for j in bad]))
