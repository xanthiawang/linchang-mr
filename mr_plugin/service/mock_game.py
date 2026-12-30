"""Stands in for a game that integrated the SDK. Sends the same requests the Unity SDK sends, and checks the replies.
The manifest is the one the Get Started sample registers. No Unity needed."""
import base64, json, struct, sys, time, urllib.request, urllib.error
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
URL = __import__('os').environ.get('SERVICE', 'http://127.0.0.1:8795'); TOKEN = (ROOT / 'local' / 'mr_service_token.txt').read_text().strip()
MANIFEST = {'game': 'Get Started', 'allow_spawn': True, 'limits': {'max_props_per_command': 10, 'max_commands': 4, 'max_effect_seconds': 60},
            'effects': [{'id': 'speed', 'name': '加速', 'description': "Multiplies the player's run speed by amount for seconds. 2 is twice as fast."},
                        {'id': 'jump', 'name': '跳得更高', 'description': 'Multiplies jump height by amount for seconds. 3 is three times as high.'},
                        {'id': 'lowgravity', 'name': '低重力', 'description': 'Divides gravity by amount for seconds. 3 feels like the moon.'},
                        {'id': 'size', 'name': '变大变小', 'description': "Multiplies the player's body size by amount for seconds. 2 is a giant, 0.5 is tiny."}]}
def call(path, body=None, token=TOKEN, raw=False):
    req = urllib.request.Request(URL + path, json.dumps(body, ensure_ascii=False).encode() if body is not None else None, {'Content-Type': 'application/json', 'X-Linchang-Token': token})
    try:
        with urllib.request.urlopen(req, timeout=120) as r: d = r.read(); return r.status, d if raw else json.loads(d)
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b'{}')
def utter(**kw): return call('/v1/utterance', {'game': 'Get Started', 'manifest': MANIFEST, 'state': {'x': 0, 'y': 0, 'z': 0, 'props_alive': 0}, **kw})
out = {}
print('health', call('/v1/health')); print('bad token', call('/v1/health', token='wrong')[0])
TEXTS = ['给我变出三颗金币，吃到能跑得更快', '在我前面放一个幽灵，碰到它我变成巨人十秒钟', '让我现在跳得特别高，持续五秒', '前面来一个紫色的魔法球，捡到以后重力变小',
         '给我一把枪，可以打死敌人', '让我无敌三十秒', '放五个南瓜当装饰，不能捡', '一下子给我一百个炸弹', '来两只小鸡，吃掉以后我变小五秒', '给我一个沙漏']
for t in TEXTS:
    s, r = utter(text=t); out[t] = r
    print('\n', t, '|', r.get('timing'), '\n   say:', r.get('say'), '\n   ', json.dumps(r.get('commands'), ensure_ascii=False))
if len(sys.argv) > 1:
    pcm = open(sys.argv[1], 'rb').read(); s, r = utter(audio_b64=base64.b64encode(pcm).decode()); print('\naudio clip ->', r.get('text'), r.get('timing'), r.get('say'))
    s, r = utter(audio_b64=base64.b64encode(bytes(64000)).decode()); print('silence ->', repr(r.get('text')), r.get('say'))
s, d = call('/v1/asset/coin', raw=True); nv, ni = struct.unpack('<ii', d[4:12]); print('\nasset coin', s, d[:4], 'vertices', nv, 'indices', ni, 'bytes', len(d)); print('missing asset', call('/v1/asset/nothing')[0])
json.dump(out, open(ROOT / 'local' / f'mr_mock_run_{int(time.time())}.json', 'w'), ensure_ascii=False, indent=1)
