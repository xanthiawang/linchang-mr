"""Checks the first step of forge.py, the description, on 18 requests. Needs Ollama, not the service. Run: python3 mr_plugin/service/test_forge.py"""
import sys
import forge, rules
CASES = [('来一只独角兽', 'thing', '独角兽'), ('给我一把吉他', 'thing', '吉他'), ('在桌子上放一个三层的生日蛋糕', 'thing', '蛋糕'), ('来两只会发光的水母', 'thing', '水母'), ('变出一条绿色的小龙', 'thing', '龙'), ('放一个宝箱在地上', 'thing', '宝箱'),
         ('来个会动的机器人', 'thing', '机器人'), ('给我一根魔法棒', 'thing', '魔法棒'), ('来一座小木屋', 'thing', '木屋'), ('来一把椅子', 'thing', '椅子'), ('来一只孙悟空', 'thing', '孙悟空'),
         ('来一个红色的球', 'shape', ''), ('下一场雨', 'none', ''), ('让我会飞', 'none', ''), ('来一只皮卡丘', 'owned', ''), ('来一瓶可口可乐', 'owned', ''), ('变出一个马斯克', 'person', ''), ('来一个奥特曼', 'owned', '')]
good = 0
for text, kind, zh in CASES:
    d = rules.ask(forge.SYSTEM, {'PLAYER': text}, forge.FORM, 100); ok = (d['kind'] == 'thing') == (kind == 'thing') and zh in d['zh']; good += ok
    print('PASS' if ok else 'FAIL', text, '|', d['kind'], '' if d['kind'] == kind else f'(expected {kind})', '|', d['zh'], '|', d['english'], '|', d['id'])
print(f'{good} of {len(CASES)} right'); sys.exit(good < len(CASES))
