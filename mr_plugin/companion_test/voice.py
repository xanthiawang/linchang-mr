"""Orders spoken by the Mac's own Chinese voices, through speech recognition, to see whether they reach the companion and are read rightly.
A synthetic voice in a quiet file, not a person in a room. Needs the service with speech recognition. Run: python3 mr_plugin/companion_test/voice.py"""
import base64, json, subprocess, sys, tempfile, urllib.request, wave
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; TOKEN = (ROOT / 'local' / 'mr_service_token.txt').read_text().strip()
THINGS = [{'id': 'cube_1', 'name': '红色方块', 'kind': 'object', 'words': ['红方块']}, {'id': 'cube_2', 'name': '蓝色方块', 'kind': 'object', 'words': ['蓝方块']}, {'id': 'cube_3', 'name': '黄色方块', 'kind': 'object', 'words': ['黄方块']}, {'id': 'p1', 'name': 'apple', 'kind': 'prop', 'words': []}, {'id': 'p2', 'name': 'apple', 'kind': 'prop', 'words': []}]
SURF = [{'id': 'floor_1', 'label': 'floor', 'width': 2, 'depth': 1}, {'id': 'table_1', 'label': 'table', 'width': 1, 'depth': .4}, {'id': 'sofa_1', 'label': 'sofa', 'width': 1.3, 'depth': .4}]
CASES = ['沐沐，把方块都放到沙发上', '沐沐，把红色方块给我', '帮我捡两个苹果', '把蓝色方块放到沙发上', '沐沐，跟着我', '停下', '沐沐，过来', '帮我把地上的东西都收到桌子上', '沐沐，你叫什么名字', '把黄色方块叠到红色方块上面']
voices = [v for v in ('Tingting', 'Meijia') if v in subprocess.run(['say', '-v', '?'], capture_output=True, text=True).stdout]
good = n = 0; heard = []
with tempfile.TemporaryDirectory() as tmp:
    for voice in voices:
        for text in CASES:
            a, w = Path(tmp) / 'a.aiff', Path(tmp) / 'a.wav'; subprocess.run(['say', '-v', voice, '-o', a, text], check=True); subprocess.run(['afconvert', '-f', 'WAVE', '-d', 'LEI16@16000', '-c', '1', a, w], check=True)
            with wave.open(str(w)) as f: pcm = f.readframes(f.getnframes())
            q = {'game': 'MR room', 'manifest': {'effects': [], 'target_effects': [], 'limits': {}}, 'state': {}, 'surfaces': SURF, 'rules': [], 'words': ['沐沐', '机器人'], 'audio_b64': base64.b64encode(pcm).decode(), 'companion': {'name': '沐沐', 'words': ['木木', '木暮', '暮暮', '慕慕', '目目', '穆穆'], 'things': THINGS}}
            with urllib.request.urlopen(urllib.request.Request((__import__('os').environ.get('SERVICE', 'http://127.0.0.1:8795') + '/v1/utterance'), json.dumps(q).encode(), {'Content-Type': 'application/json', 'X-Linchang-Token': TOKEN}), timeout=60) as r: d = json.load(r)
            c = next((c for c in d.get('commands', []) if c['op'] == 'companion'), None); n += 1; c = c or ({'goal': d['say'], 'stop': False, 'steps': []} if '名字' in text and '沐沐' in d.get('say', '') else None); good += c is not None      # its name is told without a plan
            print('PASS' if c else 'FAIL', voice, text, '| heard', d.get('text'), '|', (c['goal'] + (' STOP' if c['stop'] else '') + ' ' + '; '.join(' '.join(x for x in (p['do'], p['thing'], p['at']) if x) for p in c['steps'])) if c else d.get('say', d.get('error')), '|', d.get('timing', {}).get('total_ms'), 'ms')
print(f'{good} of {n} spoken orders reached the companion'); sys.exit(good < n)
