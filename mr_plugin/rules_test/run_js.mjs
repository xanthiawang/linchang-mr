// Runs scenarios.json through the JavaScript interpreter and prints one line per action that ran.
import { readFileSync } from 'node:fs';
import { RuleEngine } from '../sim/rules.js';
const data = JSON.parse(readFileSync(new URL('./scenarios.json', import.meta.url)));
const full = r => ({ ...r, actions: r.actions.map(a => ({ effect: '', target: '', model: '', kind: '', text: '', ...a })) });
for (const sc of data.scenarios) {
  const alive = {}, state = {}; let now = 0, engine;
  const host = { alive: k => alive[k] || 0, state: k => state[k] || 0, note() {},
    act(a, r) {
      const detail = a.op === 'effect' ? a.effect + (a.target ? '>' + a.target : '') : a.op === 'spawn' ? a.model : a.op === 'remove' ? a.kind : a.op === 'say' ? a.text : a.op === 'reraise' ? a.kind : '';
      console.log(`${sc.name}\t${+now.toFixed(3)}|${r.id}|${a.op}|${detail}`);
      if (a.op === 'throw') throw new Error('boom');
      if (a.op === 'reraise') engine.raise('collect', a.kind, now);        // must be ignored: the engine is acting
    } };
  engine = new RuleEngine(host, 8);
  for (const [t, what, x, y, z] of sc.steps) {
    now = t;
    if (what === 'add') engine.add(full(data.rules[x]), now);
    else if (what === 'raise') engine.raise(x, y, now);
    else if (what === 'tick') engine.tick(now);
    else if (what === 'set_alive') alive[x] = y;
    else if (what === 'set_state') state[x] = y;
    else if (what === 'undo') engine.undo();
    else if (what === 'clear') engine.clear();
    else if (what === 'offer') engine.offer(full(data.rules[x]));
    else if (what === 'confirm') engine.confirm(now);
    else if (what === 'decline') engine.decline();
    else if (what === 'burst') for (let i = 0; i < z; i++) { now = t + i * 0.01; engine.raise(x, y, now); }
  }
}
