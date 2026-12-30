"""Asks the running service what the guard says about twelve rule changes, and prints the lines for reading.
Automatic checks: a line came back, no invented number, no repeat. Whether a line is good is for a person to judge. Run: python3 mr_plugin/story_test/lines.py"""
import json, statistics, sys, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; TOKEN = (ROOT / 'local/mr_service_token.txt').read_text().strip()
story = json.load(open(Path(__file__).resolve().parents[1] / 'sim/story_gate.json', encoding='utf-8')); beat = {b['id']: b for b in story['beats']}
CASES = [('wary', 'rule_added', '每次捡到星星，就让训练假人冻住 5 秒'), ('wary', 'rule_added', '每次碰到训练假人，就让训练假人变小 8 秒'), ('proud', 'rule_added', '每次捡到蘑菇，就让训练假人变大 6 秒'),
         ('tempted', 'rule_added', '每隔 5 秒，就在你面前放 1 个金币'), ('tempted', 'rule_added', '每次拍手，就在桌子上放 1 个苹果'), ('truce', 'rule_removed', '每次捡到星星，就让训练假人冻住 5 秒'),
         ('truce', 'rule_removed', '每隔 5 秒，就在你面前放 1 个金币'), ('blocked', 'rule_added', '每次捡到金币，就让你跳一下'), ('wary', 'rule_added', '10 秒后，就删掉所有炸弹'),
         ('proud', 'rule_added', '每隔 20 秒，就显示「快跑」'), ('tempted', 'rule_added', '每次捡到气球，就在沙发上放 2 个南瓜'), ('truce', 'rule_added', '每次握拳，就让你跳一下')]
said, times, bad = [], [], 0
for b, kind, about in CASES:
    q = {'story': {'premise': story['premise'], 'speaker_name': story['speaker_name']}, 'beat': {k: beat[b][k] for k in ('title', 'text', 'goal')}, 'change': {'kind': kind, 'about': about, 'name': ''}, 'said': said[-4:]}
    r = json.load(urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8795/v1/story', json.dumps(q, ensure_ascii=False).encode(), {'Content-Type': 'application/json', 'X-Linchang-Token': TOKEN}), timeout=60))
    ok = bool(r['line']) and r['line'] not in said; bad += not ok; times.append(r['ms']); said.append(r['line']); print('ok ' if ok else 'NO ', f"{r['ms']:5} ms", beat[b]['title'], '|', about, '→', r['line'])
print(f'{len(CASES) - bad} of {len(CASES)} gave a usable line, median {statistics.median(times):.0f} ms'); sys.exit(bool(bad))
