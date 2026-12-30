// Lets the character and the companion be heard. The service speaks each line (service/voice.py) and this plays it from where the speaker stands. One line at a
// time: a new line of the character takes the place of its last one, the companion waits its turn, and nobody talks while the player does.
export class Voice {
  // load(text, who) -> ArrayBuffer or null. where(id) -> [x, y, z] of the speaker as the player's head sees it.
  constructor(load, where) { this.load = load; this.where = where; this.queue = []; this.now = null; this.held = false; this.log = []; this.other = null; try { this.on = localStorage.getItem('linchang_voice') !== 'off'; } catch { this.on = true; } }
  toggle() { this.on = !this.on; try { localStorage.setItem('linchang_voice', this.on ? 'on' : 'off'); } catch { /* it lasts until the page is closed */ } if (!this.on) this.hush(); return this.on; }
  // Browsers let a page make sounds only after the player has clicked or typed.
  wake() { this.audio = this.audio || new AudioContext(); if (this.audio.state === 'suspended') this.audio.resume(); }
  hush() { this.queue = []; const n = this.now; this.now = null; if (n && n.source) { n.source.onended = null; n.source.stop(); n.entry.cut = true; } }
  hold(yes) { this.held = yes; if (yes) this.hush(); }
  // who: { id: 'character' or 'companion', name, look }
  say(text, who) {
    if (!this.on || this.held || !this.audio || !text) return;
    if (who.id === 'character') { this.queue = this.queue.filter(q => q.who.id !== 'character'); if (this.now && this.now.who.id === 'character') { const n = this.now; this.now = null; if (n.source) { n.source.onended = null; n.source.stop(); n.entry.cut = true; } } }
    const entry = { text, who: who.id, name: who.name || '', ms: 0, seconds: 0, cut: false }, at = performance.now(); this.log.push(entry); if (this.log.length > 60) this.log.shift();
    const sound = this.load(text, who).then(b => b && this.audio.decodeAudioData(b)).then(b => { entry.ms = Math.round(performance.now() - at); return b; }, () => null);
    this.queue.push({ text, who, at, sound, entry }); while (this.queue.length > 3) this.queue.shift(); this.next();
  }
  async next() {
    if (this.now || !this.queue.length) return; const q = this.now = this.queue.shift(), b = await q.sound; if (this.now !== q) return;
    // On the web page a line that nobody has spoken beforehand is read by the browser.
    if (!b && this.other && performance.now() - q.at < 12000) { q.entry.started = performance.now(); const stop = this.other(q.text, q.who, () => { if (this.now === q) { this.now = null; this.next(); } }); q.source = { stop: stop || (() => {}) }; return; }
    if (!b || this.audio.state !== 'running' || performance.now() - q.at > 12000) { this.now = null; return this.next(); }                // a line that comes too late no longer fits
    const s = q.source = this.audio.createBufferSource(), p = q.panner = this.audio.createPanner(); p.panningModel = 'HRTF'; p.refDistance = 1.2; p.rolloffFactor = .5; s.buffer = b; s.connect(p).connect(this.audio.destination); q.entry.seconds = +b.duration.toFixed(1); this.tick(); s.start(); q.entry.started = performance.now();
    s.onended = () => { if (this.now === q) { this.now = null; this.next(); } };
  }
  get speaking() { return this.now && this.now.source ? this.now.who.id : ''; }
  tick() { const q = this.now; if (!q || !q.panner) return; const [x, y, z] = this.where(q.who.id), p = q.panner; p.positionX.value = x; p.positionY.value = y; p.positionZ.value = z; }
}
