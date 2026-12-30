"""Commands simple enough to carry out without the language model.

quick() reads one sentence and returns the same JSON the language model would return, or None.
It answers only when the whole sentence fits one of a few fixed forms: remove, resize, recolour or
swap the prop the player points at, move it, or create library models in front, at the pointed spot
or on a named surface. Anything else, including a sentence with a second clause, returns None and
goes to the language model. The result still passes through the service's check(), so the same
limits apply to both paths.
"""
import json, re
from pathlib import Path

NAMES = json.load(open(Path(__file__).with_name('model_names.json'), encoding='utf-8'))
DIGIT = {'一': 1, '二': 2, '两': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}
NUM = r'\d+(?:\.\d+)?|[一二两三四五六七八九十]+'
REF = r'(?:这个东西|那个东西|这个|那个|这东西|它|这|那)'
SOME = r'(一点点|一点|一些|点|些)?'
UNIT = r'(?:个|只|颗|棵|辆|把|朵|串|门|块)'
COUNT = rf'(?:({NUM})?{UNIT})?'
HERE = r'(?:这里|这儿|那里|那儿|那边|这边)'
MAKE = r'(?:放|来|摆|挂|贴|加|添|生成|变出|搁)'
COLORS = {'红': '#e53935', '蓝': '#1e88e5', '绿': '#43a047', '黄': '#fdd835', '紫': '#8e24aa', '橙': '#fb8c00',
          '粉': '#f06292', '黑': '#212121', '白': '#fafafa', '灰': '#9e9e9e', '金': '#ffc107', '棕': '#795548'}
SURFACE_WORDS = {'桌子': 'table', '桌面': 'table', '桌': 'table', '沙发': 'sofa', '地板': 'floor', '地面': 'floor', '地': 'floor',
                 '墙壁': 'wall', '墙面': 'wall', '墙': 'wall', '床': 'bed', '椅子': 'chair', '柜子': 'cabinet'}
SURF = '(' + '|'.join(sorted(SURFACE_WORDS, key=len, reverse=True)) + ')'
ON = r'(?:上面|上边|上)'


def number(s):
    """'3', '三', '十二', '二十' -> a number, or None."""
    if s is None: return None
    if re.fullmatch(r'\d+(?:\.\d+)?', s): return float(s)
    if s in DIGIT: return DIGIT[s]
    m = re.fullmatch(r'([一二两三四五六七八九])?十([一二三四五六七八九])?', s)
    return (DIGIT[m[1]] if m[1] else 1) * 10 + (DIGIT[m[2]] if m[2] else 0) if m else None


def normalise(text):
    t = re.sub(r'[\s，。！？、；,.!?;~～]+', '', text or '')
    t = re.sub(r'^(?:请|麻烦你|麻烦|帮我|帮忙)+', '', t)
    return re.sub(r'(?:吧|啊|呀|哦|呗|一下|好吗|行吗|可以吗|谢谢)+$', '', t)


def quick(text, pointing, surfaces, place, lib, rules_on=False, offered=False):
    t = normalise(text)
    if not t or len(t) > 30: return None
    if rules_on and offered:
        # The service has just offered a rule and is waiting for a yes or a no.
        if re.fullmatch(r'(?:对|是|是的|对的|没错|可以|行|好|好的|嗯|确认|确定)?(?:就)?(?:这样|这个意思|这么办|这么做|加上|加上吧|添加|用这个|按这个来)?', t) and t:
            return {'is_request': True, 'say': '好的，规则已添加。说“撤销”可以取消。', 'commands': [{'op': 'rule_confirm'}]}
        if re.fullmatch(r'(?:不|不是|不对|不要|不用|算了|不行|别|别加|取消|不是这个意思)(?:了|吧)?', t):
            return {'is_request': True, 'say': '好的，没有添加。', 'commands': [{'op': 'rule_decline'}]}
    if rules_on:
        # Undo the newest standing rule, or clear them all. The service refuses when no rule is active.
        if re.fullmatch(r'(?:撤销|撤回|取消|不要|去掉|删掉|删除)(?:刚才|上一条|上条|这条|那条|刚才那条|刚才这条|上一个|最后一条)?(?:的)?(?:规则)?了?', t) and \
           (t in ('撤销', '撤回') or '规则' in t or re.search(r'刚才|上一条|上条|这条|那条|上一个|最后一条', t)):
            return {'is_request': True, 'say': '已撤销最新的一条规则。', 'commands': [{'op': 'rule_undo'}]}
        if re.fullmatch(r'(?:把)?(?:所有|全部)?(?:的)?规则(?:都|全|全部)?(?:取消|清掉|清除|清空|删掉|删除|去掉|撤销)(?:掉)?了?', t) or \
           re.fullmatch(r'(?:取消|清掉|清除|清空|删掉|删除|去掉|撤销)(?:掉)?(?:所有|全部)(?:的)?规则', t):
            return {'is_request': True, 'say': '已清除所有规则。', 'commands': [{'op': 'rule_clear'}]}
    alias = {a: k for k, names in NAMES.items() if k in lib for a in names}
    if not alias: return None
    THING = '(' + '|'.join(sorted(alias, key=len, reverse=True)) + ')'
    by_label = {}
    for s in surfaces or []: by_label.setdefault(s['label'], []).append(s['id'])
    def surface(word):
        """The surface the word names. With several of one kind, the one the player pointed at wins."""
        ids = by_label.get(SURFACE_WORDS[word], [])
        for p in (place, pointing):
            if p and p.get('kind') == 'surface' and p.get('id') in ids: return 'surface:' + p['id']
        return 'surface:' + ids[0] if ids else None
    def spawn(count, thing, at, say):
        n = number(count) if count else 1
        if n is None or n != int(n): return None
        return {'is_request': True, 'say': say, 'commands': [{'op': 'spawn', 'name': alias[thing], 'model': alias[thing], 'at': at, 'count': int(n), 'collectible': True}]}
    can_point = (pointing or {}).get('kind', 'none') != 'none' or (place or {}).get('kind', 'none') != 'none'

    # ---- create library models ----
    m = re.fullmatch(rf'(?:在|往|给|到)?{SURF}{ON}(?:再)?{MAKE}(?:上)?{COUNT}{THING}', t)
    # A surface the room does not have: create the thing in front of the player and say so, never on some other surface.
    if m: return spawn(m[2], m[3], surface(m[1]), f'已放在{m[1]}上。') if surface(m[1]) else spawn(m[2], m[3], 'front', f'房间里没有找到{m[1]}，先放在你面前。')
    m = re.fullmatch(rf'(?:再)?{MAKE}{COUNT}{THING}(?:放在|放到|在|到){SURF}{ON}', t)
    if m: return spawn(m[1], m[2], surface(m[3]), f'已放在{m[3]}上。') if surface(m[3]) else spawn(m[1], m[2], 'front', f'房间里没有找到{m[3]}，先放在你面前。')
    m = re.fullmatch(rf'(?:在|往)?{HERE}(?:再)?{MAKE}(?:上)?{COUNT}{THING}', t) or re.fullmatch(rf'(?:再)?{MAKE}{COUNT}{THING}(?:放在|放到|在|到){HERE}', t)
    if m and can_point: return spawn(m[1], m[2], 'pointer', '已放在你指的地方。')
    m = re.fullmatch(rf'(?:再)?(?:给我来|给我|我想要|我要|再来|来|放|生成|变出)(?:上)?{COUNT}{THING}', t)
    if m: return spawn(m[1], m[2], 'front', '已放在你面前。')

    # ---- change or move the prop the player points at ----
    if (pointing or {}).get('kind') != 'prop': return None
    pid = pointing['id']
    def modify(say, **change): return {'is_request': True, 'say': say, 'commands': [{'op': 'modify', 'target': pid, **change}]}
    if re.fullmatch(rf'(?:把|将|让|叫)?{REF}(?:给我)?(?:删掉|删除|删了|去掉|拿走|拿掉|弄走|移除|消失|不要了|扔掉|丢掉)', t) or \
       re.fullmatch(rf'(?:删掉|删除|去掉|拿走|拿掉|移除|扔掉|丢掉|不要){REF}了?', t): return modify('已删除。', remove=True)
    m = re.fullmatch(rf'(?:把|将|让)?{REF}(?:变|放|弄|调|搞)大{SOME}', t)
    if m: return modify('已放大。', scale=1.5 if m[1] else 2)
    m = re.fullmatch(rf'(?:把|将|让)?{REF}(?:变|缩|弄|调|搞)小{SOME}', t)
    if m: return modify('已缩小。', scale=0.75 if m[1] else 0.5)
    m = re.fullmatch(rf'(?:把|将|让)?{REF}(?:放大|变大|扩大|变成|变)(?:到|为)?({NUM})倍大?', t)
    if m and number(m[1]): return modify(f'已放大到 {number(m[1]):g} 倍。', scale=number(m[1]))
    m = re.fullmatch(rf'(?:把|将|让)?{REF}(?:缩小|变小)(?:到|为)?({NUM})倍', t)
    if m and number(m[1]): return modify('已缩小。', scale=1 / number(m[1]))
    if re.fullmatch(rf'(?:把|将|让)?{REF}(?:缩小|变小)(?:到|成|为)?一半大?', t): return modify('已缩小一半。', scale=0.5)
    m = re.fullmatch(rf'(?:把|将|让)?{REF}(?:变成|变|弄成|换成|涂成|改成|染成|刷成)({"|".join(COLORS)})色?的?', t)
    if m: return modify(f'已变成{m[1]}色。', color=COLORS[m[1]])
    m = re.fullmatch(rf'(?:把|将|让)?{REF}(?:变成|换成|改成|弄成|变)(?:一个|一只|一颗|一棵|一辆|一门|个|只|颗|棵|辆)?{THING}', t)
    if m: return modify(f'已变成{m[1]}。', model=alias[m[1]])
    m = re.fullmatch(rf'(?:把|将)?{REF}(?:放|移|挪|搬|拿|摆|挂|贴|弄)(?:到|在|去|回)?(?:(?P<here>{HERE})|(?P<front>我的?(?:面前|前面|这里|这边|这儿|身边|跟前)|过来)|(?P<surf>{SURF}){ON}?)[去来]?', t)
    if m:
        word = None if m['here'] or m['front'] else m.group(m.re.groupindex['surf'] + 1)
        at = 'pointer' if m['here'] else 'front' if m['front'] else surface(word)
        if at: return {'is_request': True, 'say': '已移过去。', 'commands': [{'op': 'move', 'target': pid, 'at': at}]}
        # The named surface is not in the room: do not move the prop anywhere else.
        return {'is_request': True, 'say': f'房间里没有找到{word}，没有移动。', 'commands': []}
    return None
