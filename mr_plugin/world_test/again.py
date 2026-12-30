"""Which finished story a sentence asks for, and keeping and bringing back stories. Fixed code, no language model. Run: .asr/bin/python mr_plugin/world_test/again.py
The second list was written before the first was run and is there to be run once after every change of the words."""
import json, sys, tempfile, wave, io
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'service'))
import voice, world
TOLD = [{'id': 'wa', 'title': '蜂蜜保卫战', 'premise': '小熊舍不得蜂蜜，蜜虫要来抢', 'ask': '帮小熊守住蜂蜜'}, {'id': 'wb', 'title': '雪夜奇遇', 'premise': '小企鹅波波想回家，路上有雪球怪', 'ask': '护送小企鹅回家'}, {'id': 'wc', 'title': '海盗的宝藏', 'premise': '小海盗想要找到宝藏的地图', 'ask': '讲一个海盗的故事'}]
# (sentence, the player is in a story, what it asks for: an id, now, or - for nothing)
FIRST = [('再玩一次上次的故事', 0, 'wa'), ('再玩一次', 0, 'wa'), ('再来一次', 1, 'now'), ('重新开始', 1, 'now'), ('从头再来', 1, 'now'), ('再玩一遍蜂蜜保卫战', 0, 'wa'), ('我想再玩海盗的宝藏', 0, 'wc'), ('再讲一次海盗的故事', 0, 'wc'), ('再玩一次小企鹅的故事', 0, 'wb'), ('回到雪夜奇遇', 0, 'wb'),
         ('讲一个海盗的故事', 0, '-'), ('再讲一个海盗的故事', 0, '-'), ('再来两个苹果', 0, '-'), ('再来一次', 0, '-'), ('再玩一次恐龙的故事', 0, '-'), ('每次我拍手就再来一个星星', 1, '-'), ('给我一把剑', 0, '-'), ('结束故事', 1, '-')]
SECOND = [('重玩', 1, 'now'), ('这个故事再来一遍', 1, 'now'), ('刚才那个故事我还想玩', 0, 'wa'), ('上次的故事再讲一遍', 0, 'wa'), ('打开海盗的宝藏', 0, 'wc'), ('再玩一次护送小企鹅', 0, 'wb'), ('重新讲海盗的故事', 0, 'wc'), ('小临，再玩一次蜂蜜保卫战', 0, 'wa'),
          ('再放一个蜂蜜罐', 0, '-'), ('再来一个新的故事', 0, '-'), ('再给我三颗星星', 1, '-'), ('重新放到桌子上', 0, '-'), ('上次的苹果去哪了', 0, '-'), ('再跳一次', 0, '-'), ('来一个侦探的故事', 0, '-')]
bad = 0
for name, cases in (('first list', FIRST), ('second list', SECOND)):
    good = 0
    for text, inside, want in cases:
        got = world.again(text, TOLD, bool(inside)) or '-'; good += got == want
        if got != want: print('  wrong:', text, 'in a story' if inside else '', '->', got, 'not', want)
    print(f'{name}: {good} of {len(cases)}'); bad += good != len(cases)
assert world.again('再玩一次上次的故事', [], False) is None                       # nothing has been played yet

# ---------- keeping ----------
class Forge:
    ready = True; n = 0
    def __init__(self): self.jobs = {'jd': {'state': 'done', 'model': 'honey'}, 'jf': {'state': 'failed', 'model': ''}, 'jr': {'state': 'drawing', 'model': ''}}
    def view(self, i): return self.jobs.get(i)
    def order(self, zh, look, name, kind='thing'): self.n += 1; self.jobs[f'new{self.n}'] = {'state': 'waiting', 'model': ''}; return {'id': f'new{self.n}'}
kept = {k['kind']: k for k in json.loads((Path(__file__).parent / 'kept_kinds.json').read_text(encoding='utf-8'))}
with tempfile.TemporaryDirectory() as d:
    f = Forge(); k = world.Kept(Path(d) / 'worlds', lambda: f); w = json.loads(json.dumps(kept['riddle'])); w['speaker']['job'] = 'jd'; w['look']['job'] = 'gone'; places = [t for t in w['things'] if t['role'] == 'place']
    for t in places: t['job'] = 'jf'
    tool = next(t for t in w['things'] if t['role'] == 'tool'); tool['job'] = 'jr'; tool['card']['model'] = ''
    k.keep('w00000001', '侦探找东西', w); k.keep('w00000002', '守蜂蜜', kept['guard']); assert [x['id'] for x in k.told()] == ['w00000002', 'w00000001'] and k.told()[0]['kind'] == 'guard'
    r = k.revive('w00000001'); assert r['speaker']['model'] == 'honey', 'a finished model is there at once'
    p = {t['job'] for t in r['things'] if t['role'] == 'place'}; assert len(p) == 1 and p.pop().startswith('new') and f.n == 2, 'three places that failed are ordered once, and the lost view once'
    assert next(t for t in r['things'] if t['role'] == 'tool')['job'] == 'jr', 'what is still being made is left alone'
    assert k.told()[0]['id'] == 'w00000001' and k.told()[0]['times'] == 2 and k.revive('w99999999') is None and k.revive('../x') is None
    for n in range(world.Kept.MOST + 3): k.keep(f'w{n + 16:08x}', 'x', kept['escort'])
    assert len(k.told()) == world.Kept.MOST
import random
assert all(world.kind_for('讲一个故事', random.Random(n), ('guard', 'wish')) in ('escort', 'riddle') for n in range(60))
print('keeping, bringing back and varying the kind: fine')

# ---------- voices ----------
if voice.voices():
    cast = {n: voice.pick(n, l)[0] for n, l in (('小熊', 'a round brown bear'), ('莉莉', 'a witch with a purple hat'), ('波波', 'a small penguin with a scarf'), ('小海盗', 'a pirate'), ('阿布', 'something'))}; assert len(set(cast.values())) >= 4 and voice.COMPANION not in cast.values(), cast
    wav = voice.speak('你好[[volm 0]]，$(ls) 我是小熊。', '小熊'); assert voice.plain('你好[[volm 0]]，$(ls)') == '你好volm 0，ls'; s = wave.open(io.BytesIO(wav)); assert s.getframerate() == voice.RATE and s.getnframes() > voice.RATE; assert voice.speak('……') is None
    print('voices:', cast)
sys.exit(bool(bad))
