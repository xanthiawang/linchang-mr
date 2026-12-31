"""Linchang AI service. Runs outside the headset. A game that has integrated the Linchang SDK connects here.

The game sends what the player said (audio or text) together with a manifest of what it allows:
which effects exist, what they mean, and how many props may be spawned. The service turns the
utterance into commands that use only what the manifest declares, and serves 3D models on request.

Endpoints (all need the header X-Linchang-Token):
  GET  /v1/health
  POST /v1/utterance   JSON {game, manifest, state, pointing, surfaces, text | audio_b64 (PCM16 mono 16 kHz)} -> {text, commands, say, timing}
                       pointing is what the player's hand or controller ray rested on while speaking:
                         {kind: prop | target | surface | none, id, name}
                       place is the surface the ray moved to after that, used as the destination of a move: {kind: surface | none, id, name}
                       surfaces are the real surfaces the headset found in the room: [{id, label, width, depth}]
                       A sentence in one of a few simple forms is answered without the language model (see quick.py); timing.fast is then true.
                       no_fast: true sends such a sentence to the language model anyway. It exists for tests that compare the two paths.
                       rules: the standing rules now active on the headset, [{id, name}]. When the manifest lists events, a sentence that
                       states a rule ("每次捡到星星就…", "每隔五秒…") returns one rule_add command; see rules.py. "撤销" returns rule_undo.
                       no_cache: true asks the language model even when this sentence has produced a valid rule before.
                       A rule the second pass is unsure about comes back as rule_offer: the headset keeps it aside and sends
                       rule_offered: true with the next sentence, so that "就这样" returns rule_confirm and "不要" returns rule_decline.
  GET  /v1/models      -> {name: description}
  GET  /v1/asset/NAME  -> mesh bytes in LCM1 format with an embedded PNG texture
  GET  /v1/job/ID      -> how far a model that is being made has come: {id, zh, state, model, image, why, seconds}. A spawn command carries
                          the job's id in "job" when the library has no model for the thing; see forge.py. Off with --no-forge.
  GET  /v1/job/ID/image -> the picture of that thing, PNG with a transparent background, once "image" is true
  POST /v1/story       JSON {story, beat, change, said} -> {line}: what a character says about a changed rule; see story.py
  POST /v1/companion   JSON {name, order, why, note, pointed, left, memory, scene} -> {kind, thought, say, steps, more}: the companion thinks; see companion.py
  POST /v1/card        JSON {name, text, manifest} -> the card of a prop: what it does when it is used; see powers.py
  POST /v1/world       JSON {ask, manifest} -> {id, state, say}: starts making a story with its things and its look; see world.py
  GET  /v1/world/ID    -> {state: idea | lines | done | refused, say, world}
  POST /v1/worlds/ID   keeps a finished story, GET /v1/worlds lists the kept ones, GET /v1/worlds/ID -> the story again, with the models made since.
                       /v1/utterance returns {op: world_again, target: ID, or "" for the one being played} for 再玩一次上次的故事
  POST /v1/voice       JSON {text, name, look} -> WAV: a line in the voice of that character; without a name the companion's; see voice.py
                       /v1/utterance returns {op: world, goal} for a sentence such as 讲一个海盗的故事, {op: world_end} for 结束故事 when the headset sent
                       in_world: true, and {op: use} for 开火 or 用它 when it sent holding: the id of a thing in the player's hand.
                       /v1/utterance returns one command {op: companion, goal, stop, steps} when the sentence is meant for it. The headset
                       says who the companion is and what it can reach: companion {name, words, asked, recent, things: [{id, name, words}]}.
  POST /sim/hands      one webcam frame as JPEG -> the joints of the hands in it. Simulator only, this machine only; see handpose.swift
  GET  /sim/           -> a browser stand-in for the headset (no token needed for the page; its requests carry the token)

Run:  .asr/bin/python mr_plugin/service/linchang_service.py            (this machine only)
      .asr/bin/python mr_plugin/service/linchang_service.py --lan      (headsets on the same network)
"""
import base64, datetime, hashlib, json, os, re, secrets, sys, time, urllib.request
import signal, struct, subprocess, threading
import quick, rules, forge as forge_module, answer, helping, story, companion, powers, voice, world
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'codeworld'))
PROPS = ROOT / 'thirdparty_game' / 'props'
LIB = ROOT / 'codeworld' / 'assets' / 'assets.json'
LOCAL = ROOT / 'local'; LOCAL.mkdir(exist_ok=True)
SIM = Path(__file__).resolve().parents[1] / 'sim'
THREE = ROOT / 'node_modules' / 'three'
SHAPES = Path(__file__).resolve().parents[1] / 'sdk/com.linchang.sdk/Runtime/Resources/LinchangShapes.json'
GLB = ROOT / 'codeworld' / 'assets'
MIME = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.glb': 'model/gltf-binary', '.json': 'application/json', '.jpg': 'image/jpeg'}
LOG = LOCAL / 'mr_service_log.jsonl'
TOKEN_FILE = LOCAL / 'mr_service_token.txt'
RULE_CACHE = rules.Cache(LOCAL / 'mr_rule_cache.json')
PORT = 8795
FORGE = None                                      # set in __main__ unless --no-forge
KEPT = world.Kept(LOCAL / 'worlds', lambda: FORGE, lambda m: (PROPS / f'{m}.lcm').is_file())
WORLDS = world.Worlds(lambda: models(), lambda w: world.order(w, FORGE), lambda: [w['kind'] for w in KEPT.told()[:2]])
HANDPOSE = LOCAL / 'bin' / 'handpose'
MODEL = 'qwen3:14b'
# MLX keeps its GPU stream per thread, so the speech model is loaded and run on one dedicated thread.
SPEECH = ThreadPoolExecutor(1)
OPTIONS = {'temperature': 0, 'seed': 17, 'num_ctx': 8192, 'num_predict': 400}

SYSTEM = """You are the in-game assistant of a 3D mixed-reality game. The player speaks Chinese. The game has opened an interface, described in MANIFEST. Turn what the player says into commands. Return ONE JSON object only:
{"is_request":true or false,"commands":[ ... ],"say":"一句简短的中文反馈"}
is_request comes first. It is true only when the player is asking the game to create a prop or to change something. A statement of fact, a story, small talk or background speech is false, and then commands must be empty.
Command to create props near the player:
{"op":"spawn","name":"english_id","model":"<name from MODELS, or empty>","primitive":"sphere|cube|capsule|cylinder","color":"#rrggbb","count":1,"distance":3,"scale":1,"collectible":true,"on_collect":{"effect":"<effect id or empty>","amount":1.5,"seconds":8}}
Command to apply an effect right now:
{"op":"effect","effect":"<effect id>","amount":1.5,"seconds":8}
Rules. Use ONLY effect ids listed in MANIFEST.effects, and read each effect's description to choose amount. Never invent an effect. If the player asks for something the manifest does not offer, return no command for that part and explain in "say". An ability that no listed effect provides (无敌、飞行、隐身、回血 ...) is such a case: never substitute a different effect for it. A request to change what kind of game this is, or to add a level or a game mode (变成塔防游戏、换个玩法、加一关), is neither a prop nor an effect: return no command and say that the game has not opened it.
Use a model from MODELS when one fits what the player names; otherwise model is empty and you choose a primitive and a colour.
Respect MANIFEST.limits. Keep the player's numbers: how many, how long, how strong. Defaults: count 1, distance 3 metres, scale 1, seconds 8.
collectible true means the prop is picked up when the player touches it; on_collect then fires. Use collectible false only for scenery the player says cannot be picked up.
When the player says that touching, eating or picking up the prop makes something happen (变大、变成巨人、跑得快、跳得高、重力变小 ...), collectible MUST be true and on_collect MUST name the matching effect from MANIFEST with the player's duration. 巨人 or 变大 means a size-type effect with amount 2 or more; 变小 means amount below 1.
If what the player said is not a request to create something or to change something in the game (small talk, a statement, noise), return an empty commands list and a short reply in say.
When the player names no consequence, on_collect.effect is empty. Never add an effect the player did not ask for.
POINTING says what the player's hand ray rested on while speaking. SURFACES lists the real surfaces of the room. Pointing never changes whether something is a request: 让我跳得很高 or 来三个金币 is a normal request whatever POINTING is.
Every spawn command has "at", exactly one of:
"front": in front of the player. This is the default.
"pointer": the spot the player points at. Use it only when the player says 这里、这儿、那里、那边、放在这 and POINTING.kind is not "none".
"surface:<id>": on a surface from SURFACES. Use it when the player names a place by its label: 桌子上 is the table, 地上 is the floor, 墙上 is the wall, 沙发上 is the sofa, 床上 is the bed. Copy the id exactly. A sentence that names a thing and a place (沙发上来一只小鸡、在墙上挂一颗星星) is a request to create that thing there.
这个、那个、它 refer to POINTING. What the player can do depends on POINTING.kind.
kind "prop": the player can change that prop with
{"op":"modify","target":"<POINTING.id>","model":"<name from MODELS or empty>","color":"#rrggbb or empty","scale":1,"remove":false}
变成X is model X, or color when X is a colour. 变大 is scale 2 and 变小 is scale 0.5 unless the player gives a number. 删掉、去掉、消失 is remove true. Leave model and color empty and scale 1 for what the player did not mention. Effects cannot be used on a prop.
The player can also move that prop with
{"op":"move","target":"<POINTING.id>","at":"front" or "pointer" or "surface:<id>"}
放到、移到、挪到、搬到 with a named surface (放到桌子上) is "surface:<id>". With 这里、那里、那边 it is "pointer", which needs PLACE, the surface the player pointed at after the prop. 拿过来 or 放到我面前 is "front". If the player names a surface that SURFACES does not list (for example 床上 when there is no bed), never move the prop to a different surface: return no command and say that the room has no such place.
kind "target": a game object. Never use modify on it. The only thing allowed is an effect from MANIFEST.target_effects:
{"op":"effect","effect":"<target effect id>","target":"<POINTING.id>","amount":1.5,"seconds":8}
Read each target effect's description to choose amount, for example 变成两倍大 with a size effect is amount 2. If no target effect fits, return no command and say so.
kind "surface" or "none": 这个 and 它 have nothing to refer to. Return no command and say 我没看出你指的是哪个.
Examples of the commands only.
PLAYER 在桌子上放两个南瓜, SURFACES has table_1 -> [{"op":"spawn","name":"pumpkin","model":"pumpkin","at":"surface:table_1","count":2,"collectible":true,"on_collect":{"effect":"","amount":1,"seconds":0}}]
PLAYER 这儿来个箱子, POINTING {"kind":"surface","id":"floor_1"} -> [{"op":"spawn","name":"crate","model":"crate","at":"pointer","count":1,"collectible":true,"on_collect":{"effect":"","amount":1,"seconds":0}}]
PLAYER 把它缩小一半, POINTING {"kind":"prop","id":"p7"} -> [{"op":"modify","target":"p7","model":"","color":"","scale":0.5,"remove":false}]
PLAYER 让它停住三秒, POINTING {"kind":"target","id":"npc_2"}, target_effects has stop -> [{"op":"effect","effect":"stop","target":"npc_2","amount":1,"seconds":3}]
PLAYER 把它缩小一半, POINTING {"kind":"target","id":"npc_2"}, target_effects has resize -> [{"op":"effect","effect":"resize","target":"npc_2","amount":0.5,"seconds":8}]. The same words on a prop give modify; on a target they give the target effect."""


ONLY_REMOVE = re.compile(r'删|去掉|清掉|清除|拿走|移除|扔掉')
CREATE = re.compile(r'放|来|给我|生成|变出|变成|换成|加|摆|挂|再')


def strip_hint_echo(text, names):
    """The recogniser sometimes repeats the hint words after a colon at the end of a short clip. Remove that tail,
    and only that: a colon followed by nothing except hint words and punctuation."""
    m = re.search(r'[：:]([^：:]*)$', text)
    if not m: return text
    tail = re.sub(r'[\W_]+', '', m[1])
    for n in sorted((re.sub(r'[\W_]+', '', n) for n in names if n), key=len, reverse=True): tail = tail.replace(n, '')
    return text[:m.start()].rstrip() + '。' if tail == '' and m[1].strip() else text


# The recogniser writes 剪 for 捡 nearly every time (帮我剪两个苹果). Only where a cut or a check makes no sense: before a number of things, 到, 起 or 够.
PICK = re.compile(r'[剪检拣简减](?=到|起|够|[一二两三四五六七八九十\d]+[个只颗朵枚根])')
# 一把手枪 comes back as 手箱, 手强 or 手墙. A box is counted 个, never 把.
PIRATE = re.compile(r'海[灶到倒导造道](?=的|故事|船|$|[，。])')
GUN = re.compile(r'(?<=手)[箱强墙抢腔](?![子包柜])|(?<=把)(.{1,3})[箱强墙腔](?=$|[，。！？])')
FIST = re.compile(r'斡旋|卧拳|握权|我拳|沃拳|握全')
def mend(text): return PIRATE.sub('海盗', FIST.sub('握拳', GUN.sub(lambda m: (m[1] or '') + '枪', PICK.sub('捡', text))))


def models():
    try: lib = json.load(open(LIB))
    except (OSError, ValueError): return {}
    return {k: v.get('desc', '') for k, v in lib.items() if not v.get('story') and (PROPS / f'{k}.lcm').is_file()}


def clean_rules(active):
    """The rules the headset says are active: ids and names only."""
    out = []
    for r in (active if isinstance(active, list) else [])[:32]:
        if isinstance(r, dict) and re.fullmatch(r'[0-9a-f]{6,16}', str(r.get('id', ''))): out.append({'id': r['id'], 'name': re.sub(r'[^\w\u4e00-\u9fff]', '', str(r.get('name', '')))[:12]})
    return out


def plan(text, manifest, state, pointing=None, surfaces=None, place=None, no_fast=False, active=None, no_cache=False, offered=False):
    """Returns (result, timing). Order: the fast path, then a standing rule when the sentence looks like one, then the usual planning."""
    lib = models()
    pointing, surfaces, place = clean_context(pointing, surfaces, place); active = clean_rules(active)
    rules_on = rules.enabled(manifest)
    t = time.perf_counter()
    fast = None if no_fast else quick.quick(text, pointing, surfaces, place, lib, rules_on, offered)
    if fast:
        result = check(fast, manifest, lib, pointing, surfaces, place, active)
        if active and any(c['op'] == 'rule_undo' for c in result['commands']): RULE_CACHE.forget_rule(active[-1]['id'])
        return result, {'fast': True}
    if rules_on and not WISH.search(text) and (rules.RULE_HINT.search(text) or rules.WAY['fixed'] and rules.fixed_rules.parse(text, manifest, lib, surfaces)):
        made = rules.plan_rule(text, manifest, lib, surfaces, active, RULE_CACHE, not no_cache)
        if made is not None: return made['result'], made['timing']
    # The usual planning sees only the parts of the manifest it has rules for. Events, states and targets belong to rules.py.
    core = {k: rules.plain_manifest(manifest, k) if k in ('effects', 'target_effects') else manifest[k] for k in ('game', 'allow_spawn', 'effects', 'target_effects', 'limits') if k in manifest}
    user = json.dumps({'MANIFEST': core, 'MODELS': lib, 'STATE': state, 'POINTING': pointing, 'PLACE': place, 'SURFACES': surfaces, 'PLAYER': text[:400]}, ensure_ascii=False)
    req = dict(model=MODEL, stream=False, think=False, format='json', keep_alive='30m', options=OPTIONS,
               messages=[dict(role='system', content=SYSTEM), dict(role='user', content=user)])
    t = time.perf_counter()
    with rules.HOLD(), urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:11434/api/chat', json.dumps(req).encode(), {'Content-Type': 'application/json'}), timeout=120) as r:
        d = json.load(r)
    raw = json.loads(d['message']['content'])
    m = ONE_THING.fullmatch(re.sub(r'(?:可以|好|行)?吗$', '', quick.normalise(text))); aside = re.search(r'[，,；;].', text.strip('，。, ')) is not None          # 来两只小鸡，吃掉以后我变小 says what picking up does
    if m and isinstance(raw.get('commands'), list):
        for c in raw['commands']:
            if not isinstance(c, dict) or c.get('op') != 'spawn': continue
            # 冰冻枪 is not the library's cannon. And what a thing does in the hand is its card, not what picking it up does.
            names = quick.NAMES.get(c.get('model'), []); near = any(n in text or m[2] in n or n[-1] == m[2][-1] for n in names)
            if c.get('model') and not near or not c.get('model') and c.get('name') in quick.NAMES: c['model'] = ''; c['name'] = 'new_' + hashlib.sha1(m[2].encode()).hexdigest()[:6]
            if not aside: c['on_collect'] = {'effect': ''}
    result = check(raw, manifest, lib, pointing, surfaces, place, active)
    plain = re.fullmatch(r'(?:沐沐)?(?:我|给我|帮我|想要?|要|需要|来|做|造|变出?|生成|创建)+(.{1,10})', quick.normalise(text)) if not m else None
    if plain and powers.shape_of(plain[1]) and re.search(r'要|来|做|造|变|生成|创建', text) and not is_effect(plain[1], manifest): m = re.fullmatch(r'(一)?(.+)', '一' + plain[1])                    # 我想要手枪, without a number
    if m and not result['commands'] and manifest.get('allow_spawn', True):
        # A plain wish for one or more things is carried out even when the model hesitates over what the thing could do.
        result = check({'is_request': True, 'say': '已放在你面前。', 'commands': [{'op': 'spawn', 'name': 'new_' + hashlib.sha1(m[2].encode()).hexdigest()[:6], 'model': '', 'at': 'front', 'primitive': 'capsule', 'color': '#ffcc33', 'count': quick.number(m[1]) or 1, 'collectible': True}]}, manifest, lib, pointing, surfaces, place, active)
    # Something appears although the sentence neither names it nor asks for anything to appear: the model has guessed.
    guessed = [c for c in result['commands'] if c['op'] == 'spawn' and not CREATE.search(text) and not re.search(r'要|想|做|造|弄|搞|拿|召唤|创建|扔|撒|送|出现|冒|画|个|只|把', text) and not any(n in text for n in quick.NAMES.get(c['model'], []))]
    if guessed:
        result['commands'] = [c for c in result['commands'] if c not in guessed]
        if not result['commands']: result['say'] = '我没听明白，换个说法再说一次。'
    if ONLY_REMOVE.search(text) and not CREATE.search(text) and any(c['op'] == 'spawn' for c in result['commands']):
        # The model sometimes answers a request to delete something with a new one of the same kind.
        result['commands'] = [c for c in result['commands'] if c['op'] != 'spawn']
        if not result['commands']: result['say'] = '没有执行。要删掉一个东西，请指着它说“把这个删掉”。'
    if not result['commands'] and (raw.get('is_request') is not False or PROMISE.search(result['say'])) and not (raw.get('is_request') is False and len(text) <= 6):
        said = result['say']; result['say'] = '这个我没做到。你可以换短一点的说法，比如，来一把手枪，或者，讲一个海盗的故事。' if PROMISE.search(said) or not said else plain_words(said)
    return result, {'llm_ms': round((time.perf_counter() - t) * 1000)}


def plain_words(say):
    """What the checks answer is meant for a developer's eye. A player hears it."""
    for words, better in (('没看出你指的是哪个', '我没明白是哪一个。说它的名字，或者用手指着它再说一次。'), ('没有开放', '这个我做不到。换一个试试，比如冻住、睡着、跳舞。'), ('没有执行', '这个我没做到，换个说法再说一次。')):
        if words in say: return better
    return say


# 我想要一个神奇的喇叭，对着谁吹，谁就会飘起来: a wish for a thing with a description, no standing rule.
# What stands before the wish may not make it a rule: 每次我拍手就来一个星星, 碰到假人的时候来一个幽灵.
WISH = re.compile(r'^(?:(?!每|只要|一旦|如果|要是|假如|时候|就)[^，。,]){0,8}?(?:[，。,]\s*)?(?:不是?[，。,]\s*)?(?:沐沐|机器人)?[，。,]?\s*(?:我)?(?:是)?(?:想要|想|要|需要|给我|来|变|做|造|弄|有没有)(?!每)[^，。,]{0,3}?(?:[一两二三四五六七八九十]|\d)?(?:个|把|只|瓶|根|支|顶|双|件|块|面|盏|杯|台|辆|条|颗|朵|架|本|盒|罐|张|碗)(?!.{0,14}(?:每次|每当|每隔|如果|只要))')
# The model likes to promise: 好的，让我们开始这个故事吧. Without a command nothing happens, so that must not be said.
PROMISE = re.compile(r'好的|马上|开始|我会|我来|帮你|给你|已经?|正在|为你|没问题|可以的|生成|执行')
USE_IT = re.compile(r'(?:开火|发射|开枪|开炮|射击?|用它|用一下|使用|启动|打开它|吹|敲|挥|喝了?它?|吃了?它?|穿上|戴上|快用)(?:一下|吧|它|这个)*')


PUT_IT = re.compile(r'(?:沐沐)?(?:我)?(?:想)?(?:把)?(?:它|这个|这把|这)?.{0,5}?(?:放下|放开|松手|松开|扔掉|扔了|丢掉|丢了|不要了|不想要了|收起来)(?:它|这个|吧|了|.{0,4})?')


def is_effect(words, manifest): return any(w.split('=')[0] in words for e in manifest.get('effects', []) if isinstance(e, dict) for w in e.get('words') or [])


def for_world(text, q):
    """A sentence that makes or ends a story, or uses what is in the hand. Decided by fixed forms."""
    t = quick.normalise(text); wants = world.wanted(text, q.get('in_world') is True); told = KEPT.told(); old = None if wants == 'leave' else world.again(text, told, q.get('in_world') is True)
    if old: return {'commands': [{'op': 'world_again', 'target': '' if old == 'now' else old}], 'say': '好，从头再来。' if old == 'now' else '好，回到「' + next(w['title'] for w in told if w['id'] == old) + '」。'}
    if wants == 'leave' and q.get('in_world') is True: return {'commands': [{'op': 'world_end'}], 'say': '好，回到原来的房间。'}
    if wants == 'make': return {'commands': [{'op': 'world', 'goal': text.strip()[:120]}], 'say': ''}
    away = PUT_IT.fullmatch(t) if q.get('holding') else None
    if away: return {'commands': [{'op': 'put', 'target': companion.word(q['holding']), 'about': 'away' if re.search('扔|丢|不要|不想要', t) else 'put'}], 'say': ''}
    if q.get('holding') and USE_IT.fullmatch(t): return {'commands': [{'op': 'use', 'target': companion.word(q['holding'])}], 'say': ''}
    return None


def for_help(text, q):
    """A sentence of a player who is stuck. What is said and done about it is up to the headset."""
    if q.get('rule_offered') is True: return None
    if (small := helping.chat(text, companion.word((q.get('companion') or {}).get('name'), 8) if isinstance(q.get('companion'), dict) else '')): return {'commands': [], 'say': small}
    things = [{'id': companion.word(t.get('id')), 'name': companion.called(companion.word(t.get('name'))), 'kind': companion.word(t.get('kind')), 'words': t.get('words') if isinstance(t.get('words'), list) else []} for t in ((q.get('companion') or {}).get('things') or [])[:40] if isinstance(t, dict)] if isinstance(q.get('companion'), dict) else []
    got = helping.read(text, things, q.get('in_world') is True)
    if got and not got['target'] and isinstance(q.get('pointing'), dict) and q['pointing'].get('kind') in ('prop', 'target') and got['about'] != 'goal': got['target'] = companion.word(q['pointing'].get('id')) if q['pointing'].get('id') != 'dummy_1' else ''
    return {'commands': [{'op': 'help', **got}], 'say': ''} if got else None


def for_companion(text, q):
    """The command for a sentence that is meant for the companion, or None. Quick orders already carry their steps."""
    who = q.get('companion')
    if not isinstance(who, dict) or not isinstance(who.get('name'), str): return None
    who = {'name': companion.word(who['name'], 8), 'words': [companion.word(w, 8) for w in (who.get('words') or [])[:16]] + ['小机器人', '机器人'], 'asked': who.get('asked') is True, 'recent': who.get('recent') is True,
           'things': [{'id': companion.word(t.get('id')), 'name': companion.called(companion.word(t.get('name'))), 'kind': companion.word(t.get('kind')), 'words': [companion.word(w) for w in (t.get('words') or [])[:6]] + quick.NAMES.get(companion.word(t.get('name')), [])[1:6]} for t in (who.get('things') or [])[:40] if isinstance(t, dict)]}
    pointing, surfaces, _ = clean_context(q.get('pointing'), q.get('surfaces'), q.get('place'))
    said = companion.addressed(text, who, pointing)
    if said is None or q.get('rule_offered') is True and said == text.strip(): return None            # an answer to an offered rule stays an answer to the rule
    got = companion.quick(said, who, surfaces, pointing) or {}
    steps = [{'do': '', 'thing': '', 'at': '', 'seconds': 0, **p} for p in got.get('steps', [])]
    return {'commands': [{'op': 'companion', 'goal': said, 'stop': got.get('stop') is True, 'steps': steps}], 'say': got.get('say', '')}


# 来一把冰冻枪, 给我两瓶药水. The measure word shows that it is a thing: not 场 (雨) or 点 (音乐).
ONE_THING = re.compile(r'(?:沐沐)?(?:我|你|给我|帮我|能不能|可不可以|可以|能|想要?|要|需要|再|来|变出?|生成|创建|创造|制作|召唤|做|造|弄|搞|整|拿|放)+?(?:出)?([一二两三四五六七八九十]|\d{1,2})(?:个|把|只|瓶|根|支|顶|双|件|块|面|盏|杯|台|部|辆|条|颗|朵|架|枚|副|本|盒|罐|串|张|座)(.{1,24})')


def attach_jobs(result, text):
    """A spawn without a library model starts a job that makes one. The command carries the job's id; the reply says so."""
    made = [c for c in result['commands'] if c['op'] == 'spawn' and not c['model']]
    if not FORGE or len(made) != 1: return result
    job = FORGE.request(made[0]['name'], text, powers.noun(text))
    if job: made[0]['job'] = job['id']; result['say'] = '模型库里没有这个，先放一个占位，正在现做，要几分钟。你可以接着玩。'
    return result


def warm_up(w):
    """The lines of a story are spoken ahead while the player looks round: first what the character may say soon, then what there is to do."""
    s = w['speaker']; beats = w['story']['beats']; near = {n['to'] for b in beats if b['id'] == w['story']['start'] for n in b['next']}
    voice.warm([b['text'] for b in sorted(beats, key=lambda b: (b['id'] != w['story']['start'], b['id'] not in near))], s['name'], s.get('look', ''), s.get('temper', '')); voice.warm([b['goal'] + '。' for b in beats if b.get('goal')], '')


def respond(q, text, timing, t0):
    """The answer to one sentence: fixed forms first, then the language model, and without one what fixed code can still make of it."""
    manifest = q.get('manifest') or {}; mine = for_world(text, q) or for_help(text, q) or for_companion(text, q)
    if mine:
        c = (mine['commands'] or [{'op': 'help'}])[0]; timing.update(fast=c['op'] in ('use', 'world_end', 'world_again', 'help', 'put') or bool(c.get('steps') or c.get('stop')), total_ms=round((time.perf_counter() - t0) * 1000)); log(dict(game=q.get('game'), text=text, companion=mine, timing=timing))
        return {'text': text, **mine, 'timing': timing}
    try: result, took = plan(text, manifest, q.get('state') or {}, q.get('pointing'), q.get('surfaces'), q.get('place'), q.get('no_fast') is True, q.get('rules'), q.get('no_cache') is True, q.get('rule_offered') is True)
    except OSError: result, took = without_model(text, manifest, q), {'no_model': True}
    timing.update(took); true = answer.facts(q)
    if true and answer.only_asks(text): result['commands'] = [c for c in result['commands'] if c['op'] != 'spawn']
    if true and not result['commands'] and not took.get('fast') and (answer.asked(text) or PROMISE.search(result['say']) or '没' in result['say']) and not any(w in result['say'] for w in ('规则', '撤销')):
        t1 = time.perf_counter(); who = companion.word((q.get('companion') or {}).get('name'), 8) or '沐沐'
        try: said = answer.answer(text, true, who)
        except OSError: said = answer.simple(text, true)
        timing['answer_ms'] = round((time.perf_counter() - t1) * 1000); result['say'] = said or result['say']
    result = attach_jobs(result, text)
    for c in result['commands']:
        if c['op'] != 'spawn': continue
        c['zh'] = (quick.NAMES.get(c['model']) or [powers.noun(text)])[0]                       # what it is called when somebody speaks of it
        if abs(c.get('scale', 1) - 1) < 1e-6: c['scale'] = powers.size_of(c['zh'])
        if not c['model']: c['shape'] = powers.shape_of(c['zh'])
    timing['total_ms'] = round((time.perf_counter() - t0) * 1000); log(dict(game=q.get('game'), text=text, pointing=q.get('pointing'), place=q.get('place'), result=result, timing=timing))
    return {'text': text, **result, 'timing': timing}


def without_model(text, manifest, q):
    """A wish for a thing can be carried out without the language model; for the rest there is an honest answer."""
    m = ONE_THING.fullmatch(re.sub(r'(?:可以|好|行)?吗$', '', quick.normalise(text))) or WISH.search(text); zh = powers.noun(text)
    if m and zh and manifest.get('allow_spawn', True) and not is_effect(zh, manifest):
        lib = models(); model = next((k for k, names in quick.NAMES.items() if k in lib and zh in names), ''); n = re.search(r'(?:来|给我|要|变出?|放)([一两二三四五六七八九十]|\d{1,2})', quick.normalise(text)); pointing, surfaces, place = clean_context(q.get('pointing'), q.get('surfaces'), q.get('place'))
        return check({'is_request': True, 'say': '已放在你面前。', 'commands': [{'op': 'spawn', 'name': model or 'new_' + hashlib.sha1(zh.encode()).hexdigest()[:6], 'model': model, 'at': 'front', 'primitive': 'capsule', 'color': '#ffcc33', 'count': (quick.number(n[1]) if n else 1) or 1, 'collectible': True}]}, manifest, lib, pointing, surfaces, place, clean_rules(q.get('rules')))
    return {'commands': [], 'say': '这句话我还没学会。你可以说，来一把手枪，把红色方块放到沙发上，或者，讲一个海盗的故事。'}


class Hands:
    """The webcam hand finder: one helper process, one frame at a time."""
    def __init__(self): self.p = None; self.lock = threading.Lock()
    def find(self, jpeg):
        with self.lock:
            if not self.p or self.p.poll() is not None: self.p = subprocess.Popen([HANDPOSE], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            self.p.stdin.write(struct.pack('<I', len(jpeg)) + jpeg); self.p.stdin.flush(); return json.loads(self.p.stdout.readline())
HANDS = Hands()


def num(v, lo, hi, default):
    try: v = float(v)
    except (TypeError, ValueError): return default
    return max(lo, min(hi, v))


def clean_context(pointing, surfaces, place=None):
    """Keep only short, well-formed fields from what the game sent, so nothing else reaches the model."""
    word = lambda v, n=40: re.sub(r'[^\w\- \u4e00-\u9fff]', '', str(v or ''))[:n]
    p = pointing if isinstance(pointing, dict) else {}
    kind = p.get('kind') if p.get('kind') in ('prop', 'target', 'surface') else 'none'
    pointing = {'kind': kind, 'id': word(p.get('id')), 'name': word(p.get('name'))} if kind != 'none' and word(p.get('id')) else {'kind': 'none'}
    out = []
    for s in (surfaces if isinstance(surfaces, list) else [])[:24]:
        if isinstance(s, dict) and word(s.get('id')):
            out.append({'id': word(s.get('id')), 'label': word(s.get('label'), 20), 'width': round(num(s.get('width'), 0, 50, 0), 2), 'depth': round(num(s.get('depth'), 0, 50, 0), 2)})
    q = place if isinstance(place, dict) else {}
    place = {'kind': 'surface', 'id': word(q.get('id')), 'name': word(q.get('name'))} if q.get('kind') == 'surface' and word(q.get('id')) in {s['id'] for s in out} else {'kind': 'none'}
    return pointing, out, place


def check(raw, manifest, lib, pointing=None, surfaces=None, place=None, active=None):
    """Keep only what the game's manifest allows. The model's output is never trusted as is."""
    if raw.get('is_request') is False: return {'commands': [], 'say': str(raw.get('say', ''))[:80] or '我没有听到要做什么。'}
    effects = {e['id'] for e in manifest.get('effects', []) if isinstance(e, dict) and 'id' in e}
    target_effects = {e['id'] for e in manifest.get('target_effects', []) if isinstance(e, dict) and 'id' in e}
    pointing = pointing or {'kind': 'none'}; where = place or {'kind': 'none'}; surface_ids = {s['id'] for s in surfaces or []}; unclear = []
    def spot(at):
        if at == 'pointer' and (pointing['kind'] != 'none' or where['kind'] != 'none'): return 'pointer'
        # Pointing at a surface and naming it: the exact spot is better than the surface's centre.
        if isinstance(at, str) and at.startswith('surface:') and pointing['kind'] == 'surface' and at[8:] == pointing['id']: return 'pointer'
        if isinstance(at, str) and at.startswith('surface:') and at[8:] in surface_ids: return at
        return 'front'
    limits = manifest.get('limits', {}); max_count = int(limits.get('max_props_per_command', 10)); dropped = []
    def effect(e):
        if not isinstance(e, dict) or not e.get('effect'): return {'effect': '', 'amount': 1, 'seconds': 0}
        if e['effect'] not in effects: dropped.append('效果 ' + str(e['effect'])); return {'effect': '', 'amount': 1, 'seconds': 0}
        return {'effect': e['effect'], 'amount': num(e.get('amount'), 0.05, 20, 1.5), 'seconds': num(e.get('seconds'), 0.5, float(limits.get('max_effect_seconds', 60)), 8)}
    out = []
    for c in raw.get('commands', []) if isinstance(raw.get('commands'), list) else []:
        if not isinstance(c, dict): continue
        if c.get('op') == 'effect' and c.get('target'):
            # An effect on a game object: only the object the player points at, only effects the game opened for targets.
            if pointing['kind'] != 'target' or c.get('target') != pointing['id']: (dropped.append('对道具使用效果') if pointing['kind'] == 'prop' else unclear.append('我没看出你指的是哪个。'))
            elif c.get('effect') not in target_effects: dropped.append('效果 ' + str(c.get('effect')))
            else: out.append({'op': 'effect', 'effect': c['effect'], 'target': pointing['id'], 'amount': num(c.get('amount'), 0.05, 20, 1.5), 'seconds': num(c.get('seconds'), 0.5, float(limits.get('max_effect_seconds', 60)), 8)})
        elif c.get('op') == 'effect':
            e = effect(c)
            if e['effect']: out.append({'op': 'effect', **e})
        elif c.get('op') == 'modify':
            # Only a prop this SDK created, and only the one the player points at.
            if pointing['kind'] != 'prop' or c.get('target') != pointing['id']: (dropped.append('改动游戏自己的物体') if pointing['kind'] == 'target' else unclear.append('我没看出你指的是哪个。')); continue
            m = {'op': 'modify', 'target': pointing['id'], 'model': c.get('model') if c.get('model') in lib else '',
                 'color': c['color'] if isinstance(c.get('color'), str) and re.fullmatch('#[0-9a-fA-F]{6}', c['color']) else '',
                 'scale': num(c.get('scale'), 0.2, 4, 1), 'remove': c.get('remove') is True}
            if m['remove'] or m['model'] or m['color'] or m['scale'] != 1: out.append(m)
        elif c.get('op') in ('rule_confirm', 'rule_decline'): out.append({'op': c['op']})
        elif c.get('op') in ('rule_undo', 'rule_clear'):
            if active: out.append({'op': c['op']})
            else: unclear.append('现在没有生效的规则。')
        elif c.get('op') == 'move':
            # Only a prop this SDK created, only the one the player points at, and only to a place that exists.
            if pointing['kind'] != 'prop' or c.get('target') != pointing['id']: (dropped.append('改动游戏自己的物体') if pointing['kind'] == 'target' else unclear.append('我没看出你指的是哪个。')); continue
            at = c.get('at')
            if at == 'pointer' and where['kind'] == 'surface': out.append({'op': 'move', 'target': pointing['id'], 'at': 'pointer'})
            elif isinstance(at, str) and at.startswith('surface:') and at[8:] in surface_ids: out.append({'op': 'move', 'target': pointing['id'], 'at': at})
            elif at == 'front': out.append({'op': 'move', 'target': pointing['id'], 'at': 'front'})
            else: unclear.append('我没看出要放到哪里。')
        elif c.get('op') == 'spawn' and not manifest.get('allow_spawn', True): dropped.append('生成道具')
        elif c.get('op') == 'spawn':
            model = c.get('model') if c.get('model') in lib else ''
            color = c.get('color') if isinstance(c.get('color'), str) and re.fullmatch('#[0-9a-fA-F]{6}', c['color']) else '#ffcc33'
            out.append({'op': 'spawn', 'name': re.sub(r'[^a-zA-Z0-9_]', '', str(c.get('name', 'prop')))[:24] or 'prop', 'model': model,
                        'at': spot(c.get('at')), 'primitive': c.get('primitive') if c.get('primitive') in ('sphere', 'cube', 'capsule', 'cylinder') else 'sphere', 'color': color,
                        'count': int(num(c.get('count'), 1, max_count, 1)), '_asked': c.get('count'), 'distance': num(c.get('distance'), 0.5, 15, 3), 'scale': num(c.get('scale'), 0.2, 4, 1),
                        'collectible': bool(c.get('collectible', True)), 'on_collect': effect(c.get('on_collect'))})
    say = str(raw.get('say', ''))[:80]
    for c in out:
        asked = c.pop('_asked', None)
        if c['op'] == 'spawn' and isinstance(asked, (int, float)) and asked > max_count: say = '这个游戏一次最多生成 %d 个，已生成 %d 个。' % (max_count, c['count'])
    # The reply must not claim something that was not carried out.
    if unclear and not out: say = '没有执行。' + unclear[0]
    elif dropped and not out: say = '没有执行。这个游戏没有开放：' + '、'.join(dropped)
    elif dropped: say = (say + ' ' if say else '') + '这个游戏没有开放：' + '、'.join(dropped)
    elif not out and raw.get('commands'): say = '没有执行，这句话里没有这个游戏能做的事。'
    return {'commands': out[:int(limits.get('max_commands', 4))], 'say': say}


def log(row):
    try:
        with LOG.open('a') as f: f.write(json.dumps(dict(at=datetime.datetime.now().isoformat(timespec='seconds'), **row), ensure_ascii=False) + '\n')
    except OSError: pass


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def reply(self, body, status=200, mime='application/json'):
        if not isinstance(body, bytes): body = json.dumps(body, ensure_ascii=False).encode()
        try:
            self.send_response(status); self.send_header('Content-Type', mime); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError): pass

    def allowed(self):
        if secrets.compare_digest(self.headers.get('X-Linchang-Token', ''), TOKEN): return True
        self.reply({'error': 'bad token'}, 401); return False

    def static(self):
        """The simulator page, the 3D library it imports and the models. Fixed folders, no path may leave them."""
        path = self.path.split('?')[0]
        if path == '/sim/token':
            # Only a page opened on this machine gets the token: loopback client and a loopback Host header.
            host = (self.headers.get('Host') or '').split(':')[0]
            if self.client_address[0] in ('127.0.0.1', '::1') and host in ('127.0.0.1', 'localhost'): return self.reply({'token': TOKEN})
            return self.reply({'error': 'the simulator runs on the service machine only'}, 403)
        if path == '/sim/shapes.json': return self.reply(SHAPES.read_bytes())                              # the one file that Unity uses too
        if path == '/sim/names.json': return self.reply(quick.NAMES)                                     # what the player calls each model
        for prefix, base in (('/sim/three/', THREE), ('/sim/glb/', GLB), ('/sim/', SIM)):
            if path.startswith(prefix):
                rel = path[len(prefix):] or 'index.html'
                if not re.fullmatch(r'[A-Za-z0-9_./-]+', rel) or '..' in rel: break
                f = (base / rel).resolve()
                if base.resolve() in f.parents and f.is_file() and f.suffix in MIME: return self.reply(f.read_bytes(), 200, MIME[f.suffix])
                break
        self.reply({'error': 'not found'}, 404)

    def do_GET(self):
        if self.path.startswith('/sim/'): return self.static()
        if self.path == '/favicon.ico': return self.reply(b'', 204, 'image/x-icon')
        if not self.allowed(): return
        if self.path == '/v1/health': return self.reply({'ok': True, 'model': MODEL, 'asr': ASR_OK, 'models': len(models())})
        if self.path == '/v1/models': return self.reply(models())
        m = re.fullmatch(r'/v1/job/(j[0-9a-f]{8})(/image)?', self.path)
        if m:
            got = forge_module.picture(m[1]) if m[2] else world.jobs(FORGE, m[1])
            if got: return self.reply(got, 200, 'image/png') if m[2] else self.reply(got)
        m = re.fullmatch(r'/v1/world/(w[0-9a-f]{8})', self.path)
        if m and WORLDS.view(m[1]): return self.reply(WORLDS.view(m[1]))
        if self.path == '/v1/worlds': return self.reply({'worlds': KEPT.told()[:12]})
        m = re.fullmatch(r'/v1/worlds/(w[0-9a-f]{8})', self.path); again = m and KEPT.revive(m[1])
        if again: warm_up(again)
        if again: return self.reply({'id': m[1], 'state': 'done', 'say': '', 'world': again})
        m = re.fullmatch(r'/v1/asset/([a-z0-9_]+)', self.path)
        if m and (PROPS / f'{m[1]}.lcm').is_file(): return self.reply((PROPS / f'{m[1]}.lcm').read_bytes(), 200, 'application/octet-stream')
        self.reply({'error': 'not found'}, 404)

    def do_POST(self):
        if not self.allowed(): return
        if self.path == '/sim/hands' and self.client_address[0] in ('127.0.0.1', '::1'):
            n = int(self.headers.get('Content-Length', 0))
            if not HANDPOSE.is_file(): return self.reply({'error': '手势识别还没有编译，见 handpose.swift'}, 503)
            if not 0 < n <= 2_000_000: return self.reply({'error': 'body too large'}, 413)
            try: return self.reply(HANDS.find(self.rfile.read(n)))
            except (OSError, ValueError): return self.reply({'error': '手势识别没有响应'}, 503)
        if self.path == '/sim/trace' and self.client_address[0] in ('127.0.0.1', '::1'):
            # What the hands did in the simulator, by name only: taken, let go, used. No picture, no sound. Kept on this machine to find out why something went wrong.
            n = int(self.headers.get('Content-Length', 0))
            try: rows = json.loads(self.rfile.read(n)) if 0 < n <= 20_000 else []
            except ValueError: rows = []
            with open(LOCAL / ('mr_sim_trace.jsonl' if PORT == 8795 else 'mr_sim_trace_test.jsonl'), 'a') as f:
                for r in rows[:100] if isinstance(rows, list) else []: f.write(json.dumps({'at': datetime.datetime.now().isoformat(timespec='seconds'), 'e': str(r)[:160]}, ensure_ascii=False) + '\n')
            return self.reply({'ok': True})
        if self.path == '/v1/story':
            try:
                n = int(self.headers.get('Content-Length', 0)); t0 = time.perf_counter(); q = json.loads(self.rfile.read(n)) if 0 < n <= 20_000 else {}
                line = story.react(q); ms = round((time.perf_counter() - t0) * 1000); log(dict(story=q.get('change'), beat=(q.get('beat') or {}).get('title'), line=line, ms=ms)); return self.reply({'line': line, 'ms': ms})
            except (ValueError, KeyError, TypeError, AttributeError): return self.reply({'error': '请求无法处理'}, 422)
            except OSError: return self.reply({'error': '语言模型没有响应，请确认 Ollama 在运行'}, 503)
        if self.path == '/v1/voice':
            try:
                n = int(self.headers.get('Content-Length', 0)); q = json.loads(self.rfile.read(n)) if 0 < n <= 4000 else {}
                wav = voice.speak(q.get('text'), str(q.get('name') or '')[:20], str(q.get('look') or '')[:160], voice.plain(q.get('temper'))[:30]); return self.reply(wav, 200, 'audio/wav') if wav else self.reply({'error': '这台电脑没有中文声音'}, 503)
            except (ValueError, AttributeError): return self.reply({'error': '请求无法处理'}, 422)
            except (OSError, subprocess.SubprocessError): return self.reply({'error': '没有读出来'}, 503)
        m = re.fullmatch(r'/v1/worlds/(w[0-9a-f]{8})', self.path)
        if m:                                                                         # the headset has played the new story through and goes in
            w = WORLDS.all.get(m[1])
            if not w or not w['world']: return self.reply({'error': 'not found'}, 404)
            KEPT.keep(m[1], w['ask'], w['world']); warm_up(w['world']); return self.reply({'ok': True})
        if self.path in ('/v1/card', '/v1/world'):
            try:
                n = int(self.headers.get('Content-Length', 0)); t0 = time.perf_counter()
                if not 0 < n <= 200_000: return self.reply({'error': 'body too large'}, 413)
                q = json.loads(self.rfile.read(n)); manifest = q.get('manifest') if isinstance(q.get('manifest'), dict) else {}
                if self.path == '/v1/world':
                    w = WORLDS.request(str(q.get('ask', '')), manifest); log(dict(world=q.get('ask'), started=bool(w)))
                    return self.reply(WORLDS.view(w['id']) if w else {'error': '上一个故事还在做'})
                out = powers.card(q.get('name'), q.get('text'), manifest, models()); out = {**out, 'ms': round((time.perf_counter() - t0) * 1000)}
                log(dict(card=q.get('name'), text=q.get('text'), out=out)); return self.reply(out)
            except (ValueError, KeyError, TypeError, AttributeError) as e: return self.reply({'error': '请求无法处理：' + str(e)[:100]}, 422)
            except OSError: return self.reply({'error': '语言模型没有响应，请确认 Ollama 在运行'}, 503)
        if self.path == '/v1/companion':
            try:
                n = int(self.headers.get('Content-Length', 0)); t0 = time.perf_counter()
                if not 0 < n <= 200_000: return self.reply({'error': 'body too large'}, 413)
                q = json.loads(self.rfile.read(n)); out = companion.think(q); out['ms'] = round((time.perf_counter() - t0) * 1000)
                log(dict(companion=q.get('order'), why=q.get('why'), note=q.get('note'), out=out)); return self.reply(out)
            except (ValueError, KeyError, TypeError, AttributeError) as e: return self.reply({'error': '请求无法处理：' + str(e)[:100]}, 422)
            except OSError: return self.reply({'error': '语言模型没有响应，请确认 Ollama 在运行'}, 503)
        if self.path != '/v1/utterance': return self.reply({'error': 'not found'}, 404)
        try:
            n = int(self.headers.get('Content-Length', 0))
            if not 0 < n <= 4_000_000: return self.reply({'error': 'body too large'}, 413)
            q = json.loads(self.rfile.read(n)); t0 = time.perf_counter(); timing = {}
            text = str(q.get('text', '')).strip(); manifest = q.get('manifest') or {}
            if not text and q.get('audio_b64'):
                if not ASR_OK: return self.reply({'error': '语音识别没有加载'}, 503)
                # Names from the room and the story help the recogniser: 蜜贼 otherwise comes back as 密贼 or 逆贼.
                near = [str(w)[:8] for w in (q.get('words') if isinstance(q.get('words'), list) else [])[:14] if re.fullmatch(r'[\u4e00-\u9fff]{2,8}', str(w))]; hint = '，'.join(dict.fromkeys([*near, *(str(e.get('name', '')) for e in manifest.get('effects', []) if isinstance(e, dict))]))
                try:
                    text, info = SPEECH.submit(asr.recognize, base64.b64decode(q['audio_b64']), hint, True, LOCAL / 'mr_last_mic.wav').result(timeout=90); timing['asr_ms'] = info['ms']
                    text = mend(strip_hint_echo(text, hint.split('，')))
                except ValueError as e:
                    log(dict(game=q.get('game'), rejected=str(e))); return self.reply({'text': '', 'commands': [], 'say': '没听清，再说一次。', 'unheard': True, 'silent': '没有听到' in str(e), 'timing': timing})                # silent: nobody spoke, the fingers only happened to meet
            if not text: return self.reply({'error': '没有内容'}, 400)
            self.reply(respond(q, text, timing, t0))
        except (ValueError, KeyError, TypeError) as e: self.reply({'error': '请求无法处理：' + str(e)[:100]}, 422)
        except OSError: self.reply({'error': '语言模型没有响应，请确认 Ollama 在运行'}, 503)
        except Exception as e:
            print('utterance failed:', type(e).__name__, e, flush=True); self.reply({'error': '服务内部错误'}, 500)


if __name__ == '__main__':
    PORT = int(sys.argv[sys.argv.index('--port') + 1]) if '--port' in sys.argv else PORT                                   # tests run beside the player's own service
    if '--worlds' in sys.argv: KEPT.home = LOCAL / Path(sys.argv[sys.argv.index('--worlds') + 1]).name                    # tests keep their stories apart from the player's
    lan = '--lan' in sys.argv; signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))      # so that forge.py can end its 3D tool
    TOKEN = TOKEN_FILE.read_text().strip() if TOKEN_FILE.is_file() else secrets.token_urlsafe(18)
    TOKEN_FILE.write_text(TOKEN); os.chmod(TOKEN_FILE, 0o600)
    ASR_OK = False
    if '--no-asr' not in sys.argv:
        try:
            import asr; SPEECH.submit(asr.load).result(); ASR_OK = True
        except Exception as e: print('speech recognition unavailable:', type(e).__name__, e, flush=True)
    if '--no-forge' not in sys.argv: FORGE = forge_module.Forge(lambda *a: print(*a, flush=True))
    if '--no-voice-model' not in sys.argv: voice.SPEAKER.start()
    host = '0.0.0.0' if lan else '127.0.0.1'
    print(f'Linchang service on {host}:{PORT}  models={len(models())}  asr={ASR_OK}  forge={bool(FORGE and FORGE.ready)}  token file={TOKEN_FILE}', flush=True)
    ThreadingHTTPServer((host, PORT), Handler).serve_forever()
