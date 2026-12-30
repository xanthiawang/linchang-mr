import { readFileSync } from 'node:fs';
import { Powers } from '../sim/powers.js';
const data = JSON.parse(readFileSync(new URL('./scenarios.json', import.meta.url))), card = c => !c ? null : typeof c === 'string' ? { id: c, powers: data.cards[c], lock: null } : { powers: [], ...c };
for (const sc of data.scenarios) {
  const s = { things: sc.things.map(([id, c, kind, x, y, z, half]) => ({ id, card: card(c), kind, x, y, z, half, held: '', open: false })), x0: -3, x1: 3, z0: -3, z1: 3 }, get = id => s.things.find(t => t.id === id); let now = 0; const log = [], held = [];
  const w = new Powers({ scene: () => s, raise() {}, fx(k) { if (['light', 'fizzle', 'empty'].includes(k)) log.push([now, k]); }, apply(a, id) { log.push([now, [a.op, a.effect || a.model, id].filter(Boolean).join(' ')]); if (a.op === 'remove') s.things.splice(s.things.indexOf(get(id)), 1); if (a.op === 'unlock') get(id).open = true; } });
  let k = 0; const end = sc.steps[sc.steps.length - 1][0]; for (let n = 0; n * 0.02 <= end + 1e-9; n++) {
    now = n * 0.02; for (; k < sc.steps.length && sc.steps[k][0] <= now + 1e-9; k++) { const [, what, a, b, c] = sc.steps[k], v = l => ({ x: l[0], y: l[1], z: l[2] });
      if (what === 'use') w.use(a, now, v(b), v(c)); else if (what === 'land') w.land(a, now); else if (what === 'touch') w.touch(a, b, now); else if (what === 'give') w.give(a, b); else if (what === 'took') w.took(a); else if (what === 'held') { held.push(a); get(a).held = 'player'; } else if (what === 'hold') get(a).held = 'player'; else if (what === 'place') Object.assign(get(a), v(b)); }
    w.tick(now, 0.02, held);
  }
  console.log(`${sc.name}\t${log.map(([t, e]) => t.toFixed(2) + ' ' + e).join('; ')}|${Object.entries(w.counts).map(([a, b]) => a + '=' + b).sort().join(' ')}`);
}
