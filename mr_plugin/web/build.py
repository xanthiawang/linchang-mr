"""Puts the simulator together as a plain web page that needs no service: local/site. publish_site.py pushes it to GitHub Pages.
Run: .asr/bin/python mr_plugin/web/build.py      Lines are spoken by voices.py, functions of things are made by things.py."""
import json, re, shutil, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; ROOT = M.parent; OUT = ROOT / 'local/site'; sys.path.insert(0, str(M / 'service')); import powers, quick, world
voices = OUT / 'voice'; kept = None
if voices.is_dir(): kept = ROOT / 'local/site_voice'; shutil.rmtree(kept, ignore_errors=True); shutil.move(voices, kept)
shutil.rmtree(OUT, ignore_errors=True); (OUT / 'sim').mkdir(parents=True); (OUT / '.nojekyll').write_text('')
if kept: shutil.move(kept, voices)
else: voices.mkdir(); (voices / 'list.json').write_text('[]')
# ---- the page and its scripts: absolute addresses become relative ones
for f in M.glob('sim/*.js'): (OUT / 'sim' / f.name).write_text(f.read_text(encoding='utf-8').replace("from '/sim/", "from './"), encoding='utf-8')
page = (M / 'sim/index.html').read_text(encoding='utf-8').replace('"/sim/three/', '"./sim/three/').replace('src="/sim/sim.js"', 'src="./sim/sim.js"').replace('<title>临场 MR 模拟房间</title>', '<title>临场 MR+AI 网页试玩</title>\n<meta name="description" content="说一句话，它就到你手边。混合现实游戏原型，用手和说话来玩。">').replace('</head>', '<link rel="icon" href="data:,">\n<script src="./web/backend.js"></script>\n</head>')
assert '/sim/' not in re.sub(r'\./sim/', '', page), 'an absolute address is left'
(OUT / 'index.html').write_text(page.replace('</body>', (HERE / 'cover.html').read_text(encoding='utf-8') + '</body>'), encoding='utf-8'); shutil.copytree(ROOT / 'local/pyodide', OUT / 'pyodide'); (OUT / 'pyodide/NOTICE.txt').write_text('Pyodide 314.0.8, unchanged, Mozilla Public License 2.0. Source: https://github.com/pyodide/pyodide\n', encoding='utf-8'); (OUT / 'web').mkdir(); shutil.copy2(HERE / 'backend.js', OUT / 'web'); shutil.copy2(HERE / 'start.sh', OUT)
(OUT / 'start.ps1').write_text(re.sub(r'[^\x00-\x7f]', lambda m: '\\u%04x' % ord(m[0]), (HERE / 'start.ps1').read_text(encoding='utf-8')), encoding='ascii')
for f in ('story_gate.json',): shutil.copy2(M / 'sim' / f, OUT / 'sim' / f)
shutil.copy2(M / 'sdk/com.linchang.sdk/Runtime/Resources/LinchangShapes.json', OUT / 'sim/shapes.json'); (OUT / 'sim/names.json').write_text(json.dumps(quick.NAMES, ensure_ascii=False), encoding='utf-8')
T = ROOT / 'node_modules/three'
for f in ('build/three.module.js', 'build/three.core.js', 'LICENSE', 'examples/jsm/loaders/GLTFLoader.js', 'examples/jsm/utils/BufferGeometryUtils.js', 'examples/jsm/utils/SkeletonUtils.js'): (OUT / 'sim/three' / f).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(T / f, OUT / 'sim/three' / f)
# ---- stories: those made for the tests, the kept ones of the test service, and the sample with its models
stories, seen = [], set(); every = [json.load(open(M / 'sim/worlds/pirate.json', encoding='utf-8'))] + json.load(open(M / 'world_test/kept_kinds.json', encoding='utf-8')) + json.load(open(M / 'world_test/kept.json', encoding='utf-8')) + json.load(open(HERE / 'more_stories.json', encoding='utf-8'))
for w in every:
    if (w['title'], w['speaker']['name']) in seen: continue
    seen.add((w['title'], w['speaker']['name'])); w.setdefault('kind', 'wish'); w.setdefault('thief', {'zh': ''}); w['speaker'].setdefault('model', ''); w['speaker'].setdefault('shape', world.figure(w['speaker']['name'], w['speaker']['look'], w['title'])); w['look']['job'] = w['speaker']['job'] = ''
    if w['look'].get('picture'): w['look']['picture'] = 'sim/worlds/pirate.jpg'
    for t in w['things']: t['job'] = ''; powers.dress(t['card'])
    for b in w['story']['beats']:                                                  # the kinder numbers of today for stories made earlier
        if (b.get('task') or {}).get('kind') == 'escort': b['task'].update({'every': 6, 'most': 2, 'speed': .42, 'first': 5} if b['id'] == 'walk' else {'every': 6.5, 'most': 3, 'speed': .4, 'first': 5})
        if (b.get('task') or {}).get('kind') == 'guard': b['task'].update({'seconds': 26, 'every': 6, 'most': 2, 'speed': .34} if b['id'] == 'wave' else {'seconds': 30, 'every': 4, 'most': 3, 'speed': .42})
    stories.append(w)
(OUT / 'sim/worlds').mkdir(); shutil.copy2(M / 'sim/worlds/pirate.jpg', OUT / 'sim/worlds'); (OUT / 'sim/worlds/pirate.json').write_text(json.dumps(stories[0], ensure_ascii=False), encoding='utf-8')
# ---- models, and the Python that runs in the page
lib = json.load(open(ROOT / 'codeworld/assets/assets.json', encoding='utf-8')); (OUT / 'sim/glb').mkdir()
for k in lib:
    if (ROOT / f'codeworld/assets/{k}.glb').is_file(): shutil.copy2(ROOT / f'codeworld/assets/{k}.glb', OUT / 'sim/glb')
P = OUT / 'py'; files = []
def put(name, data): (P / name).parent.mkdir(parents=True, exist_ok=True); (P / name).write_bytes(data if isinstance(data, bytes) else data.encode()); files.append(name)
for f in ('linchang_service', 'quick', 'rules', 'fixed_rules', 'story', 'companion', 'powers', 'world', 'helping', 'answer', 'voice', 'forge'): put(f'mr_plugin/service/{f}.py', (M / f'service/{f}.py').read_bytes())
put('mr_plugin/service/model_names.json', json.dumps(quick.NAMES, ensure_ascii=False)); put('mr_plugin/sdk/com.linchang.sdk/Runtime/Resources/LinchangShapes.json', '{}'); put('codeworld/assets/assets.json', json.dumps(lib, ensure_ascii=False)); put('web_service.py', (HERE / 'web_service.py').read_bytes()); put('things.json', (HERE / 'things.json').read_bytes()); put('stories.json', json.dumps(stories, ensure_ascii=False))
(P / 'files.json').write_text(json.dumps({'files': files, 'empty': [f'thirdparty_game/props/{k}.lcm' for k in lib], 'models': sum(not v.get('story') for v in lib.values())}))
# ---- the hand finder: MediaPipe by Google, Apache-2.0, fetched once into local/eyes. Without it the page asks for it elsewhere.
E = ROOT / 'local/eyes'; pack = E / 'pkg/package'
if (E / 'hand_landmarker.task').is_file():
    (OUT / 'eyes').mkdir(); shutil.copytree(pack / 'wasm', OUT / 'eyes/wasm'); shutil.copy2(pack / 'vision_bundle.mjs', OUT / 'eyes')
    for f in ('hand_landmarker.task', 'blaze_face_short_range.tflite'): shutil.copy2(E / f, OUT / 'eyes')
    (OUT / 'eyes/NOTICE.txt').write_text('MediaPipe Tasks Vision 0.10.21, HandLandmarker and BlazeFace models by Google, Apache License 2.0, unchanged. https://github.com/google-ai-edge/mediapipe\n')
print(len(stories), 'stories,', len(list((OUT / 'sim/glb').iterdir())), 'models,', round(sum(f.stat().st_size for f in OUT.rglob('*') if f.is_file()) / 1e6), 'MB')
