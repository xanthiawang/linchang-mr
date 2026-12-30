"""Checks what fixed code decides about made stories, without a language model: that every riddle has one answer and no useless clue, that every plot of
every kind can be finished from everywhere, that every beat has its own spare line, and that the kind of story follows the words of the player.
Run: python3 mr_plugin/world_test/plots.py"""
import random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'service')); import world
d = random.Random(5); side = ['最左边', '中间', '最右边']
for _ in range(3000):
    n, c, two, more = world.riddle(d, '钥匙', '花盆')
    def ok(t, k):
        no, x = '不在' in t, t.split('在', 1)[1]
        for i in range(3):
            if x.startswith(side[i]): return (k != i) if no else k == i
        for i in range(3):
            if x.startswith(c[i]): return (k != i) if no else (k > i if t.endswith('右边') else k < i)
    assert [k for k in range(3) if all(ok(t, k) for t in two)] == [n] and all(sum(ok(t, k) for k in range(3)) > 1 for t in two) and ok(more, n) and more not in two, (n, c, two, more)
print('3000 riddles have exactly one answer, and neither clue is enough alone')
names = {r: (r, z) for r, z in dict(wish='宝石', thief='乌鸦', bait='面包', tool='喇叭', goal='大门', key='钥匙', treat='饼干', place='花盆', note='树叶', trick='披风', box='箱子').items()}; idea = {'tool': {'does': '吓跑'}, 'trick': {'does': '飘起来'}, 'bait': {'why': '香'}, 'speaker': {'temper': ''}, 'wish': {'why': ''}, 'goal': {'why': ''}}; n = 0; real = world.rules.ask
for seed in range(200):
    for kind in world.KINDS:
        dice = random.Random(seed); b = {'wish': lambda: world.plot_wish(names, idea['tool'], idea['trick'], dice), 'guard': lambda: world.plot_guard(names, idea, dice), 'escort': lambda: world.plot_escort(names, idea, dice), 'riddle': lambda: world.plot_riddle(names, idea, dice, '宝石不在红色的花盆里')}[kind]()
        b |= {'_tools': {'tool'}, '_bait': {'bait'} if kind == 'guard' else set(), '_wish': {'wish'} if kind == 'riddle' else set()}; w = world.walk(b, set(world.KINDS[kind]) - {'thief', 'box', 'goal', 'place', 'note'} - ({'wish'} if kind in ('wish', 'riddle') else set()), {'goal': ('key', '')} if kind == 'escort' else {'box': ('key', 'wish')} if kind == 'wish' else {})
        assert not w['stuck'] and len(w['ends']) >= 3 and w['ends'] <= set(world.ENDINGS), (kind, seed, w); n += 1
        if seed < 3:
            world.rules.ask = lambda *a, **k: {}; out, left = world.lines(idea, '小海盗', '', b, {r: names[r] for r in world.KINDS[kind]}); world.rules.ask = real; assert len(set(out.values())) == len(out) == sum(i[0] != '_' for i in b) and not any('那个东西' in t for t in out.values()), (kind, out)
print(n, 'plots have no dead end and three endings or more; every beat has a spare line of its own')
asks = [('帮小熊守住蜂蜜', 'guard'), ('护送小企鹅回家', 'escort'), ('讲一个侦探的故事', 'riddle'), ('来一个猜谜的故事', 'riddle'), ('讲一个抓小偷的故事', 'guard'), ('带小机器人逃出工厂的故事', 'escort')]; bad = [(a, world.kind_for(a, d)) for a, k in asks if world.kind_for(a, d) != k]; assert not bad, bad
assert all(world.kind_for('讲一个海盗的故事', random.Random(i), ('wish', 'guard')) in ('escort', 'riddle') for i in range(50)); print('the kind of story follows what was asked, and otherwise is not one told lately')
