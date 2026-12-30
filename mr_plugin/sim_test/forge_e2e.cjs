// Asks for a thing the library does not have and follows it to the finished model, in a real browser. While the model is being made it
// states two rules that need the language model, to see how long they take then. Needs the service with forge on. Takes several minutes.
// Run: PW_MODULE=<playwright> node mr_plugin/sim_test/forge_e2e.cjs 来一只独角兽
const { chromium } = require(process.env.PW_MODULE); const path = require('path'); const M = path.resolve(__dirname, '../../local/sim_test'); const ask = process.argv[2] || '来一只独角兽';
(async () => {
  const b = await chromium.launch({ channel: 'chrome', headless: true, args: ['--enable-unsafe-swiftshader'] }); const p = await b.newPage({ viewport: { width: 1440, height: 860 } });
  const errs = []; p.on('pageerror', e => errs.push(String(e).slice(0, 200))); const t0 = Date.now(), s = () => ((Date.now() - t0) / 1000).toFixed(1) + ' s';
  await p.goto((process.env.SERVICE || 'http://127.0.0.1:8795') + '/sim/'); await p.waitForFunction(() => document.querySelector('#status').textContent.startsWith('就绪'));
  const tell = t => p.evaluate(async t => { const d = await window.sim.send({ text: t, no_cache: true }, null, null); return { say: d.say, ms: d.round_trip_ms, job: (d.commands[0] || {}).job }; }, t);
  const first = await tell(ask); console.log(s(), ask, first); if (!first.job) { console.log('no job was started'); await b.close(); process.exit(1); }
  let state = '', card = false, asked = 0;
  while (Date.now() - t0 < 540000) {
    const w = await p.evaluate(id => { const w = window.sim.working.get(id); return w ? { state: w.state && w.state.state, zh: w.state && w.state.zh, card: !!w.card } : null; }, first.job);
    if (!w) break; if (w.state !== state) { state = w.state; console.log(s(), state, w.zh || ''); }
    if (w.card && !card) { card = true; await p.waitForTimeout(300); await p.screenshot({ path: `${M}/forge_card.png` }); console.log(s(), 'the picture stands in the room'); }
    if (state === 'modelling' && asked < 2) { await p.waitForTimeout(12000); const r = ['我把手攥成拳头的话，让假人停住两秒', '捡到五个苹果以后，每次碰假人都让它变大'][asked++]; const a = await tell(r); console.log(s(), 'a rule while modelling:', r, a.ms, 'ms |', a.say.slice(0, 60)); }
    await p.waitForTimeout(500);
  }
  await p.waitForTimeout(1500); await p.screenshot({ path: `${M}/forge_done.png` });
  const end = await p.evaluate(() => [window.sim.state().props, document.querySelector('#log').textContent.slice(0, 80)]); console.log(s(), JSON.stringify(end)); console.log('errors', errs);
  const again = await tell(ask); console.log('asked again:', again.ms, 'ms', again.say, again.job ? 'NEW JOB' : 'from the library'); await b.close(); process.exit(end[0].some(x => x.model) && !errs.length ? 0 : 1);
})();
