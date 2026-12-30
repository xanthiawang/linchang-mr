// What a prop can do. A prop has a card, and a card is built only from the parts below, so a thing the language model has just thought up can shoot,
// freeze, pull or unlock without any code being written for it. The C# twin is Runtime/LinchangPowers.cs; powers_test/run.py runs one set of
// scenarios through both. No Three.js in here.
//
// card:  { id, zh, model, powers: [power], lock: { key: <card id>, inside: { model or card, count } } or null }
// power: { when, how, what: [...], color, range, speed, radius, seconds, cooldown, uses }
//   when  use    the player pulls the index finger while holding it, or says 用它        touch  it touches a thing while it is held
//         land   it was thrown and hits the ground or a thing                            held   again and again while it is in the hand
//   how   shoot  a shot flies from it and works on the first thing it meets               beam   works at once on the first thing it is aimed at
//         burst  works on everything within radius     touch  works on the thing touched   me    works on the player      light  it glows
//   what  { op: effect, effect, amount, seconds }  an effect the game opened, on a character or an object of the game, or on the player with "me"
//         { op: turn, model }  { op: tint, color }  { op: scale, amount }  { op: remove }  on props
//         { op: push }  { op: pull }  { op: lift }  with amount as strength, on props and objects that nobody holds      { op: spawn, model, count }
//         { op: say, text }      { op: unlock }  opens a thing whose lock names this card
// Counters for the story and for rules: used:<card>, hit:<card> (it worked on a character) and hit:any, opened:<card>, given:<card>, had:<card>.
const far = (a, b) => Math.sqrt((a.x - b.x) * (a.x - b.x) + (a.y - b.y) * (a.y - b.y) + (a.z - b.z) * (a.z - b.z));
const STEP = 0.05, SHOT = 0.05;
// A thing is a post: a radius r around its middle and half its height up and down.
const meets = (p, t, more = SHOT) => { const dx = p.x - t.x, dz = p.z - t.z; return Math.sqrt(dx * dx + dz * dz) <= (t.r || t.half) + more && Math.abs(p.y - t.y) <= t.half + more; };

export class Powers {
  // host: scene() -> { things: [{ id, kind: prop|object|character, x, y, z, half, r, held, card }], x0, x1, z0, z1 }; kind foe is a thief of quest.js: anything drives it off
  //       apply(what, target id or "player", card, power, from)   does one thing; from is where the power came from
  //       fx(kind, data)   shot, end, beam, burst, light, hit, fizzle, empty: for the picture and the sound        raise(event, kind)   tells the rules
  constructor(host) { this.host = host; this.shots = []; this.state = new Map(); this.counts = {}; this.serial = 0; }
  count(name) { this.counts[name] = (this.counts[name] || 0) + 1; }
  ready(id, k, p, now) {                                                   // cooldown and number of uses, per prop and power
    const key = id + '#' + k, s = this.state.get(key) || { next: -1, used: 0 }; if (now < s.next) return false; if (p.uses > 0 && s.used >= p.uses) return null;
    s.next = now + p.cooldown; s.used++; this.state.set(key, s); return true;
  }
  forget(id) { for (const k of [...this.state.keys()]) if (k.startsWith(id + '#')) this.state.delete(k); }
  each(t, when, now, run) { let did = false, empty = false; (t.card ? t.card.powers : []).forEach((p, k) => { if (p.when !== when) return; const r = this.ready(t.id, k, p, now); if (r) { run(p); did = true; } else if (r === null) empty = true; }); return did ? 'did' : empty ? 'empty' : ''; }

  // The player uses what is in the hand. from is the tip of the prop, dir where it is aimed. Returns whether anything happened.
  use(id, now, from, dir) {
    const t = this.find(id); if (!t || !t.card) return false;
    const r = this.each(t, 'use', now, p => this.go(p, t, from, dir, now)); if (r === 'empty') this.host.fx('empty', { id, ...from }); if (r !== 'did') return false;
    this.count('used:' + t.card.id); this.host.raise('use_prop', t.card.id); return true;
  }
  // It was thrown and came down. A prop that is simply put down does not land.
  land(id, now) { const t = this.find(id); if (!t || !t.card) return false; const at = { x: t.x, y: t.y, z: t.z }; const r = this.each(t, 'land', now, p => this.go(p, t, at, { x: 0, y: -1, z: 0 }, now)); if (r !== 'did') return false; this.count('used:' + t.card.id); this.host.raise('use_prop', t.card.id); return true; }
  touch(id, other, now) {
    const t = this.find(id), o = this.find(other); if (!t || !o || id === other) return false; let did = false;
    if (o.card && o.card.lock && t.card && o.card.lock.key === t.card.id) did = this.work([{ op: 'unlock' }], o, t, null) || did;
    if (t.card && this.each(t, 'touch', now, p => { did = this.work(p.what, o, t, p) || did; }) === 'did') this.count('used:' + t.card.id);
    return did;
  }
  give(id, who) { const t = this.find(id), o = this.find(who); if (!t || !o || o.kind !== 'character') return false; if (t.card) this.count('given:' + t.card.id); this.host.raise('give_prop', t.card ? t.card.id : ''); return true; }
  took(id) { const t = this.find(id); if (t && t.card) this.count('had:' + t.card.id); }

  // Call every frame. held: the ids of props in a hand of the player.
  tick(now, dt, held = []) {
    for (const id of held) { const t = this.find(id); if (t && t.card) this.each(t, 'held', now, p => this.go(p, t, { x: t.x, y: t.y, z: t.z }, null, now)); }
    if (!this.shots.length) return; const s = this.host.scene();
    for (const q of [...this.shots]) {
      let left = q.p.speed * dt;
      while (left > 0 && !q.done) {
        const step = Math.min(STEP, left); left -= step; q.gone += step; q.x += q.dx * step; q.y += q.dy * step; q.z += q.dz * step;
        const t = this.first(s, q, q.from.id); if (t) { q.done = true; this.host.fx('end', { shot: q.n }); this.arrive(q.p, t, q.from, q); }
        else if (q.gone >= q.p.range || q.y <= 0 || q.x < s.x0 - 0.3 || q.x > s.x1 + 0.3 || q.z < s.z0 - 0.3 || q.z > s.z1 + 0.3) { q.done = true; this.host.fx('end', { shot: q.n }); if (q.p.radius > 0) this.arrive(q.p, null, q.from, q); else this.host.fx('fizzle', { shot: q.n, x: q.x, y: q.y, z: q.z, color: q.p.color }); }
      }
    }
    this.shots = this.shots.filter(q => !q.done);
  }

  find(id) { return this.host.scene().things.find(t => t.id === id) || null; }
  first(s, p, own) { return s.things.find(t => t.id !== own && t.held !== 'player' && meets(p, t)) || null; }
  go(p, t, from, dir, now) {
    if (p.how === 'light') { this.host.fx('light', { id: t.id, color: p.color, range: p.range, seconds: p.when === 'held' ? 0 : p.seconds }); return; }
    if (p.how === 'me') { for (const w of p.what) if (['effect', 'say', 'spawn'].includes(w.op)) this.host.apply(w, 'player', t.card, p, from); return; }
    if (p.how === 'burst') { this.around(p, t, from); return; }
    if (!dir) return; const n = Math.sqrt(dir.x * dir.x + dir.y * dir.y + dir.z * dir.z) || 1, d = { dx: dir.x / n, dy: dir.y / n, dz: dir.z / n };
    if (p.how === 'shoot') { const q = { n: ++this.serial, p, from: t, ...from, ...d, gone: 0, done: false }; this.shots.push(q); this.host.fx('shot', { shot: q.n, ...from, ...d, color: p.color, speed: p.speed }); return; }
    if (p.how === 'beam') {
      const s = this.host.scene(), q = { ...from }; let hit = null, gone = 0; while (gone < p.range && !hit) { gone += STEP; q.x += d.dx * STEP; q.y += d.dy * STEP; q.z += d.dz * STEP; if (q.y <= 0) break; hit = this.first(s, q, t.id); }
      this.host.fx('beam', { ...from, to: { ...q }, color: p.color }); if (hit) this.arrive(p, hit, t, q);
    }
  }
  arrive(p, hit, from, at) { if (p.radius > 0) this.around(p, from, at); else if (hit) { this.host.fx('hit', { x: at.x, y: at.y, z: at.z, color: p.color }); this.work(p.what, hit, from, p, at); } }
  around(p, from, at) {
    this.host.fx('burst', { x: at.x, y: at.y, z: at.z, radius: p.radius, color: p.color, quiet: p.when === 'held' }); const at0 = { x: at.x, y: at.y, z: at.z };
    for (const t of [...this.host.scene().things]) if (t.id !== from.id && t.held !== 'player' && far(t, at0) <= p.radius + (t.r || t.half)) this.work(p.what.filter(w => w.op !== 'spawn' && w.op !== 'say'), t, from, p, at0);
    for (const w of p.what) if (w.op === 'spawn' || w.op === 'say') this.host.apply(w, '', from.card, p, at0);        // once, however many things were near
  }
  // Does each part of `what` that makes sense for this thing. Returns whether one did.
  work(what, t, from, p, at = null) {
    let did = false; const loose = t.held === '';
    for (const w of what) {
      const ok = t.kind === 'foe' ? !['spawn', 'say', 'unlock'].includes(w.op) : w.op === 'effect' ? t.kind !== 'prop' : ['turn', 'tint', 'scale', 'remove'].includes(w.op) ? t.kind === 'prop' && loose : ['push', 'pull', 'lift'].includes(w.op) ? t.kind !== 'character' && loose
        : w.op === 'unlock' ? !!(t.card && t.card.lock && t.card.lock.key === from.card.id && !t.open) : w.op === 'spawn' || w.op === 'say';
      if (!ok) continue; did = true; this.host.apply(w, t.id, from.card, p, at || { x: from.x, y: from.y, z: from.z }); if (w.op === 'unlock') { this.count('opened:' + t.card.id); this.host.raise('open_prop', t.card.id); }
    }
    if (t.kind === 'character' && (did || !what.length)) { this.count('hit:' + from.card.id); this.count('hit:any'); this.host.raise('hit_character', from.card.id); }
    return did;
  }
}
