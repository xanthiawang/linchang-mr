import { readFileSync } from 'node:fs';
import { StoryEngine } from '../sim/story.js';
const data = JSON.parse(readFileSync(new URL('./scenarios.json', import.meta.url))), story = JSON.parse(readFileSync(new URL('../sim/story_gate.json', import.meta.url)));
const EFFECTS = { freeze: { story: 'guard_weak' }, grow: { story: 'guard_strong', story_low: 'guard_weak' }, jump: {} };
const rule = n => ({ id: n, off: '', when: { event: data.rules[n].when }, actions: data.rules[n].actions.map(([op, effect, target, amount]) => ({ op, effect, target, amount })) });
for (const sc of data.scenarios) {
  const values = {}; const say = s => console.log(`${sc.name}\t${s}`);
  const e = new StoryEngine(story, { value: l => values[l] || 0, info: id => EFFECTS[id], act: a => say(`act|${a.op}`), onBeat: (b, f, why) => say(`${b.id}|${why}`) });
  for (const [t, what, ...a] of sc.steps) {
    if (what === 'start') e.start(t); else if (what === 'rules') e.rulesChanged(a.map(rule), t); else if (what === 'fire') e.ruleFired(rule(a[0]), t);
    else if (what === 'tick') e.tick(t); else if (what === 'value') values[a[0]] = a[1];
  }
}
