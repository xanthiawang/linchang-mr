"""Gives a prop its function: a card built only from the parts that sim/powers.js and Runtime/LinchangPowers.cs can carry out.

The language model reads the player's sentence and the thing's name and picks when the prop works, how it reaches something and what it does there.
The answer is constrained by a JSON Schema made from what the game opened, then checked again. No code is generated. What the player asked for and the
game cannot do comes back in "missing" and is said aloud; it is never replaced by something else without saying so.
A card is ready a few seconds after the sentence, long before the 3D model is, so the placeholder already works.
"""
import colorsys, hashlib, json, re, threading
from pathlib import Path
import rules
from quick import NAMES

VERSION = 12
FILE = Path(__file__).resolve().parents[2] / 'local' / 'prop_cards.json'
LOCK = threading.Lock()
WHEN = {'use': ('shoot', 'beam', 'burst', 'me', 'light'), 'touch': ('touch',), 'land': ('burst',), 'held': ('light', 'burst')}
# What the model does not have to decide: how far, how fast and how often each way of working goes.
WAY = {'shoot': {'range': 6, 'speed': 7, 'radius': 0, 'cooldown': 0.35}, 'beam': {'range': 6, 'speed': 0, 'radius': 0, 'cooldown': 0.5}, 'burst': {'range': 0, 'speed': 0, 'radius': 1.2, 'cooldown': 1.0},
       'touch': {'range': 0, 'speed': 0, 'radius': 0, 'cooldown': 0.8}, 'me': {'range': 0, 'speed': 0, 'radius': 0, 'cooldown': 1.5}, 'light': {'range': 3, 'speed': 0, 'radius': 0, 'cooldown': 1.0}}

SYSTEM = """A player of a family-friendly mixed-reality game has just been given a thing, THING, after saying SENTENCE in Chinese. Decide what the thing does in the hand. Return one JSON object, fields in this order.
"thought": one short Chinese sentence: what such a thing is for, and what SENTENCE says it should do. What SENTENCE says always wins over what is usual.
"promises": what the name or SENTENCE says it does, in two to six Chinese characters: 冻住, 变小, 回血, 照亮, 打电话. "" for an ordinary thing that promises nothing: 椅子, 杯子, 苹果, 石头, 地图. With "" powers is [].
"powers": none, one or two. Use only what is listed. Each has, in this order,
 "what"  what happens, one or two of
   {"op":"effect","effect":id,"amount":n,"seconds":n}   an id from PLAYER_EFFECTS when it happens to the player (how is then "me"), an id from OTHERS_EFFECTS when it happens to characters and game objects. Read each description for amount.
   {"op":"turn","model":name}   把东西变成X, 变成X: the prop it reaches becomes that model from MODELS      {"op":"tint","color":"#rrggbb"}  colours a prop      {"op":"scale","amount":n}  0.5 halves a prop, 2 doubles it      {"op":"remove"}  makes a prop vanish
   {"op":"push","amount":1-5}  {"op":"pull","amount":1-5}  {"op":"lift","amount":1-3}   moves props and objects away, closer or up
   {"op":"spawn","model":name,"count":n}   变出X, 冒出X, 撒出X: new things from MODELS appear there. 变成 is turn, 变出 is spawn
   []  nothing but light: lamps and torches, with how "light"
 "when"  "use"   the player pulls the trigger finger: guns, wands, flutes, remote controls, potions one drinks, shoes one puts on, things one opens or blows
         "touch" it works on what it touches: hammers, swords, brushes, stamps, erasers
         "land"  it was thrown and hits something: bombs, eggs, balls, nets, seeds, fireworks
         "held"  it works all the time while it is held: lamps, torches, magnets, fans
 "how"   with "use": "shoot" a flying shot, "beam" an instant ray, "burst" everything around it at once (a horn, a drum, a flute, a bell, a hat things come out of), "me" the player, "light" it lights up. With "touch": "touch". With "land": "burst". With "held": "burst", or "light" only for lamps.
 "color" "#rrggbb" of the shot, ray, burst or light
"missing": what SENTENCE clearly asks the thing to do and nothing above can do (隐身, 说话, 打电话, 回血), in a few Chinese words, else "". Never put a nearby power in its place without naming what is missing.
Food, coins, plants, stones, furniture and animals usually have no powers: powers is [] unless SENTENCE gives them one. A thing whose name promises a power has it: 冰冻枪 freezes, 磁铁 pulls, 炸弹 bursts when thrown, 手电筒 shines, 变大药水 makes the player bigger.
A thing against someone works on others; a thing one eats, drinks, wears or rides works on "me". 能把人变小的枪 makes others small. 吃了会变小的饼干 makes the player small: "use","me".
Examples, for a game with PLAYER_EFFECTS speed, OTHERS_EFFECTS stop, MODELS rabbit, brick.
一把定身枪 -> {"thought":"枪用来打中别人，让人停住","promises":"定身","powers":[{"what":[{"op":"effect","effect":"stop","amount":1,"seconds":5}],"when":"use","how":"shoot","color":"#66ccff"}],"missing":""}
会变出兔子的帽子 -> {"thought":"用一下帽子就变出兔子","promises":"变出兔子","powers":[{"what":[{"op":"spawn","model":"rabbit","count":1}],"when":"use","how":"burst","color":"#ffd166"}],"missing":""}
一杯喝了跑得快的果汁 -> {"thought":"喝的是玩家自己，让玩家加速","promises":"跑得快","powers":[{"what":[{"op":"effect","effect":"speed","amount":2,"seconds":8}],"when":"use","how":"me","color":"#ff9f43"}],"missing":""}
一盏台灯 -> {"thought":"台灯用来照亮","promises":"照亮","powers":[{"what":[],"when":"held","how":"light","color":"#fff2cc"}],"missing":""}
一块砖头 -> {"thought":"普通的砖头，没有功能","promises":"","powers":[],"missing":""}
一件隐身斗篷 -> {"thought":"要让玩家隐身，但是没有这种效果","promises":"隐身","powers":[],"missing":"隐身"}"""


def parts(manifest):
    pick = lambda key: [{'id': e['id'], 'name': e.get('name', ''), 'description': e.get('description', '')} for e in manifest.get(key, []) if isinstance(e, dict) and re.fullmatch(r'\w{1,24}', str(e.get('id', '')))]
    return pick('effects'), pick('target_effects')


def form(me, others, models):
    colour = {'type': 'string', 'pattern': '^#[0-9a-fA-F]{6}$'}; n = {'type': 'number'}; op = lambda name, **f: {'type': 'object', 'properties': {'op': {'const': name}, **f}, 'required': ['op', *f], 'additionalProperties': False}
    effect = lambda ids: [op('effect', effect={'enum': ids}, amount=n, seconds=n)] if ids else []
    spawn = [op('spawn', model={'enum': models}, count={'type': 'integer'})] if models else []; turn = [op('turn', model={'enum': models})] if models else []
    on = effect([e['id'] for e in others]) + turn + [op('tint', color=colour), op('scale', amount=n), op('remove'), op('push', amount=n), op('pull', amount=n), op('lift', amount=n)] + spawn
    def power(when, how, what, least=1): return {'type': 'object', 'properties': {'what': {'type': 'array', 'minItems': least, 'maxItems': 2, 'items': {'anyOf': what}} if what else {'type': 'array', 'maxItems': 0}, 'when': {'enum': when}, 'how': {'enum': how}, 'color': colour}, 'required': ['what', 'when', 'how', 'color'], 'additionalProperties': False}
    kinds = [power(['use'], ['shoot', 'beam', 'burst'], on), power(['touch'], ['touch'], on), power(['land', 'held'], ['burst'], on), power(['use', 'held'], ['light'], None)]
    if me or spawn: kinds.append(power(['use'], ['me'], effect([e['id'] for e in me]) + spawn))
    return {'type': 'object', 'properties': {'thought': {'type': 'string', 'maxLength': 120}, 'promises': {'type': 'string', 'maxLength': 24}, 'powers': {'type': 'array', 'maxItems': 2, 'items': {'anyOf': kinds}}, 'missing': {'type': 'string', 'maxLength': 30}}, 'required': ['thought', 'promises', 'powers', 'missing']}


def clean_what(w, me, others, models, how, longest=60):
    """One checked part, or None."""
    op = w.get('op'); num = rules.num
    if op == 'effect':
        ids = {e['id'] for e in (me if how == 'me' else others)}
        return {'op': op, 'effect': w['effect'], 'amount': num(w.get('amount'), .05, 20, 1), 'seconds': num(w.get('seconds'), .5, longest, 5)} if w.get('effect') in ids else None
    if op in ('turn', 'spawn'): return ({'op': op, 'model': w['model'], **({'count': int(num(w.get('count'), 1, 5, 1))} if op == 'spawn' else {})}) if w.get('model') in models else None
    if how == 'me': return None
    if op == 'tint': return {'op': op, 'color': w['color']} if re.fullmatch('#[0-9a-fA-F]{6}', str(w.get('color', ''))) else None
    if op == 'scale': return {'op': op, 'amount': num(w.get('amount'), .25, 4, 2)}
    if op in ('push', 'pull', 'lift'): return {'op': op, 'amount': num(w.get('amount'), .5, 5, 2)}
    return {'op': op} if op == 'remove' else None


def clean_power(p, me, others, models, longest=60):
    when, how = p.get('when'), p.get('how')
    if when not in WHEN or how not in WHEN[when]: return None
    what = [c for c in (clean_what(w, me, others, models, how, longest) for w in (p.get('what') or []) if isinstance(w, dict)) if c]
    if how != 'light' and not what: return None
    out = {'when': when, 'how': how, 'color': p['color'].lower() if re.fullmatch('#[0-9a-fA-F]{6}', str(p.get('color', ''))) else '#ffcc33', **WAY[how], 'seconds': 8 if how == 'light' else 3, 'uses': 0, 'what': [] if how == 'light' else what}
    if when == 'held' and how == 'burst': out['cooldown'] = 0.4 if any(w['op'] in ('push', 'pull', 'lift') for w in what) else 2.0
    if when == 'held' and any(w['op'] == 'spawn' for w in what): out['cooldown'] = 6.0
    if when == 'use' and how == 'burst': out['radius'] = 2.5                         # a horn or a drum is heard across the room
    return out


# How a thing is made to work with the hand, by what kind of thing it is. trigger: the index finger pulls. shake: to and fro. swing: one quick stroke. blow and eat:
# to the mouth. head: put on. body: held against the chest. squeeze: open the hand and close it again. Things that touch, are thrown or work all the time need nothing.
START = {'trigger': '扣食指', 'shake': '摇一摇', 'swing': '挥一下', 'blow': '举到嘴边', 'eat': '送到嘴边', 'head': '戴到头上', 'body': '贴到胸前', 'squeeze': '松开再握紧'}
BY_WORD = [('shake', '沙锤|沙槌|骰子|摇铃|风铃|铃|拨浪鼓|雪花球|水晶球|存钱罐|调料|盐|胡椒|万花筒'), ('swing', '魔法棒|仙女棒|魔杖|法杖|权杖|杖|棒|剑|刀|斧|锤|鞭|旗|扇子?|羽毛|刷|画笔|毛笔|笔|扫帚|掸|勺|铲|网|球拍|拍子|鱼竿|钓竿|绳|丝带|鼓|锣|镲|琴弓|花|叶子?|树枝'),
           ('blow', '喇叭|号角|号|笛子?|箫|哨子?|口琴|唢呐|海螺|法螺|蒲公英|泡泡(?:水|棒|瓶)|蜡烛'), ('eat', '药水|药|果汁|饮料|汽水|牛奶|奶茶|咖啡|茶|酒|水|汤|饼干|蛋糕|面包|糖果?|巧克力|果|苹果|香蕉|桃|梨|橘子|葡萄|樱桃|西瓜|蘑菇|包子|饺子|派|冰淇淋|零食|胡萝卜|蜂蜜|汉堡|薯条|披萨|面条?|米饭|饭团?|鸡腿|寿司|火锅|饺|粥|棒冰|雪糕'), ('head', '帽|皇冠|头盔|头巾|发夹|发箍|眼镜|墨镜|面具|耳机|耳环|花环'),
           ('body', '披风|斗篷|衣|裙|袍|外套|毯|鞋|靴|袜|翅膀|背包|围巾|腰带|护甲|盔甲|徽章|项链'), ('squeeze', '书|日记|卷轴|地图|信|伞|盒|宝石|水晶|石头?|戒指|手镯|手环|贝壳|星星|皮球|玩偶|布偶|鸭子'), ('trigger', '枪|炮|弩|弓|发射器|喷壶|喷雾|喷头|吹风机|遥控器?|相机|照相机|手电筒?|电筒|灯|手机|计时器|打火机|电钻|吸尘器|话筒|麦克风')]


# 摇一摇旁边的都会跳舞: the player has said how it is to be started, which counts more than what the thing is called.
SAID_HOW = [('shake', '摇一?[摇晃下]|晃一?[晃下]'), ('swing', '挥一?[挥下]|挥动'), ('blow', '吹一?[吹下口]'), ('trigger', '扣(?:食指|扳机)'), ('squeeze', '捏一?[捏下]|握紧')]
def said_how(text): return next((how for how, words in SAID_HOW if re.search(words, text or '')), '')


def start_of(zh, p):
    """How this power of the thing called zh is started. Only for powers that the player starts."""
    if p.get('when') != 'use': return ''
    best = ('', -1, 0)
    for how, words in BY_WORD:
        for m in re.finditer(words, zh or ''):
            if (m.end(), len(m[0])) > best[1:]: best = (how, m.end(), len(m[0]))
    how = best[0]
    if how == 'eat' and p['how'] != 'me': how = 'swing'                         # a potion that works on others is splashed
    if how in ('head', 'body') and p['how'] in ('shoot', 'beam'): how = 'trigger'
    if how == 'blow' and p['how'] == 'me' and not re.search('喇叭|号|笛|箫|哨|琴|螺', zh or ''): how = 'eat'
    if how == 'blow' and p['how'] == 'light': how = 'trigger'                   # a candle is lit, not blown out
    return how or {'shoot': 'trigger', 'beam': 'swing', 'burst': 'shake', 'me': 'squeeze', 'light': 'trigger'}[p['how']]


EDIBLE = re.compile(next(w for k, w in BY_WORD if k == 'eat'))


def edible(zh): return start_of(zh, {'when': 'use', 'how': 'me'}) == 'eat' and not re.search(r'蜡烛|泡泡|蒲公英', zh or '')


# How large things are, as a part of the usual 30 cm. What fits in a palm should not be as large as a bucket.
SIZES = [(.45, '戒指|钥匙|硬币|金币|糖果?|巧克力|骰子|耳环|徽章|宝石|饼干|哨子?|花生|药丸'), (.6, '杯|奶茶|咖啡|茶|果汁|饮料|可乐|牛奶|汽水|药水|瓶|苹果|香蕉|桃|梨|橘子|蛋|手机|遥控器?|铃铛?|面包|汉堡|冰淇淋|勺|表|笔'), (.85, '枪|喇叭|笛子?|魔法棒|仙女棒|锤|书|帽|灯|手电筒?|相机|球|花|鼓|铲'),
         (1.9, '钢琴|沙发|桌|床|柜|门|自行车|摩托车?|树|大象|恐龙|马|独角兽|雪人|机器人'), (2.6, '汽车|卡车|公交车?|船|飞机|火箭|房子?|城堡|塔')]


def size_of(zh):
    best = (1, -1, 0)
    for size, words in SIZES:
        for m in re.finditer(words, zh or ''):
            if (m.end(), len(m[0])) > best[1:]: best = (size, m.end(), len(m[0]))
    return best[0] if best[1] == len(zh or '') else 1


def dress(card):
    """Fills in how each power is started and puts that into the sentence that explains the thing. For new cards and for those of stories made earlier."""
    said = card.get('tells', '').split('；')
    for n, p in enumerate(card.get('powers') or []):
        p['start'] = p.get('when') == 'use' and card.get('by') or start_of(card.get('zh'), p)
        if p['start'] and len(said) == len(card['powers']):
            for words in START.values():
                if said[n].startswith(words): said[n] = START[p['start']] + said[n][len(words):]; break
    card['tells'] = '；'.join(said); card['edible'] = edible(card.get('zh')); return card


def shade(c):
    """The everyday name of a colour."""
    h, light, s = colorsys.rgb_to_hls(*(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    if light > .92: return '白色'
    if light < .1: return '黑色'
    if s < .15: return '灰色'
    return next(n for top, n in ((.04, '红色'), (.11, '橙色'), (.19, '黄色'), (.45, '绿色'), (.7, '蓝色'), (.83, '紫色'), (.95, '粉色'), (1.01, '红色')) if h < top)


def tells(powers, manifest):
    """How the thing is used and what then happens, put together from the checked card, so that what is said is what will happen."""
    names = {e['id']: e['name'] for e in parts(manifest)[0] + parts(manifest)[1]}; zh = lambda m: (NAMES.get(m) or [m])[0]
    def one(w):
        op, big = w['op'], w.get('amount', 1) >= 1
        if op == 'effect': n = names.get(w['effect']) or w['effect']; return ('变大' if big else '变小') if '变大变小' in n else n
        return {'turn': '变成' + zh(w.get('model', '')), 'tint': '变成' + shade(w['color']) if op == 'tint' else '', 'scale': '变大' if big else '变小', 'remove': '消失', 'push': '被推开', 'pull': '被吸过来', 'lift': '浮起来'}[op]
    def line(p):
        make = [w for w in p['what'] if w['op'] == 'spawn']; do = '、'.join(one(w) for w in p['what'] if w['op'] != 'spawn'); out = '，变出 ' + '和 '.join(f"{w['count']} 个{zh(w['model'])}" for w in make) if make else ''
        start = {'use': '扣食指', 'touch': '拿它去碰', 'land': '扔出去', 'held': '拿在手里'}[p['when']]
        if p['how'] == 'light': return start + '就会发光'
        who = {'shoot': '发射，打中的会', 'beam': '放出光线，照到的会', 'burst': '，附近的会' if p['when'] != 'land' else '，落点附近的会', 'touch': '，碰到的会', 'me': '，你会'}[p['how']]
        return start + (who + do if do else '') + out
    return '；'.join(line(p) for p in powers)


def signature(manifest):
    me, others = parts(manifest); return hashlib.sha1(json.dumps([VERSION, me, others], ensure_ascii=False).encode()).hexdigest()[:10]


CHECK = """In a playful game a thing PROMISES something in a few words, and the game built what it DOES. Return one JSON object. "why": one short Chinese sentence. "same": is it the same kind of thing happening to the same one?
true when it is, whether stronger, weaker or shown in the game's own way. More or less, higher or lower, faster or a little faster is the same kind: 冲刺 and 你会跑得更快, 蹦起来 and 你会跳一下, 掀翻 and 附近的会被推开, 催眠 and 打中的会睡着, 定身 and 会冻住, 轰炸 and 会吓跑 or 会被推开, 砸扁 and 会变小.
false when something else happens: 回血 and 你会变小, 隐身 and 会消失, 力气变大 and 你会变大 (strength is not size), 打电话 and 会跳舞, 瞬移 and 你会飘起来. Also false when it happens to the wrong one: 自己喝了犯困 and 照到的会睡着."""


def keeps(promise, powers, manifest):
    """Whether what the card does is what the thing promises. Pushing, pulling, colouring, turning into something and the like say exactly what they do and
    are never chosen for want of something better. An effect of the game is: with no 回血 on the list, the model reaches for 变小. So effects are looked at
    again, unless the words themselves already show that they fit."""
    if any(w['op'] != 'effect' for p in powers for w in p['what']) or not any(p['what'] for p in powers): return True
    does = tells(powers, manifest); about = {e['id']: e['description'] for e in parts(manifest)[0] + parts(manifest)[1]}
    bare = lambda t: set(re.sub(r'[会的你了能让人把东西变成就在里来个得]', '', t))
    if bare(promise) and bare(promise) <= bare(does): return True
    return rules.ask(CHECK, {'PROMISES': promise, 'DOES': does, 'MEANS': [about.get(w['effect'], '') for p in powers for w in p['what']]}, {'type': 'object', 'properties': {'why': {'type': 'string', 'maxLength': 60}, 'same': {'type': 'boolean'}}, 'required': ['why', 'same']}, 90).get('same') is True


ON_SELF = re.compile(r'喝|吃|穿|戴|披|骑|坐上'); FOR_OTHERS = re.compile(r'让人|把人|别人|对方|大家|他们|它们|敌人|喂|给.{1,6}(?:吃|喝|戴|穿)')
OTHERS_DO = re.compile(r'(?:让|把|使)(?:别?人|对方|大家|他|她|它|他们|敌人|假人|小人|角色|怪兽?)|对着?(?:谁|人|他|它|假人)|谁就会|(?:打|照|碰|吹)(?:中|到)的')
COMES_OUT = re.compile(r'变出|冒|撒|掉出|开出|生出|下蛋|孵|长出|喷出|吐出|装着|里面有')


def fits(p, text, promise):
    """Two mistakes that fixed code can see: a thing made to appear that nobody mentioned, and what one eats or wears working on somebody else."""
    said = text + promise
    for w in p['what']:
        if w['op'] in ('spawn', 'turn') and not any(n in said for n in NAMES.get(w['model'], [w['model']])) and not (w['op'] == 'spawn' and COMES_OUT.search(said)): return False
        if w['op'] == 'effect' and p['how'] != 'me' and ON_SELF.search(text) and not FOR_OTHERS.search(text): return False
        if w['op'] == 'effect' and p['how'] == 'me' and OTHERS_DO.search(text): return False
    return True


def load():
    try: return json.loads(FILE.read_text(encoding='utf-8'))
    except (OSError, ValueError): return {}


# A sentence that says what the thing should do gets its own card. 来一把枪 and 给我两把枪 share one.
SAYS = re.compile(r'能|会|可以|用来|让|把|打中|碰到|吃了|喝了|扔|的时候|之后')


# 我有点渴了，给我来杯奶茶: the part that wishes is the second one. A measure word may stand without a number.
WISHES = re.compile(r'(?:想要|要|需要|想|给我|来|变出?|生成|创建|创造|制作|召唤|做|造|弄|搞|整|拿|放|求|有没有)+(?:出)?(?:[一二两三四五六七八九十几]|\d{1,2})?(?:个|把|只|瓶|根|支|顶|双|件|块|面|盏|杯|台|部|辆|条|颗|朵|架|枚|副|本|盒|罐|串|张|座|碗|包|袋|份|些|点)?(?!是|不)')


def noun(text):
    """What the player called a new thing: 来一瓶喝了会飞的药水 -> 药水, 来一个扔出去会变出小鸡的蛋 -> 蛋, 来一把大扇子，能把东西吹走 -> 大扇子."""
    parts = [p for p in re.split(r'[，,。；;！!？?]', re.sub(r'\s', '', text or '')) if p and p not in ('沐沐', '机器人')] or ['']; t = next((p for p in parts if WISHES.search(p)), parts[0])
    t = re.sub(r'(?:可以吗|好吗|行吗|好不好|行不行|吗|吧|呢|啊|呀)+$', '', t); m = WISHES.search(t); t = t[m.end():] if m else re.sub(r'^(?:请|麻烦你?|帮我|再|你|我)+', '', t)
    return re.sub(r'[^\u4e00-\u9fff]', '', t.split('的')[-1] or t)[-8:]


# Which simple shape stands in for a new thing until its model is made. The last fitting word counts: 钥匙扣 is no key but 魔法喇叭 is a horn.
LOOKS_LIKE = {'gun': '枪|发射器|炮|弩|喷壶|水枪', 'wand': '魔法棒|法杖|权杖|魔杖|杖|仙女棒|棒', 'bottle': '药水|瓶|果汁|饮料|汽水|墨水|油|香水', 'horn': '喇叭|号角|笛|小号|口琴|哨', 'bell': '铃|钟', 'drum': '鼓', 'hammer': '锤|斧', 'brush': '刷|笔|毛笔|扫帚', 'spoon': '勺|铲', 'lamp': '灯|手电筒?|火把|蜡烛|火炬', 'mirror': '镜|放大镜', 'hat': '帽|皇冠|头盔',
              'cape': '披风|斗篷|衣|裙|毯', 'shoe': '鞋|靴', 'ring': '戒指|手镯|手环|项链|指环', 'book': '书|本子|日记|相册', 'scroll': '地图|藏宝图|图|卷轴|信|纸|海报|画', 'leaf': '叶|羽毛', 'flower': '花', 'fruit': '果|桃|梨|橘子|橙|番茄|樱桃|葡萄', 'cake': '蛋糕|饼干|派|面包|月饼|饼', 'candy': '糖|巧克力', 'egg': '蛋', 'shell': '贝壳|海螺|螺|扇', 'gem': '宝石|水晶|钻石|琥珀|石头?',
              'star': '星星|星', 'cup': '杯|奶茶|咖啡|茶', 'pot': '花盆|盆|罐|壶|锅|桶', 'bird': '鸟|鹦鹉|鸽|乌鸦|猫头鹰', 'bug': '蜜蜂|蝴蝶|虫|蜻蜓', 'ghost': '幽灵|妖精', 'ball': '球|气球', 'key': '钥匙', 'chest': '宝箱|箱', 'box': '盒|包裹|礼物', 'door': '门'}


def shape_of(name):
    """The shape whose word stands nearest to the end of the name, the longest first. '' when nothing fits."""
    name = re.sub(r'(?<=.)[子铛儿]$', '', name or ''); best = ('', -1, 0)                        # 铃铛, 帽子 and 锤子 are 铃, 帽 and 锤
    for shape, words in LOOKS_LIKE.items():
        for m in re.finditer(words, name or ''):
            if (m.end(), len(m[0])) > best[1:]: best = (shape, m.end(), len(m[0]))
    return best[0] if best[1] == len(name or '') else ''


def fixed_card(name, zh, text, manifest, lib):
    """What a thing does, read from the words alone: 会让人跳舞的手枪. A thing that says nothing about itself does what such things did before (web/things.json)."""
    me, others = parts(manifest); said = re.sub(r'\s', '', text or ''); words = lambda key: [(w, e) for e in manifest.get(key, []) if isinstance(e, dict) for w in [e.get('name', ''), *(e.get('words') or [])] if w]
    more = {'冰冻': 'freeze', '冻': 'freeze', '催眠': 'sleep', '睡': 'sleep', '跳舞': 'dance', '晕': 'spin', '吓': 'scare', '缩小': 'grow=0.5', '变小': 'grow=0.5', '放大': 'grow=2', '变大': 'grow=2'}; mine = {'飘': 'float', '飞': 'float', '快': 'fast', '变小': 'size=0.4', '缩小': 'size=0.4', '变大': 'size=2', '巨人': 'size=2', '跳得高': 'jump=3', '跳': 'jump=2'}
    eaten = start_of(zh, {'when': 'use', 'how': 'me'}) in ('eat', 'head', 'body'); on_me = eaten and not FOR_OTHERS.search(said); found = None
    for w, e in (mine if on_me else more).items():
        i, _, v = e.partition('=')
        if w in said and any(x['id'] == i for x in (me if on_me else others)): found = (i, float(v or 1)); break
    if not found: return None
    start = said_how(said) or start_of(zh, {'when': 'use', 'how': 'me' if on_me else 'shoot'}); how = 'me' if on_me else {'trigger': 'shoot', 'swing': 'beam', 'shake': 'burst', 'blow': 'burst'}.get(start, 'shoot')
    p = clean_power({'when': 'use', 'how': how, 'color': '#66ccff', 'what': [{'op': 'effect', 'effect': found[0], 'amount': found[1], 'seconds': 8 if on_me else 5}]}, me, others, set(lib)); return dress({'by': said_how(said), 'id': name, 'zh': zh, 'model': name if name in lib else '', 'powers': [p], 'lock': {'key': '', 'inside': {'model': '', 'card': '', 'count': 1}}, 'missing': '', 'tells': tells([p], manifest), 'thought': ''}) if p else None


def card(name, text, manifest, lib, use_cache=True):
    """name: a library model or the English id of a new thing. text: what the player said. Returns the card with "missing"."""
    name = re.sub(r'[^a-z0-9_]', '', str(name).lower())[:24] or 'thing'; known = (NAMES.get(name) or [''])[0]; text = re.sub(r'[\x00-\x1f{}<>]', '', str(text or ''))[:120]
    zh = known or noun(text); special = bool(SAYS.search(text)); key = signature(manifest) + ':' + name + (':' + hashlib.sha1(re.sub(r'\W', '', text).encode()).hexdigest()[:10] if special or not known else '')
    if use_cache:
        got = load().get(key)
        if got: return dress(got)
    me, others = parts(manifest); models = sorted(lib)
    user = {'THING': zh or name, 'SENTENCE': text if special or not known else zh, 'PLAYER_EFFECTS': me, 'OTHERS_EFFECTS': others, 'MODELS': {m: (NAMES.get(m) or [m])[0] for m in models}}
    raw = rules.ask(SYSTEM, user, form(me, others, models), 400); longest = float((manifest.get('limits') or {}).get('max_effect_seconds', 60))
    into = re.search(r'变成(?:一?[个只颗块朵枚])?(.{1,6})', text)              # 把苹果变成金币 changes the apple; it does not add a coin
    for p in raw.get('powers', []):
        for w in p.get('what') or []:
            if w.get('op') == 'spawn' and into and p.get('how') != 'me' and any(n in into[1] for n in NAMES.get(w.get('model'), [])): w['op'] = 'turn'
    powers = [p for p in (clean_power(p, me, others, set(models), longest) for p in raw.get('powers', [])[:2] if isinstance(p, dict)) if p]
    word = lambda v, n: re.sub(r'[\x00-\x1f{}<>*#]', '', str(v or ''))[:n]
    promise, missing = word(raw.get('promises'), 12), word(raw.get('missing'), 20)
    if missing in ('无', '没有', '无。', '空') or not special and (missing in zh and len(missing) * 2 > len(zh) or not any(ch in zh for ch in missing)): missing = ''              # 来一个铃铛 asks for no sound
    if not promise and not special: powers = []                             # an ordinary thing gets no made-up function
    if not all(fits(p, text, promise) for p in powers): powers, missing = [], missing or promise
    if powers and promise and not keeps(promise, powers, manifest): powers, missing = [], missing or promise
    out = {'id': name, 'zh': zh, 'model': name if name in lib else '', 'powers': powers, 'lock': {'key': '', 'inside': {'model': '', 'card': '', 'count': 1}}, 'missing': missing, 'tells': tells(powers, manifest), 'thought': word(raw.get('thought'), 80), 'by': said_how(text)}
    dress(out)
    with LOCK:
        all_cards = load(); all_cards[key] = out; t = FILE.with_suffix('.tmp'); t.write_text(json.dumps(all_cards, ensure_ascii=False, indent=1), encoding='utf-8'); t.replace(FILE)
    return out
