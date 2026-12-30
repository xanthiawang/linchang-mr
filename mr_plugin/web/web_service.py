"""The service inside the web page: the very Python files of mr_plugin/service, run by Pyodide in the visitor's browser. There is no language model, so what fixed code
understands is what the page understands. Functions of things and whole stories were made beforehand (things.json, stories.json). backend.js calls these functions."""
import json, random, re, sys, time
sys.path.insert(0, '/app/mr_plugin/service')
import rules
def gone(*a, **k): raise OSError('the web page has no language model')
rules.ask = gone
import linchang_service as s, powers, quick, world
s.urllib.request.urlopen = gone; s.log = lambda row: None
read = lambda f: json.load(open('/app/' + f, encoding='utf-8')); THINGS, STORIES = read('things.json'), read('stories.json'); made = {}; told = []


def utterance(raw):
    q = json.loads(raw); text = s.mend(str(q.get('text', '')).strip())
    if not text: return json.dumps({'text': '', 'commands': [], 'say': '没听清，再说一次。', 'unheard': True, 'silent': True})
    try: return json.dumps(s.respond(q, text, {}, time.perf_counter()), ensure_ascii=False)
    except (ValueError, KeyError, TypeError, OSError) as e: return json.dumps({'text': text, 'commands': [], 'say': '这句话我还没学会，换个说法试试。', 'timing': {}, 'why': str(e)[:200]}, ensure_ascii=False)


def card(raw):
    q = json.loads(raw); name = re.sub(r'[^a-z0-9_]', '', str(q.get('name', '')).lower())[:24] or 'thing'; text = str(q.get('text') or ''); zh = (quick.NAMES.get(name) or [''])[0] or powers.noun(text); lib = s.models()
    c = powers.fixed_card(name, zh, text, q.get('manifest') or {}, lib) if text else None
    if not c: like = max((k for k in THINGS if zh.endswith(k)), key=len, default=''); c = json.loads(json.dumps(THINGS[like])) if like else {'powers': [], 'tells': '', 'missing': '', 'lock': {'key': '', 'inside': {'model': '', 'card': '', 'count': 1}}, 'thought': ''}
    return json.dumps(powers.dress({**c, 'id': name, 'zh': zh, 'model': name if name in lib else ''}), ensure_ascii=False)


def story(raw):
    """The finished story that comes nearest to what was asked for, one that has not been told yet if there is one."""
    ask = str(json.loads(raw).get('ask', '')); bare = re.sub(r'[^\u4e00-\u9fff]', '', re.sub(r'故事|讲|一个|来|给我|我想|听|玩|帮|的', '', ask)); pairs = {bare[k:k + 2] for k in range(len(bare) - 1)}; kind = next((k for k, w in world.ASKED.items() if w.search(ask)), '')
    fits = lambda w: 3 * sum(p in w['title'] + w['premise'] + w['speaker']['name'] + ''.join(t['card']['zh'] for t in w['things']) for p in pairs) + 2 * (w.get('kind') == kind) - 2.5 * (w['title'] in told) + (w['speaker'].get('model') != '') * .5 + random.random() * .4
    w = json.loads(json.dumps(max(STORIES, key=fits))); told.append(w['title']); i = 'w%08x' % random.randrange(16 ** 8); made[i] = (ask, w); return json.dumps({'id': i, 'state': 'done', 'say': f"这个故事叫{w['title']}。", 'world': w, 'seconds': 0}, ensure_ascii=False)


def keep(i):
    if i in made: s.KEPT.keep(i, *made[i])
def kept(): return json.dumps({'worlds': s.KEPT.told()[:12]}, ensure_ascii=False)
def again(i): w = s.KEPT.revive(i); return json.dumps({'id': i, 'state': 'done', 'say': '', 'world': w} if w else {'error': 'not found'}, ensure_ascii=False)
