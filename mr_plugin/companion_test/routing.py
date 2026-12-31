"""Which sentences go to the companion, and which orders are read without the language model. No service needed.
Run: python3 mr_plugin/companion_test/routing.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'service'))
import companion
THINGS = [{'id': 'cube_1', 'name': '红色方块', 'words': ['红方块']}, {'id': 'cube_2', 'name': '蓝色方块', 'words': ['蓝方块']}, {'id': 'cube_3', 'name': '黄色方块', 'words': ['黄方块']},
          {'id': 'p1', 'name': '苹果', 'kind': 'prop', 'words': ['apple']}, {'id': 'p2', 'name': '苹果', 'kind': 'prop', 'words': ['apple']}, {'id': 'dummy_1', 'name': '训练假人', 'words': ['假人']}]
WHO = {'name': '沐沐', 'words': ['木木', '慕慕', '目目'], 'asked': False, 'things': THINGS}
SURF = [{'id': 'floor_1', 'label': 'floor'}, {'id': 'wall_1', 'label': 'wall'}, {'id': 'table_1', 'label': 'table'}, {'id': 'sofa_1', 'label': 'sofa'}]
NONE, CUBE = {'kind': 'none'}, {'kind': 'target', 'id': 'cube_2', 'name': '蓝色方块'}; PROP = {'kind': 'prop', 'id': 'p1', 'name': 'apple'}
step = lambda do, thing='', at='': (do, thing, at)
# sentence, pointing, is it for the companion, what quick() should read ('stop', a list of steps, or None for the language model)
CASES = [
    ('沐沐，把红色方块给我', NONE, True, [step('carry', 'cube_1', 'player')]), ('木木把红方块递给我', NONE, True, [step('carry', 'cube_1', 'player')]), ('把蓝色方块放到沙发上', NONE, True, [step('carry', 'cube_2', 'surface:sofa_1')]),
    ('帮我把黄色方块叠到红色方块上面', NONE, True, [step('carry', 'cube_3', 'on:cube_1')]), ('跟着我', NONE, True, [step('follow')]), ('停下', NONE, True, 'stop'), ('沐沐停', NONE, True, 'stop'), ('过来', NONE, True, [step('go', '', 'player')]),
    ('沐沐，过来一下', NONE, True, [step('go', '', 'player')]), ('把这个给我', CUBE, True, [step('carry', 'cube_2', 'player')]), ('把它放到桌子上', CUBE, True, [step('carry', 'cube_2', 'surface:table_1')]),
    ('帮我把方块都放到沙发上', NONE, True, None), ('你帮我捡三个苹果', NONE, True, None), ('帮我捡两个苹果', NONE, True, [step('collect', 'p1'), step('collect', 'p2')]), ('沐沐你叫什么名字', NONE, True, None), ('把苹果给我', NONE, True, None), ('帮我收拾一下地上的东西', NONE, True, None), ('帮我把地上的东西都收到桌子上', NONE, True, None), ('帮我看看沙发上有几个方块', NONE, True, None),
    ('沐沐，把红色方块放到墙上', NONE, True, None), ('把除了红色以外的方块都搬到桌子上', NONE, True, None), ('沐沐', NONE, True, None),
    # not for the companion: these keep working as before
    ('来三个苹果', NONE, False, None), ('在桌子上放三个苹果', NONE, False, None), ('帮我放两个南瓜在桌子上', NONE, False, None), ('给我来一只独角兽', NONE, False, None), ('把它放到桌子上', PROP, False, None), ('把这个变成红色', PROP, False, None),
    ('把它变大', CUBE, False, None), ('每次捡到苹果就让假人冻住三秒', NONE, False, None), ('每次我拿起方块就来一个星星', NONE, False, None), ('让我跳一下', NONE, False, None), ('撤销', NONE, False, None), ('今天天气真好', NONE, False, None),
    ('把假人冻住五秒', NONE, False, None), ('把苹果都删掉', NONE, False, None), ('清空道具', NONE, False, None), ('捡到三个星星就把假人变大', NONE, False, None)]
bad = 0
for text, point, mine, want in CASES:
    said = companion.addressed(text, WHO, point); got = companion.quick(said, WHO, SURF, point) if said is not None else None
    have = 'stop' if got and got.get('stop') else [step(p['do'], p.get('thing', ''), p.get('at', '')) for p in got['steps']] if got else None
    ok = (said is not None) == mine and have == want; bad += not ok
    if not ok: print('FAIL', text, '| for the companion:', said is not None, 'expected', mine, '| read as', have, 'expected', want)
asked = {**WHO, 'asked': True}
for text, mine in [('红色的', True), ('地上那个', True), ('来三个苹果', False), ('每次捡到苹果就跳一下', False)]:
    ok = (companion.addressed(text, asked, NONE) is not None) == mine; bad += not ok
    if not ok: print('FAIL after a question:', text)
recent = {**WHO, 'recent': True}
for text, mine in [('蓝色的也放过去', True), ('黄色的也是', True), ('再把它放回原来的地方', True), ('剩下的也拿过来', True), ('再来三个苹果', False), ('再放两个南瓜', False), ('蓝色真好看', False)]:
    ok = (companion.addressed(text, recent, NONE) is not None) == mine; bad += not ok
    if not ok: print('FAIL just after it was busy:', text)
print(f'{len(CASES) + 11 - bad} of {len(CASES) + 11} sentences go the right way'); sys.exit(bool(bad))
