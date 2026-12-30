"""Writes scenarios.json. expect is the list of events in order, without times, written by hand from what the companion should do."""
import json
from pathlib import Path
C = lambda t, at: {'do': 'carry', 'thing': t, 'at': at}
P = lambda *steps, say='', more=False, thought='想好了': {'kind': 'do', 'thought': thought, 'say': say, 'steps': list(steps), 'more': more}
SOFA, TABLE, FLOOR = 'surface:sofa_1', 'surface:table_1', 'surface:floor_1'
S = []
def sc(name, seconds, steps, expect, end=()): S.append({'name': name, 'seconds': seconds, 'steps': steps, 'expect': expect, 'end': list(end)})
put = lambda t, at: [f'took {t}', f'put {t} {at}', f'done carry {t} {at}']
sc('an order that needs no thought starts at once', 12, [[0, 'hear', '把红色方块放到沙发上', [C('cube_1', SOFA)]]], ['fast', *put('cube_1', SOFA), 'finished', 'says 放好了。'], [f'cube_1 {SOFA}', 'rounds 1'])
sc('thinks, then carries two things', 25, [[0, 'hear', '把红的和蓝的放到沙发上'], [2, 'answer', 'last', P(C('cube_1', SOFA), C('cube_2', SOFA), say='好。')]],
   ['think order', 'says 好。', *put('cube_1', SOFA), *put('cube_2', SOFA), 'finished', 'says 放好了。'], [f'cube_1 {SOFA}', f'cube_2 {SOFA}', 'rounds 1'])
sc('a new plan that begins with the same step does not break it off', 14, [[0, 'hear', '把红色方块放到沙发上', [C('cube_1', SOFA)]], [2.6, 'hear', '蓝的也要'], [4, 'answer', 'last', P(C('cube_1', SOFA))]],
   ['fast', 'took cube_1', 'think order', 'goes on with the same step', f'put cube_1 {SOFA}', f'done carry cube_1 {SOFA}', 'finished', 'says 放好了。'])
sc('an answer to an older order is dropped', 14, [[0, 'hear', '把红色方块放到沙发上'], [0.5, 'hear', '不对，把蓝色方块放到沙发上'], [1, 'answer', 1, P(C('cube_1', SOFA))], [2, 'answer', 2, P(C('cube_2', SOFA))]],
   ['think order', 'think order', 'late answer dropped', *put('cube_2', SOFA), 'finished', 'says 放好了。'], [f'cube_1 {TABLE}', f'cube_2 {SOFA}'])
sc('the player reaches for the same cube: it yields, and goes on when the hand is gone', 16, [[0, 'hear', '把红色方块放到沙发上', [C('cube_1', SOFA)]], [1, 'reach', 'cube_1', True], [4, 'reach', 'cube_1', False]],
   ['fast', 'says 你来。', 'yields cube_1', *put('cube_1', SOFA), 'finished', 'says 放好了。'])
sc('the player takes the cube: that one is theirs, the rest goes on', 18, [[0, 'hear', '都放到沙发上', [C('cube_1', SOFA), C('cube_2', SOFA)]], [1, 'reach', 'cube_1', True], [1.5, 'takes', 'cube_1']],
   ['fast', 'says 你来。', 'yields cube_1', 'player_has carry cube_1 ' + SOFA, *put('cube_2', SOFA), 'finished', 'says 放好了。'], ['cube_1 player', f'cube_2 {SOFA}'])
sc('hands it over', 14, [[0, 'hear', '把红色方块给我', [C('cube_1', 'player')]], [8, 'takes', 'cube_1']], ['fast', 'took cube_1', 'says 给你。', 'offers cube_1', 'player took cube_1', 'done carry cube_1 player', 'finished', 'says 拿好。'], ['cube_1 player', 'holding -'])
sc('nobody takes what it offers: it puts it down', 22, [[0, 'hear', '把红色方块给我', [C('cube_1', 'player')]]], ['fast', 'took cube_1', 'says 给你。', 'offers cube_1', 'sets down cube_1', 'done carry cube_1 player', 'finished', 'says 拿好。'], ['holding -'])
bad = P(C('cube_9', SOFA))
sc('a plan with one impossible step is refused whole, three times', 6, [[0, 'hear', '放好', None], [1, 'answer', 'last', P(C('cube_1', SOFA), C('cube_9', SOFA))], [2, 'answer', 'last', bad], [3, 'answer', 'last', bad]],
   ['think order', 'plan refused', 'think order', 'plan refused', 'think order', 'plan refused', 'gives up', 'says 我没弄明白，你换个说法。'], [f'cube_1 {TABLE}', 'recent 0', 'rounds 0'])
sc('the cube disappears on the way: it thinks again', 10, [[0, 'hear', '把红色方块放到沙发上', [C('cube_1', SOFA)]], [0.5, 'remove', 'cube_1'], [2, 'answer', 'last', {'kind': 'cannot', 'thought': '红色方块没了', 'say': '红色方块不见了。', 'steps': []}]],
   ['fast', 'gone carry cube_1 ' + SOFA, 'think step_failed', 'says 红色方块不见了。', 'cannot'])
sc('looks again while the order is not fulfilled', 20, [[0, 'prop', 'p1', 0.4], [0, 'hear', '帮我捡两个苹果'], [1, 'answer', 'last', P({'do': 'collect', 'thing': 'p1'}, more=True)], [4, 'prop', 'p2', -0.6], [6, 'answer', 'last', P({'do': 'collect', 'thing': 'p2'})]],
   ['think order', 'done collect p1', 'think look_again', 'done collect p2', 'finished', 'says 捡到了。'], ['rounds 2'])
sc('nothing left to do ends the order', 6, [[0, 'hear', '把红色方块放到桌子上'], [1, 'answer', 'last', P(say='已经在桌子上了。')]], ['think order', 'says 已经在桌子上了。', 'finished'])
sc('it walks around the table and never through it', 14, [[0, 'player', 0.6, -1.6], [0, 'hear', '过来', [{'do': 'go', 'at': 'player'}]]], ['fast', 'done go player', 'finished', 'says 到了。'])
sc('a new order while its hand is full: it puts that down first', 22, [[0, 'hear', '拿着红色方块', [{'do': 'hold', 'thing': 'cube_1'}]], [6, 'hear', '把黄色方块放到沙发上', [C('cube_3', SOFA)]]],
   ['fast', 'took cube_1', 'done hold cube_1', 'finished', 'says 拿着呢。', 'fast', 'sets down cube_1', *put('cube_3', SOFA), 'finished', 'says 放好了。'], [f'cube_1 {FLOOR}', f'cube_3 {SOFA}'])
sc('small talk does not end the work', 14, [[0, 'hear', '把红色方块放到沙发上', [C('cube_1', SOFA)]], [1, 'hear', '你累不累'], [2.5, 'answer', 'last', {'kind': 'chat', 'thought': '玩家在关心我', 'say': '不累。', 'steps': []}]],
   ['fast', 'think order', 'says 不累。', 'chat, work goes on', *put('cube_1', SOFA), 'finished', 'says 放好了。'])
sc('stop: it stops with the cube in its hand, then hands it over', 16, [[0, 'hear', '把红色方块放到沙发上', [C('cube_1', SOFA)]], [2.6, 'stop'], [5, 'hear', '给我', [C('cube_1', 'player')]], [10, 'takes', 'cube_1']],
   ['fast', 'took cube_1', 'says 好，停了。', 'stopped', 'fast', 'says 给你。', 'offers cube_1', 'player took cube_1', 'done carry cube_1 player', 'finished', 'says 拿好。'])
sc('a frozen cube is waited for', 16, [[0, 'freeze', 'cube_1', True], [0, 'hear', '把红色方块放到沙发上', [C('cube_1', SOFA)]], [3, 'freeze', 'cube_1', False]], ['fast', *put('cube_1', SOFA), 'finished', 'says 放好了。'])
sc('no answer for 25 seconds counts as a refused plan', 32, [[0, 'hear', '放好'], [27, 'answer', 'last', P(C('cube_3', SOFA))]], ['think order', 'plan refused', 'think order', 'says 我想想。', *put('cube_3', SOFA), 'finished', 'says 放好了。'])
sc('the player stands in the way: it asks for room, waits, and goes on', 16, [[0, 'player', 0.45, -0.42], [0, 'hear', '把红色方块放到沙发上', [C('cube_1', SOFA)]], [5, 'player', 0, 2.2]], ['fast', 'says 借过一下。', 'waits for room', *put('cube_1', SOFA), 'finished', 'says 放好了。'])
sc('it follows the player', 12, [[0, 'hear', '跟着我', [{'do': 'follow'}]], [0, 'player', 1.4, 0.4], [5, 'player', -1.4, 0.4]], ['fast'])
sc('stacks one cube on another', 12, [[0, 'hear', '叠起来', [C('cube_3', 'on:cube_1')]]], ['fast', *put('cube_3', 'on:cube_1'), 'finished', 'says 放好了。'], ['cube_3 on:cube_1 0.45 0.96 -0.80'])
sc('fifteen thoughts are kept, older ones go', 20, [x for i in range(17) for x in ([i, 'hear', f'第{i}句'], [i + 0.5, 'answer', 'last', {'kind': 'chat', 'thought': f'想法{i}', 'say': '嗯。', 'steps': []}])], [e for _ in range(17) for e in ('think order', 'says 嗯。', 'chat')], ['rounds 15', 'recent 0'])
sc('the player moves a thing back after it was placed: it notices at the end', 26, [[0, 'hear', '都放到沙发上', [C('cube_3', SOFA), C('cube_1', SOFA)]], [3.5, 'takes', 'cube_3'], [4, 'drops', 'cube_3', 1.0], [9, 'answer', 'last', P(C('cube_3', SOFA))]],
   ['fast', *put('cube_3', SOFA), *put('cube_1', SOFA), 'think not_there', *put('cube_3', SOFA), 'finished', 'says 放好了。'], [f'cube_3 {SOFA}'])
Path(__file__).with_name('scenarios.json').write_text(json.dumps({'scenarios': S}, ensure_ascii=False, indent=1), encoding='utf-8'); print(len(S), 'scenarios')
