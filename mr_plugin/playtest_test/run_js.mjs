import { readFileSync } from 'node:fs';
import { playtest } from '../sim/playtest.js';
const data = JSON.parse(readFileSync(new URL('./cases.json', import.meta.url))), story = JSON.parse(readFileSync(new URL('../sim/story_gate.json', import.meta.url)));
const manifest = { limits: { max_props_per_command: 10, max_rules: 8, max_props_alive: 30 }, effects: [{ id: 'jump' }], target_effects: [{ id: 'freeze', story: 'guard_weak' }, { id: 'grow', story: 'guard_strong', story_low: 'guard_weak' }], events: ['collect', 'spawn', 'timer', 'touch_dummy', 'take_cube', 'gesture_clap'].map(id => ({ id })), states: [{ id: 'score', changes_on: 'collect' }] };
const rule = n => ({ cooldown: 0, once: false, ...data.rules[n], when: { kind: '', seconds: 0, repeat: false, ...data.rules[n].when } });
let ms = 0; for (const c of data.cases) {
  const t0 = performance.now(), r = playtest({ rules: c.rules.map(rule), counts: {}, manifest, story, beat: c.beat, states: { score: c.score || 0 }, props: c.props || [], models: ['apple', 'star', 'coin'] }); ms = Math.max(ms, performance.now() - t0);
  console.log(`${c.name}\t${r.ok ? 'ok' : 'no'}|${r.text}|` + r.runs.map(x => `${x.who} ${x.end || '-'} ${x.seconds} ${x.got} ${x.full ? 'full' : ''} ${x.fired.map(f => f.fired).join(',')}`).join(';'));
}
console.error(`longest ${ms.toFixed(1)} ms`);
