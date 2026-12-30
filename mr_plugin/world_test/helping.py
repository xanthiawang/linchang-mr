"""Sentences of a player who is stuck, wishes in many wordings, and others that must be left alone. Fixed code, no language model.
Run: .asr/bin/python mr_plugin/world_test/helping.py      The second lists were written before the first were run."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'service'))
import helping, linchang_service as service, powers, quick
THINGS = [{'id': 'p1', 'name': '手枪', 'kind': 'prop', 'words': []}, {'id': 'p2', 'name': '钥匙', 'kind': 'object', 'words': []}, {'id': 'cube_1', 'name': '红色方块', 'kind': 'object', 'words': ['红方块', '红色的']}, {'id': 'p3', 'name': '魔法饼干', 'kind': 'object', 'words': []}, {'id': 'dummy_1', 'name': '小海盗', 'kind': 'character', 'words': ['他']}]
ONE = [('我拿不到我的手枪。手枪是哪个?', 'take p1'), ('我拿不到我的手枪，。', 'take p1'), ('这个手枪怎么启动', 'use p1'), ('枪怎么开', 'use p1'), ('这个怎么用', 'use'), ('怎么拿起来', 'take'), ('钥匙在哪里', 'where p2'), ('我够不着那个红色方块', 'take cube_1'), ('魔法饼干有什么用', 'use p3'), ('现在要干什么', 'goal'), ('我不知道怎么玩', 'goal'), ('手枪不见了', 'where p1'),
       ('来一把手枪', ''), ('你好', ''), ('把红色方块放到沙发上', ''), ('我看不到你的文字', ''), ('每次我拿不到东西就来一个星星', ''), ('讲一个海盗的故事', ''), ('把钥匙给我', ''), ('发射', '')]
TWO = [('小临，手枪抓不起来', 'take p1'), ('怎么开枪', 'use p1'), ('怎么才能把钥匙拿起来', 'take p2'), ('这把枪没反应', 'use p1'), ('饼干是干什么的', 'use p3'), ('下一步该做什么', 'goal'), ('给我点提示', 'goal'), ('那个方块我碰不到', 'take cube_1'), ('我的枪呢，在哪', 'where p1'), ('不会用', 'use'),
       ('这个故事真有意思', ''), ('让他睡着', ''), ('帮我拿一下钥匙', ''), ('能不能来一把会冻住人的枪', ''), ('我跳不起来', ''), ('他在哪儿', ''), ('把灯打开', ''), ('做一个怎么都拿不起来的锤子', '')]
WISH = [('我想要一把手枪', '手枪'), ('我要一把手枪', '手枪'), ('我想要一把手枪，', '手枪'), ('给我一把手枪', '手枪'), ('能不能给我一把水枪', '水枪'), ('帮我做一把木剑', '木剑'), ('我需要一个手电筒', '手电筒'), ('创建一把手枪', '手枪'), ('小临，来一把冰冻枪', '冰冻枪')]
WISH2 = [('你可以给我变一根魔法棒吗', '魔法棒'), ('再来一把手枪', '手枪'), ('我想来一杯果汁', '果汁'), ('召唤一只小龙', '小龙'), ('可以做一顶帽子吗', '帽子'), ('我要两瓶药水', '药水')]
ROBOT = [('这个机器人是干嘛的', 1), ('这个机器人做什么的', 1), ('为什么我拿不到机器人?', 1), ('那个白色的机器人是谁', 1), ('来一个机器人', 0), ('把机器人变大', 0)]
MEND = [('我想要一把手箱', '我想要一把手枪'), ('来一把冰冻强。', '来一把冰冻枪。'), ('来一个手提箱', '来一个手提箱'), ('每次我斡旋，就来一个星星', '每次我握拳，就来一个星星'), ('给我一个箱子', '给我一个箱子'), ('把手抢放下', '把手枪放下'), ('把它搬到墙边', '把它搬到墙边')]
CHAT = [('你好', 1), ('你好,你好。', 1), ('小临，你好', 1), ('谢谢你', 1), ('你是谁', 1), ('你能干什么', 1), ('听得到吗', 1), ('你好，来一把手枪', 0), ('来一个金币', 0), ('在桌子上放两个苹果', 0)]
# What two testers, Codex and Claude, said on 2026-12-31, as the recogniser wrote it, and what should have come of it. LATER was written before SAID was run.
NEAR = [{'id': 'cube_1', 'name': '红色方块', 'kind': 'object', 'words': ['红方块', '红色的']}, {'id': 'p1', 'name': '喇叭', 'kind': 'prop', 'words': []}]
SAID = [('我想玩一个故事，帮小熊守住蜂蜜，。', 'world'), ('把小熊守住蜂蜜。', 'world'), ('机器人，帮我把桌上的红色方块拿过来给我，。', 'companion'), ('你去把红色方块搬到沙发上，', 'companion'), ('帮我把地上的红色方块收拾在桌子上，', 'companion'), ('就是我手指着的这个红色方块,帮我放在桌子上。', 'companion'), ('我松手了，喇叭怎么还粘在我手上？怎么放到桌子上啊', 'help put'), ('故事开始了吗？我现在该做什么', 'help goal'), ('故事呢？怎么什么都没有', 'help goal'),
        ('你好，你是谁？这里能干什么？', 'say'), ('那你能帮我干什么活?', 'say'), ('那我具体要怎么做？给我举个例子吧', 'say'), ('给我讲一个海灶的故事，', 'world')]
LATER = [('我们来玩个故事吧，保护小恐龙的蛋', 'world'), ('机器人，把蓝色的递给我', 'companion'), ('你能帮我把红方块放到桌子上吗', 'companion'), ('喇叭放不下', 'help put'), ('怎么松开它', 'help put'), ('接下来要干嘛，我不知道', 'help goal'), ('这儿可以玩什么', 'say'), ('怎么没动静', 'help goal'), ('来一个会飞的机器人', ''), ('把方块放下', 'companion'), ('讲故事的人是谁', '')]
WISHED = [('我想要一个神奇的喇叭，对着谁吹，谁就会飘起来，', 1, '喇叭'), ('不是,我是要一个喇叭,拿在手里吹，吹一下红色的小人就飘起来，', 1, '喇叭'), ('我又严渴了，给我来杯奶茶，', 0, '奶茶'), ('我有点饿，来个汉堡吧', 0, '汉堡'), ('给我一把锤子，砸到谁谁就变小', 1, '锤子'), ('每次我拍手，就来一个星星', 0, None), ('如果分数到五分，就给我一个金币', 0, None), ('我一握拳，就来一个星星', 0, None)]
def way(t):
    t = service.mend(t); q = {'companion': {'name': '小临', 'words': ['小林'], 'things': NEAR}, 'surfaces': [{'id': 'table_1', 'label': 'table'}, {'id': 'sofa_1', 'label': 'sofa'}]}; got = service.for_world(t, q) or service.for_help(t, q) or service.for_companion(t, q)
    return '' if not got else 'say' if not got['commands'] else ' '.join(v for v in (got['commands'][0]['op'], got['commands'][0].get('about')) if v)
# 把方块放下 was first expected to be nobody's business. It is meant for the player's own hand when that holds something, else for the robot, which may be carrying the cube.
got = service.for_world('把方块放下', {'holding': 'cube_1'}); assert got and got['commands'][0]['op'] == 'put', got
bad = 0
for name, cases in (('what the testers said', SAID), ('more of that kind', LATER)):
    wrong = [(t, way(t), w) for t, w in cases if way(t) != w]; bad += len(wrong); print(f'{name}: {len(cases) - len(wrong)} of {len(cases)}', *(f'\n   {x}' for x in wrong))
wrong = [(t, bool(service.WISH.search(t)), powers.noun(t)) for t, w, n in WISHED if n is None and service.WISH.search(t) or n and (w and not service.WISH.search(t) or powers.noun(t) != n)]; bad += len(wrong); print(f'wishes with a description: {len(WISHED) - len(wrong)} of {len(WISHED)}', *(f'\n   {x}' for x in wrong))
wrong = [t for t, w in ROBOT if ((helping.read(t, THINGS) or {}).get('about') == 'robot') != bool(w)] + [(t, service.mend(t)) for t, w in MEND if service.mend(t) != w]; bad += len(wrong); print(f'the robot and misheard guns: {len(ROBOT) + len(MEND) - len(wrong)} of {len(ROBOT) + len(MEND)}', *wrong)
wrong = [t for t, w in CHAT if bool(helping.chat(t)) != bool(w)]; bad += len(wrong); assert helping.chat('你叫什么名字', '阿布') == '我叫阿布，在这个房间里帮你。' and helping.chat('阿布，你好', '阿布').startswith('你好'); print(f'small talk: {len(CHAT) - len(wrong)} of {len(CHAT)}', *wrong)
for name, cases in (('stuck, first list', ONE), ('stuck, second list', TWO)):
    wrong = [(t, g, w) for t, w in cases if (g := ' '.join(v for v in (helping.read(t, THINGS) or {'x': ''}).values() if v)) != w]; bad += len(wrong); print(f'{name}: {len(cases) - len(wrong)} of {len(cases)}', *(f'\n   {x}' for x in wrong))
for name, cases in (('wishes, first list', WISH), ('wishes, second list', WISH2)):
    wrong = [(t, m and m[2], powers.noun(t)) for t, w in cases if not (m := service.ONE_THING.fullmatch(quick.normalise(t).removesuffix('吗'))) or powers.noun(t) != w]; bad += len(wrong); print(f'{name}: {len(cases) - len(wrong)} of {len(cases)}', *(f'\n   {x}' for x in wrong))
sys.exit(bool(bad))
