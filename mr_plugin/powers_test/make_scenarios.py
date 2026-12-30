"""Writes scenarios.json for powers_test/run.py. expect is written by hand from what each card should do."""
import json
from pathlib import Path
P = lambda when, how, *what, **k: {'when': when, 'how': how, 'what': list(what), 'color': '#7dc8e8', 'range': 6, 'speed': 6, 'radius': 0, 'seconds': 3, 'cooldown': 0.4, 'uses': 0, **k}
W = lambda op, **k: {'op': op, **k}
CARDS = {
  'ice_gun': [P('use', 'shoot', W('effect', effect='freeze', seconds=4))], 'wand': [P('use', 'beam', W('turn', model='chick'), W('effect', effect='grow', amount=.5))], 'bomb': [P('land', 'burst', W('push', amount=3), W('effect', effect='freeze'), radius=1.2)],
  'torch': [P('held', 'light', range=3, cooldown=1)], 'magnet': [P('held', 'burst', W('pull', amount=1), radius=1.5, cooldown=.5)], 'potion': [P('use', 'me', W('effect', effect='float', seconds=6), uses=2)], 'hammer': [P('touch', 'touch', W('scale', amount=.5), W('effect', effect='grow', amount=.5), cooldown=1)],
  'fireball': [P('use', 'shoot', W('remove'), W('spawn', model='star', count=2), radius=.8)], 'key': [], 'hook': [P('use', 'beam', W('pull', amount=1))], 'horn': [P('use', 'burst', radius=3)]}
S = []
# things: id, card or '', kind, x, y, z, half     the guard is a character at (0, .5, -1), an apple lies at (1, .1, -1)
WORLD = [['guard', '', 'character', 0, .5, -1, .5], ['apple', '', 'prop', 1, .1, -1, .1], ['cube', '', 'object', -1, .8, -1, .07]]
def sc(name, steps, expect, counts, things=()): S.append({'name': name, 'things': WORLD + list(things), 'steps': steps, 'expect': expect, 'counts': counts})
AT = [0, 1, 1]; FWD = [0, -.2, -1]
sc('a shot flies to the guard and freezes him', [[0, 'use', 'g', AT, FWD], [2, 'end']], ['effect freeze guard'], {'used:ice_gun': 1, 'hit:ice_gun': 1, 'hit:any': 1}, [['g', 'ice_gun', 'prop', 0, 1, 1, .1]])
sc('a shot past everything ends in the air', [[0, 'use', 'g', AT, [1, .3, 0]], [2, 'end']], ['fizzle'], {'used:ice_gun': 1}, [['g', 'ice_gun', 'prop', 0, 1, 1, .1]])
sc('a gun cannot fire twice within its cooldown', [[0, 'use', 'g', AT, FWD], [.2, 'use', 'g', AT, FWD], [.5, 'use', 'g', AT, FWD], [3, 'end']], ['effect freeze guard', 'effect freeze guard'], {'used:ice_gun': 2, 'hit:ice_gun': 2, 'hit:any': 2}, [['g', 'ice_gun', 'prop', 0, 1, 1, .1]])
sc('a beam turns an apple into a chick and leaves the guard alone', [[0, 'use', 'w', AT, [1, -.9, -2]], [.1, 'end']], ['turn chick apple'], {'used:wand': 1}, [['w', 'wand', 'prop', 0, 1, 1, .1]])
sc('the same beam makes the guard small, and cannot turn him into a chick', [[0, 'use', 'w', AT, FWD], [.1, 'end']], ['effect grow guard'], {'used:wand': 1, 'hit:wand': 1, 'hit:any': 1}, [['w', 'wand', 'prop', 0, 1, 1, .1]])
sc('a bomb works where it lands, on everything near and nothing far', [[0, 'place', 'b', [.8, .1, -.6]], [0, 'land', 'b'], [.1, 'end']], ['effect freeze guard', 'push apple'], {'used:bomb': 1, 'hit:bomb': 1, 'hit:any': 1}, [['b', 'bomb', 'prop', 0, 1, 1, .1]])
sc('a torch glows while it is held', [[0, 'held', 't'], [2.5, 'end']], ['light', 'light', 'light'], {}, [['t', 'torch', 'prop', 0, 1, 1, .1]])
sc('a magnet pulls loose things, not the guard and not what a hand holds', [[0, 'hold', 'cube'], [0, 'held', 'm'], [.7, 'end']], ['pull apple', 'pull apple'], {}, [['m', 'magnet', 'prop', .3, .6, -.6, .1]])
sc('a potion works on the player twice, then it is empty', [[0, 'use', 'p', AT, FWD], [1, 'use', 'p', AT, FWD], [2, 'use', 'p', AT, FWD], [3, 'end']], ['effect float player', 'effect float player', 'empty'], {'used:potion': 2}, [['p', 'potion', 'prop', 0, 1, 1, .1]])
sc('a hammer works on what it touches, once a second', [[0, 'touch', 'h', 'apple'], [.5, 'touch', 'h', 'apple'], [1.1, 'touch', 'h', 'guard'], [1.2, 'end']], ['scale apple', 'effect grow guard'], {'used:hammer': 2, 'hit:hammer': 1, 'hit:any': 1}, [['h', 'hammer', 'prop', 0, 1, 1, .1]])
sc('a fireball bursts at the first thing: the apple goes, stars come once', [[0, 'use', 'f', [1, 1, 1], [0, -.45, -1]], [2, 'end']], ['remove apple', 'spawn star'], {'used:fireball': 1}, [['f', 'fireball', 'prop', 1, 1, 1, .1]])
chest = {'key': 'key', 'inside': {'model': 'gem', 'card': '', 'count': 2}}
sc('the right key opens the chest, once', [[0, 'touch', 'k', 'c'], [1, 'touch', 'k', 'c'], [1.1, 'end']], ['unlock c'], {'opened:chest': 1}, [['k', 'key', 'prop', 0, 1, 1, .05], ['c', {'id': 'chest', 'lock': chest}, 'prop', .5, .2, 0, .2]])
sc('a wrong key does not', [[0, 'touch', 'h', 'c'], [.1, 'end']], ['scale c'], {'used:hammer': 1}, [['h', 'hammer', 'prop', 0, 1, 1, .1], ['c', {'id': 'chest', 'lock': chest}, 'prop', .5, .2, 0, .2]])
sc('giving a thing to the guard counts, giving it to a cube does not', [[0, 'took', 'k'], [0, 'give', 'k', 'cube'], [0, 'give', 'k', 'guard'], [.1, 'end']], [], {'had:key': 1, 'given:key': 1}, [['k', 'key', 'prop', 0, 1, 1, .05]])
sc('a horn that does nothing but sound still reaches the guard', [[0, 'use', 'n', AT, FWD], [.1, 'end']], [], {'used:horn': 1, 'hit:horn': 1, 'hit:any': 1}, [['n', 'horn', 'prop', 0, 1, 1, .1]])
sc('a push reaches a thief as well as an effect does, and he is not the character', [[0, 'use', 'h', AT, FWD], [.1, 'end']], ['pull thief'], {'used:hook': 1}, [['h', 'hook', 'prop', 0, 1, 1, .1], ['thief', '', 'foe', 0, .8, 0, .12]])
sc('a prop without a card does nothing', [[0, 'use', 'apple', AT, FWD], [0, 'land', 'apple'], [.1, 'end']], [], {})
Path(__file__).with_name('scenarios.json').write_text(json.dumps({'cards': CARDS, 'scenarios': S}, ensure_ascii=False, indent=1)); print(len(S), 'scenarios')
