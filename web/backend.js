// Takes the place of the service on the Mac when the simulator is a plain web page. Requests that would go to the service are answered here: by the service's own Python
// files run in the browser (web_service.py on Pyodide), by hands found with MediaPipe, by the browser's speech recognition, and by lines that were spoken beforehand.
// Pictures of the camera never leave the page. Loaded before sim.js, which asks for window.linchangWeb.
window.linchangWeb = (() => {
  const real = window.fetch.bind(window), base = new URL('./', document.baseURI), json = (o, status = 200) => new Response(typeof o === 'string' ? o : JSON.stringify(o), { status, headers: { 'Content-Type': 'application/json' } });
  const PY = 'https://cdn.jsdelivr.net/npm/pyodide@314.0.8/', MODELS = 'https://storage.googleapis.com/mediapipe-models/';
  let brain = null; const files = path => real(new URL(path, base));
  const load = () => brain = brain || (async () => {
    const { loadPyodide } = await import(PY + 'pyodide.mjs'), py = await loadPyodide({ indexURL: PY }), list = await (await files('py/files.json')).json(); py.FS.mkdirTree('/app');
    await Promise.all(list.files.map(async f => { const t = new Uint8Array(await (await files('py/' + f)).arrayBuffer()); py.FS.mkdirTree('/app/' + f.split('/').slice(0, -1).join('/')); py.FS.writeFile('/app/' + f, t); })); for (const f of list.empty) { py.FS.mkdirTree('/app/' + f.split('/').slice(0, -1).join('/')); py.FS.writeFile('/app/' + f, ''); }
    py.runPython("import sys; sys.path.insert(0, '/app'); import web_service"); const m = py.pyimport('web_service'); window.linchangWeb.ready = true; return { ask: (fn, arg) => arg === undefined ? m[fn]() : m[fn](arg) };
  })();
  const key = async t => [...new Uint8Array(await crypto.subtle.digest('SHA-1', new TextEncoder().encode(t)))].slice(0, 8).map(b => b.toString(16).padStart(2, '0')).join(''); let spoken = null;
  const plain = t => String(t || '').replace(/[^\u4e00-\u9fffA-Za-z0-9，。！？、：；,.!?~…— ]/g, '').slice(0, 160).trim();
  const ANSWER = {
    '/sim/token': () => json({ token: 'web' }), '/sim/trace': () => json({ ok: true }), '/v1/health': async () => { load().catch(() => {}); return json({ ok: true, models: (await (await files('py/files.json')).json()).models, asr: !!SR }); },
    '/v1/utterance': async b => json((await load()).ask('utterance', b)), '/v1/card': async b => json((await load()).ask('card', b)), '/v1/world': async b => { await new Promise(o => setTimeout(o, 1200)); return json((await load()).ask('story', b)); }, '/v1/worlds': async () => json((await load()).ask('kept')),
    '/v1/story': () => json({ line: '' }), '/v1/companion': () => json({ error: 'no language model' }),
    '/v1/voice': async b => { const q = JSON.parse(b), k = await key(`${q.name || ''}|${plain(q.text)}`); spoken = spoken || (await files('voice/list.json')).json().catch(() => []); return (await spoken).includes(k) ? files(`voice/${k}.mp3`) : json({ error: 'not spoken beforehand' }, 503); } };
  window.fetch = async (what, how = {}) => {
    const url = new URL(typeof what === 'string' ? what : what.url || String(what), base), p = url.pathname; if (url.origin !== location.origin) return real(what, how); if (ANSWER[p]) return ANSWER[p](how.body);
    const m = p.match(/^\/v1\/worlds\/(w[0-9a-f]{8})$/); if (m) { const b = await load(); if ((how.method || 'GET') === 'POST') { b.ask('keep', m[1]); return json({ ok: true }); } return json(b.ask('again', m[1])); }
    if (p.startsWith('/v1/')) return json({ error: 'not found' }, 404); return p.startsWith('/sim/') ? files('sim/' + p.slice(5)) : real(what, how);
  };
  // ---------- hearing: the browser's own speech recognition. It must not hear the page itself, so it pauses while somebody in the game speaks. ----------
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition; let run = null, wanted = null;
  const start = () => { if (!SR || run || !wanted || wanted.busy()) return; const r = run = new SR(); r.lang = 'zh-CN'; r.continuous = false; r.interimResults = false; r.maxAlternatives = 1; r.onspeechstart = () => wanted && wanted.start && wanted.start();
    r.onresult = e => { const t = [...e.results].map(x => x[0].transcript).join(''); if (wanted && !wanted.busy()) wanted.text(t); }; r.onerror = e => { if (e.error === 'not-allowed' && wanted) { const w = wanted; wanted = null; w.refused && w.refused(); } }; r.onend = () => { run = null; if (wanted && wanted.always) setTimeout(start, 150); else if (wanted && wanted.end) wanted.end(); }; try { r.start(); } catch { run = null; } };
  setInterval(() => { if (wanted && wanted.always) { if (wanted.busy() && run) run.abort(); else start(); } }, 300);
  // ---------- hands and face ----------
  let eyes = null; const JOINTS = [0, 2, 4, 5, 6, 8, 9, 10, 12, 13, 14, 16, 17, 18, 20];
  // Networks differ in what they let through, so everything from outside is asked for several times, and first from this very site, where a copy may lie.
  const again = async (what, times = 4) => { for (let n = 1; ; n++) try { return await what(); } catch (e) { if (n >= times) throw e; await new Promise(o => setTimeout(o, 700 * n)); } };
  const model = (name, far) => again(async () => { for (const u of [new URL('eyes/' + name, base).href, far]) { const r = await real(u).catch(() => null); if (r && r.ok) return new Uint8Array(await r.arrayBuffer()); } throw Error('not reached: ' + name); });
  const see = () => eyes = eyes || (async () => {
    let where = ''; const V = await again(async () => { for (const u of [new URL('eyes', base).href, 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.21', 'https://unpkg.com/@mediapipe/tasks-vision@0.10.21']) try { const m = await import(u + '/vision_bundle.mjs'); where = u; return m; } catch { /* the next one */ } throw Error('the hand finder was not reached'); });
    const [handModel, faceModel, set] = await Promise.all([model('hand_landmarker.task', MODELS + 'hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task'), model('blaze_face_short_range.tflite', MODELS + 'face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite').catch(() => null), again(() => V.FilesetResolver.forVisionTasks(where + '/wasm'))]);
    const hand = await V.HandLandmarker.createFromOptions(set, { baseOptions: { modelAssetBuffer: handModel, delegate: 'GPU' }, runningMode: 'VIDEO', numHands: 2 }), face = faceModel && await V.FaceDetector.createFromOptions(set, { baseOptions: { modelAssetBuffer: faceModel, delegate: 'GPU' }, runningMode: 'VIDEO' }).catch(() => null); return { hand, face };
  })().catch(e => { eyes = null; throw e; });
  let turn = 0, lastFace = [];
  return { load, see, hears: !!SR, ready: false,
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
