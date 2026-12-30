"""The speaking model in a process of its own: Qwen3-TTS 1.7B CustomVoice, 8 bit, on MLX (Apache-2.0). voice.py starts it with the Python of .tts and talks to it over
pipes, one JSON line for each sentence. The model lies in local/tts_model; nothing is sent anywhere. Run by hand: .tts/bin/python voice_model.py MODEL_FOLDER"""
import json, sys, time, wave
import numpy as np


def main(folder):
    out = sys.stdout; sys.stdout = sys.stderr                                 # libraries print; only answers go to the pipe
    say = lambda **m: (out.write(json.dumps(m, ensure_ascii=False) + '\n'), out.flush())
    from mlx_audio.tts.utils import load_model
    t = time.time(); model = load_model(folder); rate = int(getattr(model, 'sample_rate', 24000))
    list(model.generate_custom_voice(text='你好，我在。', speaker='Serena', language='Chinese', instruct='')); say(ready=True, seconds=round(time.time() - t, 1), rate=rate)
    for line in sys.stdin:
        q = json.loads(line); t = time.time()
        try:
            parts = [np.array(r.audio).reshape(-1) for r in model.generate_custom_voice(text=q['text'], speaker=q['speaker'], language='Chinese', instruct=q.get('instruct', ''))]
            x = np.concatenate(parts).astype(np.float32); top = float(np.abs(x).max()) or 1.0; x = x * min(4.0, 0.85 / top)
            with wave.open(q['out'], 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes((np.clip(x, -1, 1) * 32767).astype('<i2').tobytes())
            say(done=True, ms=round((time.time() - t) * 1000), seconds=round(len(x) / rate, 2))
        except Exception as e: say(done=False, why=f'{type(e).__name__}: {e}'[:200])


if __name__ == '__main__': main(sys.argv[1])
