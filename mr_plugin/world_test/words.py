"""Which sentences ask for a story, end one or use what is in the hand, and which things a plain wish creates. Fixed forms only: no language model, no service.
Run: python3 mr_plugin/world_test/words.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'service'))
import linchang_service as service, powers, quick, world
STORY = [('讲一个海盗的故事', 'make'), ('来一段雪山冒险', 'make'), ('给我编个童话', 'make'), ('我想玩一个森林精灵的故事', 'make'), ('换一个故事', 'make'), ('生成一个外星世界', 'make'), ('讲个故事吧', 'make'), ('结束故事', 'leave'), ('回到原来的房间', 'leave'), ('退出这个故事', 'leave'),
         ('来一个世界地图', ''), ('每次我拍手就讲一个故事', ''), ('来三个苹果', ''), ('这个故事真有意思', ''), ('沐沐，把方块放到沙发上', ''), ('来一把冰冻枪', '')]
# A task for somebody who is not here is a story too. The second list was written before the first was run.
TASK = [('帮小熊守住蜂蜜', 'make'), ('护送小企鹅回家', 'make'), ('保护小恐龙的蛋', 'make'), ('送小狐狸回家', 'make'), ('我想帮小兔子找回胡萝卜', 'make'), ('带小美人鱼回到大海', 'make'), ('把方块送到沙发上', ''), ('帮我找到钥匙', ''), ('沐沐，帮我守住桌子', ''), ('送我回家', ''), ('带红色方块去桌上', ''), ('保护它', '')]
TASK2 = [('我们一起保护月亮上的灯塔', 'make'), ('陪小刺猬去森林吧', 'make'), ('帮老船长赶走海怪', 'make'), ('守护精灵的花园', 'make'), ('护送公主离开城堡', 'make'), ('沐沐，跟我走', ''), ('帮忙把苹果拿过来', ''), ('送给训练假人一个苹果', ''), ('带上那把冰冻枪', ''), ('让假人去墙边', ''), ('陪我玩', ''), ('每次有人护送小鸡就加一分', '')]
PUT = [('放下', 'put'), ('把它放下', 'put'), ('把手枪放下吧', 'put'), ('不要了', 'away'), ('这个不要了', 'away'), ('扔掉它', 'away'), ('把它放到桌子上', ''), ('把苹果扔给他', ''), ('放一个苹果', ''), ('我不要规则了', ''), ('来一把枪', '')]
USE = [('开火', 1), ('用它', 1), ('发射', 1), ('喝了它', 1), ('吹一下', 1), ('打开它', 1), ('把它变成红色', 0), ('来一把枪', 0), ('把它放到桌子上', 0)]
THING = [('来一把冰冻枪', '冰冻枪'), ('给我来两瓶喝了会飞的药水', '喝了会飞的药水'), ('变出一根能把人变小的魔法棒', '能把人变小的魔法棒'), ('来一场雨', None), ('来一点音乐', None), ('把它放大', None), ('让我跳一下', None)]
NOUN = [('来一瓶喝了会飞的药水', '药水'), ('来一把冰冻枪', '冰冻枪'), ('来一把大扇子，能把东西吹走', '大扇子'), ('给我一根能把人变小的魔法棒', '魔法棒'), ('来一个扔出去会变出小鸡的蛋', '蛋'), ('变出两把锤子', '锤子')]
bad = [('story', t, world.wanted(t)) for t, w in STORY if world.wanted(t) != w] + [('use', t) for t, w in USE if bool(service.for_world(t, {'holding': 'p1'})) != bool(w)] + [('use with an empty hand', t) for t, _ in USE if service.for_world(t, {})]
for t, w in THING: m = service.ONE_THING.fullmatch(quick.normalise(t)); bad += [('thing', t, m and m[2])] if (m and m[2]) != w else []
bad += [('noun', t, powers.noun(t)) for t, w in NOUN if powers.noun(t) != w]; first, second = ([(t, world.wanted(t)) for t, w in L if world.wanted(t) != w] for L in (TASK, TASK2)); bad += [('task', *b) for b in first + second] + [('in a story', t) for t, _ in TASK + TASK2 if world.wanted(t, True)]
put = [('put', t) for t, w in PUT if (((service.for_world(t, {'holding': 'p1'}) or {}).get('commands') or [{}])[0].get('about', '') != w)] + [('put with an empty hand', t) for t, _ in PUT if service.for_world(t, {})]; bad += put
print(f'tasks: {len(TASK) - len(first)} of {len(TASK)}, second list {len(TASK2) - len(second)} of {len(TASK2)}'); n = 2 * len(PUT) + 2 * len(TASK + TASK2) + len(STORY) + 2 * len(USE) + len(THING) + len(NOUN)
for b in bad: print('FAIL', *b)
print(f'{n - len(bad)} of {n} sentences are read as they should'); sys.exit(bool(bad))
