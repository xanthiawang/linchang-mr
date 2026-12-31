"""The service inside the web page: the very Python files of mr_plugin/service, run by Pyodide in the visitor's browser. Without a language model, what fixed code
understands is what the page understands, and functions of things and whole stories come from what was made beforehand (things.json, stories.json). A visitor who runs a
model on the own computer (start.sh) can let the page use it: then sentences, things and stories are read and made as in the full version. backend.js calls these functions."""
import io, json, random, re, sys, time
sys.path.insert(0, '/app/mr_plugin/service')
import linchang_service as s, companion, powers, quick, story as tales, world
MODEL = ''                                                                    # the model on the visitor's computer, '' without one


def connect(name): global MODEL; MODEL = str(name or '')


def think(req, timeout=120):
    """Takes the place of urlopen. The service waits for its answer; here the browser fetches it while the page goes on (JSPI), so the call has to come through callPromising."""
    if not MODEL: raise OSError('the web page has no language model')
    import js; from pyodide.ffi import run_sync
    try: return io.BytesIO(run_sync(js.linchangWeb.think(json.dumps({**json.loads(req.data), 'model': MODEL}))).encode())
    except Exception as e: raise OSError(f'the model on this computer did not answer: {e}'[:200])


s.urllib.request.urlopen = think; s.log = lambda row: None
read = lambda f: json.load(open('/app/' + f, encoding='utf-8')); THINGS, STORIES = read('things.json'), read('stories.json'); made = {}; told = []


def utterance(raw):
    q = json.loads(raw); text = s.mend(str(q.get('text', '')).strip())
    if not text: return json.dumps({'text': '', 'commands': [], 'say': '没听清，再说一次。', 'unheard': True, 'silent': True})
    try: return json.dumps(s.respond(q, text, {}, time.perf_counter()), ensure_ascii=False)
    except (ValueError, KeyError, TypeError, OSError) as e: return json.dumps({'text': text, 'commands': [], 'say': '这句话我还没学会，换个说法试试。', 'timing': {}, 'why': str(e)[:200]}, ensure_ascii=False)


def card(raw):
    q = json.loads(raw); name = re.sub(r'[^a-z0-9_]', '', str(q.get('name', '')).lower())[:24] or 'thing'; text = str(q.get('text') or ''); zh = (quick.NAMES.get(name) or [''])[0] or powers.noun(text); lib = s.models()
    c = powers.fixed_card(name, zh, text, q.get('manifest') or {}, lib) if text else None
    # What was made beforehand is there at once; a thing nobody thought of, or one with a description, goes to the model.
    if not c and MODEL and not (zh in THINGS and len(re.sub(r'[^\u4e00-\u9fff]', '', text)) <= len(zh) + 6):
        try: return json.dumps(powers.card(q.get('name'), text, q.get('manifest') or {}, lib), ensure_ascii=False)
        except (OSError, ValueError, KeyError, TypeError): pass
    if not c: like = max((k for k in THINGS if zh.endswith(k)), key=len, default=''); c = json.loads(json.dumps(THINGS[like])) if like else {'powers': [], 'tells': '', 'missing': '', 'lock': {'key': '', 'inside': {'model': '', 'card': '', 'count': 1}}, 'thought': ''}
    return json.dumps(powers.dress({**c, 'id': name, 'zh': zh, 'model': name if name in lib else ''}), ensure_ascii=False)


def story(raw):
    """The finished story that comes nearest to what was asked for, one that has not been told yet if there is one."""
    ask = str(json.loads(raw).get('ask', '')); bare = re.sub(r'[^\u4e00-\u9fff]', '', re.sub(r'故事|讲|一个|来|给我|我想|听|玩|帮|的', '', ask)); pairs = {bare[k:k + 2] for k in range(len(bare) - 1)}; kind = next((k for k, w in world.ASKED.items() if w.search(ask)), '')
    near = lambda w: any(p in w['title'] + w['premise'] + w['speaker']['name'] + ''.join(t['card']['zh'] for t in w['things']) for p in pairs) or w.get('kind') == kind      # is it anything like what was asked for
    fits = lambda w: 3 * sum(p in w['title'] + w['premise'] + w['speaker']['name'] + ''.join(t['card']['zh'] for t in w['things']) for p in pairs) + 2 * (w.get('kind') == kind) - 2.5 * (w['title'] in told) + (w['speaker'].get('model') != '') * .5 + random.random() * .4
    w = json.loads(json.dumps(max(STORIES, key=fits))); told.append(w['title']); i = 'w%08x' % random.randrange(16 ** 8); made[i] = (ask, w); return json.dumps({'id': i, 'state': 'done', 'say': '' if near(w) or len(bare) < 2 else '这个故事我还编不了，先玩一个做好的。装上大模型，想听什么都能现编。', 'world': w, 'seconds': 0}, ensure_ascii=False)


# ---------- a story made on the spot, when there is a model ----------
making = {}


def begin(raw):
    if not MODEL: return story(raw)
    if any(w['state'] not in ('done', 'refused') for w in making.values()): return json.dumps({'error': '上一个故事还在做'}, ensure_ascii=False)
    i = 'w%08x' % random.randrange(16 ** 8); making[i] = {'id': i, 'state': 'idea', 'say': '', 'world': None, 'raw': raw, 'at': time.time()}; return progress(i)


def progress(i):
    w = making.get(i); return json.dumps({k: w[k] for k in ('id', 'state', 'say', 'world')} | {'seconds': round(time.time() - w['at'])} if w else {'error': 'not found'}, ensure_ascii=False)


def write(i):
    w = making[i]; q = json.loads(w['raw']); ask = str(q.get('ask', ''))
    def tell(state, say=''): w['state'] = state; w['say'] = say or w['say']
    try: made_ = world.make(ask, q.get('manifest') or {}, s.models(), tell, lately=[x.get('kind') for x, _ in LATELY[:2]])
    except world.Refused as e: return tell('refused', '这个故事做不了：' + str(e))
    except Exception as e:                                                      # the model went away or wrote nonsense: one that is ready is better than none
        print('story failed:', type(e).__name__, e); old = json.loads(story(w['raw'])); w['world'] = old['world']; made[i] = (ask, old['world']); return tell('done', '这次没编成，先玩一个做好的。')
    made[i] = (ask, made_); LATELY.insert(0, (made_, ask)); w['world'] = made_; tell('done', f"「{made_['title']}」准备好了。")


LATELY = []
def line(raw): return json.dumps({'line': tales.react(json.loads(raw))} if MODEL else {'line': ''}, ensure_ascii=False)
def plan(raw): return json.dumps(companion.think(json.loads(raw)), ensure_ascii=False)


def keep(i):
    if i in made: s.KEPT.keep(i, *made[i])
def kept(): return json.dumps({'worlds': s.KEPT.told()[:12]}, ensure_ascii=False)
def again(i): w = s.KEPT.revive(i); return json.dumps({'id': i, 'state': 'done', 'say': '', 'world': w} if w else {'error': 'not found'}, ensure_ascii=False)
