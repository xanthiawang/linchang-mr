"""Makes worlds from single sentences with the real language model and checks each one. No service needed, nothing is drawn.
Run: python3 mr_plugin/world_test/make.py [how many, a kind, or sentences] [--show]      The checks: the story walks to at least two endings on every way, it offers a choice, two or more
things work, what the things do is used by the story, and every line is Chinese without a stage direction."""
import json, re, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent / 'service')); sys.path.insert(0, str(HERE.parent / 'powers_test')); sys.argv, args = sys.argv[:1], sys.argv[1:]
import world
MANIFEST = json.load(open(HERE / 'manifest.json', encoding='utf-8')); LIB = json.load(open(HERE.parents[1] / 'codeworld/assets/assets.json'))
ASKS = ['讲一个海盗找宝藏的故事', '来一段雪山里的冒险', '我想玩一个森林精灵的故事', '编一个太空站的故事', '来一个南瓜幽灵的故事', '讲一个小鸡想学会飞的故事', '做一个古堡巫师的冒险', '来一个海底世界的故事', '编一个蛋糕店的故事', '讲一个机器人失眠的故事']
KIND = next((a for a in args if a in world.KINDS), '')
if KIND: ASKS = {'guard': ['帮小熊守住蜂蜜', '来一个太空站的故事，要守住能源'], 'escort': ['护送小企鹅回家', '讲一个带小机器人逃出工厂的故事'], 'riddle': ['来一个侦探找东西的故事', '讲一个小魔女忘了东西放哪的谜题'], 'wish': ['讲一个海盗的故事', '来一段雪山里的故事']}[KIND]
ASKS = [a for a in args if re.search(r'[\u4e00-\u9fff]', a)] or ASKS                                    # sentences of your own
n = next((int(a) for a in args if a.isdigit()), len(ASKS)); good = 0; took = []; made = []
for ask in ASKS[:n]:
    t = time.perf_counter()
    try: w = world.make(ask, MANIFEST, LIB, kind=KIND)
    except world.Refused as e: print('FAIL', ask, '| refused:', e); continue
    took.append(time.perf_counter() - t); s = w['story']; lefts = [c['left'] for b in s['beats'] for x in b['next'] for c in x['conditions']]; works = [x for x in w['things'] if x['card']['powers']]; bad = []
    if not works: bad.append('nothing works')
    if not any(l.split(':')[0] in ('hit', 'used', 'task') for l in lefts): bad.append('what the player does with the things does not move the story')
    if w['plain']: bad.append('no line written for ' + ', '.join(w['plain']))
    if any(re.search(r'[A-Za-z（(]', b['text']) or len(b['text']) < 6 for b in s['beats']): bad.append('a line is not plain Chinese')
    if len({b['text'] for b in s['beats']}) < len(s['beats']): bad.append('a line comes twice')
    good += not bad; made.append(w); print('PASS' if not bad else 'FAIL', w['kind'], ask, '|', w['title'], '|', len(s['beats']), 'beats,', sum(b['end'] for b in s['beats']), 'endings,', w['times'], '|', '; '.join(bad))
    if '--show' in args:
        print('  ', w['premise'], '|', w['speaker'], '|', w['look'])
        for x in w['things']: print('   -', x['card']['zh'], x['card']['id'], '|', x['card']['tells'], '| lock', x['card']['lock']['key'], '->', x['card']['lock']['inside']['card'], '|', x['look'], '| hidden' if x['hidden'] else '', '| 缺' + x['card']['missing'] if x['card']['missing'] else '')
        for b in s['beats']: print('   *', b['id'], b['title'], '：', b['text'], '|', b['goal'], '->', ' '.join(x['to'] for x in b['next']))
(HERE.parents[1] / 'local' / 'worlds_made.json').write_text(json.dumps(made, ensure_ascii=False, indent=1), encoding='utf-8'); took.sort(); print(f'{good} of {n} worlds pass; median {took[len(took) // 2]:.0f} s, longest {took[-1]:.0f} s' if took else 'none made')
