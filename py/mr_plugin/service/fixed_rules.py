"""Standing rules in common spoken forms, read without the language model.

parse() takes one sentence and returns the same JSON the language model would return for it, or None. It answers only
when the WHOLE sentence fits: one or two triggers it knows, then one to three actions it knows, with nothing left over.
Anything else returns None and goes to the language model. The result still passes through rules.check_rule().

The words come from the game's manifest. Every effect, event, state and target may carry "words", the ways a player says it:
  {"id": "freeze", "name": "冻住", "words": ["冻住", "定住"]}     {"id": "grow", ..., "words": ["变大=2", "变小=0.5"]}
"变大=2" means that word stands for amount 2. Without "words" only the name is known.
"""
import re
import quick

N = quick.NUM
UNIT = r'(?:个|只|颗|棵|辆|把|朵|串|门|块|枚|座|尊|样|种)'
AFTER = r'(?:的时候|时候|的话|时|以后|之后|后)'
ALWAYS = r'(?:每次|每当|每回|每一次|只要|一旦|如果|要是|假如|当|第一次|头一次|首次)'
CMP = {'达到': '>=', '到了': '>=', '涨到': '>=', '到': '>=', '满': '>=', '不少于': '>=', '超过': '>', '多于': '>', '大于': '>', '高于': '>',
       '低于': '<', '少于': '<', '小于': '<', '不到': '<', '不多于': '<='}
COMPARE = '(' + '|'.join(sorted(CMP, key=len, reverse=True)) + ')'


def alternatives(words): return '(' + '|'.join(re.escape(w) for w in sorted(words, key=len, reverse=True)) + ')' if words else r'(?!)'


def spoken(entries):
    """{what the player says: (id, amount or None)} for a list of manifest entries."""
    out = {}
    for e in entries:
        if not isinstance(e, dict) or 'id' not in e: continue
        for w in (e.get('words') or []) + ([e['name']] if e.get('name') else []):
            word, _, amount = str(w).partition('=')
            if word and word not in out: out[word] = (e['id'], float(amount) if re.fullmatch(r'\d+(\.\d+)?', amount) else None)
    return out


def seconds_of(number, unit):
    v = 0.5 if number == '半' else quick.number(number)
    return None if v is None else v * (60 if unit.startswith('分') else 1)


class Reader:
    def __init__(self, manifest, lib, surfaces):
        self.things = {a: k for k, names in quick.NAMES.items() if k in lib for a in names}
        self.any = ('道具', '东西')
        self.effects = spoken(manifest.get('effects', [])); self.target_effects = spoken(manifest.get('target_effects', []))
        self.targets = spoken(manifest.get('targets', [])); self.states = spoken(manifest.get('states', []))
        self.events = {w: v for w, v in spoken([e for e in manifest.get('events', []) if isinstance(e, dict) and e.get('id') not in ('collect', 'spawn', 'timer')]).items()}
        self.state_info = {s['id']: s for s in manifest.get('states', []) if isinstance(s, dict) and 'id' in s}
        self.by_label = {}
        for s in surfaces or []: self.by_label.setdefault(s['label'], s['id'])
        self.THING = alternatives(list(self.things) + list(self.any))
        self.it = None                                     # what 它 refers to: the target named last
        self.kind = ''                                     # what 再放三个 refers to: the thing the trigger was about

    # ---------- when ----------
    def trigger(self, t):
        """One trigger at the start of t. Returns (when or None, condition or None, facts, rest) or None."""
        head = rf'^(?P<always>{ALWAYS})?(?:等)?我?(?P<quick>一|要是|只要|每次|第一次)?我?'
        always = lambda m: m['always'] in ('每次', '每当', '每回', '每一次', '只要') or m['quick'] in ('每次', '只要')
        first = lambda m: '第一次' in (m['always'], m['quick']) or m['always'] in ('头一次', '首次')
        m = re.match(rf'^(?:每隔|每过|每)(?P<n>半|{N})(?:个)?(?P<u>秒|分钟)钟?', t)
        if m and seconds_of(m['n'], m['u']): return {'event': 'timer', 'seconds': seconds_of(m['n'], m['u']), 'repeat': True}, None, {'marked': True}, t[m.end():]
        m = re.match(rf'^(?P<w>等|过)?(?P<n>半|{N})(?:个)?(?P<u>秒|分钟)钟?(?P<a>之后|以后|后)?', t)
        if m and (m['w'] or m['a']) and seconds_of(m['n'], m['u']): return {'event': 'timer', 'seconds': seconds_of(m['n'], m['u']), 'repeat': False}, None, {'marked': True, 'once': True}, t[m.end():]
        m = re.match(head + rf'(?P<verb>捡到|捡起|捡满|捡够|捡了|捡|拿到|拿起|吃到|收集到|收集)了?(?:(?P<n>{N})?(?P<u>{UNIT})的?|任何|任意)?{self.THING}了?(?P<a>{AFTER})?', t)
        if m:
            word = m[m.re.groups - 1]; kind = self.things.get(word, ''); n = quick.number(m['n']) if m['n'] else 1
            if n is None or n != int(n) or (n > 1 and (not kind or always(m))): return None     # "every two things" is not something a rule can count
            when = {'event': 'collect', 'kind': kind}
            if n > 1: return when, {'left': 'count:' + kind, 'cmp': '>=', 'right': n}, {'once': True, 'marked': True}, t[m.end():]
            return when, None, {'once': first(m), 'marked': True}, t[m.end():]
        m = re.match(head + rf'(?P<verb>放出来|放出|放下|放了|放|变出|生成)了?(?:一?{UNIT})?{self.THING}(?P<a>{AFTER})?', t)
        if m and (m['always'] or m['quick'] or m['a'] or t.startswith('我') and re.match(r'，?你?就', t[m.end():])):       # 我放出木箱，你就在我面前放只小鸡
            return {'event': 'spawn', 'kind': self.things.get(m[m.re.groups - 1], '')}, None, {'once': first(m), 'marked': True}, t[m.end():]
        m = re.match(head + alternatives(self.events) + rf'(?P<a>{AFTER})?', t)
        if m:
            word = m[m.re.groups - 1]
            named = [self.targets[w][0] for w in self.targets if w in word]
            if named: self.it = named[0]
            return {'event': self.events[word][0]}, None, {'once': first(m), 'marked': True}, t[m.end():]
        units = {s.get('unit') for s in self.state_info.values() if s.get('unit')}
        m = re.match(head + rf'(?P<s>{alternatives(self.states)[1:-1]})?{COMPARE}(?P<n>{N})(?P<u>{"|".join(map(re.escape, units)) or "(?!)"})?了?(?P<a>{AFTER})?', t)
        if m and (m['s'] or m['u']):
            ids = {self.states[m['s']][0]} if m['s'] else {i for i, s in self.state_info.items() if s.get('unit') == m['u']}
            v = quick.number(m['n'])
            if len(ids) == 1 and v is not None:
                cmp = CMP[m[m.re.groupindex['n'] - 1]]; sid = ids.pop()
                on = self.state_info[sid].get('changes_on')
                return ({'event': on} if on else None), {'left': 'state:' + sid, 'cmp': cmp, 'right': v}, {'once': cmp in ('>', '>=') and not always(m), 'marked': True, 'soft': True}, t[m.end():]
        m = re.match(rf'^(?:{ALWAYS})?(?:房间里|屋里|场上)的?{self.THING}(?:的数量)?{COMPARE}(?P<n>{N}){UNIT}?了?(?P<a>{AFTER})?', t)
        if m and self.things.get(m[1]) and quick.number(m['n']) is not None:
            kind, cmp = self.things[m[1]], CMP[m[2]]
            return {'event': 'spawn' if cmp in ('>', '>=') else 'collect', 'kind': kind}, {'left': 'alive:' + kind, 'cmp': cmp, 'right': quick.number(m['n'])}, {'marked': True, 'soft': True}, t[m.end():]
        m = re.match(rf'^(?:{ALWAYS})?(?:房间里|屋里|场上)没有{self.THING}了?(?P<a>{AFTER})?', t)
        if m and self.things.get(m[1]):
            kind = self.things[m[1]]
            return {'event': 'collect', 'kind': kind}, {'left': 'alive:' + kind, 'cmp': '==', 'right': 0}, {'marked': True, 'soft': True}, t[m.end():]
        return None

    # ---------- what then ----------
    def action(self, a):
        a = re.sub(r'^(?:你|就|都|也|会|便|再|那就|那|顺便|同时|然后|还)+', '', a)
        lasts = rf'(?:，?(?:持续|保持|维持)?(?P<sec>半|{N})(?P<secu>秒|分钟)钟?)?'
        def length(m): return seconds_of(m['sec'], m['secu']) if m['sec'] else 8
        # 显示 / 说 a line of text
        m = re.fullmatch(r'(?:在屏幕上)?(?:显示|提醒我|提示我|提示|弹出|播报|喊|说)(?:出|一下|一声|一?句话|一?句)?[，：]?(.{1,30})', a)
        if m: return {'op': 'say', 'text': m[1].strip('，')}
        # an effect on a game object
        targets = {**self.targets, **({'它': (self.it, None)} if self.it else {})}
        T, E = alternatives(targets), alternatives(self.target_effects)
        m = re.fullmatch(rf'(?:把|让|将|给|使)?{T}(?:也)?(?:变|放)大?(?:成|到|为)?({N})倍大?{lasts}', a)
        if m and quick.number(m[2]):
            grow = [v for v in self.target_effects.values() if v[1] and v[1] > 1]
            if grow: self.it = targets[m[1]][0]; return {'op': 'effect', 'effect': grow[0][0], 'target': self.it, 'amount': quick.number(m[2]), 'seconds': length(m)}
        m = re.fullmatch(rf'(?:把|让|将|给|使)?{T}(?:也|就|都|给|再)?{E}{lasts}', a)
        who, what = (m[1], m[2]) if m else (None, None)
        if not m:
            m = re.fullmatch(rf'{E}{T}{lasts}', a)
            if m: who, what = m[2], m[1]
        if m:
            effect, amount = self.target_effects[what]; self.it = targets[who][0]
            return {'op': 'effect', 'effect': effect, 'target': self.it, 'amount': amount or 1.5, 'seconds': length(m)}
        # an effect on the player
        m = re.fullmatch(rf'(?:让我|使我|我)?(?:也|就|都|再)?{alternatives(self.effects)}{lasts}', a)
        if m:
            effect, amount = self.effects[m[1]]
            return {'op': 'effect', 'effect': effect, 'amount': amount or 1.5, 'seconds': length(m)}
        # remove props
        thing = self.THING; gone = r'(?:删掉|删除|删光|删了|删|清掉|清除|清空|清了|去掉|拿走|移除|消失)'
        m = re.fullmatch(rf'(?:把|让|将)?(?:所有|全部)?的?{thing}(?:都|全部|全都|全|通通)?(?:给)?{gone}了?', a) or re.fullmatch(rf'{gone}(?:所有|全部)?的?{thing}', a)
        if m: return {'op': 'remove', 'kind': self.things.get(m[1], '')}
        # create props
        surf = quick.SURF; make = r'(?:放|来|挂|摆|搁|生成|变出|冒出|冒|出现|掉下|掉)(?:上|下|出来|出)?'
        count = rf'(?:(?P<n>{N})?{UNIT})?'; more = r'(?:也|再|又)?'
        place = rf'(?:(?:在|往|到)?(?:(?P<surf>{surf[1:-1]})(?:上面|上边|上|里)?|我?(?:的)?(?:面前|前面|跟前|眼前)))?'
        m = re.fullmatch(rf'{place}{more}{make}{count}(?P<thing>{thing[1:-1]})', a) or re.fullmatch(rf'{more}{make}{count}(?P<thing>{thing[1:-1]})(?:在|到)(?P<surf>{surf[1:-1]})(?:上面|上边|上)?', a)
        same = None if m or not self.kind else re.fullmatch(rf'{more}{make}(?P<n>{N}){UNIT}', a)
        if same and quick.number(same['n']) in range(1, 11): return {'op': 'spawn', 'model': self.kind, 'count': int(quick.number(same['n'])), 'at': 'front'}
        if m and self.things.get(m['thing']):
            n = quick.number(m['n']) if m['n'] else 1
            at = 'front'
            if m['surf']:
                sid = self.by_label.get(quick.SURFACE_WORDS[m['surf']])
                if not sid: return None
                at = 'surface:' + sid
            if n is None or n != int(n): return None
            return {'op': 'spawn', 'model': self.things[m['thing']], 'count': int(n), 'at': at}
        return None

    def actions(self, rest):
        """All of rest as one to three actions, or None. A cut is tried at every 再, 然后, 也 and comma."""
        rest = rest.strip('，')
        if not rest: return None
        before = self.it; one = self.action(rest)
        if one: return [one]
        self.it = before
        for m in re.finditer(r'，|(?=再|然后|并且|同时|顺便|也|还)', rest):
            if m.start() == 0: continue
            before = self.it; left = self.action(rest[:m.start()].strip('，'))
            if left and left['op'] != 'say':
                right = self.actions(rest[m.end():])
                if right and len(right) <= 2: return [left] + right
            self.it = before
        return None


def parse(text, manifest, lib, surfaces):
    t = re.sub(r'[\s“”"「」『』‘’]+', '', text or ''); t = re.sub(r'[，,。、；;：:!！?？~～]+', '，', t).strip('，')
    t = re.sub(r'(?:吧|啊|呀|哦|呗|好吗|行吗|可以吗|谢谢)$', '', t)
    if not 6 <= len(t) <= 60: return None
    r = Reader(manifest, lib, surfaces); found = []; rest = t
    while len(found) < 2:
        got = r.trigger(rest)
        if not got: break
        found.append(got); rest = got[3].lstrip('，'); r.kind = (got[0] or {}).get('kind') or ''
        do = r.actions(re.sub(r'^(?:你|我)?(?:就|都|便|会)+', '', rest) or rest) or r.actions(rest)
        if do: break
    else: do = None
    if not found or not do: return None
    # With two triggers the second is the moment and the first must be a condition (分数低于三分的时候碰假人).
    if len(found) == 2 and not found[0][2].get('soft'): return None
    when = found[-1][0]; conditions = [f[1] for f in found if f[1]]
    if not when: return None
    return {'type': 'rule', 'said_trigger': t[:len(t) - len(rest)].strip('，'), 'said_action': rest, 'name': '', 'when': when, 'if': conditions, 'do': do,
            'once': bool(found[-1][2].get('once')) if len(found) == 1 else False}
