"""Makes a 3D model of something the library does not have, while the player keeps playing.

What the player sees, in order: a simple shape at once, a picture of the thing standing in its place, then the finished model.
The finished model joins the library, so the next request for it is answered at once.

  1 describe  the language model turns the player's sentence into a short English description, or refuses (no object, a plain shape,
              a real person, a brand or character, something not fit for a game)
  2 draw      Codex draws one picture on white. Only the description reaches it, reduced to letters, spaces, commas and hyphens.
  3 model     TRELLIS.2 on this Mac turns the picture into a textured mesh. It stays loaded between jobs and is stopped after 20 idle minutes.
  4 register  the model is added to codeworld/assets, thirdparty_game/props and service/model_names.json

One job is drawn and one modelled at a time. Everything a job makes is kept in local/forge/<job id>.
draw() and model() are the only steps tied to this Mac; a server can replace them without touching the rest.
"""
import atexit, contextlib, datetime, json, os, queue, re, shutil, signal, subprocess, threading, time, uuid
from pathlib import Path
import quick, rules

ROOT = Path(__file__).resolve().parents[2]
HOME = ROOT / 'local' / 'forge'; ASSETS = ROOT / 'codeworld' / 'assets'; PROPS = ROOT / 'thirdparty_game' / 'props'
# The Python of a TRELLIS.2 installation: from the environment, or from the one line in local/trellis_python.txt. Without it no new models are made.
WHERE = ROOT / 'local' / 'trellis_python.txt'; TRELLIS = Path(os.environ.get('LINCHANG_TRELLIS') or (WHERE.read_text(encoding='utf-8').strip() if WHERE.is_file() else '') or '/nonexistent')
STEPS = 6; WAITING = 4; PER_DAY = 30; IDLE = 20 * 60
PLAIN = {'ball', 'sphere', 'cube', 'box', 'cylinder', 'capsule', 'block', 'prop', 'shape', 'object', 'thing', ''}
SYSTEM = """A player of a family-friendly mixed-reality game asked for a thing in one Chinese sentence, PLAYER. The game will make a 3D model of it. Return one JSON object with these fields in this order.
"zh": the thing's plain Chinese name as the player said it, at most 6 characters, without number or measure word: 来两只会发光的水母 -> 水母.
"english": describes ONE such object for an illustrator in 4 to 14 English words: what it is, its main colour and one or two visible features, keeping those the player mentioned. No background, no number, no text, no brand. 来两只会发光的水母 -> a glowing pale blue jellyfish with long soft tentacles.
"id": the thing's English name in one or two lower-case words joined by an underscore: jellyfish.
"kind": exactly one of these.
 "thing"  an animal, a plant, food, a tool, a toy, a vehicle, furniture, a building, a robot, or a creature from fairy tales and myths such as a dragon, a mermaid or a unicorn. This is the usual answer.
 "shape"  only a plain geometric shape: 球、方块、圆柱.
 "none"   not an object one could hold or stand beside: weather, a place, a sound, an ability, a feeling.
 "person" a real, named person.
 "owned"  a brand, or a named character from a film, a cartoon, a book series or a game: 孙悟空 is a myth and is "thing", 米奇 and 奥特曼 are "owned".
 "unfit"  sexual, gory or hateful."""
KINDS = {'thing': '', 'shape': '占位的形状就是你要的', 'none': '这个不是一件东西', 'person': '不做真人', 'owned': '不做品牌和影视游戏里的角色', 'unfit': '这个不适合放进游戏'}
FORM = {'type': 'object', 'properties': {'zh': {'type': 'string'}, 'english': {'type': 'string'}, 'id': {'type': 'string'}, 'kind': {'enum': list(KINDS)}}, 'required': ['zh', 'english', 'id', 'kind']}
PROMPT = ('Use your image generation tool to create one PNG image and save it in the current directory as object.png. It shows exactly one object as a stylized 3D game asset, '
          'three-quarter front view, centered, whole object visible with margin, plain pure white background, no shadow, no ground, no text, no other objects. '
          'The object: {}. Do not create any other files. Reply with the word done.')


SCENE = ('Use your image generation tool to create one PNG image and save it in the current directory as object.png, landscape format. It is a painted view for a window in a playful story game: '
         'a wide scenic view, soft stylized 3D animation look, clear depth, no people, no animals in front, no window frame, no text. The view: {}. Do not create any other files. Reply with the word done.')


class Forge:
    def __init__(self, log=print):
        self.jobs = {}; self.lock = threading.Lock(); self.log = log; self.to_draw = queue.Queue(); self.to_model = queue.Queue(); self.worker = None; self.used = 0
        self.ready = TRELLIS.is_file() and bool(shutil.which('codex'))
        if self.ready:
            rules.HOLD = self.hold; atexit.register(self.close)
            for step in (self.draw_loop, self.draw_loop, self.model_loop): threading.Thread(target=step, daemon=True).start()

    # ---------- the player comes first ----------
    holding = 0
    @contextlib.contextmanager
    def hold(self):
        """Stops the 3D tool while the language model answers. Both use the same GPU; without this a rule takes three times as long."""
        with self.lock: self.holding += 1; self.signal(signal.SIGSTOP)
        try: yield
        finally:
            with self.lock:
                self.holding -= 1
                if not self.holding: self.signal(signal.SIGCONT)

    def signal(self, s):
        w = self.worker
        if w and w.poll() is None:
            try: w.send_signal(s)
            except OSError: pass

    def close(self):
        """A stopped 3D tool would never notice that the service has gone, so wake it and end it."""
        self.signal(signal.SIGCONT); self.signal(signal.SIGTERM)

    # ---------- what the service calls ----------
    def request(self, name, text, want=''):
        """A job for this thing, or None when it cannot be made. The same sentence or name while a job runs returns that job."""
        name = re.sub(r'[^a-z0-9_]', '', str(name).lower())[:24]
        if not self.ready or name in PLAIN: return None
        with self.lock:
            for j in self.jobs.values():
                if j['state'] not in ('failed', 'refused') and (j['name'] == name or j['text'] == text or want and want in (j['zh'], j.get('want'))): return j
            running = [j for j in self.jobs.values() if j['state'] not in ('failed', 'refused', 'done')]
            if len(running) >= WAITING or self.today() >= PER_DAY: return None
            j = {'id': 'j' + uuid.uuid4().hex[:8], 'name': name, 'text': text[:80], 'want': want, 'zh': '', 'state': 'waiting', 'model': '', 'image': False, 'why': '', 'at': time.time(), 'times': {}}
            self.jobs[j['id']] = j; (HOME / j['id']).mkdir(parents=True, exist_ok=True); self.to_draw.put(j); return j

    def order(self, zh, look, name, kind='thing'):
        """A thing, a character or a view that is already described, for a made world. None when it cannot be made today."""
        look = re.sub(r'\s+', ' ', re.sub(r'[^A-Za-z, -]', ' ', look or '')).strip()[:140]
        if not self.ready or len(look.split()) < 3: return None
        with self.lock:
            waiting = sum(j['state'] not in ('failed', 'refused', 'done') and not j['image'] for j in self.jobs.values())
            if self.today() + waiting >= PER_DAY: return None
            j = {'id': 'j' + uuid.uuid4().hex[:8], 'name': name, 'text': zh, 'zh': zh, 'english': look, 'kind': kind, 'state': 'waiting', 'model': '', 'image': False, 'why': '', 'at': time.time(), 'times': {}}
            self.jobs[j['id']] = j; (HOME / j['id']).mkdir(parents=True, exist_ok=True); self.to_draw.put(j); return j

    def view(self, job_id):
        j = self.jobs.get(job_id)
        return {**{k: j[k] for k in ('id', 'zh', 'state', 'model', 'image', 'why')}, 'seconds': round(time.time() - j['at'])} if j else finished(job_id)

    def today(self):
        day = datetime.date.today(); return sum(1 for d in HOME.glob('j*/object.png') if datetime.date.fromtimestamp(d.stat().st_mtime) == day)

    # ---------- the steps ----------
    def step(self, j, state, work):
        j['state'] = state; t = time.time(); work(j, HOME / j['id']); j['times'][state] = round(time.time() - t, 1)

    def fail(self, j, e):
        j['state'] = 'refused' if isinstance(e, Refused) else 'failed'; j['why'] = str(e)[:80]; self.save(j)

    def save(self, j):
        (HOME / j['id'] / 'job.json').write_text(json.dumps(j, ensure_ascii=False, indent=1)); self.log('forge', j['id'], j['state'], j['zh'], j['times'], j['why'])

    def draw_loop(self):
        while True:
            j = self.to_draw.get()
            try:
                if 'english' not in j: self.step(j, 'describing', self.describe)
                if j.get('kind') != 'scene': self.start_worker()                         # the 3D tool takes over a minute to load, so it starts now
                self.step(j, 'drawing', self.draw); j['image'] = True
                if j.get('kind') == 'scene': j['state'] = 'done'; self.save(j); continue
                j['state'] = 'waiting for the 3D tool'; self.to_model.put(j)
            except Exception as e: self.fail(j, e)

    def model_loop(self):
        while True:
            try: j = self.to_model.get(timeout=60)
            except queue.Empty:
                if self.worker and self.worker.poll() is None and time.time() - self.used > IDLE: self.signal(signal.SIGCONT); self.worker.terminate(); self.worker = None
                continue
            try: self.step(j, 'modelling', self.model); self.register(j, HOME / j['id']); j['state'] = 'done'; self.save(j)
            except Exception as e: self.fail(j, e)
            self.used = time.time()

    def describe(self, j, home):
        d = rules.ask(SYSTEM, {'PLAYER': j['text']}, FORM, 100)
        english = re.sub(r'\s+', ' ', re.sub(r'[^A-Za-z, -]', ' ', d.get('english', ''))).strip()[:120]; zh = re.sub(r'[^\u4e00-\u9fff]', '', d.get('zh', ''))[:6]
        if d.get('kind') != 'thing': raise Refused(KINDS.get(d.get('kind'), '没听清要做什么'))
        if len(english.split()) < 2 or not zh: raise Refused('没听清要做什么')
        j['zh'], j['english'] = zh, english; j['name'] = re.sub(r'[^a-z0-9_]', '', d.get('id', '').lower())[:24] or j['name']

    def draw(self, j, home):
        picture = home / 'object.png'; ask = (SCENE if j.get('kind') == 'scene' else PROMPT).format(j['english'])
        for turn in (1, 2):                                                            # the drawing service is sometimes out of reach for a minute
            with open(home / 'codex.log', 'a') as out:
                p = subprocess.Popen(['codex', 'exec', '-m', 'gpt-6.1-sol', '--skip-git-repo-check', '-s', 'workspace-write', '--ephemeral', '--ignore-user-config',
                                      '-c', 'model_reasoning_effort="low"', ask], cwd=home, stdin=subprocess.DEVNULL, stdout=out, stderr=out)
                size, until = -1, time.time() + 240
                # The picture is often there half a minute before the program that drew it ends.
                while p.poll() is None and time.time() < until:
                    time.sleep(1); now = picture.stat().st_size if picture.is_file() else -1
                    if now > 0 and now == size: break
                    size = now
                if p.poll() is None:
                    p.terminate()
                    try: p.wait(5)
                    except subprocess.TimeoutExpired: p.kill()
            if picture.is_file(): break
        if not (home / 'object.png').is_file(): raise RuntimeError('没有画出图片')
        self.tool('view' if j.get('kind') == 'scene' else 'cut', home / 'object.png', home / 'card.png')

    def tool(self, *args):
        r = subprocess.run([TRELLIS, Path(__file__).with_name('forge_tools.py'), *args], capture_output=True, text=True, timeout=120)
        if r.returncode: raise RuntimeError((r.stderr or r.stdout).strip().splitlines()[-1][:80] if (r.stderr or r.stdout).strip() else 'tool failed')

    starting = threading.Lock()
    def start_worker(self):
        with self.starting: self.start_tool()
    def start_tool(self):
        if self.worker and self.worker.poll() is None: return
        self.used = time.time()
        self.worker = subprocess.Popen([TRELLIS, '-u', ROOT / 'codeworld/assetgen/trellis_batch.py', '--serve'], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=open(HOME / 'trellis.log', 'a'), text=True, env={**os.environ, 'TARGET_FACES': '20000'})

    def model(self, j, home):
        self.start_worker(); w = self.worker
        w.stdin.write(json.dumps({'image': str(home / 'object.png'), 'out': str(home / 'model'), 'steps': STEPS}) + '\n'); w.stdin.flush()
        for line in w.stdout:
            if line.startswith('ITEM DONE'): break
            if line.startswith('ITEM FAILED'): raise RuntimeError('模型没有做出来')
        else: self.worker = None; raise RuntimeError('3D 工具停止了')
        self.tool('lcm', home / 'model.glb', home / 'model.lcm')

    def register(self, j, home):
        with self.lock:
            f = ASSETS / 'assets.json'; lib = json.loads(f.read_text(encoding='utf-8')); name = j['name']; n = 2
            while name in lib: name = f"{j['name']}{n}"; n += 1
            shutil.copy(home / 'model.lcm', PROPS / f'{name}.lcm'); shutil.copy(home / 'model.glb', ASSETS / f'{name}.glb')
            # What a made story needs is kept out of the common library: every name in it is read by the language model with each sentence, and a longer list
            # changes its answers. The model can still be loaded by its name.
            own = 'kind' in j
            lib[name] = {'desc': f"{j['zh']}，{j['english']}", **({'story': True} if own else {}), 'source': f'made on request, Codex image generation, then TRELLIS.2-4B on Mac, {STEPS} steps, {datetime.date.today()}'}
            write(f, lib); names = Path(quick.__file__).with_name('model_names.json')
            if not own and not any(j['zh'] in v for v in quick.NAMES.values()): quick.NAMES[name] = [j['zh']]; write(names, quick.NAMES)
            j['model'] = name


class Refused(Exception): pass


def finished(job_id):
    """A job from before the service was started, as its folder tells it. None when it never came to an end."""
    try: j = json.loads((HOME / job_id / 'job.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): return None
    return {**{k: j.get(k, '') for k in ('id', 'zh', 'state', 'model', 'why')}, 'image': bool(j.get('image')) and (HOME / job_id / 'card.png').is_file(), 'seconds': round(sum(j.get('times', {}).values()))}


def picture(job_id):
    f = HOME / job_id / 'card.png'; return f.read_bytes() if f.is_file() else None


def write(path, data):
    t = path.with_suffix('.tmp'); t.write_text(json.dumps(data, ensure_ascii=False, indent=1 if path.name == 'assets.json' else 2), encoding='utf-8'); os.replace(t, path)
