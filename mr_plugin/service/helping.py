"""The player is stuck: 我拿不到我的手枪, 这个怎么用, 钥匙在哪, 现在要干什么. Read by fixed forms, so the answer is quick and never turns into a rule or a new thing.
Returns what is asked and which thing is meant. What is then said and done is up to the headset, which knows where the thing is and whether hands or buttons are used."""
import re

PLAYER_NOT = re.compile(r'每次|每当|每隔|如果|只要|规则')
USE = re.compile(r'(?:怎么|怎样|咋|如何)(?:才能|能|去|来)?(?:使?用|使|启动|开火?|开枪|发射|射击?|打|操作|触发|玩它|玩这个|吹|喝|吃|穿|戴|点亮)|(?:用|开|启动|发射|打)不了|不会用|不知道.{0,6}用|(?:有什么|有啥|什么|啥)(?:用处|用|功能|作用)|(?:能|可以|是)(?:干什么|干嘛|干啥|做什么|干吗)|(?:用法|使用方法|说明书?)|(?:没有?|没)反应')
TAKE = re.compile(r'(?:拿|抓|捡|取|够|碰|摸|握|捏)(?:它|这个|那个|东西)?(?:不到|不起来?|不了|不住|不着|不动|不上)|(?:怎么|怎样|咋|如何)(?:才能|能|去)?(?:把.{1,8})?(?:拿|抓|捡|取|够|握)|没(?:有|法|办法)?(?:拿|抓|捡)(?:到|起来|住)')
WHERE = re.compile(r'(?:在|去|跑|掉|到)(?:了)?(?:哪|什么地方|啥地方)|是哪(?:个|一个|把|只|件)|哪(?:个|一个|把|只|件)(?:才)?是|(?:找|看)不(?:到|见)|不见了|没看(?:到|见)')
ROBOT = re.compile(r'机器人|沐沐')
WHAT = re.compile(r'是(?:谁|什么|啥|干|做)|干(?:什么|嘛|啥|吗)|做什么|有(?:什么|啥)用|什么(?:东西|用)|介绍')
GOAL = re.compile(r'(?:现在|接下来|下一步|然后|这里|这个故事|故事)?.{0,2}(?:我|我们)?(?:现在|接下来)?(?:该|要|应该|需要|能|可以)?(?:干什么|干嘛|干啥|做什么|怎么办|怎么玩|怎么做|往哪走)(?:呢|啊|呀)?|(?:我)?不知道(?:该|要)?(?:干什么|干嘛|怎么玩|做什么|怎么办)(?:了)?|(?:目标|任务)是(?:什么|啥)|(?:提示|帮)(?:我)?一下|给(?:我)?(?:个|点)?提示')
IT = re.compile(r'它(?!们)|这个|那个|这把|那把|东西|道具|这玩意')
MAKE = re.compile(r'^(?:沐沐)?(?:请|帮我|给我|我想要?|我要|再)?(?:来|做|生成|变|造|创建)(?:出)?(?:[一二两三四五六七八九十]|\d|个|把)')


# Said so often that it needs no language model, which once answered 你好 with a coin on the wall.
CHAT = [(re.compile(r'(?:你好|您好|哈喽|哈罗|嗨|嘿|喂|hello|hi|早上好|下午好|晚上好|在吗|在不在|有人吗){1,4}(?:沐沐)?(?:啊|呀|吗)?', re.I), '你好，我在。想要什么就告诉我，比如，来一把冰冻枪。'), (re.compile(r'(?:你)?(?:听得?到|听得?见)(?:我|我说话|我的声音)?(?:吗|么)?'), '听得到，你说。'),
        (re.compile(r'(?:谢谢|多谢|感谢)(?:你|啦|了)?(?:沐沐)?'), '不客气。'), (re.compile(r'(?:你|沐沐)?(?:是谁|叫什么(?:名字)?)(?:啊|呀)?'), '我叫沐沐，在这个房间里帮你。'), (re.compile(r'(?:你好|哎|嗨)?你是谁.{0,14}'), '我是沐沐，这里的帮手。你说要什么，我就变给你，也会教你怎么用。先试试说，来一把手枪。'), (re.compile(r'(?:那|那么)?(?:你|沐沐|这里|这儿|这个游戏|我)?(?:都|还)?(?:能|会|可以)(?:帮我|在这里|在这儿)?(?:干什么|干嘛|干点什么|做什么|做些什么|玩什么|帮我什么|帮我做什么|帮什么忙)(?:活|事)?(?:啊|呀|呢)?|.{0,14}(?:举个例子|教教我|教我玩).{0,4}'), '我能变出东西，搬东西，加规则，还能讲故事。比如，来一把冰冻枪，或者，帮小熊守住蜂蜜。'),
        (re.compile(r'(?:再见|拜拜|晚安|回头见)(?:啦|了)?(?:沐沐)?'), '再见，下次再来玩。')]


def chat(text, name='沐沐'):
    """The answer to a greeting and the like, else ''."""
    t = re.sub(r'[\s，。！？、；,.!?;~～…]+', '', text or ''); t = t.replace(name, '沐沐') if name else t; t = re.sub(r'^沐沐(?=.)', '', t); return next((say.replace('沐沐', name or '小助手') for form, say in CHAT if form.fullmatch(t)), '')


def named(text, things):
    """The thing whose name stands in the sentence, the longest fit first. 枪 is enough for 手枪, 方块 alone fits none of three cubes better than the nearest."""
    best = ('', 0)
    for t in things:                                                        # nearest first
        if t.get('kind') == 'character': continue
        for name in [t.get('name', ''), *(t.get('words') or [])]:
            name = re.sub(r'[^\u4e00-\u9fff]', '', str(name)).split('的')[-1]
            for n in range(len(name), 0, -1):
                if name[-n:] in text:
                    if n > best[1]: best = (t['id'], n)
                    break
    return best[0]


PUT = re.compile(r'(?:怎么|怎样|如何|咋)(?:才能|能)?(?:把.{1,6})?(?:放|松|丢|扔|收)|(?:放|松|扔|丢|甩)(?:不下|不开|不掉|不了)|粘(?:在|着|住)|黏(?:在|着|住)|(?:还|一直)在(?:我)?手(?:上|里)')
STORY = re.compile(r'故事(?:呢|开始了|怎么|在哪|没)|怎么(?:什么)?(?:都)?没(?:有|动静)|开始了(?:吗|没)')


def read(text, things, in_world=False):
    """The first part of what was said that shows what the player is stuck with. See one()."""
    whole = one(text, things)
    if whole: return whole
    for part in re.split(r'[，。！？；,.!?;]', text or ''):
        got = one(part, things) if len(part) > 2 else None
        if got: return got
    return {'about': 'goal', 'target': ''} if STORY.search(re.sub(r'[\s，。！？、,.!?]+', '', text or '')) else None


def one(text, things):
    """{'about': use | take | where | goal, 'target': id or ''} or None."""
    t = re.sub(r'[\s，。！？、；,.!?;~～…]+', '', text or ''); t = re.sub(r'^(?:沐沐|喂|哎|诶|请问|那|那么|可是|但是|不过)+', '', t)
    if not t or len(t) > 40 or PLAYER_NOT.search(t) or MAKE.search(t): return None
    # The robot is not a thing: 这个机器人是干嘛的, 为什么我拿不到机器人.
    if '机器人' in t and not any('机器人' in str(x.get('name', '')) for x in things) and (WHAT.search(t) or TAKE.search(t) or USE.search(t)): return {'about': 'robot', 'target': ''}
    which = named(t, things); it = bool(IT.search(t))
    if PUT.search(t): return {'about': 'put', 'target': which}
    if TAKE.search(t): return {'about': 'take', 'target': which}
    if USE.search(t) and (which or it or len(t) <= 8): return {'about': 'use', 'target': which}
    # 离你最近的方块是哪个 is a question for the companion.
    if WHERE.search(t) and (which or it) and not re.search(r'最|几|多少|有什么|旁边|离', t): return {'about': 'where', 'target': which}
    if GOAL.fullmatch(t): return {'about': 'goal', 'target': ''}
    return None
