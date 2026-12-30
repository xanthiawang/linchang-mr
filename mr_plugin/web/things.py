"""Asks the language model beforehand what some hundred common things do, for the web page, which has no language model. Writes web/things.json: name -> card.
Run: .asr/bin/python mr_plugin/web/things.py MANIFEST.json"""
import concurrent.futures as cf, json, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent / 'service')); import linchang_service as s, powers, quick
NAMES = '''手枪 水枪 冰冻枪 激光枪 泡泡枪 弓箭 大炮 魔法棒 仙女棒 法杖 宝剑 光剑 锤子 斧头 鞭子 扇子 雨伞 扫把 画笔 刷子 球拍 渔网 喇叭 小号 笛子 口琴 哨子 海螺 铃铛 摇铃 沙锤 骰子 雪花球 鼓 锣 吉他 小提琴 钢琴
奶茶 咖啡 可乐 果汁 苹果汁 牛奶 水 药水 汉堡 蛋糕 饼干 面包 冰淇淋 巧克力 糖果 棒棒糖 苹果 香蕉 西瓜 蘑菇 胡萝卜 饺子 包子 帽子 皇冠 头盔 眼镜 面具 耳机 披风 靴子 溜冰鞋 翅膀 背包 围巾 手电筒 台灯 蜡烛 灯笼 火把 相机 遥控器 手机
书 魔法书 地图 宝石 水晶球 戒指 镜子 放大镜 钥匙 磁铁 气球 炸弹 烟花 雪球 足球 篮球 皮球 飞盘 种子 花 椅子 桌子 箱子 花盆 小鸡 小狗 小猫 恐龙 独角兽 机器人 火箭 飞机 汽车'''.split()
manifest = json.load(open(sys.argv[1], encoding='utf-8')); f = HERE / 'things.json'; out = json.loads(f.read_text(encoding='utf-8')) if f.is_file() else {}; lib = s.models(); t0 = time.time()
def one(zh):
    if zh in out: return
    model = next((k for k, names in quick.NAMES.items() if k in lib and zh in names), ''); out[zh] = powers.card(model or 'thing', f'来一个{zh}', manifest, lib)
with cf.ThreadPoolExecutor(2) as ex: list(ex.map(one, NAMES))
f.write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding='utf-8'); print(len(out), 'things,', sum(bool(c['powers']) for c in out.values()), f'with a function, {time.time() - t0:.0f} s')
for z, c in out.items(): print(z, '|', c['tells'], '| 缺' + c['missing'] if c['missing'] else '', '| 能吃' if c.get('edible') else '')
