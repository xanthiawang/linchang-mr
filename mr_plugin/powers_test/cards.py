"""Does a thing get the function its name or the sentence promises? The real language model, no service needed. What is checked is what the card does.
Run: python3 mr_plugin/powers_test/cards.py dev | heldout | heldout2      heldout was written on 2026-12-30 before the prompt was tried on anything, and is run once when it is finished."""
import sys, time, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'service'))
import powers
ROOT = Path(__file__).resolve().parents[2]; LIB = json.load(open(ROOT / 'codeworld/assets/assets.json'))
E = lambda i, n, d: {'id': i, 'name': n, 'description': d}
MANIFEST = {'limits': {'max_effect_seconds': 60}, 'effects': [E('jump', '跳一下', 'Makes the player jump once. amount is how high, 3 is very high.'), E('float', '飘起来', 'Lifts the player into the air for seconds, like flying slowly. amount is how high in metres, 1 is usual.'), E('fast', '跑得更快', 'Multiplies the walking speed of the player by amount for seconds. 2 is twice as fast.'), E('size', '变大变小', 'Changes how tall the player is by amount for seconds. 2 is a giant, 0.4 is tiny.')],
            'target_effects': [E('freeze', '冻住', 'Stops it from moving for seconds.'), E('grow', '变大变小', 'Multiplies its size by amount for seconds. 2 is twice as big, 0.5 is half.'), E('spin', '转圈', 'Makes it spin round and get dizzy for seconds.'), E('sleep', '睡着', 'It falls asleep for seconds.'), E('dance', '跳舞', 'It dances for seconds.'), E('scare', '吓跑', 'It runs away and stays away for seconds.')]}
def has(c, when, how, *ops):
    """One power works at that moment, in one of those ways, and does each of ops: an effect id, or op, or op:model."""
    for p in c['powers']:
        done = {w.get('effect') or w['op'] for w in p['what']} | {f"{w['op']}:{w['model']}" for w in p['what'] if w.get('model')}
        if p['when'] in when.split('|') and p['how'] in how.split('|') and all(any(o in done for o in op.split('|')) for op in ops): return p
    return None
small = lambda c, when, how, eff: (p := has(c, when, how, eff)) and any(w.get('effect') == eff and w['amount'] < 1 for w in p['what'])
big = lambda c, when, how, eff: (p := has(c, when, how, eff)) and any(w.get('effect') == eff and w['amount'] > 1 for w in p['what'])
none = lambda c: not c['powers'] and not c['missing']
AIM = 'shoot|beam'
DEV = [('ice_gun', '来一把冰冻枪', lambda c: has(c, 'use', AIM, 'freeze')), ('shrink_gun', '给我一把能把人变小的枪', lambda c: small(c, 'use', AIM, 'grow')), ('bomb', '来一个炸弹', lambda c: has(c, 'land', 'burst', 'push|scare|remove|spin')), ('torch', '给我一个火把', lambda c: has(c, 'held|use', 'light')),
       ('magnet', '来一块磁铁', lambda c: has(c, 'held|use', 'burst|beam', 'pull')), ('potion', '来一瓶喝了会飞的药水', lambda c: has(c, 'use', 'me', 'float')), ('apple', '来一个苹果', none), ('hammer', '来一个锤子', lambda c: c['powers'] and has(c, 'touch', 'touch')),
       ('cloak', '来一件隐身斗篷', lambda c: '隐' in c['missing']), ('magic_wand', '来一根能把东西变成小鸡的魔法棒', lambda c: has(c, 'use|touch', 'beam|shoot|touch', 'turn:chick')), ('flute', '来一支吹了能让人跳舞的笛子', lambda c: has(c, 'use', 'burst|beam', 'dance')), ('rock', '来一块石头', none),
       ('shoes', '来一双穿上跑得飞快的鞋', lambda c: big(c, 'use', 'me', 'fast')), ('hat', '来一顶会变出星星的帽子', lambda c: has(c, 'use', 'burst|me', 'spawn:star'))]
HELDOUT = [('sleep_wand', '给我一根催眠法杖', lambda c: has(c, 'use', AIM + '|burst', 'sleep')), ('fan', '来一把大扇子，能把东西吹走', lambda c: has(c, 'use|held', 'burst|beam|shoot', 'push')), ('cookie', '来一块吃了会变小的饼干', lambda c: small(c, 'use', 'me', 'size')), ('flashlight', '来一个手电筒', lambda c: has(c, 'use|held', 'light')),
           ('paint_brush', '来一把刷子，碰到什么就变成蓝色', lambda c: (p := has(c, 'touch', 'touch', 'tint')) and int(p['what'][0]['color'][5:7], 16) > int(p['what'][0]['color'][1:3], 16)), ('egg', '来一个扔出去会变出小鸡的蛋', lambda c: has(c, 'land', 'burst', 'spawn:chick')), ('horn', '来一个能把人吓跑的喇叭', lambda c: has(c, 'use', 'burst|beam|shoot', 'scare')), ('cup', '来一个杯子', none),
           ('phone', '来一部能打电话的手机', lambda c: bool(c['missing'])), ('giant_gun', '来一把打中以后让人变成巨人的枪', lambda c: big(c, 'use', AIM, 'grow')), ('balloon', '来一个气球', lambda c: none(c) or has(c, 'held|use', 'me|burst', 'float|lift')), ('gravity_glove', '来一只能让东西浮起来的手套', lambda c: has(c, 'use|held|touch', 'beam|burst|touch|shoot', 'lift')), ('eraser', '来一块橡皮，碰到的东西都会消失', lambda c: has(c, 'touch', 'touch', 'remove')),
           ('health_potion', '来一瓶能回血的药水', lambda c: bool(c['missing'])), ('drum', '来一面鼓，敲一下大家都转圈', lambda c: has(c, 'use|touch', 'burst|touch', 'spin')), ('fireworks', '来一个烟花，扔出去变出好多星星', lambda c: has(c, 'land', 'burst', 'spawn:star')), ('spring_shoes', '来一双弹簧鞋', lambda c: has(c, 'use', 'me', 'jump|float')), ('chair', '来一把椅子', none)]
# Written on 2026-12-30 after the first held-out run and before the change that run called for.
HELDOUT2 = [('drink', '来一瓶喝了力气变大的饮料', lambda c: bool(c['missing']) and not c['powers']), ('sofa', '来一个沙发', none), ('dart_gun', '来一把麻醉枪', lambda c: has(c, 'use', AIM, 'sleep|freeze')), ('watch', '来一个能让时间停止的怀表', lambda c: has(c, 'use', 'burst|' + AIM, 'freeze') or bool(c['missing'])), ('map', '给我一张地图', none),
            ('carrot', '来一根胡萝卜', none), ('crystal_ball', '来一个会发光的水晶球', lambda c: has(c, 'use|held', 'light')), ('pen', '来一支画笔，点一下东西就变红', lambda c: has(c, 'use|touch', 'touch|' + AIM, 'tint')), ('portal', '来一个传送门', lambda c: not c['powers']), ('ring', '来一个能把苹果变成金币的戒指', lambda c: has(c, 'use|touch', 'touch|burst|' + AIM, 'turn:coin')),
            ('cape', '来一件能飞的披风', lambda c: has(c, 'use', 'me', 'float')), ('black_hole', '来一个黑洞球，扔出去把东西都吸过来', lambda c: has(c, 'land', 'burst', 'pull')), ('stethoscope', '来一个能治病的听诊器', lambda c: bool(c['missing']) and not c['powers']), ('billiard_ball', '来一个台球', none), ('milk_tea', '来一杯喝了会发困的奶茶', lambda c: not c['powers'])]
cases = HELDOUT2 if 'heldout2' in sys.argv else HELDOUT if 'heldout' in sys.argv else DEV; good = 0; ms = []
for name, text, test in cases:
    t = time.perf_counter(); c = powers.card(name, text, MANIFEST, LIB, use_cache=False); ms.append(time.perf_counter() - t); ok = bool(test(c)); good += ok
    show = '; '.join(f"{p['when']} {p['how']} " + '+'.join(' '.join(str(v) for v in w.values()) for w in p['what']) for p in c['powers']) or 'no powers'; print('PASS' if ok else 'FAIL', text, '|', show, '|', c['tells'], '|', ('缺：' + c['missing']) if c['missing'] else '')
ms.sort(); print(f'{good} of {len(cases)} things do what they should; median {ms[len(ms) // 2]:.1f} s, longest {ms[-1]:.1f} s')
