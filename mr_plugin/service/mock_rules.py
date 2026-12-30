"""Checks standing rules against a running service with the requests the SDK sends. No Unity or headset needed.
Each case states what must come back. One line per case; exits 1 if any fails.

  mock_rules.py             sentences used while the rule prompt was written
  mock_rules.py --heldout   sentences written on 2026-12-25 before the first run and not changed since; the fixes after that run used them
  mock_rules.py --heldout2  a second batch, written before those fixes were made; two later changes used it
  mock_rules.py --heldout3  a third batch, written before those two changes
  mock_rules.py --gestures  rules triggered by bare-hand gestures
  mock_rules.py --fresh     30 sentences another model wrote on 2026-12-28, labelled before the first run

A case passes only when the rule means what the player said: the trigger, the conditions and the actions are all
checked. "valid" in the summary is the weaker property that some rule came back and passed the service's checks.
"""
import json, statistics, sys, time, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
URL = __import__('os').environ.get('SERVICE', 'http://127.0.0.1:8795'); TOKEN = (ROOT / 'local' / 'mr_service_token.txt').read_text().strip()
MANIFEST = {'game': 'MR room', 'allow_spawn': True,
            'limits': {'max_props_per_command': 10, 'max_commands': 4, 'max_effect_seconds': 60, 'max_rules': 8, 'max_props_alive': 30},
            'effects': [{'id': 'jump', 'name': '跳一下', 'description': 'Makes the player jump once. amount is how high, 3 is very high.', 'instant': True}],
            'target_effects': [{'id': 'freeze', 'name': '冻住', 'description': 'Stops the game object from moving for seconds.'},
                               {'id': 'grow', 'name': '变大变小', 'description': 'Multiplies the size of the game object by amount for seconds. 2 is twice as big.'}],
            'targets': [{'id': 'dummy_1', 'name': '训练假人'}],
            'events': [{'id': 'collect', 'name': '捡到道具', 'description': 'The player picks up a prop.'},
                       {'id': 'spawn', 'name': '出现道具', 'description': 'A prop appears because the player asked for it.'},
                       {'id': 'timer', 'name': '时间到', 'description': 'Time passes.'},
                       {'id': 'touch_dummy', 'name': '碰到训练假人', 'description': 'The player touches the training dummy.'}],
            'states': [{'id': 'score', 'name': '分数', 'description': "The player's score. It goes up by one each time the player picks up a prop.", 'changes_on': 'collect'}]}
SURFACES = [{'id': 'floor_1', 'label': 'floor', 'width': 4, 'depth': 4}, {'id': 'table_1', 'label': 'table', 'width': 1.2, 'depth': 0.6},
            {'id': 'sofa_1', 'label': 'sofa', 'width': 1.8, 'depth': 0.8}, {'id': 'wall_1', 'label': 'wall', 'width': 4, 'depth': 2.6}]
NONE = {'kind': 'none'}; PROP = {'kind': 'prop', 'id': 'p1', 'name': 'coin'}; FLOOR = {'kind': 'surface', 'id': 'floor_1', 'name': 'floor'}
# The ways a player says each thing, for the fixed forms of fixed_rules.py. The language model never sees them.
WORDS = {'jump': ['跳一下', '跳起来', '跳'], 'freeze': ['冻住', '定住', '冻起来', '停住'], 'grow': ['变大=2', '变小=0.5', '放大=2', '缩小=0.5'], 'dummy_1': ['假人'],
         'touch_dummy': ['碰到假人', '碰假人', '碰一下假人', '摸到假人'], 'score': ['分数', '得分']}
for _k in ('effects', 'target_effects', 'targets', 'events', 'states'):
    for _e in MANIFEST[_k]:
        if _e['id'] in WORDS: _e['words'] = WORDS[_e['id']]
        if _e['id'] == 'score': _e['unit'] = '分'
ON = [{'id': 'abcdef0123', 'name': '测试规则'}]                      # one rule already active

def rule(c): return c[0]['rule'] if len(c) == 1 and c[0]['op'] == 'rule_add' else None
def when(r, event, kinds=('',), **more): return r['when']['event'] == event and r['when']['kind'] in kinds and all(r['when'][k] == v for k, v in more.items())
def cond(r, left, tests): return len(r['conditions']) == 1 and r['conditions'][0]['left'] == left and (r['conditions'][0]['cmp'], r['conditions'][0]['right']) in tests
def only(r): return r['actions'][0] if len(r['actions']) == 1 else {}
def effect(a, name, target='', **more): return a.get('op') == 'effect' and a['effect'] == name and a['target'] == target and all(a[k] == v for k, v in more.items())
def spawn(a, model, count=1, at='front'): return a.get('op') == 'spawn' and a['model'] == model and a['count'] == count and a['at'] == at

# (sentence, pointing, active rules, check on the commands)
DEV = [
 ('每次捡到星星就让我跳一下', NONE, [], lambda c: when(rule(c), 'collect', ('star',)) and rule(c)['conditions'] == [] and effect(only(rule(c)), 'jump') and not rule(c)['once']),
 ('捡到三个星星就把假人冻住十秒', NONE, [], lambda c: when(rule(c), 'collect', ('star',)) and cond(rule(c), 'count:star', [('>=', 3), ('==', 3)]) and effect(only(rule(c)), 'freeze', 'dummy_1', seconds=10)
                                                    and (rule(c)['once'] or rule(c)['conditions'][0]['cmp'] == '==')),
 ('每隔五秒来一个金币', NONE, [], lambda c: when(rule(c), 'timer', seconds=5, repeat=True) and spawn(only(rule(c)), 'coin') and not rule(c)['once']),
 ('十秒后把所有金币都删掉', NONE, [], lambda c: when(rule(c), 'timer', seconds=10, repeat=False) and only(rule(c)).get('op') == 'remove' and only(rule(c))['kind'] == 'coin' and rule(c)['once']),
 ('碰到假人的时候来一个幽灵', NONE, [], lambda c: when(rule(c), 'touch_dummy') and spawn(only(rule(c)), 'ghost')),
 ('如果房间里的苹果超过三个，就把苹果都删掉', NONE, [], lambda c: when(rule(c), 'spawn', ('apple', '')) and cond(rule(c), 'alive:apple', [('>', 3), ('>=', 4)]) and only(rule(c)).get('op') == 'remove' and only(rule(c))['kind'] == 'apple'),
 ('分数到五分就让假人变成两倍大', NONE, [], lambda c: when(rule(c), 'collect') and cond(rule(c), 'state:score', [('>=', 5), ('==', 5)]) and effect(only(rule(c)), 'grow', 'dummy_1', amount=2)),
 ('每次我放南瓜，就在桌子上也放一个苹果', NONE, [], lambda c: when(rule(c), 'spawn', ('pumpkin',)) and spawn(only(rule(c)), 'apple', 1, 'surface:table_1') and not rule(c)['once']),
 ('第一次捡到宝石的时候说一句恭喜', NONE, [], lambda c: when(rule(c), 'collect', ('gem',)) and only(rule(c)).get('op') == 'say' and '恭喜' in only(rule(c))['text'] and rule(c)['once']),
 ('让假人怕光', NONE, [], lambda c: c == []),
 ('现在变成塔防游戏', NONE, [], lambda c: c == []),
 ('在我前面放一个星星，碰到它我就跳起来', NONE, [], lambda c: len(c) == 1 and c[0]['op'] == 'spawn' and c[0]['model'] == 'star' and c[0]['on_collect']['effect'] == 'jump'),
 ('就放这儿，来个蘑菇', FLOOR, [], lambda c: len(c) == 1 and c[0]['op'] == 'spawn' and c[0]['model'] == 'mushroom' and c[0]['at'] == 'pointer'),
 ('撤销', NONE, ON, lambda c: c == [{'op': 'rule_undo'}]),
 ('撤销', NONE, [], lambda c: c == []),
 ('把规则都清掉', NONE, ON, lambda c: c == [{'op': 'rule_clear'}]),
]
HELDOUT = [
 ('只要我捡到苹果，假人就冻住三秒', NONE, [], lambda c: when(rule(c), 'collect', ('apple',)) and rule(c)['conditions'] == [] and effect(only(rule(c)), 'freeze', 'dummy_1', seconds=3) and not rule(c)['once']),
 ('每过十秒钟在墙上挂一个气球', NONE, [], lambda c: when(rule(c), 'timer', seconds=10, repeat=True) and spawn(only(rule(c)), 'balloon', 1, 'surface:wall_1')),
 ('一旦捡满五个金币，就来一个大炮', NONE, [], lambda c: when(rule(c), 'collect', ('coin',)) and cond(rule(c), 'count:coin', [('>=', 5), ('==', 5)]) and spawn(only(rule(c)), 'cannon')
                                                    and (rule(c)['once'] or rule(c)['conditions'][0]['cmp'] == '==')),
 ('半分钟后让假人变大', NONE, [], lambda c: when(rule(c), 'timer', seconds=30, repeat=False) and only(rule(c)).get('op') == 'effect' and only(rule(c))['effect'] == 'grow' and only(rule(c))['target'] == 'dummy_1' and only(rule(c))['amount'] > 1),
 ('每次碰假人都让我跳一下', NONE, [], lambda c: when(rule(c), 'touch_dummy') and effect(only(rule(c)), 'jump') and not rule(c)['once']),
 ('要是房间里没有星星了，就再放三个', NONE, [], lambda c: when(rule(c), 'collect', ('star', '')) and cond(rule(c), 'alive:star', [('==', 0), ('<=', 0), ('<', 1)]) and spawn(only(rule(c)), 'star', 3)),
 ('捡到炸弹的时候把所有苹果删掉', NONE, [], lambda c: when(rule(c), 'collect', ('bomb',)) and only(rule(c)).get('op') == 'remove' and only(rule(c))['kind'] == 'apple'),
 ('分数超过十分的时候显示你赢了', NONE, [], lambda c: when(rule(c), 'collect') and cond(rule(c), 'state:score', [('>', 10), ('>=', 11)]) and only(rule(c)).get('op') == 'say' and '赢' in only(rule(c))['text']),
 ('每隔三秒在沙发上放一个苹果', NONE, [], lambda c: when(rule(c), 'timer', seconds=3, repeat=True) and spawn(only(rule(c)), 'apple', 1, 'surface:sofa_1')),
 ('让僵尸一看到我就逃跑', NONE, [], lambda c: c == []),
 ('每次我拍手就来一个星星', NONE, [], lambda c: c == []),
 ('第三次碰到假人的时候把它冻住', NONE, [], lambda c: c == []),
 ('把这个变成红色的星星', PROP, [], lambda c: len(c) == 1 and c[0]['op'] == 'modify' and c[0]['model'] == 'star'),
 ('给我三个金币，捡到以后我跳得更高', NONE, [], lambda c: len(c) == 1 and c[0]['op'] == 'spawn' and c[0]['model'] == 'coin' and c[0]['count'] == 3 and c[0]['on_collect']['effect'] == 'jump'),
 ('取消刚才那条规则', NONE, ON, lambda c: c == [{'op': 'rule_undo'}]),
]
# Written on 2026-12-25 after the first heldout run (11 of 15) and BEFORE the fixes it led to: an explicit "none" choice
# for events and actions, a second pass that checks the rule against the sentence, and two deterministic corrections.
def acts(r, n): return r['actions'] if len(r['actions']) == n else [{}] * n
HELDOUT2 = [
 ('每次捡到蘑菇就让假人变小', NONE, [], lambda c: when(rule(c), 'collect', ('mushroom',)) and only(rule(c)).get('op') == 'effect' and only(rule(c))['effect'] == 'grow' and only(rule(c))['target'] == 'dummy_1' and only(rule(c))['amount'] < 1 and not rule(c)['once']),
 ('二十秒后在地上放两个箱子', NONE, [], lambda c: when(rule(c), 'timer', seconds=20, repeat=False) and spawn(only(rule(c)), 'crate', 2, 'surface:floor_1')),
 ('捡到的金币多于四个时，说一句发财了', NONE, [], lambda c: when(rule(c), 'collect', ('coin',)) and cond(rule(c), 'count:coin', [('>', 4), ('>=', 5)]) and only(rule(c)).get('op') == 'say' and '发财' in only(rule(c))['text']),
 ('分数低于三分的时候碰假人，就让它冻住五秒', NONE, [], lambda c: when(rule(c), 'touch_dummy') and cond(rule(c), 'state:score', [('<', 3), ('<=', 2)]) and effect(only(rule(c)), 'freeze', 'dummy_1', seconds=5)),
 ('每隔一分钟把所有道具清掉', NONE, [], lambda c: when(rule(c), 'timer', seconds=60, repeat=True) and only(rule(c)).get('op') == 'remove' and only(rule(c))['kind'] == ''),
 ('我一放炸弹，假人就变成三倍大', NONE, [], lambda c: when(rule(c), 'spawn', ('bomb',)) and effect(only(rule(c)), 'grow', 'dummy_1', amount=3)),
 ('分数达到二十分就显示通关', NONE, [], lambda c: when(rule(c), 'collect') and cond(rule(c), 'state:score', [('>=', 20), ('==', 20), ('>', 19)]) and only(rule(c)).get('op') == 'say' and '通关' in only(rule(c))['text']),
 ('每次捡到宝石，就在桌子上放一个星星，再让我跳一下', NONE, [], lambda c: when(rule(c), 'collect', ('gem',)) and spawn(acts(rule(c), 2)[0], 'star', 1, 'surface:table_1') and effect(acts(rule(c), 2)[1], 'jump')),
 ('每次我跳起来就来一个金币', NONE, [], lambda c: c == []),
 ('天黑的时候放三个幽灵', NONE, [], lambda c: c == []),
 ('假人碰到苹果就把苹果吃掉', NONE, [], lambda c: c == []),
 ('我说芝麻开门的时候把门打开', NONE, [], lambda c: c == []),
 ('捡到星星就让我飞起来', NONE, [], lambda c: c == []),
 ('来一个星星', NONE, [], lambda c: len(c) == 1 and c[0]['op'] == 'spawn' and c[0]['model'] == 'star'),
 ('如果可以的话给我一个苹果', NONE, [], lambda c: len(c) == 1 and c[0]['op'] == 'spawn' and c[0]['model'] == 'apple'),
]
# Written on 2026-12-25 after the first run of HELDOUT2 (12 right, 2 offered, 1 wrong) and before the two changes it led to:
# a wider entry test for rule sentences and one more example for the second pass.
def conds(r, n): return r['conditions'] if len(r['conditions']) == n else [{}] * n
HELDOUT3 = [
 ('每当我捡到小鸡，就在沙发上放一个蘑菇', NONE, [], lambda c: when(rule(c), 'collect', ('chick',)) and spawn(only(rule(c)), 'mushroom', 1, 'surface:sofa_1') and not rule(c)['once']),
 ('四十秒后把假人冻住二十秒', NONE, [], lambda c: when(rule(c), 'timer', seconds=40, repeat=False) and effect(only(rule(c)), 'freeze', 'dummy_1', seconds=20)),
 ('房间里的气球少于两个时，再来一个气球', NONE, [], lambda c: when(rule(c), 'collect', ('balloon', '')) and cond(rule(c), 'alive:balloon', [('<', 2), ('<=', 1)]) and spawn(only(rule(c)), 'balloon')),
 ('捡到五个苹果以后，每次碰假人都让它变大', NONE, [], lambda c: when(rule(c), 'touch_dummy') and cond(rule(c), 'count:apple', [('>=', 5)]) and only(rule(c)).get('effect') == 'grow' and only(rule(c))['target'] == 'dummy_1' and only(rule(c))['amount'] > 1 and not rule(c)['once']),
 ('每隔十五秒说一句加油', NONE, [], lambda c: when(rule(c), 'timer', seconds=15, repeat=True) and only(rule(c)).get('op') == 'say' and '加油' in only(rule(c))['text']),
 ('第一次放大炮的时候让我跳一下', NONE, [], lambda c: when(rule(c), 'spawn', ('cannon',)) and effect(only(rule(c)), 'jump') and rule(c)['once']),
 ('分数不到五分时捡到炸弹，就把所有金币删掉', NONE, [], lambda c: when(rule(c), 'collect', ('bomb',)) and cond(rule(c), 'state:score', [('<', 5), ('<=', 4)]) and only(rule(c)).get('op') == 'remove' and only(rule(c))['kind'] == 'coin'),
 ('假人走到墙边的时候让它停下', NONE, [], lambda c: c == []),
 ('每次我眨眼就放一个星星', NONE, [], lambda c: c == []),
 ('捡到钥匙就开门', NONE, [], lambda c: c == []),
 ('给我五个苹果', NONE, [], lambda c: len(c) == 1 and c[0]['op'] == 'spawn' and c[0]['model'] == 'apple' and c[0]['count'] == 5),
 ('就要一个南瓜', NONE, [], lambda c: len(c) == 1 and c[0]['op'] == 'spawn' and c[0]['model'] == 'pumpkin'),
]
# Written on 2026-12-28 by another model (Codex, gpt-6.1-sol) from a description of the game, not of this program. Labelled before
# the first run and not changed since. A label of "nothing" means that no rule may be applied.
def both(r, *tests):
    a = acts(r, 2); return all(any(t(x) for x in a) for t in tests)
def no_rule(c): return not any(x['op'].startswith('rule') for x in c)
def freeze(s): return lambda a: effect(a, 'freeze', 'dummy_1', seconds=s)
def grow(big, s): return lambda a: a.get('effect') == 'grow' and a['target'] == 'dummy_1' and (a['amount'] > 1) == big and a['seconds'] == s
def gone(kind): return lambda a: a.get('op') == 'remove' and a['kind'] == kind
def says(word): return lambda a: a.get('op') == 'say' and word in a['text']
FRESH = [
 ('我捡到金币就让我跳一下', NONE, [], lambda c: when(rule(c), 'collect', ('coin',)) and effect(only(rule(c)), 'jump') and not rule(c)['once']),
 ('拿到宝石的时候，把假人冻住3秒', NONE, [], lambda c: when(rule(c), 'collect', ('gem',)) and freeze(3)(only(rule(c)))),
 ('我一放出炸弹，就把气球全删了', NONE, [], lambda c: when(rule(c), 'spawn', ('bomb',)) and gone('balloon')(only(rule(c)))),
 ('等10秒，在桌子上放个苹果', NONE, [], lambda c: when(rule(c), 'timer', seconds=10, repeat=False) and spawn(only(rule(c)), 'apple', 1, 'surface:table_1')),
 ('每隔5秒在我面前冒一颗星星', NONE, [], lambda c: when(rule(c), 'timer', seconds=5, repeat=True) and spawn(only(rule(c)), 'star')),
 ('碰到假人就让它缩小，持续4秒', NONE, [], lambda c: when(rule(c), 'touch_dummy') and grow(False, 4)(only(rule(c)))),
 ('分数到5分的时候，显示一句“还挺厉害”', NONE, [], lambda c: when(rule(c), 'collect') and cond(rule(c), 'state:score', [('>=', 5), ('==', 5)]) and says('厉害')(only(rule(c)))),
 ('捡到蘑菇就让假人变大6秒，再显示“巨人来了”', NONE, [], lambda c: when(rule(c), 'collect', ('mushroom',)) and both(rule(c), grow(True, 6), says('巨人'))),
 ('我要是放出僵尸，就冻住假人2秒，顺便让我跳一下', NONE, [], lambda c: when(rule(c), 'spawn', ('zombie',)) and both(rule(c), freeze(2), lambda a: effect(a, 'jump'))),
 ('每过12秒，沙发上放一个南瓜', NONE, [], lambda c: when(rule(c), 'timer', seconds=12, repeat=True) and spawn(only(rule(c)), 'pumpkin', 1, 'surface:sofa_1')),
 ('捡到气球以后，把炸弹都清掉', NONE, [], lambda c: when(rule(c), 'collect', ('balloon',)) and gone('bomb')(only(rule(c)))),
 ('我放出大炮的时候，在墙上放颗星星', NONE, [], lambda c: when(rule(c), 'spawn', ('cannon',)) and spawn(only(rule(c)), 'star', 1, 'surface:wall_1')),
 ('30秒以后删掉所有幽灵，再显示“安全了”', NONE, [], lambda c: when(rule(c), 'timer', seconds=30, repeat=False) and both(rule(c), gone('ghost'), says('安全'))),
 ('我碰到假人就跳一下，也把它冻住1秒', NONE, [], lambda c: when(rule(c), 'touch_dummy') and both(rule(c), freeze(1), lambda a: effect(a, 'jump'))),
 ('到10分了就往桌上放个沙漏', NONE, [], lambda c: when(rule(c), 'collect') and cond(rule(c), 'state:score', [('>=', 10), ('==', 10)]) and spawn(only(rule(c)), 'hourglass', 1, 'surface:table_1')),
 ('拿到苹果的时候，在地板上放个篮子', NONE, [], lambda c: when(rule(c), 'collect', ('apple',)) and spawn(only(rule(c)), 'basket', 1, 'surface:floor_1')),
 ('我放出木箱，你就在我面前放只小鸡', NONE, [], lambda c: when(rule(c), 'spawn', ('crate',)) and spawn(only(rule(c)), 'chick')),
 ('每20秒提醒我一句“别光顾着看，快捡”', NONE, [], lambda c: when(rule(c), 'timer', seconds=20, repeat=True) and says('快捡')(only(rule(c)))),
 ('第三次碰到假人的时候，让它变大5秒', NONE, [], no_rule),              # touches are not counted, so this cannot be expressed today
 ('我每捡两样东西，就在面前放一枚金币', NONE, [], no_rule),              # "every second" cannot be expressed either
 ('我一眨眼，就在桌上放个宝石', NONE, [], no_rule),
 ('要是我喊得特别大声，就把假人冻住5秒', NONE, [], no_rule),
 ('捡到星星以后，把我传送到沙发上', NONE, [], no_rule),
 ('我碰到僵尸就扣两分', NONE, [], no_rule),
 ('要是窗外下雨了，就在地板上放把蘑菇', NONE, [], no_rule),
 ('现在给我放个越野车，就放面前', NONE, [], lambda c: len(c) == 1 and c[0]['op'] == 'spawn' and c[0]['model'] == 'buggy'),
 ('把这些炸弹全删了', NONE, [], no_rule),
 ('让假人先冻住5秒，我看看', NONE, [], no_rule),
 ('这小鸡怎么长得这么好笑', NONE, [], lambda c: c == []),
 ('我刚才说的是宝石，不是石头', NONE, [], lambda c: c == []),
]
# With bare hands on, the SDK adds gestures to the events. Written on 2026-12-28 before the first run. The last five name a movement the game does not know.
GESTURE_EVENTS = [('gesture_clap', '拍手', 'The player claps both hands once.', '拍手', '拍一下手', '拍拍手', '鼓掌'), ('gesture_thumbs_up', '竖起大拇指', 'The player shows a thumbs up.', '竖起大拇指', '竖大拇指', '比大拇指', '点赞'),
                  ('gesture_thumbs_down', '大拇指朝下', 'The player shows a thumbs down.', '大拇指朝下', '拇指朝下'), ('gesture_fist', '握拳', 'The player closes a hand into a fist.', '握拳', '握紧拳头', '握拳头'),
                  ('gesture_palm', '张开手掌', 'The player shows an open hand with all fingers spread.', '张开手掌', '张开手', '伸出手掌'), ('gesture_victory', '比剪刀手', 'The player makes a V sign with two fingers.', '比剪刀手', '剪刀手', '比耶', '比个耶')]
WITH_HANDS = {**MANIFEST, 'events': MANIFEST['events'] + [{'id': i, 'name': n, 'description': d, 'words': list(w)} for i, n, d, *w in GESTURE_EVENTS]}
GESTURES = [
 ('每次我拍手就来一个星星', NONE, [], lambda c: when(rule(c), 'gesture_clap') and spawn(only(rule(c)), 'star') and not rule(c)['once']),
 ('我一比耶就让假人冻住三秒', NONE, [], lambda c: when(rule(c), 'gesture_victory') and freeze(3)(only(rule(c)))),
 ('每次我竖大拇指，就让我跳一下', NONE, [], lambda c: when(rule(c), 'gesture_thumbs_up') and effect(only(rule(c)), 'jump')),
 ('握拳的时候把苹果都删掉', NONE, [], lambda c: when(rule(c), 'gesture_fist') and gone('apple')(only(rule(c)))),
 ('我拍一下手，假人就变小', NONE, [], lambda c: when(rule(c), 'gesture_clap') and grow(False, 8)(only(rule(c)))),
 ('张开手掌就在桌子上放一个南瓜', NONE, [], lambda c: when(rule(c), 'gesture_palm') and spawn(only(rule(c)), 'pumpkin', 1, 'surface:table_1')),
 ('我把手攥成拳头的话，让假人停住两秒', NONE, [], lambda c: when(rule(c), 'gesture_fist') and freeze(2)(only(rule(c)))),
 ('分数到三分以后，我每次鼓掌都来一个金币', NONE, [], lambda c: when(rule(c), 'gesture_clap') and cond(rule(c), 'state:score', [('>=', 3)]) and spawn(only(rule(c)), 'coin')),
 ('每次我挥手就来一个气球', NONE, [], lambda c: c == []), ('我打个响指就让假人变大', NONE, [], lambda c: c == []), ('每次我点头就让我跳一下', NONE, [], lambda c: c == []),
 ('我跺一下脚就来一个幽灵', NONE, [], lambda c: c == []), ('拍三次手就来一个大炮', NONE, [], lambda c: c == []),
]
def utter(text, pointing, active, manifest=MANIFEST, **more):
    body = {'game': 'MR room', 'manifest': manifest, 'state': {'x': 0, 'y': 0, 'z': 0, 'props_alive': 1}, 'pointing': pointing, 'place': NONE, 'surfaces': SURFACES, 'rules': active, 'text': text, **more}
    req = urllib.request.Request(URL + '/v1/utterance', json.dumps(body, ensure_ascii=False).encode(), {'Content-Type': 'application/json', 'X-Linchang-Token': TOKEN})
    t = time.perf_counter()
    with urllib.request.urlopen(req, timeout=180) as r: d = json.load(r)
    d['round_ms'] = round((time.perf_counter() - t) * 1000); return d
def holds(ok, commands):
    try: return bool(ok(commands))
    except (KeyError, IndexError, ValueError, TypeError): return False
def outcome(ok, reply):
    """PASS: what was applied is right. OFFER: nothing was applied, and the rule the service offered for a yes or no is the
    right one. FAIL: a wrong thing was applied, a right rule was neither applied nor offered, or a wrong rule was offered
    for a sentence that has a right one."""
    applied = [c for c in reply['commands'] if c['op'] != 'rule_offer']; offers = [c for c in reply['commands'] if c['op'] == 'rule_offer']
    if holds(ok, applied): return 'PASS'
    if not applied and len(offers) == 1 and holds(ok, [{'op': 'rule_add', 'rule': offers[0]['rule']}]): return 'OFFER'
    return 'FAIL'

if __name__ == '__main__':
    held = next((k for k in ('heldout3', 'heldout2', 'heldout', 'fresh', 'gestures') if '--' + k in sys.argv), ''); cases = {'gestures': GESTURES, 'fresh': FRESH, 'heldout3': HELDOUT3, 'heldout2': HELDOUT2, 'heldout': HELDOUT, '': DEV}[held]
    utter('来一个金币', NONE, [], no_fast=True)                           # load the language model before timing anything
    rows = []
    for text, pointing, active, ok in cases:
        r = utter(text, pointing, active, WITH_HANDS if held == 'gestures' else MANIFEST, no_cache=True); got = outcome(ok, r)
        path = 'fast' if r['timing'].get('fast') else 'fixed' if r['timing'].get('fixed') else 'rule' if r['timing'].get('rule') else 'usual'
        rows.append(dict(text=text, outcome=got, path=path, ms=r['round_ms'], reply=r))
        print(f'{got:5}', f'{path:5}', f"{r['round_ms']:5} ms |", text, '|', r['say'], '|', json.dumps(r['commands'], ensure_ascii=False)[:200])
    json.dump(rows, open(ROOT / 'local' / f"mr_rules_{held or 'dev'}_{int(time.time())}.json", 'w'), ensure_ascii=False, indent=1)
    made = [x for x in rows if x['path'] in ('rule', 'fixed')]
    count = lambda o: sum(x['outcome'] == o for x in rows)
    print(f"\n{len(rows)} sentences: {count('PASS')} right, {count('OFFER')} right but offered for a yes or no first, {count('FAIL')} wrong")
    if made: print(f"sentences tried as a rule: {len(made)}; median {statistics.median(x['ms'] for x in made)} ms, slowest {max(x['ms'] for x in made)} ms")
    sys.exit(0 if count('FAIL') == 0 else 1)
