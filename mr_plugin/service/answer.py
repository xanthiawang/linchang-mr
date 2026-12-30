"""An answer to a question about the game, from facts only. Two testers were told 你手中拿着的是枪 with a cube in the hand, 点击射击按钮 where there is no button, and 这里没有蜜贼 while
the thieves came. The main planner knows neither the room nor the story, so it makes things up. Here the headset says what is true, and nothing else may be said."""
import re
import rules

ASKS = re.compile(r'吗|呢|？|\?|什么|怎么|为什么|哪|谁|多少|几个|是不是|有没有|能不能|行不行|如何')
SYSTEM = """You are ME, a small friendly robot, the player's helper in a mixed-reality room. The player asks you something aloud, in Chinese, possibly misheard by speech recognition: 逆贼, 密贼 may be a name from FACTS that sounds alike.
Answer from FACTS only. FACTS is all that is true. Never invent buttons, menus, things, rules or places. Of the world outside this room, such as the weather, you know nothing and say so. If FACTS does not say, admit it in a few words and name one thing from FACTS the player can do now.
The player has bare hands and a voice, no buttons, no screen.
Return one JSON object: "answer": spoken Chinese, one or two short sentences, at most 45 characters, warm and plain, no lists, no brackets, no English."""
FORM = {'type': 'object', 'properties': {'answer': {'type': 'string', 'minLength': 2, 'maxLength': 90}}, 'required': ['answer']}
HOW = ['想要东西，直接说，比如，来一把手枪', '拿东西，张开手盖住它再握拳', '不要了，甩出去或者说，不要了', '放下，张开手停在桌子前或者说，放下', '让我搬东西，说清楚拿什么放哪里', '想听故事，说，讲一个海盗的故事']


def facts(q):
    return [re.sub(r'[\x00-\x1f{}<>]', '', str(f))[:80] for f in (q.get('facts') if isinstance(q.get('facts'), list) else [])[:24] if f]


# 这里有几个方块 asks; it does not wish for a cube.
COUNTS = re.compile(r'几个|多少|是不是|有没有|哪(?:个|里|边|些)|是什么|为什么'); WISHES = re.compile(r'来|给我|变|生成|想要|我要|做|造|再')
def only_asks(text): return bool(COUNTS.search(text or '')) and not WISHES.search(text or '')


def asked(text): return bool(ASKS.search(text or ''))


def simple(text, true):
    """Without the language model: the fact that has the most to do with the question."""
    t = re.sub(r'[^\u4e00-\u9fff]', '', text or ''); hand = next((f for f in true if f.startswith('玩家手里')), '')
    if re.search(r'手里|拿到的|拿的是|我拿', t) and hand: return hand.replace('玩家手里', '你手里') + '。'
    if re.search(r'瞄准|对准|打中|怎么打', t): return '把手移到目标前面，手挡住谁就对准谁，看到绿点再开枪。'
    if re.search(r'红色的人|红人|假人|那个人', t): return '红色的是训练假人，不危险，可以拿它试道具。'
    pairs = lambda s: {s[k:k + 2] for k in range(len(s) - 1)}; best = max(true, key=lambda f: len(pairs(f) & pairs(t)), default=''); score = len(pairs(best) & pairs(t))
    return best.replace('玩家', '你') + '。' if score >= 2 else ''


def answer(text, true, name='小临'):
    """'' when there is nothing to go by."""
    if not true: return ''
    got = rules.ask(SYSTEM.replace('ME', name), {'PLAYER': text[:160], 'FACTS': true + HOW}, FORM, 120, temperature=0.2)
    say = re.sub(r'[（(][^）)]*[）)]|[A-Za-z*#"“”「」]', '', str(got.get('answer', ''))).strip(); return '' if re.search(r'按钮|菜单|屏幕|界面|点击|按键|鼠标|键盘', say) else say[:70]
