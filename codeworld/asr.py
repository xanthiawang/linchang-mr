"""Speech recognition with guards against hallucinated text.

Whisper invents text when the audio holds no clear speech: silence gave 请不吝点赞 订阅, a 0.4 s clip gave
字幕志愿者, and a live recording on 2026-12-14 gave one character repeated 26 times. The guards are: trim
silence, decode with temperature fallback, give the model the game's own nouns, and reject output that
looks like a known hallucination so the caller can ask the player to speak again.
"""
import re, time, zlib, wave
from pathlib import Path
import numpy as np

WHISPER = 'a4aaeec0636e6fef84abdcbe3544cb2bf7e9f6fb'
wpath = Path.home() / '.cache/huggingface/hub/models--mlx-community--whisper-large-v3-turbo/snapshots' / WHISPER
STOCK = re.compile('字幕|点赞|订阅|打赏|明镜|谢谢观看|感谢观看|请不吝|志愿者|Amara|优优独播|by索兰娅')
BASE_HINT = '以下是普通话。玩家在描述或修改一个三维小游戏，比如方向键、空格、道具、得分、过关、倒计时。'


def load():
    import mlx.core as mx
    from mlx_whisper.transcribe import ModelHolder
    if not wpath.is_dir(): raise FileNotFoundError(str(wpath))
    ModelHolder.get_model(str(wpath), mx.float16)


def trim(buf, sr=16000):
    """Cut leading and trailing non-speech. Returns (audio, seconds judged as speech, peak)."""
    n = len(buf) // 320
    if n < 5: return buf, 0.0, float(np.abs(buf).max()) if len(buf) else 0.0
    rms = np.sqrt((buf[:n * 320].reshape(n, 320) ** 2).mean(1))
    floor = float(np.percentile(rms, 10)); top = float(np.percentile(rms, 95))
    thr = max(0.0008, floor * 3, top * 0.12)
    on = np.where(rms > thr)[0]
    if not len(on): return buf, 0.0, float(np.abs(buf).max())
    a, b = max(0, on[0] - 15), min(n, on[-1] + 20)
    return buf[a * 320:b * 320], len(on) * 0.02, float(np.abs(buf).max())


def suspicious(text, hint=''):
    t = re.sub(r'[\W_]+', '', text)
    if not t: return '没有识别到内容'
    if STOCK.search(text): return '识别结果像是无声片段的幻觉'
    if re.search(r'(.{1,6})\1{4,}', t): return '识别结果是重复的字'
    if len(t) >= 16 and len(t.encode()) / len(zlib.compress(t.encode())) > 2.4: return '识别结果高度重复'
    h = re.sub(r'[\W_]+', '', hint)
    if h and len(t) > 12 and t in h: return '识别结果只是提示词'
    return ''


def recognize(pcm, hint='', guard=True, keep=None):
    """pcm is 16 kHz mono int16 bytes. Returns (text, info). Raises ValueError when nothing usable was heard."""
    import mlx_whisper
    buf = np.frombuffer(pcm, dtype='<i2').astype('float32') / 32768
    info = dict(seconds=round(len(buf) / 16000, 2), guard=guard)
    if keep is not None:
        try:
            with wave.open(str(keep), 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(pcm)
        except OSError: pass
    t = time.perf_counter()
    if not guard:
        r = mlx_whisper.transcribe(buf, path_or_hf_repo=str(wpath), language='zh', temperature=0., condition_on_previous_text=False, verbose=None)
        info['ms'] = round((time.perf_counter() - t) * 1000, 1); return r['text'].strip(), info
    cut, speech, peak = trim(buf)
    info.update(speech=round(speech, 2), peak=round(peak, 4), kept=round(len(cut) / 16000, 2))
    if peak < 0.002 or speech < 0.25:
        info['reject'] = '几乎没有声音'; raise ValueError('没有听到清楚的声音。请看音量条有没有跳动，靠近麦克风再说一次')
    prompt = BASE_HINT + ('相关词语：' + hint[:300] + '。' if hint.strip() else '')
    r = mlx_whisper.transcribe(cut, path_or_hf_repo=str(wpath), language='zh', temperature=(0.0, 0.2, 0.4), compression_ratio_threshold=2.2,
                               logprob_threshold=-1.0, no_speech_threshold=0.6, condition_on_previous_text=False, initial_prompt=prompt, verbose=None)
    text = r['text'].strip(); info['ms'] = round((time.perf_counter() - t) * 1000, 1)
    segs = r.get('segments') or []
    if segs: info['logprob'] = round(float(np.mean([s['avg_logprob'] for s in segs])), 2); info['no_speech'] = round(float(max(s['no_speech_prob'] for s in segs)), 2)
    why = suspicious(text, prompt)
    if not why and segs and info['logprob'] < -1.0 and info['no_speech'] > 0.5: why = '识别把握很低'
    if why:
        info['reject'] = why; info['raw'] = text[:80]; raise ValueError('没有听清，请再说一次。' + why)
    return text, info
