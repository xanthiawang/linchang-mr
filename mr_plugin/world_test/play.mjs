// Plays the worlds that make.py left in local/worlds_made.json through the real engines, every way. Run: node mr_plugin/world_test/play.mjs
import { readFileSync } from 'node:fs';
import { playWorld } from '../sim/playtest.js'; import { Powers } from '../sim/powers.js'; import { Quest } from '../sim/quest.js';
const all = JSON.parse(readFileSync(new URL('../../local/worlds_made.json', import.meta.url))); let good = 0, ms = 0;
for (const w of all) { const t = performance.now(), r = playWorld(w, Powers, Quest); ms = Math.max(ms, performance.now() - t); good += r.ok; console.log(r.ok ? 'PASS' : 'FAIL', w.kind || 'wish', w.title, '|', r.paths, 'moments played,', r.endings.length, 'endings', r.ok ? '' : JSON.stringify(r)); }
console.log(`${good} of ${all.length} worlds can be played to the end every way; longest ${ms.toFixed(0)} ms`); process.exit(good === all.length ? 0 : 1);
