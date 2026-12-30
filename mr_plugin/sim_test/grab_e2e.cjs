// Walks to the table, takes a cube with a bare hand, carries and turns it, puts it on the sofa, stacks another on it, passes one from hand to hand
// and throws one, in a real browser. The hand's joints are computed; the walking uses the real keys. Needs the service (the last step states a rule).
// Run: PW_MODULE=<playwright> node mr_plugin/sim_test/grab_e2e.cjs
const { chromium } = require(process.env.PW_MODULE); const path = require('path'); const M = path.resolve(__dirname, '../../local/sim_test');
(async () => {
  const b = await chromium.launch({ channel: 'chrome', headless: true, args: ['--enable-unsafe-swiftshader'] }); const p = await b.newPage({ viewport: { width: 1440, height: 860 } });
  const errs = []; p.on('pageerror', e => errs.push(String(e).slice(0, 300)));
  await p.goto((process.env.SERVICE || 'http://127.0.0.1:8795') + '/sim/'); await p.waitForFunction(() => document.querySelector('#status').textContent.startsWith('就绪'));
  await p.evaluate(() => {
    const BASE = [[-.024, .092], [0, .095], [.021, .09], [.04, .08]], FAN = [-.25, -.03, .1, .25];
    // Fingers forward, palm down, turned about the vertical by the player's yaw and tilted by roll.
    window.handAt = (shape, at, side = 'right', yaw = 0, roll = 0) => {
      const q = [[0, 0, 0], [-.03, .035, .005], [-.09, .05, .005]];
      BASE.forEach(([x, y], i) => { const a = FAN[i]; q.push([x, y, 0], ...(shape === 'open' ? [[x + .04 * a, y + .04, 0], [x + .085 * a, y + .085, 0]] : [[x + .02 * a, y + .03, .024], [x, y + .005, .062]])); });
      return q.map(([x, y, z]) => { if (side === 'left') x = -x; let v = [x, -z, -y]; v = [v[0] * Math.cos(roll) - v[1] * Math.sin(roll), v[0] * Math.sin(roll) + v[1] * Math.cos(roll), v[2]];
        return [v[0] * Math.cos(yaw) + v[2] * Math.sin(yaw) + at[0], v[1] + at[1], -v[0] * Math.sin(yaw) + v[2] * Math.cos(yaw) + at[2]]; });
    };
    // Where the wrist must be for the hand to close around a point.
    const palm = j => [0, 1, 2].map(i => (j[0][i] + j[6][i]) / 2), centre = j => { const m = palm(j); return m.map((v, i) => (v + (j[5][i] + j[8][i] + j[11][i] + j[14][i]) / 4) / 2); };
    window.wristFor = (to, side, yaw = 0, roll = 0) => { const c = centre(handAt('close', [0, 0, 0], side, yaw, roll)); return to.map((v, i) => v - c[i]); };
    // Moves the hands over time. A key is [seconds, {right: [shape, wrist, roll], left: ...}].
    window.move = async (keys, yaw = 0) => {
      let last = {}; const lerp = (a, b, k) => a.map((v, i) => v + (b[i] - v) * k);
      for (const [secs, to] of keys) {
        const t0 = performance.now(); let k = 0;
        while (k < 1) { k = Math.min(1, (performance.now() - t0) / 1000 / secs); const now = {}; for (const s of ['left', 'right']) if (to[s]) { const [shape, w, roll = 0] = to[s], f = last[s]; const a = handAt(shape, w, s, yaw, roll); const blend = Math.min(1, k * secs / Math.min(secs, to.smooth ? secs : .15)); now[s] = f ? a.map((v, i) => lerp(f[i], v, blend)) : a; }
          sim.useHands(performance.now() / 1000, now.left || null, now.right || null); await new Promise(requestAnimationFrame); if (k === 1) last = now; }
      }
    };
    window.cube = id => sim.blocks.get(id).object.position.toArray();
  });
  const checks = []; const ok = (name, v, more = '') => { checks.push(!!v); console.log(v ? 'PASS' : 'FAIL', name, more); }; const at = id => p.evaluate(id => cube(id).map(v => +v.toFixed(2)), id);
  const settled = () => p.waitForFunction(() => sim.falling.size === 0, null, { timeout: 5000 }); const events = () => p.evaluate(() => sim.handLog.filter(e => e.type !== 'carry').map(e => [e.type, e.side, e.id || e.name].filter(Boolean).join(' ')).join(', '));

  // 1 too far away: closing the hand takes nothing
  await p.evaluate(async () => { const e = sim.eye.toArray(), w = [e[0] + .1, 1.2, e[2] - .5]; await move([[.4, { right: ['open', w] }], [.5, { right: ['close', w] }], [.3, { right: ['open', w] }]]); });
  ok('from where the player starts, closing the hand takes nothing', await p.evaluate(() => sim.held.size === 0 && !sim.handLog.some(e => e.type === 'grab')));
  // 2 walk to the table with the keys
  const start = await p.evaluate(() => sim.eye.z); await p.keyboard.down('KeyW'); await p.keyboard.down('KeyD'); await p.waitForTimeout(500); await p.keyboard.up('KeyD'); await p.waitForTimeout(1300); await p.keyboard.up('KeyW');
  const eye = await p.evaluate(() => sim.eye.toArray().map(v => +v.toFixed(2))); ok('the player walked up to the table and stopped in front of it', eye[2] < start - 1 && eye[2] > -0.6, JSON.stringify(eye));
  // 3 reach, close, lift
  await p.evaluate(async () => { sim.look(0, -0.55); const c = cube('cube_1'), w = wristFor(c, 'right'); await move([[.4, { right: ['open', [w[0], w[1] + .25, w[2] + .3]] }], [.5, { right: ['open', w], smooth: 1 }]]); });
  await p.waitForTimeout(100); await p.screenshot({ path: `${M}/grab_1_reach.png` }); ok('the cube lights up when the hand is at it', await p.evaluate(() => sim.hands.reach('right') === 'cube_1'));
  await p.evaluate(async () => { const c = cube('cube_1'), w = wristFor(c, 'right'); await move([[.05, { right: ['open', w] }], [.3, { right: ['close', w] }], [.5, { right: ['close', [w[0], w[1] + .3, w[2] + .1]], smooth: 1 }], [.4, { right: ['close', [w[0], w[1] + .3, w[2] + .1], .8], smooth: 1 }]]); });
  await p.screenshot({ path: `${M}/grab_2_held.png` }); let c = await at('cube_1'); ok('closing the hand takes it and it goes up with the hand', c[1] > 1.0 && await p.evaluate(() => sim.held.has('cube_1')), JSON.stringify(c));
  // The palm side is where the curled fingertips are. The cube has to lie there, with its surface at the palm.
  const seat = await p.evaluate(() => { const e = sim.hands3d().right, m = i => (e[0][i] + e[6][i]) / 2, palm = [0, 1, 2].map(m), tips = [0, 1, 2].map(i => (e[5][i] + e[8][i] + e[11][i] + e[14][i]) / 4), c = cube('cube_1'); const u = tips.map((v, i) => v - palm[i]), w = c.map((v, i) => v - palm[i]); return { side: u.reduce((a, v, i) => a + v * w[i], 0) > 0, far: Math.hypot(...w) }; });
  ok('the cube lies in the palm, not on the back of the hand', seat.side && seat.far > .07 && seat.far < .13, seat.far.toFixed(3) + ' m from the palm to its centre');
  ok('it turns with the hand', await p.evaluate(() => { const q = sim.blocks.get('cube_1').object.quaternion; return 2 * Math.acos(Math.min(1, Math.abs(q.w))) > .6; }));
  // 4 carry it over the sofa and let go
  await p.evaluate(async () => { const w = wristFor([-1.0, .8, -1.45], 'right'); await move([[.05, { right: ['close', wristFor(cube('cube_1'), 'right'), .8] }], [1, { right: ['close', w], smooth: 1 }], [.4, { right: ['close', w] }], [.4, { right: ['open', w] }]]); }); await settled();
  c = await at('cube_1'); ok('let go over the sofa, it falls and rests on the seat', Math.abs(c[1] - .47) < .03 && Math.abs(c[0] + 1) < .15, JSON.stringify(c));
  // 5 stack the blue cube on it
  await p.evaluate(async () => { const w = wristFor(cube('cube_2'), 'right'), to = cube('cube_1'), v = wristFor([to[0], to[1] + .3, to[2]], 'right'); await move([[.4, { right: ['open', [w[0], w[1] + .2, w[2] + .2]] }], [.4, { right: ['open', w], smooth: 1 }], [.3, { right: ['close', w] }], [1, { right: ['close', [v[0], v[1], v[2]]], smooth: 1 }], [.3, { right: ['close', v] }], [.4, { right: ['open', v] }]]); }); await settled();
  c = await at('cube_2'); const under = await at('cube_1'); ok('a second cube can be stacked on the first', Math.abs(c[1] - under[1] - .14) < .02, JSON.stringify([under, c])); await p.evaluate(() => { sim.useHands(performance.now() / 1000, null, null); sim.look(.35, -.35); }); await p.waitForTimeout(200); await p.screenshot({ path: `${M}/grab_3_stack.png` }); await p.evaluate(() => sim.look(0, -.55));
  // 6 the yellow cube goes from the right hand to the left, then is thrown
  await p.evaluate(async () => { const w = wristFor(cube('cube_3'), 'right'), up = wristFor([.2, 1.2, .2], 'right'), l = wristFor([.2, 1.2, .2], 'left'); const away = [l[0] - .35, l[1], l[2]];
    await move([[.4, { right: ['open', [w[0], w[1] + .2, w[2]]] }], [.4, { right: ['open', w], smooth: 1 }], [.3, { right: ['close', w] }], [.6, { right: ['close', up], left: ['open', away], smooth: 1 }], [.4, { right: ['close', up], left: ['open', l], smooth: 1 }], [.3, { right: ['close', up], left: ['close', l] }], [.4, { right: ['open', [up[0] + .3, up[1], up[2]]], left: ['close', l] }]]); });
  ok('it passes from one hand to the other', await p.evaluate(() => sim.held.has('cube_3') && sim.held.get('cube_3').side === 'left'), await events());
  await p.evaluate(async () => { const l = wristFor(cube('cube_3'), 'left'); await move([[.05, { left: ['close', l] }], [.25, { left: ['close', [l[0] + .1, l[1] + .1, l[2] - .6]], smooth: 1 }], [.12, { left: ['open', [l[0] + .12, l[1] + .1, l[2] - .75]], smooth: 1 }]]); }); const thrown = await p.evaluate(() => document.querySelector('#log').textContent.includes('扔出了')); await settled();
  c = await at('cube_3'); ok('swinging the hand and opening it throws the cube', thrown && c[2] < -.6, JSON.stringify(c));
  // 7 taking a cube can trigger a rule
  await p.evaluate(() => sim.send({ text: '每次我拿起方块，就来一个星星' })); ok('taking a cube is a trigger for rules', await p.evaluate(() => sim.engine.rules.length === 1), await p.evaluate(() => lastReply.say));
  await p.evaluate(async () => { const w = wristFor(cube('cube_2'), 'right'); await move([[.3, { right: ['open', [w[0], w[1] + .2, w[2]]] }], [.4, { right: ['open', w], smooth: 1 }], [.4, { right: ['close', w] }], [.3, { right: ['open', w] }]]); }); await settled(); ok('and the rule fires', await p.evaluate(() => sim.state().props.some(x => x.model === 'star')));
  ok('no page errors', !errs.length, errs.join(' | ')); console.log(`${checks.filter(Boolean).length} of ${checks.length}`); await b.close(); process.exit(checks.every(Boolean) ? 0 : 1);
})();
