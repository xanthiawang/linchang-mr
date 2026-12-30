"""Standing rules: "捡到三个星星就把假人冻住十秒", "每隔五秒来一个金币".

The player states a rule in one sentence. The language model turns it into ONE event-condition-action rule,
and its output is constrained by a JSON Schema built from what the game opened, so it cannot name an event,
state, effect, target, model or surface that is not on the list. check_rule() then validates everything again
and builds the rule that is sent to the headset, where a fixed interpreter runs it. No code is generated.

A rule has
  when        one trigger: collect (the player picks up a prop), spawn (a prop the player asked for appears),
              timer (after or every N seconds), or an event the game raises
  conditions  up to two comparisons that must hold when the trigger happens
  actions     one to three of: an effect on the player, an effect on a registered game object, create library
              models, remove props of one model, show a line of text
Rules never trigger each other: what a rule does raises no event. That removes loops by construction.

Rules are on only when the game's manifest lists events. Older clients send none and are not affected.
"""
import contextlib, hashlib, json, re, time, urllib.request
from pathlib import Path
import fixed_rules, quick

MODEL = 'qwen3:14b'
OPTIONS = {'temperature': 0, 'seed': 17, 'num_ctx': 8192, 'num_predict': 500}
PROMPT_VERSION = 5
# Which way a rule is made. "fixed": common spoken forms are read by fixed_rules.py without the language model.
# "short": the first pass writes shorter field names and no rule name. "why": the second pass writes a reason first.
# The four ways are compared in rules_test/latency.py; the values here are the ones the service uses.
WAY = {'fixed': True, 'short': False, 'why': True}
SPECIAL = ('collect', 'spawn', 'timer')            # events the SDK raises itself; the rest are raised by the game
COMPARE = {'>=': '不少于', '<=': '不多于', '==': '等于', '>': '多于', '<': '少于', '!=': '不等于'}
SURFACE_CN = {'table': '桌子', 'sofa': '沙发', 'floor': '地板', 'wall': '墙', 'bed': '床', 'chair': '椅子', 'cabinet': '柜子'}
# Words with which a player names a trigger. A sentence without any of them states only a condition (分数到五分就…).
TRIGGER_WORD = re.compile(r'捡|拿|吃|收|摸|碰|撞|放|来|出现|生成|变出|秒|分钟|每隔|每过')
# A sentence is tried as a rule only when it carries one of these markers. Anything else goes the usual way.
RULE_HINT = re.compile(r'每当|每次|每回|每隔|每过|每\s*\d|只要|一旦|如果|要是|假如|的时候|[时后]就|(?:之后|以后).{0,6}(?:就|都|会)'
                       r'|(?:\d+|[一二两三四五六七八九十半]+)\s*(?:秒|分钟)钟?(?:之后|以后|后)|.{2,}就.{2,}|规则'
                       r'|.{2,}时[，,]|的话|(?:多于|少于|超过|达到|不少于|不多于|低于|高于|不到|满).{0,10}(?:时|就|，|,)|以后.{0,4}每')

SYSTEM = """You turn ONE sentence from the player of a mixed-reality game into a standing rule, using only what the game has opened. Return one JSON object.
"type" comes first:
"rule"   the player states something that should happen LATER or REPEATEDLY when a condition is met (每当、每次、只要、一…就、…的时候、如果…就、每隔N秒、N秒后).
"other"  the player wants something done right now, or is chatting. A sentence that asks to create or place a prop now (放、来、给我、生成、变出) is "other" even when it goes on to say what touching, eating or picking up THAT prop does: 来两只小鸡，吃掉以后我变小 and 在我前面放一个火把，碰到它我就跑得更快 are both "other". Changing the thing the player points at is "other" too.
"cannot" the player states a rule, but nothing the game opened can express it. Give a short Chinese explanation in "reason".
For "other" and "cannot" leave the remaining fields out.

"said_trigger" repeats, in the player's own words, WHEN the rule should act (捡到钥匙、每隔二十秒、我拍手). "said_action" repeats what should then happen (我跑得更快、来一个火把).
"when" is the trigger. "event" is the id from EVENTS whose meaning is said_trigger, or "none" when no event means that. 拍手、看到我、天黑、跳起来、说一句话、别的东西碰到道具 are not events unless EVENTS lists them. An effect is not an event. Never choose the nearest event: a wrong trigger is worse than no rule.
 collect  the player picks up a prop. "kind" is the model from MODELS, or "" for any prop.
 spawn    a prop appears because the player asked for it. "kind" as above.
 timer    time passes. "seconds" is the wait. "repeat" is true for 每隔N秒 and false for N秒后. 半分钟 is 30, 一分钟 is 60.
 any other id is an event the game raises, with no further fields.
 "kind" stays "" unless the player names which prop.
 When the player gives a condition but names no trigger (如果房间里的X超过三个就…、分数到五分就…), the trigger is the event that changes that number: alive:<model> changes on spawn of that model, count:<model> changes on collect of that model, and for state:<id> read its description in STATE.
"if" holds zero, one or two conditions that must all be true at the moment of the trigger. "left" is one of the listed names: count:<model> is how many props of that model the player has picked up so far, alive:<model> is how many are in the room at that moment, state:<id> is a number the game reports (see STATE). 捡到三个星星就… is when collect star, if count:star >= 3. 超过、多于 N is > N. 到、达到、满、不少于 N is >= N. 少于、低于 N is < N. 没有 is == 0. A count that no listed name keeps (第三次碰到…、拍了五下) cannot be expressed: use event "none".
"do" holds one to three actions:
 {"op":"effect","effect":"<id from EFFECTS>","amount":1.5,"seconds":8} acts on the player.
 {"op":"effect","effect":"<id from TARGET_EFFECTS>","target":"<id from TARGETS>","amount":1.5,"seconds":8} acts on that game object. A target effect always needs its target.
 {"op":"spawn","model":"<MODELS>","count":1,"at":"front"} creates props. "at" is "front" or "surface:<id>" for a surface from SURFACES that the player names (桌子上、地上、墙上、沙发上).
 {"op":"remove","kind":"<model, or empty for every prop>"} removes props.
 {"op":"say","text":"一句中文"} shows a line of text.
 {"op":"none"} when no effect's description does what said_action says. 飞起来、逃跑、吃掉、开门、追我 are not actions unless an effect says so. Never choose the nearest effect.
 Read each effect's description to choose amount. Keep the player's numbers. Defaults: amount 1.5, seconds 8, count 1.
"once" is true when the rule should work a single time (第一次…、到了N个就…、N秒后…) and false when it keeps working (每次、每当、只要、每隔).
"name" is a Chinese name of at most 8 characters.
Examples, with a game that has EVENTS collect, spawn, timer, door_reached; STATE hp; EFFECTS speed; TARGET_EFFECTS stop; TARGETS npc_2; MODELS key, torch.
每次捡到钥匙我就跑得更快 -> {"type":"rule","said_trigger":"捡到钥匙","said_action":"我跑得更快","name":"钥匙加速","when":{"event":"collect","kind":"key"},"if":[],"do":[{"op":"effect","effect":"speed","amount":1.5,"seconds":8}],"once":false}
捡到两把钥匙就让守卫停十秒 -> {"type":"rule","said_trigger":"捡到两把钥匙","said_action":"让守卫停十秒","name":"两钥匙停守卫","when":{"event":"collect","kind":"key"},"if":[{"left":"count:key","cmp":">=","right":2}],"do":[{"op":"effect","effect":"stop","target":"npc_2","amount":1,"seconds":10}],"once":true}
每隔二十秒来一个火把 -> {"type":"rule","said_trigger":"每隔二十秒","said_action":"来一个火把","name":"定时火把","when":{"event":"timer","seconds":20,"repeat":true},"if":[],"do":[{"op":"spawn","model":"torch","count":1,"at":"front"}],"once":false}
走到门口的时候，如果血量低于三，就显示快跑 -> {"type":"rule","said_trigger":"走到门口，血量低于三","said_action":"显示快跑","name":"门口警告","when":{"event":"door_reached"},"if":[{"left":"state:hp","cmp":"<","right":3}],"do":[{"op":"say","text":"快跑"}],"once":false}
如果房间里的火把多于四个，就把火把都删掉 -> {"type":"rule","said_trigger":"房间里的火把多于四个","said_action":"把火把都删掉","name":"火把太多","when":{"event":"spawn","kind":"torch"},"if":[{"left":"alive:torch","cmp":">","right":4}],"do":[{"op":"remove","kind":"torch"}],"once":false}
每次我吹口哨就来一把钥匙 -> {"type":"rule","said_trigger":"我吹口哨","said_action":"来一把钥匙","name":"口哨钥匙","when":{"event":"none"},"if":[],"do":[{"op":"spawn","model":"key","count":1,"at":"front"}],"once":false}
捡到火把就让守卫睡着 -> {"type":"rule","said_trigger":"捡到火把","said_action":"让守卫睡着","name":"火把催眠","when":{"event":"collect","kind":"torch"},"if":[],"do":[{"op":"none"}],"once":false}
给我一个火把，拿到以后我跑得更快 -> {"type":"other"}"""

VERIFY = """A player of a game asked for a standing rule in one Chinese sentence, PLAYER. The game built a rule, BUILT. Decide two things and return one JSON object.
"why": one short Chinese sentence, written first.
"same_trigger": is the moment at which BUILT acts the moment the player described?
 false when it is a different kind of moment: the player said 拍手 and BUILT acts when the player touches something; the player said 看到我 and BUILT acts when a prop is picked up; the player said 第三次 and nothing in BUILT counts that.
 true when BUILT acts on picking up or creating the prop the player named, on the time the player gave, or on the game event the player described. Also true when the player gave only a number to reach (分数到五分、房间里没有星星了、苹果超过三个) and BUILT acts when a prop is picked up or appears with that number as its condition: that is the moment the number changes.
"same_action": is what BUILT does the kind of thing the player asked for, done to the same thing?
 false when it is a different or weaker thing: the player said 飞起来 and BUILT makes the player jump; the player said 逃跑 or 吃掉 or 开门 and BUILT does something else.
 true when the effect's description covers what the player said. An effect that multiplies size, whatever it is called (变大变小, 缩放), covers 变大, 变小, 两倍大 and 三倍大: the player said 让假人变小 and BUILT uses the effect 变大变小 on 假人 with amount 0.5, which is true.
Do not compare durations, amounts or whether the rule works once or many times. Those are checked elsewhere."""

def enabled(manifest):
    return bool(ids(manifest, 'events'))


def ids(manifest, key):
    return [e['id'] for e in manifest.get(key, []) if isinstance(e, dict) and isinstance(e.get('id'), str) and re.fullmatch(r'[A-Za-z0-9_]{1,40}', e['id'])]


def schema(manifest, lib, surfaces):
    """The shape the model's answer must have. Every name is an enum taken from the manifest, the model library or the room."""
    kinds = [''] + sorted(lib)
    lefts = [f'{p}:{k}' for p in ('count', 'alive') for k in sorted(lib)] + ['state:' + s for s in ids(manifest, 'states')]
    cond = {'type': 'object', 'properties': {'left': {'enum': lefts or ['none']}, 'cmp': {'enum': list(COMPARE)}, 'right': {'type': 'number'}}, 'required': ['left', 'cmp', 'right']}
    act = {'type': 'object', 'properties': {
        'op': {'enum': ['effect', 'spawn', 'remove', 'say', 'none']},
        'effect': {'enum': ids(manifest, 'effects') + ids(manifest, 'target_effects') or ['none']},
        'target': {'enum': ids(manifest, 'targets') or ['none']},
        'amount': {'type': 'number'}, 'seconds': {'type': 'number'},
        'model': {'enum': sorted(lib) or ['none']}, 'count': {'type': 'integer'},
        'at': {'enum': ['front'] + ['surface:' + s['id'] for s in surfaces or []]},
        'kind': {'enum': kinds}, 'text': {'type': 'string'}}, 'required': ['op']}
    return {'type': 'object', 'properties': {
        'type': {'enum': ['rule', 'other', 'cannot']}, 'reason': {'type': 'string'}, 'said_trigger': {'type': 'string'}, 'said_action': {'type': 'string'}, 'name': {'type': 'string'},
        'when': {'type': 'object', 'properties': {'event': {'enum': ids(manifest, 'events') + ['none']}, 'kind': {'enum': kinds}, 'seconds': {'type': 'number'}, 'repeat': {'type': 'boolean'}}, 'required': ['event']},
        'if': {'type': 'array', 'maxItems': 2, 'items': cond}, 'do': {'type': 'array', 'maxItems': 3, 'items': act}, 'once': {'type': 'boolean'}},
        'required': ['type']}


def num(v, lo, hi, default):
    try: v = float(v)
    except (TypeError, ValueError): return default
    return max(lo, min(hi, v))


def cn(model):
    """The Chinese word for a library model, for the read-back."""
    return quick.NAMES.get(model, [model])[0] if model else '道具'


def key_of(rule):
    core = {k: rule[k] for k in ('when', 'conditions', 'actions', 'once')}
    return hashlib.sha1(json.dumps(core, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:10]


def check_rule(raw, text, manifest, lib, surfaces, active):
    """Validate the model's rule against the manifest. Returns (rule or None, what to tell the player).
    A rule with any invalid part is refused as a whole: dropping one condition or action would change its meaning."""
    limits = manifest.get('limits', {})
    events = {e['id']: e for e in manifest.get('events', []) if isinstance(e, dict) and 'id' in e}
    effects = {e['id']: e for e in manifest.get('effects', []) if isinstance(e, dict) and 'id' in e}
    target_effects = {e['id']: e for e in manifest.get('target_effects', []) if isinstance(e, dict) and 'id' in e}
    targets = {e['id']: e for e in manifest.get('targets', []) if isinstance(e, dict) and 'id' in e}
    states = {e['id']: e for e in manifest.get('states', []) if isinstance(e, dict) and 'id' in e}
    surface_by_id = {s['id']: s for s in surfaces or []}
    refuse = lambda why: (None, '没有添加规则。' + why)
    w = raw.get('when') if isinstance(raw.get('when'), dict) else {}
    event = w.get('event'); said = lambda k: re.sub(r'[“”"「」\s]', '', str(raw.get(k) or ''))[:20]
    if event == 'none': return refuse(f'这个游戏没有“{said("said_trigger") or "这个"}”这种触发时机。')
    if any(isinstance(a, dict) and a.get('op') == 'none' for a in raw.get('do') if isinstance(raw.get('do'), list)): return refuse(f'这个游戏做不到“{said("said_action") or "这件事"}”。')
    if event not in events: return refuse('没听出什么时候触发。')
    named = {k for k, names in quick.NAMES.items() if any(n in text for n in names)}                 # the library props the player's sentence names
    numbers = {quick.number(m) for m in re.findall(quick.NUM, text)} - {None}
    when = {'event': event, 'kind': '', 'seconds': 0, 'repeat': False}
    if event in ('collect', 'spawn'):
        if w.get('kind') not in (None, '') and w['kind'] not in lib: return refuse('模型库里没有这种道具。')
        when['kind'] = w.get('kind') or ''
        if when['kind'] not in named: when['kind'] = ''                    # the player named no such prop, so the rule is about any prop
    elif event == 'timer':
        seconds = num(w.get('seconds'), 0, 3600, 0)
        if seconds <= 0: return refuse('没听出要等多少秒。')
        when['seconds'] = max(float(limits.get('min_timer_seconds', 2)), seconds); when['repeat'] = w.get('repeat') is True
    conditions = []
    for c in raw.get('if') if isinstance(raw.get('if'), list) else []:
        left = c.get('left') if isinstance(c, dict) else None; kind, _, name = (left or '').partition(':')
        if not (kind in ('count', 'alive') and name in lib or kind == 'state' and name in states) or c.get('cmp') not in COMPARE: return refuse('条件里有这个游戏不认识的东西。')
        cmp, right = c['cmp'], num(c.get('right'), -9999, 9999, 0)
        # "In the room" and "picked up so far" are different counts, and the model sometimes swaps them. The player's words decide.
        in_room = re.search(r'房间里|屋里|场上|剩下|还剩|还有|没有.{0,6}了', text); picked = re.search(r'捡到|捡了|捡满|捡够|收集|吃了|吃到|拿到', text)
        if kind == 'count' and in_room and not picked: left = 'alive:' + name
        if kind == 'alive' and picked and not in_room: left = 'count:' + name
        # 超过三个 is "more than 3". The model often writes "at least 3" for it; the player's own word decides.
        if cmp == '>=' and right in numbers and re.search(r'超过|多于|大于|高于|不止', text) and not re.search(r'达到|不少于|至少|满', text): cmp = '>'
        if cmp == '<=' and right in numbers and re.search(r'少于|低于|小于|不到|不足', text) and not re.search(r'不多于|至多|最多', text): cmp = '<'
        conditions.append({'left': left, 'cmp': cmp, 'right': right})
    if len(conditions) > 2: return refuse('条件太多，最多两个。')
    # A sentence that gives only a condition names no trigger, and the model then guesses one. The condition itself says
    # when to look: a picked-up count changes on pickup, a count in the room grows on creation and shrinks on pickup,
    # and a game state changes on the event the game declared for it.
    if len(conditions) == 1 and event in ('collect', 'spawn') and not TRIGGER_WORD.search(str(raw.get('said_trigger') or text)):
        kind, _, name = conditions[0]['left'].partition(':')
        if kind == 'count': when.update(event='collect', kind=name)
        elif kind == 'alive': when.update(event='spawn' if conditions[0]['cmp'] in ('>', '>=') else 'collect', kind=name)
        elif states[name].get('changes_on') in events: when.update(event=states[name]['changes_on'], kind='')
        event = when['event']
    actions = []; max_seconds = float(limits.get('max_effect_seconds', 60))
    for a in raw.get('do') if isinstance(raw.get('do'), list) else []:
        if not isinstance(a, dict): return refuse('动作的格式不对。')
        blank = {'op': a.get('op'), 'effect': '', 'target': '', 'amount': 1.0, 'seconds': 0.0, 'model': '', 'count': 1, 'at': 'front', 'kind': '', 'text': ''}
        if a.get('op') == 'effect':
            target = a.get('target') or ''
            if target:
                if a.get('effect') not in target_effects or target not in targets: return refuse('这个游戏没有开放对这个物体做这件事。')
            elif a.get('effect') in target_effects: return refuse('没听出要对哪个物体做这件事。')
            elif a.get('effect') not in effects: return refuse('这个游戏没有开放这个效果。')
            info = (target_effects if target else effects)[a['effect']]
            seconds = 0.0 if info.get('instant') else num(a.get('seconds'), 0.5, max_seconds, 8)       # an instant effect has no duration
            actions.append({**blank, 'effect': a['effect'], 'target': target, 'amount': num(a.get('amount'), 0.05, 20, 1.5), 'seconds': seconds})
        elif a.get('op') == 'spawn':
            at = a.get('at') or 'front'
            if not manifest.get('allow_spawn', True) or a.get('model') not in lib: return refuse('模型库里没有要生成的东西。')
            if at != 'front' and not (at.startswith('surface:') and at[8:] in surface_by_id): return refuse('房间里没有找到要放的地方。')
            actions.append({**blank, 'model': a['model'], 'count': int(num(a.get('count'), 1, int(limits.get('max_props_per_command', 10)), 1)), 'at': at})
        elif a.get('op') == 'remove':
            if a.get('kind') not in (None, '') and a['kind'] not in lib: return refuse('模型库里没有要删除的东西。')
            actions.append({**blank, 'kind': a.get('kind') or ''})
        elif a.get('op') == 'say':
            line = re.sub(r'\s+', ' ', str(a.get('text') or '')).strip()[:40]
            if not line: return refuse('没听出要显示什么。')
            actions.append({**blank, 'text': line})
        else: return refuse('动作的格式不对。')
    if not 1 <= len(actions) <= 3: return refuse('没听出要做什么。')
    # The sentence broke off before it named the thing (就来一个). The model fills the gap with a guess, so ask instead.
    if any(a['op'] == 'spawn' and a['model'] not in named for a in actions) and re.search(rf'(?:放|来|生成|变出|加|挂|摆)(?:{quick.NUM})?{quick.UNIT}?[。，！？,.!?\s]*$', text): return refuse('没听清要放什么，请再说一次。')
    once = raw.get('once') is True or (event == 'timer' and not when['repeat'])
    if event != 'timer':
        # "Only once" needs a reason in the sentence: the word itself, or a threshold being reached. 每次 and 只要 mean every time.
        if re.search(r'每次|每当|每回|每一次|只要', text): once = False
        elif once and not (re.search(r'第一次|头一次|首次|只.{0,3}一次', text) or any(c['cmp'] in ('>=', '>', '==') for c in conditions)): once = False
    rule = {'name': re.sub(r'\s+', '', str(raw.get('name') or ''))[:12], 'text': text[:80], 'when': when, 'conditions': conditions, 'actions': actions,
            'once': once, 'cooldown': 0.0 if event == 'timer' else 0.5}
    rule['id'] = key_of(rule)
    active = active or []
    if any(r.get('id') == rule['id'] for r in active): return None, '已经有这条规则了。'
    if len(active) >= int(limits.get('max_rules', 8)): return refuse(f'规则已经有 {len(active)} 条，先说“撤销”去掉一条。')

    # The read-back is built from the validated rule, so it says what will actually happen.
    if event == 'collect': trigger = f'捡到{cn(when["kind"])}'
    elif event == 'spawn': trigger = f'出现{cn(when["kind"])}'
    elif event == 'timer': trigger = f'每隔 {when["seconds"]:g} 秒' if when['repeat'] else f'{when["seconds"]:g} 秒后'
    else: trigger = str(events[event].get('name') or event)
    if event != 'timer': trigger = ('第一次' if once and not conditions else '每次') + trigger
    def left_cn(left):
        kind, _, name = left.partition(':')
        return f'已经捡到的{cn(name)}' if kind == 'count' else f'房间里的{cn(name)}' if kind == 'alive' else str(states[name].get('name') or name)
    cond = '，而且' + '、'.join(f'{left_cn(c["left"])}{COMPARE[c["cmp"]]} {c["right"]:g}' for c in conditions) if conditions else ''
    def called(info, a):
        # The word a player would use for this amount: 变小 for 0.5, where the effect's own name is 变大变小.
        worth = [(w.split('=')[0], float(w.split('=')[1])) for w in info.get('words') or [] if re.fullmatch(r'[^=]+=\d+(\.\d+)?', str(w))]
        if not worth: return info.get('name') or a['effect']
        same = [x for x in worth if (x[1] < 1) == (a['amount'] < 1)] or worth; word, usual = min(same, key=lambda x: abs(x[1] - a['amount']))
        return word if usual == a['amount'] else f'{word}（{a["amount"]:g} 倍）'
    def act_cn(a):
        length = f' {a["seconds"]:g} 秒' if a['seconds'] else ''
        if a['op'] == 'effect' and a['target']: return f'让{targets[a["target"]].get("name") or a["target"]}{called(target_effects[a["effect"]], a)}{length}'
        if a['op'] == 'effect': return f'让你{effects[a["effect"]].get("name") or a["effect"]}{length}'
        if a['op'] == 'spawn':
            label = surface_by_id[a['at'][8:]].get('label', '') if a['at'] != 'front' else ''
            return f'在{"你面前" if a["at"] == "front" else SURFACE_CN.get(label, label or "表面") + "上"}放 {a["count"]} 个{cn(a["model"])}'
        if a['op'] == 'remove': return f'删掉所有{cn(a["kind"])}'
        return f'显示「{a["text"]}」'
    if not rule['name']:                                 # a short name for the rules panel: 拍手→星星
        first = actions[0]; short = cn(first['model']) if first['op'] == 'spawn' else '删' + cn(first['kind']) if first['op'] == 'remove' else first['text'][:6] if first['op'] == 'say' \
            else called((target_effects if first['target'] else effects)[first['effect']], first)
        rule['name'] = re.sub(r'\s|^每次|^第一次', '', trigger)[:7] + '→' + short
    rule['description'] = f'{trigger}{cond}，就{"，再".join(act_cn(a) for a in actions)}{"，只生效一次" if once and event != "timer" else ""}'
    # What the second pass is shown: the trigger and the actions with the game's own descriptions, without defaults.
    def act_plain(a):
        if a['op'] == 'effect':
            info = (target_effects if a['target'] else effects)[a['effect']]
            who = targets[a['target']].get('name') if a['target'] else '玩家'
            return {'does': f"effect on {who}: {info.get('name')}", 'effect_description': info.get('description', ''), 'amount': a['amount']}
        return {'does': act_cn(a)}
    rule['plain'] = {'acts_when': trigger.replace('每次', '').replace('第一次', '') + (f"（{events[event].get('description', '')}）" if event not in SPECIAL else ''),
                     'condition': cond.lstrip('，而且') or 'none', 'actions': [act_plain(a) for a in actions]}
    return rule, f'已添加规则「{rule["name"]}」。{rule["description"]}。说“撤销”可以取消。'


HOLD = contextlib.nullcontext                      # forge.py puts in a pause of the 3D tool, so that the player's sentence gets the whole GPU
CALLS = []                                         # token counts and times Ollama reports, read by rules_test/latency.py


def ask(system, user, form, predict=500, **options):
    req = dict(model=MODEL, stream=False, think=False, format=form, keep_alive='30m', options={**OPTIONS, 'num_predict': predict, **options},
               messages=[dict(role='system', content=system), dict(role='user', content=json.dumps(user, ensure_ascii=False))])
    with HOLD(), urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:11434/api/chat', json.dumps(req).encode(), {'Content-Type': 'application/json'}), timeout=120) as r:
        d = json.load(r)
    CALLS.append({k: d.get(k, 0) for k in ('prompt_eval_count', 'prompt_eval_duration', 'eval_count', 'eval_duration', 'load_duration')}); del CALLS[:-50]
    return json.loads(d['message']['content'])


# The first pass with shorter field names and no rule name: fewer words for the model to write.
SHORT = {'said_trigger': 'trig', 'said_action': 'act'}
SYSTEM_SHORT = re.sub(r'"name":"[^"]*",', '', SYSTEM).replace('"name" is a Chinese name of at most 8 characters.\n', '')
for _long, _short in SHORT.items(): SYSTEM_SHORT = SYSTEM_SHORT.replace(_long, _short)


def schema_short(manifest, lib, surfaces):
    form = schema(manifest, lib, surfaces); p = form['properties']
    form['properties'] = {SHORT.get(k, k): v for k, v in p.items() if k != 'name'}
    return form


def plain_manifest(manifest, key):
    """What the language model sees of a manifest list. "words" and "unit" are for fixed_rules.py only."""
    return [{k: v for k, v in e.items() if k not in ('words', 'unit', 'story', 'story_low')} for e in manifest.get(key, []) if isinstance(e, dict)]


def verify(text, plain):
    """A second pass: does the rule that was built act at the moment, and do the kind of thing, the player said?
    The first pass can only pick from the game's list, so for a request the game cannot express it tends to pick
    the nearest entry. This pass is there to catch that. It does not judge numbers; check_rule handles those."""
    form = {'type': 'object', 'properties': {'why': {'type': 'string'}, 'same_trigger': {'type': 'boolean'}, 'same_action': {'type': 'boolean'}},
            'required': ['why', 'same_trigger', 'same_action']}
    system = VERIFY
    if not WAY['why']:                             # two booleans and no reason: about 8 words to write instead of 45
        system = VERIFY.replace('"why": one short Chinese sentence, written first.\n', '')
        form = {'type': 'object', 'properties': {k: {'type': 'boolean'} for k in ('same_trigger', 'same_action')}, 'required': ['same_trigger', 'same_action']}
    v = ask(system, {'PLAYER': text[:200], 'BUILT': plain}, form, 120)
    return v.get('same_trigger') is True and v.get('same_action') is True, v


# ---------- cache: a sentence that already produced a valid rule skips the language model ----------
class Cache:
    def __init__(self, path):
        self.path = Path(path)
        try: self.data = json.loads(self.path.read_text())
        except (OSError, ValueError): self.data = {}
        self.data.setdefault('raw', {}); self.data.setdefault('by_rule', {})

    def save(self):
        try: self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=1))
        except OSError: pass

    @staticmethod
    def key(text, manifest, lib, surfaces):
        opened = {k: sorted(ids(manifest, k)) for k in ('events', 'states', 'effects', 'target_effects', 'targets')}
        blob = json.dumps([PROMPT_VERSION, MODEL, quick.normalise(text), opened, sorted(lib), sorted(s['id'] for s in surfaces or [])], ensure_ascii=False, sort_keys=True)
        return hashlib.sha1(blob.encode()).hexdigest()

    def forget_rule(self, rule_id):
        """The player undid this rule, so the sentence that made it is asked afresh next time."""
        k = self.data['by_rule'].pop(rule_id, None)
        if k: self.data['raw'].pop(k, None); self.save()


def plan_rule(text, manifest, lib, surfaces, active, cache=None, use_cache=True):
    """Returns None when the sentence is not a rule, so the caller continues the usual way. Otherwise
    {'result': {'commands': [...], 'say': ...}, 'timing': {...}}."""
    t = time.perf_counter(); timing = {'rule': True}
    k = cache.key(text, manifest, lib, surfaces) if cache else None
    raw = fixed_rules.parse(text, manifest, lib, surfaces) if WAY['fixed'] else None
    if raw is not None: timing['fixed'] = True      # the whole sentence was read, word by word, so no second look is needed
    elif cache and use_cache: raw = cache.data['raw'].get(k)
    if raw is not None and 'fixed' not in timing: timing['cache'] = True
    if raw is not None: pass
    else:
        seen = lambda key: plain_manifest(manifest, key)
        user = {'EVENTS': seen('events'), 'STATE': seen('states'), 'EFFECTS': seen('effects'), 'TARGET_EFFECTS': seen('target_effects'), 'TARGETS': seen('targets'), 'MODELS': lib,
                'SURFACES': surfaces or [], 'RULES_ALREADY_ON': [r.get('name') for r in active or []], 'PLAYER': text[:200]}
        if WAY['short']: raw = ask(SYSTEM_SHORT, user, schema_short(manifest, lib, surfaces)); raw.update({k: raw[s] for k, s in SHORT.items() if s in raw})
        else: raw = ask(SYSTEM, user, schema(manifest, lib, surfaces))
        timing['llm_ms'] = round((time.perf_counter() - t) * 1000)
    if raw.get('type') == 'other':
        # A sentence that opens with "when X" is never an order for now. If the game does not know that moment, say so instead of acting at once.
        m = re.match(r'(?!现在|这时|可以)([^，,。]{2,12}?)的?时候', text.strip())
        if m and not re.search(r'给我|来|放|变', m[1]): return {'result': {'commands': [], 'say': f'没有添加规则。这个游戏没有“{m[1]}”这种触发时机。'}, 'timing': timing, 'raw': raw}
        return None
    if raw.get('type') == 'cannot':
        return {'result': {'commands': [], 'say': '没有添加规则。' + (str(raw.get('reason') or '')[:80] or '这个游戏开放的事件和动作表达不了这条规则。')}, 'timing': timing, 'raw': raw}
    rule, say = check_rule(raw, text, manifest, lib, surfaces, active)
    if not rule: return {'result': {'commands': [], 'say': say}, 'timing': timing, 'raw': raw}
    description, plain = rule.pop('description'), rule.pop('plain'); rule['about'] = description
    if 'cache' not in timing and 'fixed' not in timing:
        # A rule that passes the second look is applied and remembered. One that does not is only offered: the player
        # hears what it would do and it starts when they say "就这样". Nothing the player did not ask for runs silently.
        t2 = time.perf_counter(); same, verdict = verify(text, plain); timing['verify_ms'] = round((time.perf_counter() - t2) * 1000)
        guessed = [a['model'] for a in rule['actions'] if a['op'] == 'spawn' and a['model'] not in {k for k, names in quick.NAMES.items() if any(n in text for n in names)}]
        if not same or guessed:                    # a thing the player did not name is offered, never added
            return {'result': {'commands': [{'op': 'rule_offer', 'rule': rule}], 'say': f'还没有添加。我能做到的最接近的规则是：{description}。如果就是这个意思，说“就这样”。'},
                    'timing': timing, 'raw': raw, 'verdict': verdict}
        if cache: cache.data['raw'][k] = raw; cache.data['by_rule'][rule['id']] = k; cache.save()
    return {'result': {'commands': [{'op': 'rule_add', 'rule': rule}], 'say': say}, 'timing': timing, 'raw': raw}
