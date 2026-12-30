"""One line for a character of the story, about the rule the player has just changed.

Which beat the story is in is decided on the headset by fixed code (sim/story.js, LinchangStory.cs). This only writes a line.
The line is checked: Chinese, one or two short sentences, no numbers that are not in the facts it was given, no speaker label."""
import re
import rules

SYSTEM = """You write one spoken line for SPEAKER, a character in a light-hearted mixed-reality game. The player has just changed a rule of the game world, and SPEAKER notices. Return one JSON object {"line": "..."}.
The line is natural spoken Chinese in the first person, 8 to 32 characters, one or two short sentences.
It must react to what CHANGE says, concretely: name the thing or the action in the player's rule. When CHANGE.kind is rule_removed, SPEAKER reacts to that rule being gone.
It must fit BEAT: its title is the character's mood, its text is what the character has just said. Do not repeat that text and do not repeat a line from SAID.
Never promise a reward, a new condition or an event. Never state a number that is not in CHANGE or BEAT. Never explain game mechanics, never mention rules engines, AI or the player's device. No quotation marks, no name in front, no emoji.
SPEAKER is proud, a little vain, easily annoyed and funny. Complain, tease, boast, bargain or worry; do not report. Never begin with 你加了, 你定了 or 每次, and never just say the rule again.
Examples for a sleepy watchman, not to be reused:
戒备, 每次捡到贝壳，就让看门人打喷嚏 5 秒 -> 又是贝壳！我的鼻子跟你有什么仇？
动心, 每隔 5 秒，就在你面前放 1 个面包 -> 面包……别递这么近，我可是在上班。
膨胀, 每次捡到羽毛，就让看门人变大 -> 再来一根羽毛，我就能摸到月亮了。
和解, rule_removed, 每次捡到贝壳，就让看门人打喷嚏 -> 鼻子总算通了，这回算你讲道理。
拦路, 每次捡到鱼，就让你跳一下 -> 抱着鱼蹦来蹦去，你就这么过门？"""
FORM = {'type': 'object', 'properties': {'line': {'type': 'string'}}, 'required': ['line']}
def alike(a, b, n=7):
    """Whether the two share n Chinese characters in a row."""
    a, b = (re.sub(r'[^\u4e00-\u9fff]', '', x) for x in (a, b)); return any(a[i:i + n] in b for i in range(len(a) - n + 1))


# A character may not make up a new price or gift: the way through the story is fixed.
PROMISE = re.compile(r'加倍|翻倍|双倍|减半|打折|涨价|奖励|送你|给你开|放你过|让你过')
DIGITS = '一二两三四五六七八九十'


def numbers(s): return set(re.findall(rf'\d+|[{DIGITS}]+(?=[个只颗次分秒样条枚把座])', s))


def clean(line, facts):
    line = re.sub(r'\s+', '', str(line)); line = re.sub(r'^[^，。：:]{1,6}[：:]', '', line); line = re.sub(r'[“”"「」『』*#]', '', line)[:48]
    if not 4 <= len(re.findall(r'[\u4e00-\u9fff]', line)) or re.search(r'[A-Za-z]{2,}', line): return ''
    allowed = {quick_number(x) for x in numbers(facts)}
    return line if all(quick_number(x) in allowed or quick_number(x) == 1 for x in numbers(line)) else ''


def quick_number(x):
    import quick
    return quick.number(x)


def react(q):
    """q: {story: {premise, speaker_name}, beat: {title, text, goal}, change: {kind, about, name}, said: [lines]} from the headset."""
    word = lambda v, n: re.sub(r'[\x00-\x1f{}<>]', '', str(v or ''))[:n]
    s, b, c = (q.get(k) if isinstance(q.get(k), dict) else {} for k in ('story', 'beat', 'change'))
    kind = c.get('kind') if c.get('kind') in ('rule_added', 'rule_removed') else 'rule_added'
    user = {'PREMISE': word(s.get('premise'), 200), 'SPEAKER': word(s.get('speaker_name'), 12), 'BEAT': {'title': word(b.get('title'), 20), 'text': word(b.get('text'), 80)},
            'CHANGE': {'kind': kind, 'rule': word(c.get('about') or c.get('name'), 100)}, 'SAID': [word(x, 48) for x in (q.get('said') or [])[-4:]]}
    if not user['CHANGE']['rule'] or not user['SPEAKER']: return ''
    facts = user['CHANGE']['rule'] + user['BEAT']['text']; old = [user['BEAT']['text'], user['CHANGE']['rule'], *user['SAID']]
    for heat in (0.6, 0.9):                        # a second try when the first repeats something or breaks a check
        line = clean(rules.ask(SYSTEM, user, FORM, 60, temperature=heat).get('line', ''), facts)
        if line and not re.match(r'你(加|定)了|每次', line) and not PROMISE.search(line) and not any(alike(line, x) for x in old): return line
    return ''
