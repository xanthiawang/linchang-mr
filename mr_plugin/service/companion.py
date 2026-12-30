"""The companion's thinking: what the player said, what is in the room and what happened before go in; one short plan comes out.

The headset runs the companion (sim/companion.js, Runtime/LinchangCompanion.cs). It asks here only when something changed: a new
order, a step that failed, a plan that needs another look. In between, fixed code walks and carries, so nothing waits for the model.

addressed()  decides whether a sentence is meant for the companion at all
quick()      reads the commonest orders without the language model
think()      asks the language model. Its answer is constrained by a JSON Schema built from what is in the room, and then checked
             again: one step that cannot be done throws the whole plan away and it is asked once more, with the reason.
"""
import json, re, time
import rules
from quick import normalise, number as quick_number, NAMES

VERBS = ('carry', 'collect', 'touch', 'hold', 'go', 'follow', 'wait')
MAX_STEPS = 12
LABEL = {**rules.SURFACE_CN}
word = lambda v, n=24: re.sub(r'[^\w\- \u4e00-\u9fff]', '', str(v or ''))[:n]


def called(name):
    """What players call a model: the headset sends its library name for a prop."""
    return NAMES[name][0] if name in NAMES else name


def scene_of(q):
    """Keeps only short, well-formed fields from what the headset sent."""
    s = q.get('scene') if isinstance(q.get('scene'), dict) else {}
    pos = lambda v: [round(rules.num(x, -50, 50, 0), 1) for x in (v if isinstance(v, list) else [])[:3]]
    things = []
    for t in (s.get('things') if isinstance(s.get('things'), list) else [])[:40]:
        if isinstance(t, dict) and word(t.get('id')):
            things.append({'id': word(t['id']), 'name': called(word(t.get('name'))), 'kind': t.get('kind') if t.get('kind') in ('prop', 'object', 'character') else 'object',
                           'on': re.sub(r'[^\w:]', '', str(t.get('on') or ''))[:40], 'held': t.get('held') if t.get('held') in ('player', 'me') else '', 'at': pos(t.get('at')), 'words': [word(w) for w in (t.get('words') or [])[:6]]})
    surfaces = [{'id': word(x.get('id')), 'label': word(x.get('label'))} for x in (s.get('surfaces') if isinstance(s.get('surfaces'), list) else [])[:24] if isinstance(x, dict) and word(x.get('id'))]
    return {'things': things, 'surfaces': surfaces, 'player': pos(s.get('player')), 'me': pos(s.get('me')), 'facts': [re.sub(r'[\x00-\x1f{}<>]', '', str(f))[:60] for f in (s.get('facts') or [])[:8]]}


# ---------- is it meant for the companion ----------
ASK_IT = re.compile(r'^(?:那|那么)?(?:请?你|麻烦你?|帮我|你?帮忙|替我|能不能|可以)')
PURE = re.compile(r'^(?:跟着我|跟我来|跟上|过来|来我这|到我这|别跟|停下|停|别动|站住|不用了|算了)')
CARRY = re.compile(r'拿|递|搬|放|捡|收|整理|叠|摞|堆|挪|移|送|端|抱|抓|碰|摸|清理|归位|摆|搁|给我')
LOOK = re.compile(r'看|数|找|告诉|瞧')
MAKE = re.compile(r'(?:来|放|给我|变|生成|造|做)[一二两三四五六七八九十\d]+[个只颗块把朵棵条辆座]|来(?:一)?[个只颗块把]|变出|生成|换成|变成|变大|变小|每次|每当|每隔|就(?!是)')                      # 就是我指着的这个 is not a rule


def names_of(who):
    return [w for w in [who.get('name', ''), *(who.get('words') or [])] if w]


def addressed(text, who, pointing=None):
    """Returns the sentence with the companion's name taken off, or None when it is not for the companion.
    who: {name, words, things: [{id, name, kind, words}] nearest first, asked, recent} from the headset. asked: it has just asked the player something. recent: it was busy a moment ago."""
    if not isinstance(who, dict) or not who.get('name'): return None
    t = re.sub(r'^[\s，。！？、,.!?]+', '', text.strip())
    for n in sorted(names_of(who), key=len, reverse=True):
        m = re.match(rf'(?:嘿|喂|哎|诶|欸)?[，,\s]*{re.escape(n)}(?:同学|小朋友)?[，,。！!\s]*', t)
        if m: return t[m.end():] or '你好'
    short = normalise(t)
    if PURE.match(short) and len(short) <= 8: return t
    if who.get('asked') and len(short) <= 16 and not MAKE.search(short): return t                 # it has just asked something: this is the answer
    if MAKE.search(short): return None
    if who.get('recent') and re.search(r'也|再|还有|另外|另一|剩下|其他|其它|刚才|放回|原来', short) and (CARRY.search(short) or re.search(r'也(?:是|一样|要|行)', short)): return t      # it goes on about what the companion just did
    seen = [t['name'] for t in who.get('things') or [] if t.get('name')] + [w for t in who.get('things') or [] for w in (t.get('words') or [])]
    named = any(w and w in short for w in seen) or re.search(r'方块|东西|道具|它们|那些|这些', short)
    # 把红色方块放到沙发上: the game's own things cannot be moved by magic, so this is work for the companion.
    if CARRY.search(short) and named and (ASK_IT.match(t) or re.search(r'(?:帮我|你去|替我)', short) or re.match(r'(?:先|再)?把', short) or re.search(r'(?:递|拿|搬|送|扔)?给我', short)) and not re.search(r'把(?:它|这个|那个|这|那)(?![些只个块]?方块|些)', short): return t
    if ASK_IT.match(t) and (CARRY.search(short) or LOOK.search(short)): return t
    if isinstance(pointing, dict) and pointing.get('kind') == 'target' and re.search(r'把(?:它|这个|那个).*(?:放|搬|拿|挪|移|递|给我)', short) and pointing.get('id') in {x.get('id') for x in who.get('things') or []}: return t
    return None


# ---------- the commonest orders, without the language model ----------
def quick(text, who, surfaces, pointing=None):
    """Returns {'stop': True}, {'steps': [...], 'say': ...} or None when the language model has to read it."""
    t = normalise(text); t = re.sub(r'^(?:请?你|麻烦你?|帮我|你?帮忙|替我|先)+(?:去|来)?', '', t); t = re.sub(r'(?:吧|啊|呀|一下|好吗|行吗|可以吗|谢谢)+$', '', t)
    if re.fullmatch(r'停下?|停下来|别动|站住|不用了|算了|别拿了|别跟(?:着我)?了?', t): return {'stop': True}
    if re.fullmatch(r'跟着我|跟我来|跟上(?:来|我)?|一直跟着我', t): return {'steps': [{'do': 'follow'}], 'say': '来了。'}
    if re.fullmatch(r'过来|来我这(?:里|儿|边)?|到我这(?:里|儿|边)?来?|回来', t): return {'steps': [{'do': 'go', 'at': 'player'}], 'say': '来了。'}
    things = who.get('things') or []
    def one(w):
        if w in ('它', '这个', '那个') and isinstance(pointing, dict): return pointing.get('id') if pointing.get('id') in {x['id'] for x in things} else None
        w = re.sub(r'^(?:那|这)?一?[个块只颗]', '', w); hit = [x['id'] for x in things if w and (w == x.get('name') or w in (x.get('words') or []))]
        return hit[0] if len(hit) == 1 else None
    # 捡两个苹果: the things come nearest first, so the first N of that name are the ones. With fewer than N in the room the model decides.
    m = re.fullmatch(r'(?:去)?捡(?:起|够)?([一二两三四五六七八九十]|\d{1,2})[个只颗块朵枚根](.+?)(?:过?来|回来)?', t)
    if m:
        n, hit = quick_number(m[1]), [x['id'] for x in things if x.get('kind') == 'prop' and (m[2] == x.get('name') or m[2] in (x.get('words') or []))]
        if n and n <= min(len(hit), MAX_STEPS): return {'steps': [{'do': 'collect', 'thing': i} for i in hit[:n]], 'say': '好，我去捡。'}
    m = re.fullmatch(r'(?:把(.+?)(?:递|拿|送|搬|拿来|拿过来)?给我|(?:递|拿)给我(.+)|给我(?:拿|递)(?:来|过来)?(.+))', t)
    if m:
        thing = one(m[1] or m[2] or m[3])
        if thing: return {'steps': [{'do': 'carry', 'thing': thing, 'at': 'player'}], 'say': '好，我去拿。'}
    m = re.fullmatch(r'把(.+?)(?:交给|送给|递给|拿给|还给|给)(.+)', t)
    if m and one(m[1]) and any(x['id'] == one(m[2]) and x.get('kind') == 'character' for x in things): return {'steps': [{'do': 'carry', 'thing': one(m[1]), 'at': 'to:' + one(m[2])}], 'say': '好，我去给。'}
    m = re.fullmatch(r'把(.+?)(?:放|搬|拿|挪|移|送|叠|摞|堆)(?:到|在|去)?(.+?)(?:的)?(?:上面|上|顶上|里)?(?:去)?', t)
    if m:
        thing, w = one(m[1]), re.sub(r'(?:的)?(?:上面|上|顶上)$', '', m[2]); label = {v: k for k, v in LABEL.items()} | {'地': 'floor', '地上': 'floor', '桌': 'table', '桌面': 'table'}
        spots = [s['id'] for s in surfaces if s['label'] == label.get(w)]
        if thing and len(spots) == 1 and label.get(w) != 'wall': return {'steps': [{'do': 'carry', 'thing': thing, 'at': 'surface:' + spots[0]}], 'say': '好，我去放。'}
        other = one(w)
        if thing and other and other != thing and next(x for x in things if x['id'] == other).get('kind') == 'character': return None
        if thing and other and other != thing: return {'steps': [{'do': 'carry', 'thing': thing, 'at': 'on:' + other}], 'say': '好，我来叠。'}
    return None


# ---------- the language model ----------
SYSTEM = """You are the mind of NAME, a small robot who lives in the player's room in a mixed-reality game and helps with its hands. The player speaks Chinese. You see ROOM exactly. Fixed code does the walking and gripping; you only choose the steps. Return one JSON object, fields in this order.
"thought": one short Chinese sentence: which things are meant, where each is now, what has to change.
"kind":
 "do"     the player wants something done with things in ROOM, or wants you to come, follow or wait.
 "chat"   the player only talks to you, or asks what is in the room (有几个、有没有、在哪、哪个最近、看看、数一数). You already see everything: answer from ROOM and HOW_MANY in "say" and never walk there to look. steps is empty.
 "ask"    two or more things fit equally well and it matters which, or the place is missing. Ask in "say" which one. steps is empty.
 "cannot" the thing or place is not in ROOM, or no step can do it (画画、飞、开灯、做饭、搬动家具). Say so in "say". steps is empty. Never use a different thing instead: when the player says 绿色方块 and ROOM has none, that is "cannot".
"say": what you say aloud before starting, natural spoken Chinese, at most 20 characters, no emoji.
"steps": at most 12, in order. You can hold one thing at a time; carry includes walking there, taking it, bringing it and putting it down.
 {"do":"carry","thing":id,"at":place}  place is "surface:<id>" from ROOM.surfaces, "on:<thing id>" to stack on that thing, "player" to hand it to the player, or "to:<character id>" to give it to a character (交给、送给、拿给 the character), or "here" for the spot the player points at when POINTED is given and the player says 这里、那里.
 {"do":"collect","thing":id}  pick up a prop for the player: it disappears and counts as collected. Only things of kind prop. 捡、收集、吃掉 mean this.
 {"do":"touch","thing":id}  touch it once. 碰、摸、拍 mean this.
 {"do":"hold","thing":id}  take it and keep it in your hand.
 {"do":"go","at":place}  walk there.  {"do":"follow"} stay with the player.  {"do":"wait","seconds":n}
"more": true only when the order cannot be finished with the things that are in ROOM now, because more of them must appear first (捡够五个 and only two are there). Otherwise false.
How to read an order.
- 都、全部、所有、每个 mean every thing that fits: one step for each. A number means exactly that many, the nearest to you first; HOW_MANY has counted the things for you, and DID says what has already been done for this order. Name each thing once.
- Leave out what already is where it should be: look at "on". If everything is already so, kind is "do" with no steps, and say so.
- The name decides which thing is meant, colour included. 方块 without a colour fits every 方块. 东西 fits props and objects, never characters. 地上的东西 are only the things whose "on" is the floor.
- Characters cannot be carried.
- 叠、摞、堆成一摞: the lowest stays where it is, or goes to the named place, and has no step "on:"; put the second on it, the third on the second. Two things need only one step. A thing that has another on it must be freed first.
- 放到一起、集中: choose one place, leave what is already there and bring the others to it.
- 腾空、收拾出来 of a place: carry everything on it somewhere else, to the floor when no other place is named.
- 换、对调 of two places: bring the first to the floor, the second to the first's old place, then the first to the second's old place.
- 除了X means X is left alone. 先A再B gives the order of the steps.
- 刚才那个、它、另一个、也、再、原来的地方、放回去 refer to MEMORY: the newest entry there says what was carried, from where and to where. 放回去 and 放回原来的地方 mean the place it was taken FROM. X也是 and X也一样: do with X exactly what the newest entry did, to the same place. POINTED is what the player points at; 这个 is that when it is given.
- 给我、递给我、拿过来 are "player". Things with held "player" are in the player's hand: leave them.
WHY says why you are thinking. "order": a new order. "step_failed": NOTE says what went wrong; LEFT is what was still to do; choose what can still be done, another way when there is one, otherwise "cannot". "look_again": the steps are done and you look whether ORDER is fulfilled now; when it is, kind is "do" with no steps. "not_there": a thing is no longer where you put it; put it there again.
Example ROOM: things c1 圆凳 on surface:rug_1, c2 花瓶 on surface:rug_1, c3 花瓶 on surface:desk_1, p1 梨 on surface:rug_1 (prop), surfaces rug_1 floor, desk_1 table.
把地上的东西都放到桌子上 -> {"thought":"地上有圆凳、一个花瓶和梨，都搬到桌子上","kind":"do","say":"好，我来收拾。","steps":[{"do":"carry","thing":"c1","at":"surface:desk_1"},{"do":"carry","thing":"c2","at":"surface:desk_1"},{"do":"carry","thing":"p1","at":"surface:desk_1"}],"more":false}
把花瓶给我 -> {"thought":"有两个花瓶，不知道要哪一个","kind":"ask","say":"地上的还是桌上的花瓶？","steps":[],"more":false}
帮我捡三个梨 -> {"thought":"现在只有一个梨，先捡它，等别的梨出现","kind":"do","say":"先捡这一个。","steps":[{"do":"collect","thing":"p1"}],"more":true}
把蜡烛拿来 -> {"thought":"房间里没有蜡烛","kind":"cannot","say":"我没看到蜡烛。","steps":[],"more":false}"""


def form(scene, pointed):
    things = [t['id'] for t in scene['things']]; props = [t['id'] for t in scene['things'] if t['kind'] == 'prop']; lift = [t['id'] for t in scene['things'] if t['kind'] != 'character']
    places = ['surface:' + s['id'] for s in scene['surfaces'] if s['label'] != 'wall'] + ['on:' + i for i in lift] + ['to:' + t['id'] for t in scene['things'] if t['kind'] == 'character'] + ['player'] + (['here'] if pointed else [])
    step = lambda do, **f: {'type': 'object', 'properties': {'do': {'const': do}, **f}, 'required': ['do', *f], 'additionalProperties': False}
    one = [step('go', at={'enum': places}), step('follow'), step('wait', seconds={'type': 'number'})]
    if lift: one = [step('carry', thing={'enum': lift}, at={'enum': places}), step('hold', thing={'enum': lift})] + one
    if props: one.append(step('collect', thing={'enum': props}))
    if things: one.append(step('touch', thing={'enum': things}))
    return {'type': 'object', 'properties': {'thought': {'type': 'string', 'maxLength': 120}, 'kind': {'enum': ['do', 'chat', 'ask', 'cannot']}, 'say': {'type': 'string', 'maxLength': 60},
                                             'steps': {'type': 'array', 'maxItems': MAX_STEPS, 'items': {'anyOf': one}}, 'more': {'type': 'boolean'}}, 'required': ['thought', 'kind', 'say', 'steps', 'more']}


def wanted(order):
    """How many things the player asked to have picked up, or 0 when no single number was said."""
    n = [quick_number(m) for m in re.findall(r'([一二两三四五六七八九十]+|\d+)\s*[个只颗块朵枚串根]', order)]; return n[0] if len(n) == 1 and re.search(r'捡|收集|摘', order) and n[0] else 0


def check(raw, scene, order, did=()):
    """Returns (answer, what is wrong). One bad step refuses the whole answer; nothing is repaired or cut short."""
    kind = raw.get('kind'); steps = raw.get('steps') if isinstance(raw.get('steps'), list) else []
    say = re.sub(r'[\x00-\x1f{}<>*#]', '', str(raw.get('say', '')))[:40]; thought = re.sub(r'[\x00-\x1f{}<>]', '', str(raw.get('thought', '')))[:120]
    by = {t['id']: t for t in scene['things']}; places = {'surface:' + s['id'] for s in scene['surfaces']}
    if kind not in ('do', 'chat', 'ask', 'cannot'): return None, 'kind is missing'
    if kind != 'do': return {'kind': kind, 'thought': thought, 'say': say or '嗯。', 'steps': [], 'more': False}, ''
    out = []; top = {}                                                       # top: what has been put on what, in this plan
    for t in scene['things']:
        if t['on'].startswith('on:'): top[t['on'][3:]] = t['id']
    for p in steps:
        if not isinstance(p, dict) or p.get('do') not in VERBS: return None, 'unknown step'
        do, i, at = p['do'], p.get('thing', ''), p.get('at', '')
        if do in ('carry', 'collect', 'touch', 'hold'):
            if i not in by: return None, f'there is no thing {word(i)}'
            if by[i]['held'] == 'player' and do != 'touch': return None, f'the player is holding {i}'
        if do in ('carry', 'hold'):
            if by[i]['kind'] == 'character': return None, f'{i} cannot be carried'
            if top.get(i): return None, f'{top[i]} stands on {i}: move {top[i]} away first'
            top = {k: v for k, v in top.items() if v != i}
        if do == 'carry':
            if at.startswith('on:'):
                under = at[3:]
                if under not in by or under == i: return None, f'{i} cannot be put on {word(under)}'
                if top.get(under): return None, f'{top[under]} already stands on {under}'
                top[under] = i
            elif at.startswith('to:') and by.get(at[3:], {}).get('kind') == 'character': pass
            elif at not in places and at not in ('player', 'here'): return None, f'there is no place {word(at)}'
        if do == 'collect' and by[i]['kind'] != 'prop': return None, f'{i} is not a prop and cannot be collected'
        if do == 'collect': top = {k: v for k, v in top.items() if v != i}
        out.append({'do': do, 'thing': i if do in ('carry', 'collect', 'touch', 'hold') else '', 'at': at if do in ('carry', 'go') else '', 'seconds': rules.num(p.get('seconds'), 1, 60, 3) if do == 'wait' else 0})
    if len(out) > MAX_STEPS: return None, 'too many steps'
    got = [p['thing'] for p in out if p['do'] == 'collect']; n = wanted(order); before = sum(d.startswith('collect') for d in did)
    if len(set(got)) < len(got): return None, 'a thing is collected twice'
    ends = {p['thing']: p['at'] for p in out if p['do'] == 'carry'}
    if re.search(r'到一起|在一起|集中|到一块', order) and len(set(ends.values())) > 1 and not any(v.startswith('on:') for v in ends.values()): return None, 'the player wants these things together in ONE place; you sent them to different places. Leave what is already at the chosen place'
    if n and before + len(got) > n: return None, f'the player asked for {n}, {before} are done, so at most {n - before} more'
    # The model sometimes lays things side by side when it was asked to stack them.
    if re.search(r'叠|摞|堆成|堆起来', order) and len([p for p in out if p['do'] == 'carry']) > 1 and not any(p['at'].startswith('on:') for p in out): return None, 'the player asked for a stack: every thing after the lowest needs "at":"on:<the thing below it>"'
    return {'kind': 'do', 'thought': thought, 'say': say, 'steps': out, 'more': raw.get('more') is True}, ''


def think(q):
    """q: {name, order, why, note, pointed, holding, left, memory: {rounds, recent}, scene}. Returns the answer with "tries"."""
    scene = scene_of(q); by = {t['id']: t for t in scene['things']}; name = word(q.get('name'), 8) or '同伴'; clean = lambda v, n: re.sub(r'[\x00-\x1f{}<>]', '', str(v or ''))[:n]
    pointed = word(q.get('pointed')); me = scene['me'] or [0, 0, 0]; far = lambda t: round(sum((a - b) ** 2 for a, b in zip(t['at'][::2], me[::2])) ** .5, 1)
    room = {'things': [{'id': t['id'], 'name': t['name'], 'kind': t['kind'], 'on': 'player' if t['held'] == 'player' else 'your hand' if t['held'] == 'me' else t['on'], 'metres_from_you': far(t)} for t in sorted(scene['things'], key=far)],
            'surfaces': [{'id': s['id'], 'is': s['label'], 'zh': LABEL.get(s['label'], s['label'])} for s in scene['surfaces']]}
    if scene['facts']: room['facts'] = scene['facts']
    m = q.get('memory') if isinstance(q.get('memory'), dict) else {}
    plain = lambda steps: '；'.join(' '.join(x for x in (word(p.get('do')), (by.get(p.get('thing')) or {}).get('name', '') + '(' + word(p.get('thing')) + ')' if p.get('thing') else '', clean(p.get('at'), 40)) if x) for p in (steps or [])[:MAX_STEPS] if isinstance(p, dict))
    memory = [f"{int(rules.num(r.get('ago'), 0, 99999, 0))} 秒前，玩家说「{clean(r.get('order'), 60)}」，我想：{clean(r.get('thought'), 80)}，步骤：{plain(r.get('steps')) or '无'}，结果：{clean(r.get('result'), 60) or '还在做'}" for r in (m.get('rounds') or [])[-15:] if isinstance(r, dict)]
    recent = [f"{int(rules.num(e.get('ago'), 0, 99999, 0))} 秒前 {clean(e.get('what'), 80)}" for e in (m.get('recent') or [])[-20:] if isinstance(e, dict)]
    did = [clean(d, 40) for d in (q.get('did') or [])[:40]]; count = {}
    for t in scene['things']: count[t['name']] = count.get(t['name'], 0) + 1
    if '方块' not in count and sum('方块' in t['name'] for t in scene['things']) > 1: count['方块'] = sum('方块' in t['name'] for t in scene['things'])
    n = wanted(clean(q.get('order'), 200))
    if q.get('why') == 'look_again' and n and sum(d.startswith('collect') for d in did) >= n: return {'kind': 'do', 'thought': f'已经捡够 {n} 个了', 'say': '', 'steps': [], 'more': False, 'tries': 0}     # counting is not left to the model
    why = q.get('why') if q.get('why') in ('order', 'step_failed', 'look_again', 'not_there') else 'order'
    user = {'ROOM': room, 'HOW_MANY': count, 'MEMORY': memory, 'RECENT': recent}
    if did: user['DID'] = did
    if q.get('left'): user['LEFT'] = plain(q['left'])
    if pointed: user['POINTED'] = pointed
    if q.get('note'): user['NOTE'] = clean(q['note'], 80)
    user |= {'WHY': why, 'ORDER': clean(q.get('order'), 200)}
    shape = form(scene, pointed); wrong = ''
    for tries in (1, 2):
        if wrong: user['REFUSED'] = f'Your last steps were [{plain(raw.get("steps"))}]. They were refused: {wrong}. Give different steps.'
        raw = rules.ask(SYSTEM.replace('NAME', name, 1), user, shape, 700, **({'temperature': 0.5, 'seed': 29} if wrong else {})); answer, wrong = check(raw, scene, user['ORDER'], did)
        if answer: return {**answer, 'tries': tries}
    return {'kind': 'refused', 'thought': '', 'say': '', 'steps': [], 'more': False, 'tries': 2, 'why': wrong}
