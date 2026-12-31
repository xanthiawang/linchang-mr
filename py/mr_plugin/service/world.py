"""One sentence becomes a small world: a character, a story with several endings, things that work, and a look for the room.

The three belong together. What a thing does is its card (powers.py). The story moves on what the player does with the things: uses one on the character,
hands one over, opens a lock with another. The look is made from the same premise and changes with the story. Nothing here is code: it is data for the
engines on the headset (sim/story.js, sim/powers.js and their C# twins).

  1 idea    the language model invents the character, what it wants and why, the things and the view from the window. What a thing does is picked from a
            list, so its card is built by fixed code and is exactly what was picked
  2 plot    fixed code lays the beats out: how the character can be won over, beaten or outwitted with these things. walk() goes through every way with what
            the player has in hand at each point, so there is no dead end and no ending that cannot be reached
  3 lines   the language model writes what the character says on each beat. It is told what the player has just done, how the character feels and what can
            come next. A line that is not plain Chinese or leaves out what it has to mention is asked for once more
  4 goals   what the player is told to do is put together from the conditions, so it is always true
  5 pictures and models are ordered from forge.py; until they are there, simple shapes stand in and the game can be played
A first version let the language model lay out the beats as well. It took 42 s, one of two asks failed, and lines did not fit what had just happened.
"""
import json, random, re, threading, time, uuid
import powers, rules
from quick import NAMES

PARTICLES = {'none': '没有', 'snow': '雪', 'rain': '雨', 'embers': '火星', 'fireflies': '萤火虫', 'bubbles': '气泡', 'stars': '星光', 'leaves': '落叶', 'dust': '灰尘'}
FLOORS = {'none': '原来的地面', 'grass': '草地', 'sand': '沙滩', 'water': '水面', 'stone': '石板', 'snow': '雪地', 'wood': '木板', 'lava': '岩浆'}
ASKS = re.compile(r'(?:讲|编|说|写)(?:一?[个段]|点)?.{0,16}(?:故事|剧情|童话)(?!的人|的是)|(?:来|生成|做|开始|换|玩|演|进入|创造|造|想要).{0,16}(?:故事|剧情|冒险|世界|副本|关卡|童话|探险)(?:吧|了|好吗)?$')
# 帮小熊守住蜂蜜, 护送小企鹅回家: a task for somebody who is not in the room asks for a story as well. Not when the player is in one, and not with the room's own things.
TASKS = re.compile(r'^(?:沐沐)?(?:我想|我要|我们|一起|来|快)*(?:帮(?!我|忙).{1,8}?(?:守住|守护|守着|保护|保住|看住|赶走|抵挡|找回|找到|破案|解谜|回家|逃出)(?!.{0,6}(?:方块|假人)).{0,12}|(?:护送|护着).{2,14}|(?:送|带|陪).{2,8}(?:回家|回到.{1,6}|去.{1,6}|逃出.{1,6}|离开.{0,6})|(?:保护|守护|守住).{2,12})(?:吧|好吗|好不好)?$')
OWN = re.compile(r'方块|假人|沐沐|道具|规则|分数|桌|沙发|地上|地板|墙|它|这个|那个|送我|带我|陪我')
NOT_NOW = re.compile(r'每次|每当|每隔|如果|只要|就')
LEAVE = re.compile(r'^(?:结束|退出|停止|关掉|不玩)(?:这个|这段)?(?:故事|剧情|冒险|世界)了?$|^回到(?:原来的|现实)')
clean = lambda v, n: re.sub(r'[\x00-\x1f{}<>*#"“”]', '', str(v or '')).strip()[:n]
english = lambda v: re.sub(r'\s+', ' ', re.sub(r'[^A-Za-z, -]', ' ', str(v or ''))).strip()[:140]

# What a thing in a story may do. On the character: the first of these effects the game has opened. For the player: what makes a trick possible.
ON_CHARACTER = {'冻住': 'freeze', '睡着': 'sleep', '转圈': 'spin', '跳舞': 'dance', '吓跑': 'scare', '变小': 'grow', '变大': 'grow'}
WAYS = {'发射': ('use', 'shoot'), '放出光线': ('use', 'beam'), '吹响或敲响': ('use', 'burst'), '碰一下': ('touch', 'touch')}
FOR_PLAYER = {'飘起来': ('float', 1), '跑得更快': ('fast', 2), '变得很小': ('size', .4), '变成巨人': ('size', 2), '跳得很高': ('jump', 3)}
FEELS = {'冻住': '被冻得动不了，又冷又气', '睡着': '刚被弄睡着又惊醒，迷糊又恼火', '转圈': '被弄得晕头转向，站不稳', '跳舞': '身不由己地跳了一阵舞，又累又窘', '吓跑': '被吓了一大跳，声音还在抖', '变小': '被变得小小的，急得直跳', '变大': '被变得太大，笨手笨脚，很不自在'}

HEAD = """You invent a small, playful, family-friendly story for one player who stands in their own room with a mixed-reality headset. ASK is what the player wants, in Chinese. Make it fit ASK, concrete and a little surprising. All things must belong to the same world. Return one JSON object, fields in this order.
"refuse": "" normally. When ASK is about a real person, a brand, a named character of a film, cartoon or game, or something sexual, gory or hateful: a short Chinese reason.
"title": 3 to 8 Chinese characters.
"speaker": the one character the player meets. "name": 2 to 5 Chinese characters. "temper": how it talks, in 4 to 10 Chinese characters, with a quirk. "look": it in 6 to 14 English words for an illustrator: a cute cartoon figure, whole body, main colours, one special feature."""
TAIL = """"premise": one or two Chinese sentences, at most 60 characters: who the character is, what it wants and why, and what stands in the way.
"look": "sky" and "light" are "#rrggbb": the sky outside and the light in the room, fitting the story. "particles" and "floor" from the lists. "window": what one sees through a big window in the player's wall, 6 to 16 English words, a wide view, nobody in it.
Everything but the character and the thieves is a solid thing one can take in the hand, never an idea, a light, a colour or the weather: not 自由, 月光 or 彩虹, but 飞船票, 月亮石 or 彩虹糖. "shape" is the one of SHAPES that comes nearest to the thing. All names and ids differ. When one of MODELS fits, its id is that model's name."""
THING = '"zh": 2 to 5 Chinese characters. "id": English, one or two lower-case words with an underscore. "look": it alone in 4 to 12 English words. "shape".'
TOOL = '"tool": a thing of this world with which the player makes others TOOL_DOES. It works by TOOL_HOW, so it is something one would use that way: 发射 a launcher or a blower, 放出光线 a lamp, a mirror or a staff, 吹响或敲响 an instrument, 碰一下 a brush, a feather or a spoon. "zh", "id", "look", "shape". Its name lets one guess what it does.'
TRICK = '"trick": a thing of this world that the player eats, drinks, wears or holds and then is TRICK_DOES. "zh", "id", "look", "shape". Its name lets one guess what it does.'
THIEF = '"thief": the small cheeky creatures {}. Funny, never frightening. "zh": 2 to 4 Chinese characters, "look": one of them in 5 to 12 English words: a cute cartoon creature that can fly or float, main colours. "shape": "bird", "bug", "ghost" or "ball".'
# What a story of each kind needs. role: (what the language model is told, has it a reason)
KINDS = {
    'wish': {'wish': ('the one thing the character longs for. ' + THING + ' "why": why the character wants it so much, at most 18 Chinese characters.', True), 'box': ('what the wish is locked in. It fits the world: a chest, a shell, a cage, a safe, a clock case. ' + THING, False), 'key': ('what opens the box. It fits the box. ' + THING, False), 'tool': (TOOL, False), 'trick': (TRICK, False)},
    'guard': {'wish': ('the thing the character keeps and loves, and that thieves are after. ' + THING + ' "why": why it is so dear to the character, at most 18 Chinese characters.', True), 'thief': (THIEF.format('that come to steal it'), False), 'bait': ('what the thieves really want more than anything, simple and harmless: a kind of food or a toy. ' + THING + ' "why": why they want it, at most 14 Chinese characters.', True), 'tool': (TOOL, False)},
    'escort': {'goal': ('the gate through which the character has to go, standing in the room: a door, an arch, a hatch, a big shell. It is locked. ' + THING + ' "why": what waits for the character behind it, at most 18 Chinese characters.', True), 'key': ('what opens the gate. It fits the gate. ' + THING, False), 'thief': (THIEF.format('that pester the character on its way and make it nervous'), False), 'treat': ('the snack or cuddly thing that gives the character its courage back. ' + THING, False), 'tool': (TOOL, False)},
    'riddle': {'wish': ('the thing the character has hidden and cannot find again. ' + THING + ' "why": why the character needs it now, at most 18 Chinese characters.', True), 'place': ('what the thing is hidden in. Three of these stand in the room, alike but for the colour: a flowerpot, a shell, a chest, a drum. Its name without a colour. ' + THING, False), 'note': ('what the clues are written on. Two of them lie about: a leaf, a scroll, a scale, a card. ' + THING, False), 'tool': (TOOL, False), 'trick': (TRICK, False)}}
ASKED = {'guard': re.compile(r'守|保护|保住|看住|抵挡|防|小偷|怪兽来|打怪|赶走'), 'escort': re.compile(r'护送|送.{0,6}回家|带.{0,8}(?:回家|回到|去|离开|逃)|陪|逃出'), 'riddle': re.compile(r'谜|侦探|线索|推理|猜|寻找|找出|找回|找到|解密|破案')}
GOES = {'wish': 'It is locked away, and the player can open it, trick or annoy the character.', 'guard': 'Thieves come in waves and the player helps to keep them off.', 'escort': 'The player leads the character through the room to the gate, with pests on the way.', 'riddle': 'The player finds out from clues in which of three places it is.'}
SHAPES = ['key', 'chest', 'box', 'door', 'gun', 'wand', 'bottle', 'horn', 'bell', 'drum', 'hammer', 'brush', 'spoon', 'lamp', 'mirror', 'hat', 'cape', 'shoe', 'ring', 'book', 'scroll', 'leaf', 'flower', 'fruit', 'cake', 'candy', 'egg', 'shell', 'gem', 'star', 'cup', 'pot', 'bird', 'bug', 'ghost', 'ball']


def idea_text(kind):
    return '\n'.join([HEAD] + [t if t.startswith(f'"{r}"') else f'"{r}": {t}' for r, (t, _) in KINDS[kind].items()] + ['The story goes like this: ' + GOES[kind], TAIL])


LINES = """You write what one character says in a small story game. SPEAKER meets a player in the player's own room. PREMISE says what it is about. BEATS are moments of the story. For each you get "happened": what the player has just done, "feels": how SPEAKER feels, "next": what may come next. Return one JSON object with one line for every beat id.
Each line is what SPEAKER says to the player at that moment: first person, natural spoken Chinese, 14 to 42 characters, in SPEAKER's temper, playful and vivid.
- It answers exactly what has "happened", as somebody to whom it has just happened. It never tells of anything that has not happened.
- It then leads on to "next" in SPEAKER's own words: a wish, a warning, a slip of the tongue that gives a hint. It never lists the choices and never mentions buttons, fingers, points or rules.
- "say" names a word that has to be somewhere in the line, but the line does not begin with it.
- On an ending SPEAKER closes the story with a last thought. Every ending has another tone.
- Lines begin in different ways: with a sound, a question, a complaint, a sigh, a name for the player. No stage directions, no quotation marks, no brackets."""


def idea_form(kind):
    s = lambda n: {'type': 'string', 'maxLength': n}; colour = {'type': 'string', 'pattern': '^#[0-9a-fA-F]{6}$'}; obj = lambda **p: {'type': 'object', 'properties': p, 'required': list(p)}
    def thing(role, why):
        if role == 'thief': return obj(zh=s(10), look=s(130), shape={'enum': ['bird', 'bug', 'ghost', 'ball']})
        o = obj(zh=s(12), id={'type': 'string', 'pattern': '^[a-z]{2,14}(_[a-z]{2,14})?$'}, look=s(130), shape={'enum': SHAPES}, **({'why': s(40)} if why else {})); return o
    return obj(refuse=s(30), title=s(16), speaker=obj(name=s(12), temper=s(30), look=s(160)), **{r: thing(r, why) for r, (_, why) in KINDS[kind].items()}, premise=s(130),
               look=obj(sky=colour, light=colour, particles={'enum': list(PARTICLES)}, floor={'enum': list(FLOORS)}, window=s(180)))


# ---------- the riddle ----------
COLOURS = {'红色': '#e0524d', '黄色': '#f0c23b', '蓝色': '#4d86e0', '绿色': '#58b368'}


def riddle(dice, what, place):
    """Three places that differ in colour and order, and clues that leave exactly one. Made by fixed code, so it can always be solved and no clue is wrong or
    useless. Returns (which one is right, the colours from the player's left, two clues that are enough together and not alone, one more true clue)."""
    colours = dice.sample(list(COLOURS), 3); right = dice.randrange(3); side = ['最左边', '中间', '最右边']; say = []
    for i in range(3):
        say += [(f'{what}不在{colours[i]}的{place}里', {0, 1, 2} - {i}), (f'{what}不在{side[i]}的{place}里', {0, 1, 2} - {i})]
        if i < 2: say.append((f'{what}在{colours[i]}{place}的右边', {k for k in range(3) if k > i}))
        if i > 0: say.append((f'{what}在{colours[i]}{place}的左边', {k for k in range(3) if k < i}))
    true = [c for c in say if right in c[1]]; pairs = [(a, b) for n, a in enumerate(true) for b in true[n + 1:] if len(a[1] & b[1]) == 1 and len(a[1]) > 1 and len(b[1]) > 1]
    a, b = dice.choice(pairs); return right, colours, [a[0], b[0]], dice.choice([c for c in true if c not in (a, b) and len(c[1]) > 1 and '不在' in c[0]])[0]


# ---------- the things ----------
def tool_card(t, manifest):
    when, how = WAYS[t['how']]; e = ON_CHARACTER[t['does']]; amount = .5 if t['does'] == '变小' else 2 if t['does'] == '变大' else 1
    return [{'when': when, 'how': how, 'color': {'freeze': '#7dc8e8', 'sleep': '#b9a6ff', 'spin': '#ffd166', 'dance': '#ff8ad1', 'scare': '#ff7b54'}.get(e, '#9be29b'), **powers.WAY[how], 'radius': 2.5 if how == 'burst' else 0, 'seconds': 3, 'uses': 0, 'what': [{'op': 'effect', 'effect': e, 'amount': amount, 'seconds': 5}]}]


def trick_card(t):
    if t['does'] not in FOR_PLAYER: return [{'when': 'use', 'how': 'light', 'color': '#ffe9a8', **powers.WAY['light'], 'seconds': 8, 'uses': 0, 'what': []}]
    e, amount = FOR_PLAYER[t['does']]; return [{'when': 'use', 'how': 'me', 'color': '#9be29b', **powers.WAY['me'], 'seconds': 3, 'uses': 0, 'what': [{'op': 'effect', 'effect': e, 'amount': amount, 'seconds': 8}]}]


# ---------- the plot ----------
def plot_wish(names, tool, trick, dice):
    """The beats, from what these things make possible. ids are fixed; which side ways there are changes from story to story.
    names: wish, box, key, tool, trick -> (id, Chinese name). who is the character. Each beat: feels, exits [(condition, times, to)], say, look, act."""
    w, b, k, t, c = (names[x][0] for x in ('wish', 'box', 'key', 'tool', 'trick')); W, B, K, T, C = (names[x][1] for x in ('wish', 'box', 'key', 'tool', 'trick')); hurt = FEELS[tool['does']]
    beats = {
        'meet': dict(title='相遇', happened='玩家刚刚走进来，第一次见到你', feels='端着架子，但一提到想要的东西就藏不住', say=W, exits=[(f'opened:{b}', 1, 'found'), ('hit:any', 1, 'cross'), (f'used:{c}', 1, 'awe')]),
        'cross': dict(title='惹恼', happened=f'玩家对你用了{T}，你{tool["does"]}了', feels=hurt, say=T, look='#ff9a8a', exits=[(f'opened:{b}', 1, 'torn'), ('hit:any', 2, 'force'), (f'used:{c}', 1, 'slip')]),
        'awe': dict(title='看呆', happened=f'玩家当着你的面用了{C}，玩家自己{trick["does"]}了，你没有变化', feels='看得目瞪口呆，羡慕得不得了，忘了端架子', say=C, look='#fff1b8', exits=[(f'opened:{b}', 1, 'found'), (f'given:{c}', 1, 'swap')]),
        'found': dict(title='打开了', happened=f'玩家用{K}打开了{B}，里面是{W}', feels='又惊又喜，心都提到了嗓子眼，生怕玩家不肯给', say=W, look='#ffe08a', shine='stars', exits=[(f'given:{w}', 1, 'friend'), ('hit:any', 2, 'force'), (f'used:{c}', 1, 'slip')]),
        'torn': dict(title='矛盾', happened=f'玩家先前惹恼了你，现在又用{K}打开了{B}，拿出了{W}', feels=f'还在生气，可是眼睛离不开{W}，嘴上不肯认输', say=W, look='#ffd0a0', exits=[(f'given:{w}', 1, 'peace'), ('hit:any', 2, 'force')]),
        'friend': dict(title='心愿成真', happened=f'玩家把{W}交到了你手里', feels='感动得说不出话，把玩家当成最好的朋友', say=W, look='#fff3c4', shine='stars', act='gifts'),
        'peace': dict(title='不打不相识', happened=f'玩家惹恼过你，最后还是把{W}送给了你', feels='不好意思，嘴硬心软，跟玩家和好了', say=W, look='#ffe6c9', shine='fireflies'),
        'force': dict(title='认输', happened=f'玩家一次又一次地对付你，你再也撑不住了', feels='彻底服了，累坏了，又好气又好笑地认输', say='认输', look='#c9d6ff', act='shrink'),
        'slip': dict(title='溜之大吉', happened=f'玩家自己用了{C}，玩家{trick["does"]}了，从你眼皮底下溜走，你没有变化', feels='扑了个空，愣在原地，又佩服又懊恼', say=C, look='#d8c9ff', shine='dust'),
        'swap': dict(title='意外的交换', happened=f'玩家把{C}送给了你，你忽然觉得它比{W}还有意思', feels='乐开了花，早把原来的心愿忘到脑后', say=C, look='#c9ffd8', shine='bubbles')}
    # Not every story has every side way: one or two of the four are left out, but never the last way to be clever or to be forceful.
    if dice.random() < .5: beats['cross']['exits'] = [e for e in beats['cross']['exits'] if e[2] != 'slip']
    else: beats['found']['exits'] = [e for e in beats['found']['exits'] if e[2] != 'slip']
    if dice.random() < .35: beats['meet']['exits'] = [e for e in beats['meet']['exits'] if e[2] != 'awe']
    return beats


def plot_guard(names, idea, dice):
    """Thieves come twice. They can be driven off, or given what they really want."""
    R, H, B, T = names['wish'][1], names['thief'][1], names['bait'][1], names['tool'][1]; w, b, t = names['wish'][0], names['bait'][0], names['tool'][0]; wave = lambda s, e, m, v: {'kind': 'guard', 'target': w, 'seconds': s, 'every': e, 'most': m, 'speed': v, 'first': 1.5}
    todo = f'守住{R}，用{T}赶走{H}，用手拍也行。把{B}扔给它们也许有用'
    beats = {
        'meet': dict(title='求助', happened='玩家刚刚走进来，第一次见到你', feels=f'急得团团转，紧紧守着{R}，知道{H}马上就要来', say=R, todo=f'拿起{T}，准备守住{R}', exits=[(f'had:{t}', 1, 'wave'), (f'had:{b}', 1, 'hint')]),
        'hint': dict(title='发现', happened=f'玩家拿起了{B}', feels=f'忽然想起来，{H}一看见{B}就走不动路，{idea["bait"].get("why") or "它们就爱这个"}', say=B, todo=f'再拿起{T}，准备守住{R}', exits=[(f'had:{t}', 1, 'wave')]),
        'wave': dict(title='它们来了', happened=f'{H}真的飞来了，正朝{R}扑过去', feels='又慌又急，大喊着让玩家快拦住它们', say=H, look='#ffc9a8', task=wave(26, 6, 2, .34), todo=todo, exits=[('task:held', 1, 'breath'), ('task:fell', 1, 'grief'), ('fed:foe', 1, 'friends')]),
        'breath': dict(title='喘口气', happened=f'玩家把第一批{H}都赶跑了', feels='松了一大口气，对玩家佩服得很，可是远处又有声音', say=H, look='#fff1b8', task={'kind': 'rest', 'seconds': 11}, todo='歇一下，它们还会回来', exits=[('task:rest', 1, 'storm')]),
        'grief': dict(title='不甘心', happened=f'{H}抢走了一些{R}', feels='又心疼又不服气，擦擦眼泪还要再守一次', say=R, look='#c9d6ff', task={'kind': 'rest', 'seconds': 11}, todo='歇一下，它们还会回来', exits=[('task:rest', 1, 'storm')]),
        'storm': dict(title='全来了', happened=f'一大群{H}一起回来了，比刚才多得多', feels='吓得躲到玩家身后，又忍不住给玩家加油', say=H, look='#ff9a8a', task=wave(30, 4, 3, .42), todo=todo, exits=[('task:held', 1, 'won'), ('task:fell', 1, 'lost'), ('fed:foe', 1, 'friends')]),
        'won': dict(title='守住了', happened=f'玩家守住了{R}，{H}全都逃走了', feels='高兴得又蹦又跳，把玩家当成大英雄', say=R, look='#fff3c4', shine='stars', act='gifts'),
        'lost': dict(title='搬空了', happened=f'{H}把{R}搬走了', feels='愣了半天，忽然觉得好笑，拍拍玩家说没关系', say=R, look='#d8c9ff', shine='dust'),
        'friends': dict(title='原来如此', happened=f'玩家把{B}分给了{H}，它们围着{B}高兴极了，再也不抢了', feels='恍然大悟，原来它们只是想要这个，跟它们成了朋友', say=B, look='#c9ffd8', shine='bubbles')}
    if dice.random() < .4: beats['meet']['exits'] = beats['meet']['exits'][:1]
    return beats


def plot_escort(names, idea, dice):
    """The character walks after the player to a locked gate. Pests make it lose its nerve, a treat gives it back, and it may change its mind at the end."""
    G, K, H, B, T = (names[x][1] for x in ('goal', 'key', 'thief', 'treat', 'tool')); g, b, t = names['goal'][0], names['treat'][0], names['tool'][0]; way = lambda e, m, v: {'kind': 'escort', 'every': e, 'most': m, 'speed': v, 'first': 1.5, 'pace': .36}; todo = f'走在前面，把它带到{G}那里。别走太快，用{T}赶走{H}，用手拍也行'
    return {
        'meet': dict(title='上路之前', happened='玩家刚刚走进来，第一次见到你', feels=f'很想去{G}那里，可是一个人不敢走，怕半路上的{H}', say=G, todo=f'拿起{T}，准备出发', exits=[(f'had:{t}', 1, 'walk')] + ([(f'had:{b}', 1, 'sniff')] if dice.random() < .6 else [])),
        'sniff': dict(title='好香', happened=f'玩家拿起了{B}', feels=f'眼睛一下子亮了，盯着{B}，说自己一紧张就靠它壮胆', say=B, todo=f'再拿起{T}，准备出发', exits=[(f'had:{t}', 1, 'walk')]),
        'walk': dict(title='出发', happened=f'玩家拿起了{T}，愿意陪你一起走', feels='又兴奋又害怕，紧紧跟在玩家后面，一路小声念叨', say=H, task=way(3.4, 1, .55), todo=todo, exits=[('task:held', 1, 'gate'), ('task:fell', 1, 'scared')]),
        'scared': dict(title='不走了', happened=f'{H}围着你闹，把你吓坏了，你蹲在地上不肯走', feels='腿都软了，快要哭出来，只想要一点安慰', say=H, look='#c9d6ff', exits=[(f'given:{b}', 1, 'brave')]),
        'brave': dict(title='再试一次', happened=f'玩家把{B}给了你', feels='肚子暖了，胆子也回来了，挺起胸膛要再走一次', say=B, look='#fff1b8', task=way(4.2, 2, .5), todo=todo, exits=[('task:held', 1, 'door'), ('task:fell', 1, 'home')]),
        'gate': dict(title='到了', happened=f'玩家一路护着你，你们走到了{G}跟前，它锁着', feels=f'激动得说不出话，可是又舍不得玩家', say=G, look='#ffe08a', shine='stars', exits=[(f'opened:{g}', 1, 'through'), (f'given:{b}', 1, 'stay')]),
        'door': dict(title='终于到了', happened=f'你们第二次出发，终于走到了{G}跟前，它锁着', feels='累坏了，可是眼睛闪闪发亮，催着玩家快开', say=G, look='#ffe08a', shine='stars', exits=[(f'opened:{g}', 1, 'through')]),
        'through': dict(title='再见', happened=f'玩家用{K}打开了{G}，后面就是你一直想去的地方', feels='高兴得直转圈，走之前回头跟玩家道别', say=G, look='#fff3c4', shine='stars', act='gifts'),
        'stay': dict(title='不走了', happened=f'到了门口，玩家却把{B}送给了你', feels='忽然不想走了，觉得有玩家在的地方才是最好的地方', say=B, look='#c9ffd8', shine='bubbles'),
        'home': dict(title='就在这儿', happened=f'路上又被{H}闹得走不动了', feels='一屁股坐下，决定不走了，就在玩家的房间里安家', say='安家', look='#ffe6c9', shine='fireflies')}


def plot_riddle(names, idea, dice, extra):
    """Two clues lie about, a third slips out when the character is taken by surprise. Two wrong places and the game is up."""
    W, P, N, T, C = (names[x][1] for x in ('wish', 'place', 'note', 'tool', 'trick')); w, c = names['wish'][0], names['trick'][0]; tool = idea['tool']; find = {'kind': 'find'}; todo = f'读一读{N}上的线索，想清楚{W}在哪个{P}里，再打开它'; open_ = [('task:right', 1, 'found'), ('task:wrong', 1, 'oops')]
    return {
        'meet': dict(title='忘了', happened='玩家刚刚走进来，第一次见到你', feels=f'急得抓耳挠腮，把{W}藏进了三个{P}中的一个，却忘了是哪个', say=W, task=find, todo=todo, exits=[('task:clue', 1, 'warm'), ('hit:any', 1, 'blurt')] + open_),
        'warm': dict(title='有线索了', happened=f'玩家读到了一张{N}上的线索', feels='又惊又喜，那是自己以前写的，可还是想不起来，催玩家再找找', say=N, look='#fff1b8', task=find, todo=todo, exits=[('hit:any', 1, 'blurt')] + open_),
        'blurt': dict(title='说漏嘴', happened=f'玩家冷不防对你用了{T}，你{tool["does"]}了，一慌就想起来一点', feels=FEELS[tool['does']] + '，脱口说出一句真话', say=extra, look='#ff9a8a', task=find, todo=todo, exits=open_),
        'oops': dict(title='空的', happened=f'玩家打开了一个{P}，里面什么也没有', feels=f'失望地叹气，又给玩家打气，说只能再错这一次了', say=P, look='#c9d6ff', task=find, todo=todo, exits=[('task:right', 1, 'found'), ('task:wrong', 1, 'giveup')]),
        'found': dict(title='找到了', happened=f'玩家打开了对的{P}，{W}就在里面', feels='高兴得跳起来，伸手想拿，又怕玩家不给', say=W, look='#ffe08a', shine='stars', exits=[(f'given:{w}', 1, 'thanks'), (f'used:{c}', 1, 'slip')]),
        'thanks': dict(title='物归原主', happened=f'玩家把{W}还给了你', feels='感激极了，保证以后再也不乱藏东西', say=W, look='#fff3c4', shine='stars', act='gifts'),
        'slip': dict(title='溜之大吉', happened=f'玩家自己用了{C}，玩家{idea["trick"]["does"]}了，带着{W}溜走，你没有变化', feels='又好气又好笑，佩服玩家比自己还会藏', say=C, look='#d8c9ff', shine='dust'),
        'giveup': dict(title='猜错了', happened=f'玩家打开了两个{P}都是空的，剩下的那个不用猜了', feels='笑得直不起腰，说自己终于也想起来了，跟玩家一起坐下来歇着', say=P, look='#ffe6c9', shine='fireflies')}


ENDINGS = ('friend', 'peace', 'force', 'slip', 'swap', 'won', 'lost', 'friends', 'through', 'stay', 'home', 'thanks', 'giveup')


# ---------- going through the whole story ----------
def walk(beats, start_has, locks):
    """Follows every way through the story with what the player has at each point. beats: id -> {exits}. locks: box -> (key, what is inside).
    Returns {reached, ends, stuck, taken}: stuck are the beats from which, on some way there, no exit can be taken."""
    seen, todo, reached, ends, stuck, taken = set(), [('meet', frozenset(start_has), frozenset())], set(), set(), set(), set()
    while todo:
        at, has, opened = todo.pop()
        if (at, has, opened) in seen: continue
        seen.add((at, has, opened)); reached.add(at); exits = beats[at].get('exits') or []
        if not exits: ends.add(at); continue
        out = 0
        for n, (left, _, to) in enumerate(exits):
            what, _, i = left.partition(':'); h, o = has, opened
            if what in ('given', 'used', 'had') and i not in has: continue
            if what == 'fed':
                if not beats['_bait'] & has: continue
                h = has - beats['_bait']
            if left == 'task:right' and '_wish' in beats: h = has | beats['_wish']
            if what == 'hit' and not any(x in has for x in beats['_tools']): continue
            if what == 'opened':
                # What was opened earlier is open: the story then goes on as soon as it gets to this beat.
                if i not in opened:
                    if locks[i][0] not in has: continue
                    o, h = opened | {i}, has | {locks[i][1]}
            if what == 'given': h = has - {i}
            out += 1; taken.add((at, n)); todo.append((to, frozenset(h), frozenset(o)))
        # The player may open the box at any time, also when no beat asks for it.
        for box, (key, inside) in locks.items():
            if box not in opened and key in has: todo.append((at, has | {inside}, opened | {box}))
        if not out: stuck.add(at)
    return {'reached': reached, 'ends': ends, 'stuck': stuck, 'taken': taken}


def says(left, times, names, speaker):
    """What an exit asks of the player, in Chinese. "" for what happens by itself."""
    zh = {i: z for i, z in names.values()}; what, _, i = left.partition(':'); key = names.get('key', ('', ''))[1]; tool = names.get('tool', ('', ''))[1]
    return {'opened': f"用{key}打开{zh.get(i, '')}", 'given': f"把{zh.get(i, '')}交给{speaker}", 'hit': f"用{tool}对付{speaker}", 'used': f"自己用一次{zh.get(i, '')}", 'had': f"拿起{zh.get(i, '')}"}.get(what, '') + (f' {times} 次' if times > 1 else '')


class Refused(Exception): pass


def lines(idea, speaker, premise, beats, names):
    """What the character says on each beat."""
    spare = {}; ask = {i: {'happened': b['happened'], 'feels': b['feels'], 'next': (b.get('todo') and [b['todo']] or [x for x in (says(l, 1, names, '你') for l, _, _ in b['exits']) if x]) if b.get('exits') else '故事到这里结束', 'say': b['say']} for i, b in beats.items() if i[0] != '_'}
    shape = lambda ids: {'type': 'object', 'properties': {i: {'type': 'string', 'minLength': 10, 'maxLength': 60} for i in ids}, 'required': list(ids)}; out = {}; left = list(ask)
    for turn in range(3):
        got = rules.ask(LINES, {'PREMISE': premise, 'SPEAKER': {'name': speaker, 'temper': clean(idea['speaker'].get('temper'), 30), 'wants': names['wish' if 'wish' in names else 'goal'][1], 'because': clean(idea['wish' if 'wish' in idea else 'goal'].get('why'), 40)}, 'BEATS': {i: ask[i] for i in left}, **({'ALREADY_WRITTEN': out} if out else {})}, shape(left), 1200, temperature=0.7 + .1 * turn, seed=random.randrange(10 ** 6))
        for i in left:
            t = re.sub(r'[（(][^）)]*[）)]', '', clean(got.get(i), 60)); t = re.sub(r'\s+', '', t)
            if len(t) >= 8 and not re.search(r'[A-Za-z]', t) and beats[i]['say'] in t and t not in out.values() and not any(t[:6] == o[:6] for o in out.values()):
                if t.startswith(beats[i]['say']) and turn < 1: spare[i] = t                  # good, but all of them would begin with the name of a thing
                else: out[i] = t
        left = [i for i in ask if i not in out]
        if not left: break
    out |= {i: spare[i] for i in left if i in spare}; left = [i for i in left if i not in out]
    # A plain line that is true is better than none.
    n = lambda r: names.get(r, ('', '那个东西'))[1]; W, C, T, H, B, G, P, N = (n(r) for r in ('wish', 'trick', 'tool', 'thief', 'bait', 'goal', 'place', 'note')); B = n('treat') if 'treat' in names else B; x = beats
    plain = {'meet': f'你来得正好，我正为{W if "wish" in names else G}发愁呢。', 'cross': f'哎呀！快把{T}拿开！', 'awe': f'等等，你那个{C}是从哪儿来的？', 'found': f'是{W}！它真的在里面！', 'torn': f'哼，我还在生气……不过，那是{W}吗？', 'friend': f'真的给我？{W}我会好好收着的，谢谢你。', 'peace': f'你还肯把{W}给我？那刚才的事就算了。',
             'force': '好了好了，我认输，你别再来了。', 'slip': f'咦，人呢？又是那个{C}！', 'swap': f'这个{C}比{W}好玩多了，归我啦。', 'hint': f'{B}！它们一看见这个就走不动路。', 'wave': f'来了来了！{H}飞过来了，快拦住它们！', 'breath': f'呼，总算赶跑了。可我好像又听见{H}的声音了。', 'grief': f'我的{W}……没关系，剩下的一定要守住！', 'storm': f'天哪，这么多{H}！你在前面，我给你加油！',
             'won': f'守住了！{W}一点都没少，你真厉害！', 'lost': f'{W}被搬空了……哈哈，算了，人没事就好。', 'friends': f'原来它们只是想要{B}啊，早说嘛！', 'sniff': f'是{B}的味道！我一紧张就想吃它。', 'walk': f'那就走吧，你可别走太快，我怕{H}。', 'scared': f'我不走了！到处都是{H}，我腿都软了。', 'brave': f'嗯，吃了{B}好多了。走，再试一次！', 'gate': f'真的到了，{G}！可是……我有点舍不得你。', 'door': f'{G}！这次真的到了，快打开看看！',
             'through': f'{G}开了！谢谢你一路陪着我，再见啦！', 'stay': f'有你和{B}，我哪儿也不想去了。', 'home': '走不动了，我决定就在你这儿安家。', 'warm': f'这张{N}是我写的！可我还是想不起来。', 'blurt': f'哎呀别闹！{x.get("blurt", {}).get("say", "")}！啊，我说漏嘴了。', 'oops': f'唉，这个{P}是空的。只能再错一次了哦。', 'thanks': f'{W}回来了！我再也不乱藏东西了。', 'giveup': f'两个{P}都是空的，哈哈，我也想起来在哪儿了！'}
    out |= {i: plain[i] for i in left}
    return out, left


PAINT = {'box': '#c98b4a', 'key': '#ffd166', 'tool': '#7dc8e8', 'trick': '#b6e38a', 'wish': '#ff9fd0', 'bait': '#ffb26b', 'treat': '#ffb26b', 'goal': '#b98a5a', 'note': '#fff3d0', 'place': '#c98b4a'}


# The figure that stands for the character until its picture is there: by its Chinese name, else by what comes first in its description.
FIGURES = {'who_bear': (r'熊|鼠|猴|考拉', r'bear|panda|hamster|mouse|koala|monkey|hedgehog'), 'who_cat': (r'猫|狐|狗|狼|虎|狮|豹', r'cat|fox|dog|wolf|tiger|lion|kitten|puppy|raccoon'), 'who_rabbit': (r'兔', r'rabbit|bunny|hare'), 'who_bird': (r'企鹅|鸟|鸡|鸭|鹅|鹰|鹦鹉', r'penguin|bird|owl|duck|chick|parrot|goose|crow'),
           'who_wizard': (r'巫|魔女|魔法师|仙|精灵', r'witch|wizard|magician|fairy|elf|sorcerer|gnome'), 'who_captain': (r'海盗|船长|水手', r'pirate|captain|sailor'), 'who_crown': (r'国王|女王|王子|公主|皇', r'king|queen|prince|princess|crown'), 'who_robot': (r'机器|宇航|外星', r'robot|android|astronaut|alien'),
           'who_dragon': (r'龙|怪兽|鳄', r'dragon|dinosaur|lizard|crocodile|monster|turtle'), 'who_snow': (r'雪人|雪宝', r'snowman'), 'who_cap': (r'侦探|探长|警|邮差', r'detective|inspector|policeman|postman'), 'ghost': (r'幽灵|鬼|云', r'ghost|spirit|cloud|jellyfish')}


def figure(name, look, title=''):
    """The name decides, then what the figure is called in its description, then what it wears, then the title: 魔女的遗忘 is told by a witch."""
    for f, (zh, _) in FIGURES.items():
        if re.search(zh, name): return f
    def first(text, some): return min(((m.start(), f) for f in some if (m := re.search(rf'\b(?:{FIGURES[f][1]})', text))), default=(0, ''))[1]
    look = look.lower(); worn = ('who_wizard', 'who_captain', 'who_crown', 'who_cap'); found = first(re.split(r',|\b(?:with|wearing|holding|carrying|in|on)\b', look)[0], FIGURES) or first(look, worn)
    return found or next((f for f in worn if re.match(rf'(?:.{{0,2}})(?:{FIGURES[f][0]})的', title)), 'who_person')


def kind_for(ask, dice, lately=()):
    """Which kind of story: what the sentence asks for, else one that has not been told lately."""
    for k, words in ASKED.items():
        if words.search(ask): return k
    return dice.choice([k for k in KINDS if k not in lately] or list(KINDS))


def make(ask, manifest, lib, tell=lambda state, say='': None, dice=None, kind='', lately=()):
    """The whole world, or Refused. tell(state, say) reports progress. Pictures and models are not ordered here."""
    ask = clean(ask, 160); dice = dice or random.Random(); times = {}; t0 = time.perf_counter(); tell('idea', '好，我来编一个，大概要半分钟。'); kind = kind or kind_for(ask, dice, lately); need = KINDS[kind]
    me, others = ({e['id'] for e in x} for x in powers.parts(manifest)); zh = {m: (NAMES.get(m) or [m])[0] for m in lib}
    if not others & set(ON_CHARACTER.values()): raise Refused('这个游戏没有开放能用在角色身上的效果')
    # What the useful things do is drawn by lot, so that every story has other means. The language model only finds the thing that fits.
    for turn in range(3):
        does, how, other = dice.choice([k for k, e in ON_CHARACTER.items() if e in others]), dice.choice(list(WAYS)), dice.choice([k for k, (e, _) in FOR_PLAYER.items() if e in me] or ['发出亮光'])
        if kind in ('guard', 'escort'): how, does = dice.choice(['发射', '放出光线', '吹响或敲响']), '转圈' if does == '变大' else does          # thieves fly: something that has to touch them is no help, nor are bigger thieves
        idea = rules.ask(idea_text(kind), {'ASK': ask, 'TOOL_DOES': does, 'TOOL_HOW': how, **({'TRICK_DOES': other} if 'trick' in need else {}), 'PARTICLES': PARTICLES, 'FLOORS': FLOORS, 'SHAPES': SHAPES, 'MODELS': zh}, idea_form(kind), 1300, temperature=0.8, seed=dice.randrange(10 ** 6))
        if clean(idea.get('refuse'), 30): raise Refused(clean(idea['refuse'], 30))
        idea['tool'] |= {'does': does, 'how': how}
        if 'trick' in need: idea['trick'] |= {'does': other}
        names = {r: ('thief' if r == 'thief' else re.sub(r'[^a-z_]', '', idea[r]['id'])[:24], re.sub(r'[^\u4e00-\u9fff]', '', idea[r]['zh'])[:6]) for r in need}
        if len({i for i, _ in names.values()}) == len(need) and len({z for _, z in names.values()}) == len(need) and all(i and z for i, z in names.values()): break
    else: raise Refused('没想好，再说一次试试')
    if kind == 'guard' and (names['wish'][1] not in idea['premise'] or names['bait'][1] in idea['premise']): idea['premise'] = f"{re.sub(r'[^一-鿿]', '', idea['speaker']['name'])[:6]}最宝贝的就是{names['wish'][1]}，可是{names['thief'][1]}总想来偷"      # the story must be about the thing that is kept
    speaker = re.sub(r'[^\u4e00-\u9fff]', '', idea['speaker']['name'])[:6] or '守门人'; title, premise = clean(idea['title'], 10) or '小世界', clean(idea['premise'], 90); times['idea'] = round(time.perf_counter() - t0, 1); tell('lines', f"这个故事叫{title}。{premise.rstrip('。！')}。马上就好。")
    # ---------- the things ----------
    things, right, find = [], '', None; shape = lambda r: idea[r].get('shape') if idea[r].get('shape') in SHAPES else 'ball'
    def thing(role, i, z, tells='', made=(), key='', inside='', hidden=False, color=''):
        things.append({'role': role, 'hidden': hidden, 'look': english(idea[role]['look']), 'job': '', 'shape': shape(role), 'color': color or PAINT[role], 'card': powers.dress({'id': i, 'zh': z, 'model': i if i in lib else '', 'powers': list(made), 'missing': '', 'tells': tells, 'lock': {'key': key, 'inside': {'model': '', 'card': inside, 'count': 1}}})})
    for r in need:
        if r == 'thief': continue
        i, z = names[r]; key = names.get('key', ('', ''))
        if r == 'tool': card = tool_card(idea['tool'], manifest); thing(r, i, z, powers.tells(card, manifest), card)
        elif r == 'trick': card = trick_card(idea['trick']); thing(r, i, z, powers.tells(card, manifest), card)
        elif r in ('box', 'goal'): thing(r, i, z, f'锁着，要用{key[1]}打开', key=key[0], inside=names['wish'][0] if r == 'box' else '')
        elif r == 'key': thing(r, i, z, f"能打开{names['box' if 'box' in names else 'goal'][1]}")
        elif r == 'bait': thing(r, i, z, f"{names['thief'][1]}最想要的东西，扔给它们试试")
        elif r == 'treat': thing(r, i, z, f'{speaker}最喜欢的东西，可以交给{speaker}')
        elif r == 'wish': thing(r, i, z, f'{speaker}的宝贝' if kind == 'guard' else f'{speaker}最想要的东西', hidden=kind in ('wish', 'riddle'))
        elif r == 'place':
            n, colours, clues, extra = riddle(dice, names['wish'][1], z); right = f'place_{n + 1}'
            for k, c in enumerate(colours): thing(r, f'place_{k + 1}', f'{c}的{z}', '打开看看里面有没有', inside=names['wish'][0] if k == n else '', color=COLOURS[c])
        elif r == 'note':
            for k in (1, 2): thing(r, f'note_{k}', z, '拿起来读一读')
    # ---------- the plot ----------
    if kind == 'riddle': find = {'kind': 'find', 'places': ['place_1', 'place_2', 'place_3'], 'right': right, 'clues': [{'id': f'note_{k + 1}', 'text': c + '。'} for k, c in enumerate(clues)]}
    beats = plot_wish(names, idea['tool'], idea['trick'], dice) if kind == 'wish' else plot_guard(names, idea, dice) if kind == 'guard' else plot_escort(names, idea, dice) if kind == 'escort' else plot_riddle(names, idea, dice, extra)
    beats |= {'_tools': {names['tool'][0]}, '_bait': {names['bait'][0]} if 'bait' in names else set(), '_wish': {names['wish'][0]} if kind == 'riddle' else set()}
    locks = {t['card']['id']: (t['card']['lock']['key'], t['card']['lock']['inside']['card']) for t in things if t['card']['lock']['key']}; went = walk(beats, {t['card']['id'] for t in things if not t['hidden'] and t['role'] not in ('box', 'goal', 'place', 'note')}, locks)
    assert not went['stuck'] and len(went['ends']) >= 3, (kind, went)            # by construction; the assertion guards later changes of the plots
    beats = {i: b for i, b in beats.items() if i in went['reached']}; said, plain = lines(idea, speaker, premise, beats, names); times['lines'] = round(time.perf_counter() - t0 - times['idea'], 1)
    look = idea['look']; hexes = lambda v, d: v if re.fullmatch('#[0-9a-fA-F]{6}', str(v or '')) else d; actions = lambda b: ([{'op': 'look', 'color': b['look'], 'text': b.get('shine', '')}] if b.get('look') else []) + ([{'op': 'spawn', 'model': 'star' if 'star' in lib else next(iter(lib), ''), 'count': 3, 'at': 'front'}] if b.get('act') == 'gifts' else [{'op': 'effect', 'effect': 'grow', 'target': 'dummy_1', 'amount': .5, 'seconds': 20}] if b.get('act') == 'shrink' and 'grow' in others else [])
    # A rule that works on the character is as good as a thing that does: 每次我拍手就冻住他 also makes it cross.
    onward = lambda b: [n for l, times_, to in b.get('exits', []) for n in ([{'to': to, 'conditions': [{'left': l, 'cmp': '>=', 'right': times_}]}] + ([{'to': to, 'conditions': [{'left': 'fired:guard_weak', 'cmp': '>=', 'right': times_ + 1}]}] if l == 'hit:any' else []))]
    task = lambda b: find if (b.get('task') or {}).get('kind') == 'find' else {**b['task'], **({'target': names['goal'][0]} if b['task']['kind'] == 'escort' else {})} if b.get('task') else {'kind': ''}
    goal = lambda b: b.get('todo') or '，或者'.join(x for x in (says(l, n, names, speaker) for l, n, _ in b.get('exits', [])) if x)
    story = {'id': 'made', 'title': title, 'premise': premise, 'speaker': 'dummy_1', 'speaker_name': speaker, 'start': 'meet', 'fresh': True,
             'beats': [{'id': i, 'title': ('结局：' if i in ENDINGS else '') + b['title'], 'text': said[i], 'goal': goal(b), 'end': i in ENDINGS, 'task': task(b), 'actions': actions(b), 'next': onward(b)} for i, b in beats.items()]}
    return {'kind': kind, 'title': title, 'premise': premise, 'speaker': {'name': speaker, 'look': english(idea['speaker']['look']), 'temper': re.sub(r'[^\u4e00-\u9fff，、]', '', clean(idea['speaker'].get('temper'), 30)), 'shape': figure(speaker, english(idea['speaker']['look']), title), 'job': '', 'model': ''}, 'thief': {'zh': names['thief'][1], 'look': english(idea['thief']['look']), 'shape': idea['thief'].get('shape') or 'bird', 'job': '', 'model': ''} if 'thief' in need else {'zh': ''},
            'look': {'sky': hexes(look.get('sky'), '#8fb8de'), 'light': hexes(look.get('light'), '#ffffff'), 'particles': look.get('particles') if look.get('particles') in PARTICLES else 'none', 'floor': look.get('floor') if look.get('floor') in FLOORS else 'none', 'window': english(look.get('window')), 'job': '', 'picture': ''},
            'things': things, 'story': story, 'plain': plain, 'times': times}


def wanted(text, inside=False):
    """'make' when the sentence asks for a story, 'leave' when it ends one, else ''. inside: the player is in a story, so a task is part of it."""
    t = re.sub(r'[\s，。！？、,.!?~]+', '', text or ''); t = re.sub(r'^把(?=.{1,8}(?:守住|守护|保护好))', '帮', t); parts = [re.sub(r'[\s、~]+', '', p) for p in re.split(r'[，。！？,.!?]', text or '') if p.strip()]
    if not inside and len(parts) > 1 and not NOT_NOW.search(t) and any(re.search(r'(?:想|要|来|玩|讲|听|给).{0,6}(?:故事|剧情|冒险)', p) for p in parts) and not re.search(r'呢|怎么|开始了|没有', t): return 'make'
    return 'leave' if LEAVE.search(t) else 'make' if not NOT_NOW.search(t) and (ASKS.search(t) or not inside and TASKS.search(t) and not OWN.search(re.sub('^沐沐', '', t))) else ''


def order(world, forge):
    """Has the pictures and models made that the library does not have, the most visible first: the view, the character, then the things."""
    if not forge or not forge.ready: return
    j = forge.order(world['title'], world['look']['window'], 'view', 'scene'); world['look']['job'] = j['id'] if j else ''
    j = forge.order(world['speaker']['name'], world['speaker']['look'], 'character'); world['speaker']['job'] = j['id'] if j else ''
    if world['thief']['zh']: j = forge.order(world['thief']['zh'], world['thief']['look'], 'thief'); world['thief']['job'] = j['id'] if j else ''
    done = {}
    for r in ('wish', 'tool', 'goal', 'box', 'place', 'bait', 'treat', 'trick', 'key', 'note'):
        for t in world['things']:
            if t['role'] != r or t['card']['model']: continue
            if t['look'] not in done: j = forge.order(t['card']['zh'].split('的')[-1], t['look'], re.sub(r'_[0-9]$', '', t['card']['id'])); done[t['look']] = j['id'] if j else ''       # three flowerpots are one picture
            t['job'] = done[t['look']]


# ---------- stories that have been played ----------
AGAIN = re.compile(r'(?:再|重新|重)(?:玩|来|讲|演|看|开始|进)(?:一?[次遍回]|(?=[^个段]))|重玩|重来|重新开始$|从头(?:再?来|再?玩|开始)|(?:上一?次|上一?个|刚才|之前|以前|昨天|玩过)的?.{0,12}(?:故事|剧情|冒险|世界)')
FILLER = re.compile(r'我|还|也|再|重新|重玩|重来|从头|继续|玩过|玩|来|讲|演|看|开始|进入|进|回到|打开|我想|想要|我要|想|要|给我|帮我|一次|一遍|一回|次|遍|回|上一个|上一|上|刚才|之前|以前|昨天|那个|这个|那段|这段|那|这|的|个|故事|剧情|冒险|世界|关于|有关|吧|了|吗|呢|啊|好|沐沐')


def again(text, told, inside):
    """Which finished story the sentence asks for: its id, 'now' for the one being played, '' for none of them, None when it asks for no such thing.
    told: the finished stories, the last one played first. inside: the player is in a story."""
    t = re.sub(r'[\s，。！？、,.!?~「」《》“”]+', '', text or '')
    if NOT_NOW.search(t): return None
    named = [w for w in told if len(w['title']) >= 3 and w['title'] in t]
    if named and re.search(r'玩|来|讲|演|看|进|回到|打开|开始|继续', t): return named[0]['id']
    if not AGAIN.search(t): return None
    about = FILLER.sub('', t)
    if not about: return 'now' if inside else told[0]['id'] if told and re.search(r'故事|剧情|冒险|世界|玩|讲|演', t) else None if not told else ''
    # 再讲一次海盗的故事: the last one whose sentence, title or premise has these words
    best = max(told, key=lambda w: sum(about[k:k + 2] in w['ask'] + w['title'] + w['premise'] for k in range(len(about) - 1)), default=None)
    return best['id'] if best and len(about) > 1 and all(about[k:k + 2] in best['ask'] + best['title'] + best['premise'] for k in range(len(about) - 1)) else ''


class Kept:
    """Finished stories, one file each in local/worlds. The models and pictures are kept by forge.py; a story only names their jobs."""
    MOST = 60
    def __init__(self, home, forge, has=lambda model: True): self.home = home; self.forge = forge; self.has = has; self.lock = threading.Lock()
    def file(self, i): return self.home / f'{i}.json' if re.fullmatch(r'w[0-9a-f]{8}', str(i or '')) else None
    def read(self, i):
        f = self.file(i)
        try: return json.loads(f.read_text(encoding='utf-8')) if f else None
        except (OSError, ValueError): return None
    def save(self, k):
        self.home.mkdir(parents=True, exist_ok=True); t = self.home / (k['id'] + '.tmp'); t.write_text(json.dumps(k, ensure_ascii=False), encoding='utf-8'); t.replace(self.file(k['id']))
    def told(self):
        """The last one played first."""
        out = [k for f in self.home.glob('w*.json') if (k := self.read(f.stem))] if self.home.is_dir() else []
        return [{x: k[x] for x in ('id', 'title', 'premise', 'kind', 'ask', 'at', 'times')} for k in sorted(out, key=lambda k: -k['at'])]
    def keep(self, i, ask, world):
        """The headset has played it through and goes in."""
        with self.lock:
            self.save({'id': i, 'title': world['title'], 'premise': world['premise'], 'kind': world['kind'], 'ask': clean(ask, 160), 'at': time.time(), 'times': 1, 'world': world})
            for old in self.told()[self.MOST:]: self.file(old['id']).unlink(missing_ok=True)
    def revive(self, i):
        """The story once more, with every model that has been finished since. What failed is ordered again."""
        with self.lock:
            k = self.read(i)
            if not k: return None
            w = k['world']; f = self.forge(); parts = [w['speaker'], *([w['thief']] if w['thief'].get('zh') else []), *w['things']]; redo = {}
            for p in parts:
                if 'card' in p: powers.dress(p['card'])                        # stories from before things had their own way to start
                model = p['card'] if 'card' in p else p
                if model.get('model') or not p.get('job'): continue
                j = jobs(f, p['job'])
                if j and j['state'] == 'done' and j['model'] and self.has(j['model']): model['model'] = j['model']
                elif f and f.ready and (not j or j['state'] == 'failed'):
                    if p['job'] not in redo: new = f.order(p['card']['zh'].split('的')[-1] if 'card' in p else p.get('name') or p['zh'], p['look'], re.sub(r'_[0-9]$', '', p['card']['id']) if 'card' in p else 'character' if 'name' in p else 'thief'); redo[p['job']] = new['id'] if new else p['job']
                    p['job'] = redo[p['job']]
            j = jobs(f, w['look']['job']) if w['look']['job'] else None
            if f and f.ready and w['look']['job'] and (not j or j['state'] == 'failed'): new = f.order(w['title'], w['look']['window'], 'view', 'scene'); w['look']['job'] = new['id'] if new else w['look']['job']
            k['at'] = time.time(); k['times'] += 1; self.save(k); return w


def jobs(forge, i):
    import forge as module
    return forge.view(i) if forge else module.finished(i)


class Worlds:
    """Worlds being made. One at a time; the headset asks how far it is."""
    def __init__(self, lib, order, lately=lambda: ()): self.all = {}; self.lib = lib; self.order = order; self.lately = lately; self.lock = threading.Lock()
    def request(self, ask, manifest):
        with self.lock:
            if any(w['state'] not in ('done', 'refused') for w in self.all.values()): return None
            w = {'id': 'w' + uuid.uuid4().hex[:8], 'state': 'idea', 'say': '', 'world': None, 'ask': ask, 'at': time.time()}; self.all[w['id']] = w
            for old in sorted(self.all.values(), key=lambda x: x['at'])[:-5]: del self.all[old['id']]
        threading.Thread(target=self.run, args=(w, ask, manifest), daemon=True).start(); return w
    def run(self, w, ask, manifest):
        def tell(state, say=''): w['state'] = state; w['say'] = say or w['say']
        try: world = make(ask, manifest, self.lib(), tell, lately=self.lately()); self.order(world); w['world'] = world; w['say'] = f"「{world['title']}」准备好了。"; w['state'] = 'done'
        except Refused as e: w['say'] = '这个故事做不了：' + str(e); w['state'] = 'refused'
        except Exception as e: print('world failed:', type(e).__name__, e, flush=True); w['say'] = '故事没有做出来，再说一次试试。'; w['state'] = 'refused'
    def view(self, i): w = self.all.get(i); return {k: w[k] for k in ('id', 'state', 'say', 'world')} | {'seconds': round(time.time() - w['at'])} if w else None
