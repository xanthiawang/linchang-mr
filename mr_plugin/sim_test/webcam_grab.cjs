// The webcam way of taking a cube. Joints that macOS found in the palm and fist pictures are grown and moved the way a hand that reaches
// toward the camera, closes, rises and opens would look, and go through the same takeFrame() as camera frames.
// Checks that reaching toward the screen reaches into the room and that closing the hand there takes the cube.
// Run: PW_MODULE=<playwright> node mr_plugin/sim_test/webcam_grab.cjs
const { chromium } = require(process.env.PW_MODULE); const { spawnSync, execFileSync } = require('child_process'); const fs = require('fs'), path = require('path'); const R = path.resolve(__dirname, '../..');
const find = n => { execFileSync('sips', ['-s', 'format', 'jpeg', '-Z', '640', `${R}/local/hand_images_2026-12-28/${n}.png`, '--out', '/tmp/linchang_hand.jpg']); const b = fs.readFileSync('/tmp/linchang_hand.jpg'), h = Buffer.alloc(4); h.writeUInt32LE(b.length); return JSON.parse(spawnSync(`${R}/local/bin/handpose`, { input: Buffer.concat([h, b]) }).stdout.toString()); };
const palm = find('palm'), fist = find('fist');
(async () => {
  const b = await chromium.launch({ channel: 'chrome', headless: true, args: ['--enable-unsafe-swiftshader'] }); const p = await b.newPage({ viewport: { width: 1440, height: 860 } }); const errs = []; p.on('pageerror', e => errs.push(String(e).slice(0, 200)));
  await p.goto((process.env.SERVICE || 'http://127.0.0.1:8795') + '/sim/'); await p.waitForFunction(() => document.querySelector('#status').textContent.startsWith('就绪'));
  const r = await p.evaluate(async ([palm, fist]) => {
    const a = palm.aspect, P = palm.hands[0].joints, F0 = fist.hands[0].joints, len = j => Math.hypot((j[0][0] - j[6][0]) * a, j[0][1] - j[6][1]), wide = j => Math.hypot((j[3][0] - j[12][0]) * a, j[3][1] - j[12][1]);
    const k = Math.max(len(P) / .095, wide(P) / .065) / Math.max(len(F0) / .095, wide(F0) / .065), mid = j => [(j[0][0] + j[6][0]) / 2, (j[0][1] + j[6][1]) / 2], mp = mid(P), mf = mid(F0);
    const F = F0.map(([x, y]) => [mp[0] + (x - mf[0]) * k, mp[1] + (y - mf[1]) * k]);          // the fist, as large as the open hand and in the same place
    const show = (from, to, m, grow, lift) => ({ aspect: a, hands: [{ side: 'right', confidence: 1, weakest: .9, joints: from.map((v, i) => { const x = v[0] + (to[i][0] - v[0]) * m, y = v[1] + (to[i][1] - v[1]) * m; return [.5 + (x - mp[0]) * grow + (Math.random() - .5) * .002, .45 + (y - mp[1]) * grow + lift + (Math.random() - .5) * .002]; }) }] });
    const run = async (secs, f) => { const t0 = performance.now(); let q = 0; while (q < 1) { q = Math.min(1, (performance.now() - t0) / 1000 / secs); sim.takeFrame(performance.now() / 1000, f(q)); await new Promise(requestAnimationFrame); } };
    const z = () => sim.hands3d().right[0][2] - sim.eye.z; const near = .55, out = {};
    await run(1, () => show(P, P, 0, near, 0)); out.rest = z(); await run(1.2, q => show(P, P, 0, near * (1 + .6 * q), 0)); await run(.4, () => show(P, P, 0, near * 1.6, 0)); out.reach = z();
    const g = sim.hands3d().right, c = [0, 1, 2].map(i => ((g[0][i] + g[6][i]) / 2 + (g[5][i] + g[8][i] + g[11][i] + g[14][i]) / 4) / 2); const cube = sim.blocks.get('cube_1'); cube.object.position.set(c[0] + .02, c[1] - .03, c[2] - .05); await run(.3, () => show(P, P, 0, near * 1.6, 0)); out.lit = sim.hands.reach('right');
    await run(.3, q => show(P, F, q, near * 1.6, 0)); await run(.4, () => show(P, F, 1, near * 1.6, 0)); out.held = sim.held.has('cube_1'); const y0 = cube.object.position.y;
    await run(.8, q => show(P, F, 1, near * 1.6, .12 * q)); out.up = cube.object.position.y - y0; await run(.4, () => show(P, F, 1, near * 1.6, .12)); await run(.3, q => show(P, F, 1 - q, near * 1.6, .12)); await run(2.2, () => show(P, P, 0, near * 1.6, .12)); out.free = !sim.held.has('cube_1'); await new Promise(o => setTimeout(o, 900)); out.near = Math.hypot(cube.object.position.x - c[0], cube.object.position.z - c[2]); out.end = cube.object.position.toArray().map(v => +v.toFixed(2));
    out.events = sim.handLog.filter(e => e.type !== 'carry').map(e => e.type + ' ' + (e.id || e.name)); return out;
  }, [palm, fist]);
  console.log(JSON.stringify(r)); const ok = [['reaching toward the camera reaches into the room', r.rest - r.reach > .15, `${(r.rest - r.reach).toFixed(2)} m`], ['the cube lights up', r.lit === 'cube_1'], ['closing the hand takes it', r.held], ['it rises with the hand', r.up > .05, `${r.up.toFixed(2)} m`], ['on the open hand, with nothing below to put it on, it stays', !r.free], ['nothing else was triggered', !r.events.some(e => /talk|tap|clap/.test(e))], ['no page errors', !errs.length, errs.join()]];
  for (const [n, v, m = ''] of ok) console.log(v ? 'PASS' : 'FAIL', n, m); await b.close(); process.exit(ok.every(x => x[1]) ? 0 : 1);
})();
