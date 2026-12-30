"""Checks the fast path alone, without the service or the language model. Run: python3 mr_plugin/service/test_quick.py
The first list must be answered by the fast path with the given command. The second list must be left to the
language model, because each sentence has a second clause, an effect, a description or something outside the library."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import quick

LIB = {k: '' for k in quick.NAMES}
SURFACES = [{'id': 'floor_1', 'label': 'floor'}, {'id': 'table_1', 'label': 'table'}, {'id': 'sofa_1', 'label': 'sofa'}, {'id': 'wall_1', 'label': 'wall'}, {'id': 'wall_2', 'label': 'wall'}]
PROP = {'kind': 'prop', 'id': 'p1', 'name': 'coin'}; NONE = {'kind': 'none'}; DUMMY = {'kind': 'target', 'id': 'dummy_1', 'name': '假人'}
FLOOR = {'kind': 'surface', 'id': 'floor_1', 'name': 'floor'}; WALL2 = {'kind': 'surface', 'id': 'wall_2', 'name': 'wall'}

ANSWERED = [   # sentence, pointing, place, the fields the one command must have
 ('把这个删掉', PROP, NONE, dict(op='modify', remove=True)), ('删掉它。', PROP, NONE, dict(op='modify', remove=True)),
 ('请把它放大一下', PROP, NONE, dict(op='modify', scale=2)), ('把这个调小一点', PROP, NONE, dict(op='modify', scale=0.75)),
 ('把它变成两倍大', PROP, NONE, dict(op='modify', scale=2)), ('把它放大到十二倍', PROP, NONE, dict(op='modify', scale=12)),
 ('把这个缩小一半', PROP, NONE, dict(op='modify', scale=0.5)), ('把它涂成紫色', PROP, NONE, dict(op='modify', color='#8e24aa')),
 ('把这个换成一只小鸡', PROP, NONE, dict(op='modify', model='chick')), ('它变成鬼', PROP, NONE, dict(op='modify', model='ghost')),
 ('把这个放到桌子上', PROP, NONE, dict(op='move', at='surface:table_1')), ('把它挂到墙上', PROP, WALL2, dict(op='move', at='surface:wall_2')),
 ('把它挪到那边去', PROP, FLOOR, dict(op='move', at='pointer')), ('把它拿过来', PROP, NONE, dict(op='move', at='front')),
 ('来三个金币', NONE, NONE, dict(op='spawn', model='coin', count=3, at='front')), ('给我一棵树', PROP, NONE, dict(op='spawn', model='tree', count=1, at='front')),
 ('在桌子上放二十个苹果', NONE, NONE, dict(op='spawn', model='apple', count=20, at='surface:table_1')), ('放两个南瓜在沙发上', NONE, NONE, dict(op='spawn', model='pumpkin', count=2, at='surface:sofa_1')),
 ('墙上挂个星星', WALL2, NONE, dict(op='spawn', model='star', at='surface:wall_2')), ('这儿放个箱子', FLOOR, NONE, dict(op='spawn', model='crate', at='pointer')),
 ('床上放个气球', NONE, NONE, dict(op='spawn', model='balloon', at='front')),          # no bed in the room: in front, with a note
]
NO_COMMAND = [('把它放到床上', PROP, NONE)]                                              # no bed: answered, but nothing moves
LEFT_TO_MODEL = [
 ('把这个变成红色的僵尸', PROP), ('把这个删掉然后来三个金币', PROP), ('来三个金币，吃了能跳得更高', NONE), ('来一个紫色的魔法球', NONE),
 ('给我一把枪', NONE), ('一下子给我一百个炸弹', NONE), ('放五个南瓜当装饰，不能捡', NONE), ('把这个冻住五秒', DUMMY), ('把它变大', DUMMY),
 ('把这个删掉', NONE), ('把它放到桌子上', FLOOR), ('这里放个箱子', NONE), ('让我跳得很高', PROP), ('它是什么东西', PROP), ('今天天气真不错', PROP),
 ('把桌子上的苹果删掉', NONE), ('把这个和那个都删掉', PROP), ('把它变大然后放到桌子上', PROP), ('如果我过去就把它删掉', PROP), ('别把它删掉', PROP),
 ('不要把这个放到桌子上', PROP), ('把这个放到桌子下面', PROP), ('把它放到桌子旁边', PROP), ('来三个半金币', NONE), ('把它变成三个苹果', PROP), ('', PROP),
]
bad = 0
for text, pointing, place, want in ANSWERED:
    r = quick.quick(text, pointing, SURFACES, place, LIB); c = r['commands'][0] if r and len(r['commands']) == 1 else {}
    ok = bool(c) and all(c.get(k) == v for k, v in want.items()); bad += not ok
    if not ok: print('WRONG', text, '->', r)
for text, pointing, place in NO_COMMAND:
    r = quick.quick(text, pointing, SURFACES, place, LIB); ok = bool(r) and r['commands'] == []; bad += not ok
    if not ok: print('WRONG', text, '->', r)
for text, pointing in LEFT_TO_MODEL:
    r = quick.quick(text, pointing, SURFACES, NONE, LIB); bad += r is not None
    if r is not None: print('SHOULD GO TO THE MODEL', text, '->', r['commands'])
n = len(ANSWERED) + len(NO_COMMAND) + len(LEFT_TO_MODEL)
print(f'{n - bad} of {n} correct ({len(ANSWERED) + len(NO_COMMAND)} answered by the fast path, {len(LEFT_TO_MODEL)} left to the language model)'); sys.exit(1 if bad else 0)
