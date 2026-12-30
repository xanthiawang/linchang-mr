// Runs scenarios.json through the JavaScript companion. One line per event: scenario <tab> time|event. The last line of a scenario is where everything ended.
import { readFileSync } from 'node:fs';
import { Companion } from '../sim/companion.js';
import { World, hostOf, insideFurniture } from './world.mjs';
const data = JSON.parse(readFileSync(new URL('./scenarios.json', import.meta.url))), f = v => (Math.round(v * 100) / 100 + 0).toFixed(2);
for (const sc of data.scenarios) {
  const w = new World(), c = new Companion(hostOf(w), { x: 0, z: 1 }); w.agent = c; let seen = 0, k = 0, inside = false;
  const print = t => { while (seen < w.log.length) console.log(`${sc.name}\t${f(t)}|${w.log[seen++]}`); };
  for (let n = 0; n * 0.05 <= sc.seconds + 1e-9; n++) {
    const now = n * 0.05;
    for (; k < sc.steps.length && sc.steps[k][0] <= now + 1e-9; k++) {
      const [, what, a, b] = sc.steps[k];
      if (what === 'hear') c.hear(a, now, b || null); else if (what === 'answer') c.reply(a === 'last' ? c.serial : a, b, now); else if (what === 'player') w.player = { x: a, z: b };
      else if (what === 'reach') w.get(a).reached = b; else if (what === 'takes') w.playerTakes(a, now); else if (what === 'drops') { const t = w.get(a); t.held = ''; t.on = 'surface:floor_1'; t.x = b; t.y = t.half; t.z = 1.5; }
      else if (what === 'remove') w.things.splice(w.things.indexOf(w.get(a)), 1); else if (what === 'freeze') w.get(a).frozen = b; else if (what === 'stop') c.stop(now); else if (what === 'prop') w.add(a, '苹果', 'prop', b, 0.15, 0.6, 'surface:floor_1', 0.15);
      print(now);
    }
    c.update(now); inside = inside || insideFurniture(c); print(now);
  }
  console.log(`${sc.name}\tend|me ${f(c.x)} ${f(c.z)} holding ${c.holding || '-'} rounds ${c.memory.rounds.length} recent ${c.memory.recent.length}${inside ? ' INSIDE FURNITURE' : ''}; ` + w.things.map(t => `${t.id} ${t.held || t.on || '-'} ${f(t.x)} ${f(t.y)} ${f(t.z)}`).join('; '));
}
