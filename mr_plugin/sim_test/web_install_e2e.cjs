// What a visitor sees while the model is being installed. The server of start.sh is played by a stand-in that opens late, tells how far the download is and then has the model.
// Port 28434 must be free. Run: SITE=http://127.0.0.1:8899/ PW_MODULE=<playwright> node mr_plugin/sim_test/web_install_e2e.cjs
const { chromium } = require(process.env.PW_MODULE); const http = require('http'), path = require('path'); const M = path.resolve(__dirname, '../../local/sim_test'), SITE = process.env.SITE;
let has = false, pulls = 0; const cors = { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*' };
const server = http.createServer((q, r) => {
  if (q.method === 'OPTIONS') { r.writeHead(204, cors); return r.end(); }
  if (q.url === '/api/tags') { r.writeHead(200, cors); return r.end(JSON.stringify({ models: has ? [{ name: 'qwen3:14b' }] : [{ name: 'qwen3:8b' }] })); }
  if (q.url === '/api/pull') { pulls++; r.writeHead(200, cors); let n = 0; const t = setInterval(() => { n++; r.write(JSON.stringify({ status: 'pulling', digest: 'a', total: 9e9, completed: n * 1.5e9 }) + '\n' + JSON.stringify({ status: 'pulling', digest: 'b', total: 3e8, completed: 3e8 }) + '\n'); if (n === 6) { clearInterval(t); has = true; r.end('{"status":"success"}\n'); } }, 900); return; }
  r.writeHead(500, cors); r.end('{}');
});
(async () => {
  const b = await chromium.launch({ channel: 'chrome', headless: true, args: ['--use-angle=metal', '--autoplay-policy=no-user-gesture-required'] }), errs = [], checks = []; const ok = (n, v, more = '') => { checks.push(!!v); console.log(v ? 'PASS' : 'FAIL', n, more); };
  const p = await b.newPage({ viewport: { width: 1280, height: 780 } }); await p.addInitScript(() => { navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException('no camera', 'NotFoundError')); }); await p.route('http://127.0.0.1:11434/**', r => r.abort());      // the Ollama of the one who runs this test is not the visitor's
  p.on('pageerror', e => errs.push(String(e).slice(0, 300))); const until = (f, a, ms = 20000) => p.waitForFunction(f, a, { timeout: ms, polling: 80 }).then(() => true, () => false), says = () => p.evaluate(() => document.querySelector('#brainsays')?.textContent);
  await p.goto(SITE); await p.waitForFunction(() => !document.getElementById('byhand').disabled, null, { timeout: 60000 }); await p.screenshot({ path: M + '/web_first.png' });
  ok('the installation is on the first screen, above the way in', await p.evaluate(() => { const a = document.querySelector('#copy').getBoundingClientRect(), b = document.querySelector('#byhand').getBoundingClientRect(); return a.bottom < b.top && a.bottom < innerHeight; }));
  await p.click('#byhand'); ok('going in without a model asks first', await p.isVisible('#ask')); await p.screenshot({ path: M + '/web_ask.png' }); await p.click('#install'); ok('and leads to the installation', !(await p.isVisible('#ask')) && await until(() => /等你在终端/.test(document.querySelector('#brainsays').textContent)), await says());
  await new Promise(o => server.listen(28434, '127.0.0.1', o)); ok('the download shows by itself', await until(() => /正在下载大模型，[1-9]\d?%/.test(document.querySelector('#brainsays').textContent), null, 12000), await says()); await p.waitForTimeout(1200); await p.screenshot({ path: M + '/web_loading.png' });
  await p.click('#byhand'); ok('one can play meanwhile', await until(() => !document.querySelector('#cover')) && !(await p.isVisible('#ask'))); ok('and hears when the model is there', await until(() => sim.voice.log.some(l => /大模型接上了/.test(l.text)), null, 15000)); ok('the page uses it, and only qwen3:14b', await p.evaluate(() => window.linchangWeb.model) === 'qwen3:14b', pulls + ' download asked for'); ok('no errors', !errs.length, errs.join(' | '));
  console.log(`${checks.filter(Boolean).length} of ${checks.length}`); await b.close(); server.close(); process.exit(checks.every(Boolean) ? 0 : 1);
})();
