"""Speaks a line in Chinese. Nothing leaves this Mac. The simulator and the headset play the same WAV.

Two ways, the better one first:
  model   Qwen3-TTS on this Mac's GPU (voice_model.py), when .tts and local/tts_model are there and it has been loaded. Natural, and it can be told the mood.
  say     the voices that macOS brings along. Always there, sounds like a machine. Used until the model is ready, and when it fails or is too slow.
Every character keeps one voice: it is picked from its name and look, the companion has its own. A line that was spoken before is answered from memory, and the lines of a
story are spoken ahead (warm), so that nobody waits for them."""
import atexit, hashlib, heapq, itertools, json, os, re, subprocess, tempfile, threading, time
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]; PYTHON = ROOT / '.tts/bin/python'; MODEL = ROOT / 'local/tts_model'
COMPANION = 'Tingting'; RATE = 22050
# How each voice of macOS reads: words a minute, and a word in the character's name or look that calls for it.
CAST = {'Flo': (205, r'女孩|公主|仙女|妹|姐|fairy|girl|princess|mermaid'), 'Sandy': (210, r'兔|猫|鸟|鸡|鸭|企鹅|鼠|rabbit|cat|bird|penguin|mouse|duck|chick'), 'Shelley': (195, r'狐|鹿|花|fox|deer|flower'),
        'Eddy': (205, r'男孩|弟|王子|机器人|robot|boy|prince|astronaut'), 'Reed': (195, r'侦探|船长|海盗|骑士|detective|pirate|captain|knight'), 'Rocko': (185, r'熊|龙|怪|巨人|雪人|bear|dragon|monster|giant|snowman'),
        'Grandma': (180, r'奶奶|婆|女巫|巫婆|witch|old woman|grandma'), 'Grandpa': (175, r'爷爷|老|巫师|wizard|old man|turtle|龟')}
# The voices of the model whose own language is Chinese, and how a character of this kind talks. Serena is kept for the companion.
GUIDE = ('Serena', '亲切自然，像在身边说话的朋友，语速适中')
ROLES = [(r'奶奶|婆|女巫|巫|魔女|witch|old woman|grandma', 'Vivian', '像童话里的女巫，声音拖长一点，神秘又俏皮'), (r'爷爷|老|巫师|龟|wizard|old man|turtle', 'Uncle_Fu', '像慈祥的老爷爷，慢悠悠的'),
         (r'熊|龙|怪|巨人|雪人|象|牛|bear|dragon|monster|giant|snowman|elephant', 'Uncle_Fu', '像憨厚的大个子，声音低沉，有点笨拙'), (r'侦探|船长|海盗|骑士|水手|detective|pirate|captain|knight|sailor', 'Dylan', '像豪爽的船长，中气十足'),
         (r'机器人|宇航|外星|robot|astronaut|alien', 'Eric', '像好奇的小机器人，一字一句很清楚'), (r'男孩|弟|王子|狗|狼|boy|prince|dog|wolf', 'Dylan', '像活泼的男孩'),
         (r'女孩|公主|仙女|妹|姐|兔|猫|鸟|鸡|鸭|企鹅|鼠|狐|鹿|花|fairy|girl|princess|mermaid|rabbit|cat|bird|penguin|mouse|duck|chick|fox|deer|flower', 'Vivian', '像可爱的小动物，声音又轻又软，有点着急')]
lock = threading.Lock(); made = OrderedDict(); have = None; KEEP = 300


def voices():
    """The Chinese voices of macOS by first name -> full name, or {} where there are none."""
    global have
    if have is None:
        try: out = subprocess.run(['say', '-v', '?'], capture_output=True, text=True, timeout=10).stdout
        except (OSError, subprocess.TimeoutExpired): out = ''
        have = {m[1].split(' ')[0]: m[1] for m in re.finditer(r'^(.+?)\s+zh_CN\s', out, re.M)}
    return have


def pick(name, look=''):
    """(first name of the macOS voice, words a minute) for a character. The same name always gives the same voice."""
    got = [v for v in CAST if v in voices()]
    if not got: return (COMPANION, 200)
    for v in got:
        if re.search(CAST[v][1], f'{name} {look}'.lower()): return v, CAST[v][0]
    v = got[hashlib.sha256(name.encode()).digest()[0] % len(got)]; return v, CAST[v][0]


def role(name, look='', temper=''):
    """(voice of the model, how to say it) for a character; no name is the companion. What it is called decides before what it looks like."""
    if not name: return GUIDE
    for text in (name, look.lower()):
        for words, who, how in ROLES:
            if re.search(words, text): return who, how + (f'，{temper}' if temper else '')
    who = ('Vivian', 'Uncle_Fu', 'Dylan', 'Eric')[hashlib.sha256(name.encode()).digest()[0] % 4]; return who, temper or '像童话故事里的角色，生动有趣'


def plain(text):
    """Only what can be read aloud. say has its own commands in double square brackets, so no bracket may get through."""
    return re.sub(r'[^\u4e00-\u9fffA-Za-z0-9，。！？、：；,.!?~…— ]', '', str(text or ''))[:160].strip()


class Speaker:
    """The model in its own process. One sentence at a time; what a player waits for comes before what is spoken ahead."""
    def __init__(self): self.p = None; self.ready = False; self.jobs = []; self.n = itertools.count(); self.wake = threading.Condition(); self.dir = tempfile.mkdtemp(prefix='linchang_voice_'); self.ms = []
    def start(self):
        if not PYTHON.is_file() or not (MODEL / 'model.safetensors').is_file() or self.p: return False
        self.p = subprocess.Popen([PYTHON, '-u', Path(__file__).with_name('voice_model.py'), MODEL], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(ROOT / 'local/tts_model.log', 'a'), text=True, env={**os.environ, 'HF_HUB_OFFLINE': '1'})
        atexit.register(self.stop); threading.Thread(target=self.run, daemon=True).start(); return True
    def stop(self):
        if self.p and self.p.poll() is None: self.p.terminate()
    def run(self):
        line = self.p.stdout.readline(); self.ready = '"ready"' in line; print('voice model', line.strip() or 'did not start, see local/tts_model.log', flush=True)
        while self.ready:
            with self.wake:
                while not self.jobs: self.wake.wait()
                job = heapq.heappop(self.jobs)[2]
            f = f'{self.dir}/line.wav'
            try:
                self.p.stdin.write(json.dumps({'text': job['text'], 'speaker': job['who'], 'instruct': job['how'], 'out': f}, ensure_ascii=False) + '\n'); self.p.stdin.flush(); a = json.loads(self.p.stdout.readline())
                job['wav'] = Path(f).read_bytes() if a.get('done') else None; self.ms = (self.ms + [a.get('ms', 0)])[-50:]
            except (OSError, ValueError): self.ready = False; job['wav'] = None
            job['done'].set()
    def ask(self, text, who, how, first=True):
        """A job; job['done'] is set when job['wav'] is there, None when it failed."""
        job = {'text': text, 'who': who, 'how': how, 'wav': None, 'done': threading.Event()}
        with self.wake: heapq.heappush(self.jobs, (0 if first else 1, next(self.n), job)); self.wake.notify()
        return job
SPEAKER = Speaker(); running = {}


def remember(key, wav):
    with lock:
        made[key] = wav; made.move_to_end(key)
        while len(made) > KEEP: made.popitem(last=False)


def with_model(text, name, look, temper, first=True, wait=9):
    who, how = role(name, look, temper); key = (who, how, text)
    with lock:
        if key in made: made.move_to_end(key); return made[key]
        job = running.get(key)
        if not job: job = running[key] = SPEAKER.ask(text, who, how, first)
        elif first and not job['done'].is_set():
            with SPEAKER.wake:                                                      # somebody waits now for what was to be spoken ahead
                for n, (rank, order, j) in enumerate(SPEAKER.jobs):
                    if j is job: SPEAKER.jobs[n] = (0, order, j); heapq.heapify(SPEAKER.jobs); break
    if not wait: return None
    got = job['done'].wait(wait)
    with lock: running.pop(key, None) if got else None
    if job['wav']: remember(key, job['wav'])
    return job['wav']


def warm(lines, name, look='', temper=''):
    """Speaks the lines of a story ahead, in the background."""
    if not SPEAKER.ready: return
    def go():
        for t in lines:
            if (t := plain(t)): with_model(t, name, look, temper, first=False, wait=120)
    threading.Thread(target=go, daemon=True).start()


def with_say(text, name, look):
    who, rate = pick(name, look) if name else (COMPANION, 215)
    if who not in voices(): return None
    key = ('say', who, text)
    with lock:
        if key in made: made.move_to_end(key); return made[key]
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / 'line.wav'; subprocess.run(['say', '-v', voices()[who], '-r', str(rate), '-o', f, f'--data-format=LEI16@{RATE}', '--', text], check=True, timeout=20, capture_output=True); wav = f.read_bytes()
    remember(key, wav); return wav


def speak(text, name='', look='', temper=''):
    """WAV bytes, 16 bit mono, or None. name '' is the companion."""
    text = plain(text)
    if not re.search(r'[\u4e00-\u9fffA-Za-z0-9]', text): return None
    return (with_model(text, name, look, temper) if SPEAKER.ready else None) or with_say(text, name, look)
