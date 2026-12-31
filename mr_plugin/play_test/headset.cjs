// Lets somebody without a headset play the PICO version step by step in the pretend headset (sim_test/fake_xr.js): with two hands, steps and turns, seeing what the left eye
// sees and hearing what is said. Things are named as their labels name them, and only what is in view can be reached. Orders come as files.
// Run: PW_MODULE=<playwright> SITE=https://.../ node headset.cjs FOLDER      Then: FOLDER/play take 摇铃      Orders: see DO below.
const { chromium } = require(process.env.PW_MODULE); const fs = require('fs'), path = require('path'); const D = path.resolve(process.argv[2]); for (const d of ['inbox', 'outbox', 'screens']) fs.mkdirSync(path.join(D, d), { recursive: true });
fs.writeFileSync(path.join(D, 'play'), `#!/bin/sh\n# Orders are separated by ;\ncd "$(dirname "$0")"; n="$(date +%s)-$$"; printf '%s' "$*" > "inbox/$n.tmp"; mv "inbox/$n.tmp" "inbox/$n.txt"\ni=0; while [ ! -f "outbox/$n.json" ]; do sleep 0.2; i=$((i+1)); [ $i -gt 500 ] && echo 'no answer' && exit 1; done; cat "outbox/$n.json"; echo\n`, { mode: 0o755 });
(async () => {
  const b = await chromium.launchPersistentContext(path.resolve(__dirname, '../../local/browser_cache/headset'), { channel: 'chrome', headless: true, viewport: { width: 1500, height: 800 }, args: ['--use-angle=metal', '--autoplay-policy=no-user-gesture-required'] }), p = await b.newPage(); p.on('pageerror', e => fs.appendFileSync(path.join(D, 'errors.txt'), String(e).slice(0, 400) + '\n'));
  await p.addInitScript({ path: path.join(__dirname, '../sim_test/fake_xr.js') }); await p.addInitScript({ path: path.join(__dirname, '../sim_test/xr_player.js') }); await p.addInitScript(() => { window.SpeechRecognition = window.webkitSpeechRecognition = undefined; });
  await p.goto(process.env.SITE); await p.waitForFunction(() => !document.querySelector('#pico').disabled, null, { timeout: 60000 }); await p.waitForTimeout(700); await p.click('#pico'); await p.waitForFunction(() => sim.headset.on && sim.headset.space, null, { timeout: 20000 });
  // Only the picture: in a headset there is no page. The black behind the things is the real room.
  await p.addStyleTag({ content: 'body>*:not(canvas):not(#trip){visibility:hidden!important}#trip{visibility:visible}' });
  await p.evaluate(() => installPlayer());
  const quiet = async most => { const t0 = Date.now(); let still = 0; while (Date.now() - t0 < most && still < 5) { await p.waitForTimeout(150); still = await p.evaluate(() => !!sim.voice.now || !!sim.voice.queue.length) ? 0 : still + 1; } };
  let step = 0; console.log('ready'); for (;;) {
    const f = fs.readdirSync(path.join(D, 'inbox')).filter(x => x.endsWith('.txt')).sort()[0]; if (!f) { await p.waitForTimeout(100); continue; } const all = fs.readFileSync(path.join(D, 'inbox', f), 'utf8').trim(); fs.unlinkSync(path.join(D, 'inbox', f)); if (all === 'quit') break; const out = []; const n = String(++step).padStart(3, '0');
    for (const order of all.split(';').map(x => x.trim()).filter(Boolean)) { const [verb, ...rest] = order.split(/\s+/); let r = ''; try { r = verb === 'listen' ? (await quiet(20000), '') : await p.evaluate(([v, a]) => { if (!DO[v]) throw Error('orders: listen ' + Object.keys(DO).join(' ')); return DO[v](...a); }, [verb, rest]) || ''; } catch (e) { r = String(e.message).replace(/^.*?Error: /, '').split('\n')[0]; } out.push(`> ${order}${r ? '   (' + r + ')' : ''}`); for (const h of await p.evaluate(() => news())) out.push('   ' + h); }
    const s = await p.evaluate(() => { try { return stateNow(); } catch (e) { return { board: String(e) }; } }); out.push('board: ' + s.board, 'hands: ' + (s.hands || 'empty'), 'in view: ' + s.view); await p.screenshot({ path: path.join(D, `screens/${n}.png`), clip: { x: 0, y: 0, width: 750, height: 800 } }).catch(() => {}); out.push(`picture: screens/${n}.png`);
    fs.appendFileSync(path.join(D, 'log.txt'), out.join('\n') + '\n\n'); fs.writeFileSync(path.join(D, 'outbox', f.replace('.txt', '.tmp')), out.join('\n')); fs.renameSync(path.join(D, 'outbox', f.replace('.txt', '.tmp')), path.join(D, 'outbox', f.replace('.txt', '.json')));
  }
  await b.close();
})();
