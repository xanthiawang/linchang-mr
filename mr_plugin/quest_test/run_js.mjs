import { readFileSync } from 'node:fs'; import { Quest } from '../sim/quest.js'; import { SOLIDS } from '../companion_test/world.mjs';
const f = v => (Math.floor(v * 100 + 0.5) / 100 + 0).toFixed(2).replace('-0.00', '0.00');
for (const sc of JSON.parse(readFileSync(new URL('./scenarios.json', import.meta.url)))) {
  const s = { player: { x: 0, z: 1.6 }, things: [], solids: SOLIDS, x0: -1.8, x1: 1.8, z0: -1.8, z1: 2.8 }, c = { x: sc.at[0], y: .5, z: sc.at[1] }, gem = { x: 0, y: .3, z: .4 }, counts = {}, log = []; let now = 0, defend = 0, k = 0;
  const q = new Quest({ scene: () => s, where: id => id === 'character' ? c : id === 'gem' ? gem : null, move(x, z) { c.x = x; c.z = z; }, count(n) { counts[n] = (counts[n] || 0) + 1; log.push([now, n]); }, fx(e, w) { log.push([now, e + (w && w.id && w.x !== undefined ? ` ${w.id} ${f(w.x)} ${f(w.z)}` : w && w.text ? ' ' + w.text : typeof w === 'string' ? ' ' + w : '')]); } });
  for (let n = 0; n * .05 <= sc.seconds + 1e-9; n++) {
    now = n * .05; for (; k < sc.steps.length && sc.steps[k][0] <= now + 1e-9; k++) { const [, what, a, b] = sc.steps[k]; if (what === 'start') q.start(a, now); else if (what === 'defend') defend = a; else if (what === 'feed') q.feed(now); else if (what === 'player') s.player = { x: a, z: b }; else if (what === 'look') q.look(a, now); else if (what === 'open') q.open(a, now); else if (what === 'stop') q.stop(); }
    const to = q.task && q.task.kind === 'escort' ? c : gem; if (defend) for (const x of [...q.foes]) if (x.state === 'come' && Math.hypot(x.x - to.x, x.z - to.z) < defend) q.hit(x.id, now); q.tick(now, .05);
  }
  console.log(`${sc.name}\t${log.map(([t, e]) => f(t) + ' ' + e).join('; ')}|${Object.entries(counts).map(([a, b]) => a + '=' + b).sort().join(' ')}|${f(c.x)} ${f(c.z)} foes ${q.foes.length}`);
}
