// Takes the place of the service on the Mac when the simulator is a plain web page. Requests that would go to the service are answered here: by the service's own Python
// files run in the browser (web_service.py on Pyodide), by hands found with MediaPipe, by the browser's speech recognition, and by lines that were spoken beforehand.
// Pictures of the camera never leave the page. Loaded before sim.js, which asks for window.linchangWeb.
window.linchangWeb = (() => {
  const real = window.fetch.bind(window), base = new URL('./', document.baseURI), json = (o, status = 200) => new Response(typeof o === 'string' ? o : JSON.stringify(o), { status, headers: { 'Content-Type': 'application/json' } });
  // Python for the browser, 6 MB on the way, lies on this very site and at its publisher's. Which is quicker differs from network to network, and one of them may be out of reach.
  const PY = [new URL('pyodide/', base).href, 'https://cdn.jsdelivr.net/npm/pyodide@314.0.8/'], MODELS = 'https://storage.googleapis.com/mediapipe-models/';
  let brain = null; const files = path => real(new URL(path, base));
  async function python() {
    const first = await Promise.any(PY.map(async u => { const r = await real(u + 'pyodide-lock.json'); if (!r.ok) throw Error(r.status); await r.arrayBuffer(); return u; })).catch(() => PY[0]); let why;
    for (const u of [first, ...PY.filter(x => x !== first)]) {
      // When its large file does not arrive, Pyodide waits for ever and only an unhandled rejection tells of it.
      let broken; const lost = new Promise((_, no) => { broken = e => { if (/fetch|network|load|wasm|abort/i.test(String(e.reason && e.reason.message || e.reason))) { e.preventDefault(); no(e.reason); } }; }); addEventListener('unhandledrejection', broken);
      try { const { loadPyodide } = await import(u + 'pyodide.mjs'), py = await Promise.race([loadPyodide({ indexURL: u }), lost]); window.linchangWeb.from = u; return py; } catch (e) { why = e; } finally { removeEventListener('unhandledrejection', broken); }
    }
    throw why;
  }
  const load = () => brain = brain || (async () => {
    const py = await python(), list = await (await files('py/files.json')).json(); py.FS.mkdirTree('/app');
    await Promise.all(list.files.map(async f => { const t = new Uint8Array(await (await files('py/' + f)).arrayBuffer()); py.FS.mkdirTree('/app/' + f.split('/').slice(0, -1).join('/')); py.FS.writeFile('/app/' + f, t); })); for (const f of list.empty) { py.FS.mkdirTree('/app/' + f.split('/').slice(0, -1).join('/')); py.FS.writeFile('/app/' + f, ''); }
    py.runPython("import sys; sys.path.insert(0, '/app'); import web_service"); const m = py.pyimport('web_service'); window.linchangWeb.ready = true; if (model) m.connect(model);
    // With a model on the visitor's computer Python has to wait for it. The browser lets it do so without standing still (JSPI, Chrome from 137).
    return { ask: (fn, arg) => arg === undefined ? m[fn]() : m[fn](arg), wait: (fn, arg) => model ? m[fn].callPromising(arg) : m[fn](arg), connect: name => m.connect(name) };
  })();
  const key = async t => [...new Uint8Array(await crypto.subtle.digest('SHA-1', new TextEncoder().encode(t)))].slice(0, 8).map(b => b.toString(16).padStart(2, '0')).join(''); let spoken = null;
  const plain = t => String(t || '').replace(/[^\u4e00-\u9fffA-Za-z0-9，。！？、：；,.!?~…— ]/g, '').slice(0, 160).trim();
  const ANSWER = {
    '/sim/token': () => json({ token: 'web' }), '/sim/trace': () => json({ ok: true }), '/v1/health': async () => { load().catch(() => {}); return json({ ok: true, models: (await (await files('py/files.json')).json()).models, asr: !!SR }); },
    '/v1/utterance': async b => json(await (await load()).wait('utterance', b)), '/v1/card': async b => json(await (await load()).wait('card', b)),
    '/v1/world': async b => { const p = await load(); if (!model) await new Promise(o => setTimeout(o, 1200)); const w = p.ask('begin', b), i = JSON.parse(w); if (model && i.id && i.state !== 'done') p.wait('write', i.id); return json(w); }, '/v1/worlds': async () => json((await load()).ask('kept')),
    '/v1/story': async b => model ? json(await (await load()).wait('line', b)) : json({ line: '' }), '/v1/companion': async b => model ? json(await (await load()).wait('plan', b)) : json({ error: 'no language model' }),
    '/v1/voice': async b => { const q = JSON.parse(b), k = await key(`${q.name || ''}|${plain(q.text)}`); spoken = spoken || (await files('voice/list.json')).json().catch(() => []); return (await spoken).includes(k) ? files(`voice/${k}.mp3`) : json({ error: 'not spoken beforehand' }, 503); } };
  window.fetch = async (what, how = {}) => {
    const url = new URL(typeof what === 'string' ? what : what.url || String(what), base), p = url.pathname; if (url.origin !== location.origin) return real(what, how); if (ANSWER[p]) return ANSWER[p](how.body);
    const m = p.match(/^\/v1\/worlds\/(w[0-9a-f]{8})$/); if (m) { const b = await load(); if ((how.method || 'GET') === 'POST') { b.ask('keep', m[1]); return json({ ok: true }); } return json(b.ask('again', m[1])); }
    const j = p.match(/^\/v1\/world\/(w[0-9a-f]{8})$/); if (j) return json((await load()).ask('progress', j[1]));
    if (p.startsWith('/v1/')) return json({ error: 'not found' }, 404); return p.startsWith('/sim/') ? files('sim/' + p.slice(5)) : real(what, how);
  };
  // ---------- a language model on the visitor's own computer, started with start.sh or start.ps1. Nothing is asked of it before the visitor says so. ----------
  // 28434 is the server of that script, which answers this page only; 11434 is an Ollama that the visitor has opened to this page.
  const HOSTS = ['http://127.0.0.1:28434', 'http://127.0.0.1:11434'], NAME = 'qwen3:14b'; let model = '', host = '';
  const near = (path, how, ms) => real(path, { ...how, signal: AbortSignal.timeout(ms), targetAddressSpace: 'loopback' });
  const think = async body => { let r; try { r = await near(host + '/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body }, 150000); } catch (e) { if (window.linchangWeb.lost) window.linchangWeb.lost(); throw e; } if (!r.ok) throw Error(r.status + ' ' + (await r.text()).slice(0, 120)); return r.text(); };
  const allowed = async () => { for (const name of ['loopback-network', 'local-network-access']) try { return (await navigator.permissions.query({ name })).state; } catch { /* an older or another browser */ } return 'unknown'; };
  // Returns { model } or { why }. quiet: only when that can happen without the browser asking the visitor something.
  async function connect(quiet = false) {
    if (!('Suspending' in WebAssembly)) return { why: 'browser' }; const may = await allowed(); if (may === 'denied') return { why: 'denied' }; if (quiet && may === 'prompt') return { why: 'quiet' }; let seen = false, thought = false;
    for (const h of HOSTS) { const t = performance.now(); let l; try { const r = await near(h + '/api/tags', {}, quiet ? 2500 : 90000); if (!r.ok) continue; l = (await r.json()).models.map(x => x.name); } catch { thought = thought || performance.now() - t > 1500; continue; } seen = true;
      const name = l.includes(NAME) ? NAME : ''; if (!name) continue; host = h; model = name; if (brain) brain.then(b => b.connect(name)).catch(() => {}); try { localStorage.setItem('linchang_model', '1'); } catch { /* asked again next time */ }
      near(h + '/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ model, messages: [], stream: false, think: false, keep_alive: '30m', options: { num_ctx: 8192 } }) }, 180000).catch(() => {}); return { model }; }
    const now = await allowed(); return { why: now === 'denied' ? 'denied' : seen ? 'loading' : now === 'prompt' && thought ? 'unasked' : 'absent' };
  }
  // Chrome asks the visitor only when something answers at that address. Nobody there fails at once; an answer that took a while was somebody closing the question.
  // The script has opened the server and is fetching the model. Asking for the same model joins that download and tells how far it is. tell(part from 0 to 1, bytes there, bytes in all)
  async function follow(tell) {
    const r = await real(HOSTS[0] + '/api/pull', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ model: NAME, stream: true }), targetAddressSpace: 'loopback' }), parts = new Map(); if (!r.ok) throw Error(String(r.status));
    const from = r.body.pipeThrough(new TextDecoderStream()).getReader(); let rest = '', shown = 0;
    for (;;) { const { value, done } = await from.read(); if (done) break; const l = (rest + value).split('\n'); rest = l.pop(); for (const x of l) { if (!x.trim()) continue; const m = JSON.parse(x); if (m.error) throw Error(m.error); if (m.digest && m.total) parts.set(m.digest, [m.completed || 0, m.total]); }
      if (performance.now() - shown > 300 && parts.size) { shown = performance.now(); const all = [...parts.values()].reduce((a, [c, t]) => [a[0] + c, a[1] + t], [0, 0]); tell(all[0] / all[1], ...all); } }
  }
  // ---------- hearing: the browser's own speech recognition. It must not hear the page itself, so it pauses while somebody in the game speaks. ----------
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition; let run = null, wanted = null, failed = 0;
  const start = () => { if (!SR || run || !wanted || wanted.busy()) return; const r = run = new SR(); r.lang = 'zh-CN'; r.continuous = false; r.interimResults = false; r.maxAlternatives = 1; r.onspeechstart = () => wanted && wanted.start && wanted.start();
    r.onresult = e => { const t = [...e.results].map(x => x[0].transcript).join(''); failed = 0; if (wanted && !wanted.busy()) wanted.text(t); }; r.onerror = e => {
      // Some browsers have the interface but nobody behind it: then it fails every time.
      if (['network', 'service-not-allowed', 'language-not-supported'].includes(e.error)) failed++; if ((['not-allowed', 'service-not-allowed', 'language-not-supported'].includes(e.error) || failed > 2) && wanted) { const w = wanted; wanted = null; w.refused && w.refused(); } }; r.onend = () => { run = null; if (wanted && wanted.always) setTimeout(start, 150); else if (wanted && wanted.end) wanted.end(); }; try { r.start(); } catch { run = null; } };
  setInterval(() => { if (wanted && wanted.always) { if (wanted.busy() && run) run.abort(); else start(); } }, 300);
  // ---------- hands and face ----------
  let eyes = null; const JOINTS = [0, 2, 4, 5, 6, 8, 9, 10, 12, 13, 14, 16, 17, 18, 20];
  // Networks differ in what they let through, so everything from outside is asked for several times, and first from this very site, where a copy may lie.
  const again = async (what, times = 4) => { for (let n = 1; ; n++) try { return await what(); } catch (e) { if (n >= times) throw e; await new Promise(o => setTimeout(o, 700 * n)); } };
  const eyeFile = (name, far) => again(async () => { for (const u of [new URL('eyes/' + name, base).href, far]) { const r = await real(u).catch(() => null); if (r && r.ok) return new Uint8Array(await r.arrayBuffer()); } throw Error('not reached: ' + name); });
  const see = () => eyes = eyes || (async () => {
    let where = ''; const V = await again(async () => { for (const u of [new URL('eyes', base).href, 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.21', 'https://unpkg.com/@mediapipe/tasks-vision@0.10.21']) try { const m = await import(u + '/vision_bundle.mjs'); where = u; return m; } catch { /* the next one */ } throw Error('the hand finder was not reached'); });
    const [handModel, faceModel, set] = await Promise.all([eyeFile('hand_landmarker.task', MODELS + 'hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task'), eyeFile('blaze_face_short_range.tflite', MODELS + 'face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite').catch(() => null), again(() => V.FilesetResolver.forVisionTasks(where + '/wasm'))]);
    const hand = await V.HandLandmarker.createFromOptions(set, { baseOptions: { modelAssetBuffer: handModel, delegate: 'GPU' }, runningMode: 'VIDEO', numHands: 2 }), face = faceModel && await V.FaceDetector.createFromOptions(set, { baseOptions: { modelAssetBuffer: faceModel, delegate: 'GPU' }, runningMode: 'VIDEO' }).catch(() => null); return { hand, face };
  })().catch(e => { eyes = null; throw e; });
  let turn = 0, lastFace = [];
  return { load, see, think, connect, follow, get model() { return model; }, hears: !!SR, ready: false,
    // The same answer as /sim/hands: joints in parts of the picture, y upwards, and the box of the face as [middle, low, top].
    async find(video) {
      const { hand, face } = await see(), t = performance.now(), aspect = video.videoWidth / Math.max(1, video.videoHeight), r = hand.detectForVideo(video, t); if (face && turn++ % 6 === 0) { const b = (face.detectForVideo(video, t).detections || []).map(d => d.boundingBox).sort((a, b) => b.height - a.height)[0]; lastFace = b ? [(b.originX + b.width / 2) / video.videoWidth, 1 - (b.originY + b.height) / video.videoHeight, 1 - b.originY / video.videoHeight] : []; }
      return { aspect, ms: performance.now() - t, face: lastFace, hands: r.landmarks.map((l, i) => ({ side: ((r.handedness || r.handednesses)[i][0].categoryName === 'Left' ? 'left' : 'right'), confidence: (r.handedness || r.handednesses)[i][0].score, weakest: .9, joints: JOINTS.map(k => [l[k].x, 1 - l[k].y]) })) };
    },
    listen(w) { wanted = w; start(); }, stop() { if (run) run.stop(); }, deaf() { wanted = null; if (run) run.abort(); },
    // For a line that nobody has spoken beforehand.
    say(text, who, done) { if (!window.speechSynthesis) return done(); const u = new SpeechSynthesisUtterance(text), zh = speechSynthesis.getVoices().filter(v => /zh[-_]CN/i.test(v.lang)); u.lang = 'zh-CN'; u.voice = zh.find(v => /Google|Natural|Xiaoxiao|Tingting/i.test(v.name)) || zh[0] || null; u.rate = 1.05; if (who.id === 'character') u.pitch = 1.25; u.onend = u.onerror = done; speechSynthesis.speak(u); return () => speechSynthesis.cancel(); }
  };
})();
