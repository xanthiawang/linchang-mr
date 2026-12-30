// The whole path without a controller, in a real browser: a pretend webcam shows the gesture pictures and a pretend microphone plays one
// sentence. The page must hear the sentence by itself, add the rule, and carry the rule out when
// the fist appears. Needs the service and make_media.sh. Run: PW_MODULE=<playwright> node mr_plugin/sim_test/hands_e2e.cjs
const { chromium } = require(process.env.PW_MODULE); const path = require('path'); const M = path.resolve(__dirname, '../../local/sim_test');
(async () => {
  const b = await chromium.launch({ channel: 'chrome', headless: true, args: ['--enable-unsafe-swiftshader', '--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream', `--use-file-for-fake-video-capture=${M}/hands.mjpeg`, `--use-file-for-fake-audio-capture=${M}/voice.wav`] });
  const p = await b.newPage({ viewport: { width: 1440, height: 860 } }); const errs = []; p.on('pageerror', e => errs.push(String(e).slice(0, 200))); p.on('console', m => m.type() === 'error' && errs.push(m.text().slice(0, 160)));
  await p.goto((process.env.SERVICE || 'http://127.0.0.1:8795') + '/sim/'); await p.waitForFunction(() => document.querySelector('#status').textContent.startsWith('就绪')); await p.click('#hands');
  const t0 = Date.now(); let shot = false;
  while (Date.now() - t0 < 27000) { await p.waitForTimeout(500); if (!shot && await p.evaluate(() => window.sim.handLog.some(e => e.name === 'fist'))) { shot = true; await p.waitForTimeout(700); await p.screenshot({ path: `${M}/hands.png` }); } }
  const r = await p.evaluate(() => ({ events: window.sim.handLog.filter(e => e.type !== 'carry').map(e => [e.type, e.side, e.name].filter(Boolean).join(' ')), heard: window.lastReply && window.lastReply.text, say: window.lastReply && window.lastReply.say, ms: window.lastReply && window.lastReply.timing,
    rules: window.sim.engine.rules.map(x => [x.name, x.fired]), props: window.sim.state().props.map(x => x.model), beat: window.sim.story().beat.title, said: window.sim.said }));
  console.log(JSON.stringify(r, null, 1)); console.log('errors', errs);
  const ok = [['the sentence was heard without a pinch', !!r.heard && !r.events.some(e => /^talk/.test(e))], ['the sentence became one rule', r.rules.length === 1], ['the fist fired it', r.rules[0] && r.rules[0][1] >= 1], ['a star is in the room', r.props.includes('star')],
    ['fist, V sign and thumbs up were seen', ['fist', 'victory', 'thumbs_up'].every(g => r.events.includes('pose right ' + g))], ['the story moved', r.beat !== '拦路'], ['no page errors', errs.length === 0]];
  for (const [n, v] of ok) console.log(v ? 'PASS' : 'FAIL', n); await b.close(); process.exit(ok.every(x => x[1]) ? 0 : 1);
})();
