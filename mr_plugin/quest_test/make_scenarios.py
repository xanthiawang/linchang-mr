"""Writes scenarios.json for quest_test/run.py. expect is written by hand from what each task should do; "~name n" means that many of that event, order aside."""
import json
from pathlib import Path
S = []
def sc(name, seconds, steps, ends, counts, at=(0, 0.6)): S.append({'name': name, 'seconds': seconds, 'steps': steps, 'ends': ends, 'counts': counts, 'at': list(at)})
G = lambda **k: {'kind': 'guard', 'target': 'gem', 'seconds': 20, 'every': 4, 'most': 1, 'speed': .5, 'first': 1, **k}; E = lambda **k: {'kind': 'escort', 'goal': {'x': -1.5, 'z': 2.2}, 'every': 6, 'most': 2, 'speed': .45, 'first': 3, **k}
F = {'kind': 'find', 'places': ['a', 'b', 'c'], 'right': 'b', 'clues': [{'id': 'n1', 'text': '不在左边'}, {'id': 'n2', 'text': '不在右边'}]}
sc('driving every thief off holds the gem', 24, [[0, 'start', G()], [0, 'defend', 0.9]], ['held'], {'task:held': 1})
sc('doing nothing loses it: two are gone when only one may be', 24, [[0, 'start', G()]], ['fell'], {'task:fell': 1})
sc('one may be lost', 24, [[0, 'start', G()], [6, 'defend', 0.9]], ['held'], {'task:held': 1})
sc('what they really want makes them friends', 12, [[0, 'start', G()], [5, 'feed']], ['fed'], {'fed:foe': 1})
sc('feeding when no task is on does nothing', 3, [[0, 'feed']], [], {})
sc('the character follows and arrives', 22, [[0, 'start', E(first=99)], [0, 'player', -.6, 1.8], [4, 'player', -1.4, 2.2]], ['held'], {'task:held': 1})
sc('it waits when the player runs ahead', 10, [[0, 'start', E(first=99)], [0, 'player', 1.6, -1.6]], ['wait'], {}, (-1.5, 2.2 - 1.2))
sc('thieves frighten it on the way until it gives up', 40, [[0, 'start', E(every=3, most=1, first=0)], [0, 'player', 0, 1.2]], ['fell'], {'task:fell': 1})
sc('with the thieves kept off it gets there', 40, [[0, 'start', E(every=4)], [0, 'defend', 1.0], [0, 'player', -.6, 1.6], [6, 'player', -1.3, 2.1]], ['held'], {'task:held': 1})
sc('clues, a wrong place, then the right one', 5, [[0, 'start', F], [1, 'look', 'n1'], [1.5, 'look', 'n1'], [2, 'look', 'n2'], [3, 'open', 'a'], [3.2, 'open', 'a'], [4, 'open', 'b'], [4.5, 'open', 'c']], ['clue 不在左边', 'clue 不在左边', 'clue 不在右边', 'wrong a', 'right b'], {'task:clue': 2, 'task:wrong': 1, 'task:right': 1})
sc('a pause ends by itself', 7, [[0, 'start', {'kind': 'rest', 'seconds': 5}]], [], {'task:rest': 1})
sc('stopping a task clears the room', 9, [[0, 'start', G(every=1)], [4, 'stop']], [], {})
Path(__file__).with_name('scenarios.json').write_text(json.dumps(S, ensure_ascii=False, indent=1), encoding='utf-8'); print(len(S), 'scenarios')
