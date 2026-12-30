"""What the player is told about things, in sim/guide.js and Runtime/LinchangGuide.cs: both have to say the same, and every way a card can work has to make a
sentence that can be read aloud. Run: python3 mr_plugin/world_test/guide.py"""
import json, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent; RT = HERE.parent / 'sdk/com.linchang.sdk/Runtime'; S = Path('/Applications/Unity/Hub/Editor/6000.6.0f1/Unity.app/Contents/Resources/Scripting')
TELLS = ['扣食指发射，打中的会冻住', '扣食指放出光线，照到的会变小', '扣食指，附近的会睡着', '扣食指，你会飘起来', '扣食指就会发光', '拿在手里就会发光', '拿它去碰，碰到的会变成红色', '扔出去，落点附近的会吓跑', '能打开宝箱', '摇一摇，附近的会睡着', '挥一下发射，打中的会变大', '举到嘴边，附近的会吓跑', '送到嘴边，你会变小', '戴到头上，你会飘起来', '贴到胸前，你会跑得更快', '松开再握紧就会发光', '扣食指，变出 2 个苹果', '扣食指发射，打中的会冻住；扔出去，落点附近的会被推开', '']
WANT = {'挥一下发射，打中的会变大': '拿着它用力挥一下就发射，打中的会变大。', '送到嘴边，你会变小': '把它送到嘴边，你会变小。', '扣食指发射，打中的会冻住': '食指伸直再扣回来就发射，打中的会冻住。', '扣食指，附近的会睡着': '食指伸直再扣回来，附近的会睡着。', '扣食指就会发光': '食指伸直再扣回来就会发光。'}
JS = f'''import {{ Guide }} from '{(HERE.parent / "sim/guide.js").as_uri()}'; for (const t of {json.dumps(TELLS, ensure_ascii=False)}) for (const h of [true, false]) console.log([Guide.use(t, h), Guide.usage('手枪', t, h), Guide.take(h), Guide.arrived('手枪', false, h, h), Guide.plain('球'), Guide.making, Guide.away, Guide.hello('阿布'), Guide.robot('阿布'), Guide.eat('奶茶'), Guide.eat('汉堡'), Guide.hit(t), Guide.aim(h), Guide.missed(h), ...[0, 24, -26, 69, -71, 139, -141, 180].map(k => Guide.side(k))].join('|'));'''
CS = 'using System; using Linchang; class T { static void Main() { Console.OutputEncoding = new System.Text.UTF8Encoding(false); foreach (var t in new[] { ' + ', '.join(json.dumps(t, ensure_ascii=False) for t in TELLS) + ' }) foreach (var h in new[] { true, false }) Console.WriteLine(string.Join("|", Guide.Use(t, h), Guide.Usage("手枪", t, h), Guide.Take(h), Guide.Arrived("手枪", false, h, h), Guide.Plain("球"), Guide.Making, Guide.Away, Guide.Hello("阿布"), Guide.Robot("阿布"), Guide.Eat("奶茶"), Guide.Eat("汉堡"), Guide.Hit(t), Guide.Aim(h), Guide.Missed(h), Guide.Side(0), Guide.Side(24), Guide.Side(-26), Guide.Side(69), Guide.Side(-71), Guide.Side(139), Guide.Side(-141), Guide.Side(180))); } }'
with tempfile.TemporaryDirectory() as d:
    d = Path(d); (d / 'm.mjs').write_text(JS, encoding='utf-8'); (d / 'T.cs').write_text(CS, encoding='utf-8'); mono = S / 'MonoBleedingEdge/bin/mono'
    js = subprocess.run(['node', '--no-warnings', d / 'm.mjs'], capture_output=True, text=True, check=True).stdout; b = subprocess.run([mono, S / 'MonoBleedingEdge/lib/mono/4.5/csc.exe', '-nologo', '-langversion:9', f'-out:{d}/t.exe', d / 'T.cs', RT / 'LinchangGuide.cs'], capture_output=True, text=True)
    if b.returncode: sys.exit(b.stdout)
    cs = subprocess.run([mono, d / 't.exe'], capture_output=True, text=True, check=True).stdout
a, b = js.strip('\n').split('\n'), cs.strip('\ufeff\n').split('\n'); same = sum(x == y for x, y in zip(a, b)); good = len(a) == len(b) == same and all(a[2 * TELLS.index(t)].split('|')[0] == w for t, w in WANT.items())
for x, y in zip(a, b):
    if x != y: print('js', x, '\nc#', y)
for t, l in zip(TELLS, a[::2]): print(' ', l.split('|')[0])
print(f'{same} of {len(a)} lines are the same in both'); sys.exit(not good)
