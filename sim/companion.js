// The companion: a character in the player's room that hears what the player wants, carries things and talks back.
// It decides nothing by itself about what to do: the language model picks steps from a short fixed list, and this file carries them out.
// The C# twin is Runtime/LinchangCompanion.cs; companion_test/run.py runs one set of scenarios through both. No Three.js in here.
//
// Four mechanisms are ported from Lumine 2 (github.com/LumineResearch/Lumine2, Apache-2.0, see THIRD_PARTY.md) and changed for a room
// that is known exactly and a language model that needs seconds instead of 200 ms:
//   Memory        server/sash/protocol/reasoning_history.py   thought rounds that are kept, plus what happened since the last thought
//   Latency       client/.../env/action_continuity.py         how long the next thought will probably take
//   handoff()     client/.../env/action_continuity.py, run.py what goes on while the model thinks, and when a late answer is thrown away
//   Guard         client/.../env/mouse_guard.py               the player takes over at once by reaching for the same thing
// Thinking only when something changed is Lumine 2's "adaptive thinking"; a slow planner over fast control is how SIMA 2 is paired with a larger model.
//
// A step: { do, thing, at, seconds }
//   carry  take thing and bring it to `at`          collect  pick a prop up for the player      touch  touch a thing
//   hold   take thing and keep it                   go       walk to `at`                       follow stay near the player    wait
// at: "player", "surface:<id>", "on:<thing id>", "to:<character id>" (hands it over), "here" (where the player pointed)
export const SETTINGS = { rounds: 15, recent: 120, speed: 1.0, reach: 0.6, pulse: 0.35, yieldFor: 0.75, invalidLimit: 3, stuck: 12, lost: 25, looks: 6, retries: 2, near: 0.9 };
const dist = (ax, az, bx, bz) => Math.sqrt((ax - bx) * (ax - bx) + (az - bz) * (az - bz));

// Two memories in one. A turn with a thought starts a new round and clears what happened before it; every other turn is added to the recent list.
// Lumine 2 keeps the picture of each round and sees results there. Here the result of a plan is written into its round before the list is cleared.
export class Memory {
  constructor(rounds = SETTINGS.rounds, recent = SETTINGS.recent) { this.max = rounds; this.window = recent; this.rounds = []; this.recent = []; }
  event(now, what) { this.recent.push({ t: now, what }); if (this.recent.length > this.window) this.recent.splice(0, this.recent.length - this.window); }
  thought(now, round) { this.rounds.push({ t: now, result: '', ...round }); if (this.rounds.length > this.max) this.rounds.splice(0, this.rounds.length - this.max); this.recent = []; }
  result(text) { if (this.rounds.length) this.rounds[this.rounds.length - 1].result = text; }
  clearRecent() { this.recent = []; }
  view(now) {
    const ago = t => Math.round(now - t);
    return { rounds: this.rounds.map(r => ({ ago: ago(r.t), order: r.order, thought: r.thought, steps: r.steps, result: r.result })), recent: this.recent.slice(-20).map(e => ({ ago: ago(e.t), what: e.what })) };
  }
}

// A smoothed duration with a tail that decays, from Lumine 2. The companion uses it to say it is thinking when that will take a while.
export class Latency {
  constructor() { this.mean = this.tail = 0; }
  observe(s) { if (!(s > 0 && s <= 60)) return; this.mean = this.mean ? this.mean * 0.75 + s * 0.25 : s; this.tail = Math.max(s, this.tail * 0.9); }
  get seconds() { return this.mean + 0.5 * (this.tail - this.mean); }
}

// The player has priority over any one thing. Reaching for it, or holding it, keeps the companion's hands off until `yieldFor` after the last touch.
export class Guard {
  constructor(seconds = SETTINGS.yieldFor) { this.seconds = seconds; this.until = new Map(); }
  trigger(id, now) { this.until.set(id, now + this.seconds); }
  paused(id, now) { return (this.until.get(id) ?? -1) > now; }
}

// ---------- finding a way around the furniture ----------
const CELL = 0.1, BODY = 0.18;
class Heap {                                                              // smallest cost first, then smallest cell number, so both languages agree
  constructor() { this.a = []; }
  less(i, j) { const p = this.a[i], q = this.a[j]; return p[0] < q[0] || (p[0] === q[0] && p[1] < q[1]); }
  push(v) { const a = this.a; a.push(v); let i = a.length - 1; while (i > 0) { const p = (i - 1) >> 1; if (!this.less(i, p)) break; [a[i], a[p]] = [a[p], a[i]]; i = p; } }
  pop() {
    const a = this.a, top = a[0], end = a.pop(); if (a.length) { a[0] = end; let i = 0; for (;;) { let m = i; const l = 2 * i + 1, r = l + 1; if (l < a.length && this.less(l, m)) m = l; if (r < a.length && this.less(r, m)) m = r; if (m === i) break; [a[i], a[m]] = [a[m], a[i]]; i = m; } }
    return top;
  }
}
const solidAt = (x, z, w) => x < w.x0 || x > w.x1 || z < w.z0 || z > w.z1 || w.solids.some(s => Math.abs(x - s.x) < s.w / 2 + BODY && Math.abs(z - s.z) < s.d / 2 + BODY);
const personAt = (x, z, w) => w.people.some(p => dist(x, z, p.x, p.z) < p.r);
// Points to walk along until `to` is within `reach`, or null. Furniture cannot be crossed. People are walked around when there is room.
export function route(from, to, reach, w) {
  const nx = Math.floor((w.x1 - w.x0) / CELL) + 1, nz = Math.floor((w.z1 - w.z0) / CELL) + 1, X = i => w.x0 + (i % nx) * CELL, Z = i => w.z0 + Math.floor(i / nx) * CELL;
  const cell = (v, lo, n) => Math.max(0, Math.min(n - 1, Math.floor((v - lo) / CELL + 0.5))); const start = cell(from.z, w.z0, nz) * nx + cell(from.x, w.x0, nx);
  if (dist(from.x, from.z, to.x, to.z) <= reach && !personAt(from.x, from.z, w)) return [];
  const cost = new Array(nx * nz).fill(Infinity), back = new Array(nx * nz).fill(-1), heap = new Heap(); cost[start] = 0; heap.push([0, start]); let end = -1; const inside = solidAt(X(start), Z(start), w);
  while (heap.a.length) {
    const [c, i] = heap.pop(); if (c > cost[i]) continue;
    if (dist(X(i), Z(i), to.x, to.z) <= reach && !personAt(X(i), Z(i), w) && !solidAt(X(i), Z(i), w)) { end = i; break; }
    const cx = i % nx, cz = Math.floor(i / nx);
    for (let dz = -1; dz <= 1; dz++) for (let dx = -1; dx <= 1; dx++) {
      const x = cx + dx, z = cz + dz; if ((!dx && !dz) || x < 0 || z < 0 || x >= nx || z >= nz) continue; const j = z * nx + x;
      if (solidAt(X(j), Z(j), w) && !(inside && c < 0.6)) continue;       // furniture was moved onto it: it may walk out
      const k = c + CELL * (dx && dz ? Math.SQRT2 : 1) * (personAt(X(j), Z(j), w) ? 6 : 1); if (k < cost[j] - 1e-9) { cost[j] = k; back[j] = i; heap.push([k, j]); }
    }
  }
  if (end < 0) return null; const cells = []; for (let i = end; i !== start && i >= 0; i = back[i]) cells.push({ x: X(i), z: Z(i) }); cells.reverse();
  const clear = (a, b) => { const n = Math.max(1, Math.ceil(dist(a.x, a.z, b.x, b.z) / 0.04)); for (let k = 0; k <= n; k++) { const x = a.x + (b.x - a.x) * k / n, z = a.z + (b.z - a.z) * k / n; if (solidAt(x, z, w) || personAt(x, z, w)) return false; } return true; };
  const out = []; let at = { x: from.x, z: from.z };                     // cut corners where the straight line is free
  for (let i = 0; i < cells.length;) { let j = cells.length - 1; while (j > i && !clear(at, cells[j])) j--; out.push(cells[j]); at = cells[j]; i = j + 1; }
  return out;
}

// ---------- the companion ----------
export const sameStep = (a, b) => !!a && !!b && a.do === b.do && (a.thing || '') === (b.thing || '') && (a.at || '') === (b.at || '');
const WHY = { gone: '东西不在了', player_has: '玩家自己拿着', no_way: '走不过去', no_spot: '那里放不下了', stuck: '一直没做成', frozen: '它被冻住了' };
const DONE = { carry: '放好了。', collect: '捡到了。', touch: '碰到了。', hold: '拿着呢。', go: '到了。', wait: '等好了。' };

export class Companion {
  // host: scene() -> { player: {x, z}, things: [{ id, name, kind, x, y, z, half, held: ''|'player'|'me', on, frozen, reached }], solids, x0, x1, z0, z1 }
  //         `reached` means a hand of the player is at that thing now. `on` is "surface:<id>", "on:<thing id>", "player" or "".
  //       spot(at, id) -> {x, y, z} or null    take(id) -> bool    carry(id, x, y, z)    put(id, x, y, z, at)    collect(id)    touch(id)
  //       think(request) answers later with reply(serial, answer, now)    say(text)    log(what)
  constructor(host, at = { x: 0, z: 0 }, settings = {}) {
    this.host = host; this.set = { ...SETTINGS, ...settings }; this.memory = new Memory(this.set.rounds, this.set.recent); this.latency = new Latency(); this.guard = new Guard(this.set.yieldFor);
    this.x = at.x; this.z = at.z; this.y = 0.9; this.yaw = 0; this.hand = null; this.holding = ''; this.last = null; this.serial = 0; this.asked = this.ended_at = -Infinity; this.moves = []; this.did = []; this.before = ''; this.reset();
  }
  reset() { this.order = ''; this.steps = []; this.i = 0; this.more = false; this.looks = 0; this.retries = 0; this.invalid = 0; this.thinking = null; this.fresh(); }
  fresh() { this.phase = 'walk'; this.pulse = 0; this.path = null; this.since = this.last ?? 0; this.yielded = false; this.asksRoom = false; }
  get step() { return this.steps[this.i] || null; }
  get busy() { return !!this.step || !!this.thinking; }
  recent(now) { return this.busy || now - this.ended_at < 40; }           // what the player says next may well be about what it just did

  // ---------- what the player says ----------
  // steps: given when the service read the sentence without the language model.
  hear(text, now, steps = null, pointed = '') {
    this.memory.event(now, '玩家说：' + text); if (this.step) this.before = this.order; this.order = text; this.pointed = pointed; this.looks = this.retries = this.invalid = 0;
    if (steps) { this.thinking = null; this.moves = []; this.did = []; this.memory.thought(now, { order: text, thought: '', steps }); this.begin(steps, false, now); this.host.log('fast'); return; }
    if (!this.step) { this.moves = []; this.did = []; }                       // small talk in the middle of a job does not wipe what the job has done
    this.ask('order', now);
  }
  stop(now) { this.memory.event(now, '玩家让我停下'); this.memory.result('玩家让我停下'); this.reset(); this.host.say('好，停了。'); this.host.log('stopped'); }
  ask(why, now, note = '', left = null) {
    this.thinking = { serial: ++this.serial, why, at: now }; this.host.log('think ' + why);
    if (why === 'order' && this.latency.seconds > 1.5 && !this.step) this.host.say('我想想。');
    this.host.think({ serial: this.serial, why, note, order: this.order, pointed: this.pointed || '', holding: this.holding, did: this.did.slice(), left: (left || this.steps.slice(this.i)).map(p => ({ do: p.do, thing: p.thing, at: p.at })), memory: this.memory.view(now) });
  }

  // ---------- the model's answer ----------
  // answer: { kind: do|chat|ask|cannot, thought, say, steps, more } or null when the service failed
  reply(serial, answer, now) {
    if (!this.thinking || serial !== this.thinking.serial) { this.host.log('late answer dropped'); return; }        // the player has said something newer
    const why = this.thinking.why; this.latency.observe(now - this.thinking.at); this.thinking = null;
    const bad = !answer ? '没有回答' : answer.kind === 'do' ? this.wrong(answer.steps) : '';
    if (bad) {                                                            // one step that cannot be done throws the whole plan away; nothing is repaired
      this.invalid++; this.host.log('plan refused'); this.memory.event(now, '想好的做法不成立：' + bad);
      if (this.invalid < this.set.invalidLimit) return this.ask(why, now, bad);
      this.memory.clearRecent(); this.give('我没弄明白，你换个说法。', now); return;
    }
    this.invalid = 0; const steps = answer.kind === 'do' ? answer.steps : [];
    this.memory.thought(now, { order: this.order, thought: answer.thought || '', steps });
    if (answer.say && !(why === 'look_again' && !steps.length)) this.host.say(answer.say);
    if (answer.kind === 'chat' && this.step) { this.order = this.before || this.order; this.memory.result('聊了一句，接着做'); this.host.log('chat, work goes on'); return; }
    if (answer.kind !== 'do') { if (answer.kind === 'ask') this.asked = now; this.memory.result(answer.kind === 'ask' ? '我问了玩家' : '没有动手'); this.steps = []; this.i = 0; this.more = false; this.host.log(answer.kind); return; }
    if (!steps.length) { this.steps = []; this.i = 0; this.more = false; this.finish(now, !!answer.say && why !== 'look_again'); return; }
    if (why === 'order') { this.moves = []; this.did = []; }
    this.begin(steps, !!answer.more, now);
  }
  wrong(steps) {
    if (!Array.isArray(steps)) return '没有步骤'; const s = this.host.scene(), find = id => s.things.find(t => t.id === id);
    for (const p of steps) {
      if (!['carry', 'collect', 'touch', 'hold', 'go', 'follow', 'wait'].includes(p.do)) return '不会做：' + p.do;
      const t = p.thing ? find(p.thing) : null; if (['carry', 'collect', 'touch', 'hold'].includes(p.do) && !t) return '房间里没有这个东西';
      if (p.do === 'collect' && t.kind !== 'prop') return t.name + '不是能捡走的道具'; if ((p.do === 'carry' || p.do === 'hold') && t.kind === 'character') return t.name + '搬不动';
      if (p.do === 'carry' && !p.at) return '没有说放到哪里'; if (p.at && p.at.startsWith('to:') && (find(p.at.slice(3)) || {}).kind !== 'character') return '没有这个人'; if (p.at && p.at.startsWith('on:') && (!find(p.at.slice(3)) || p.at.slice(3) === p.thing)) return '那个东西上放不了';
    }
    return '';
  }
  // The new plan takes over. When it starts with what is already being done, that goes on without a break; otherwise the old step ends here.
  begin(steps, more, now) {
    const on = this.step, keep = sameStep(on, steps[0]); this.steps = steps.map(s => ({ thing: '', at: '', seconds: 0, ...s, result: '' })); this.i = 0; this.more = more;
    if (keep) this.host.log('goes on with the same step'); else this.fresh(); this.since = now;
  }

  // ---------- every frame ----------
  update(now) {
    const dt = this.last === null ? 0 : Math.min(0.1, Math.max(0, now - this.last)); this.last = now; const s = this.host.scene();
    for (const t of s.things) if (t.reached || t.held === 'player') this.guard.trigger(t.id, now);
    if (this.thinking && now - this.thinking.at > this.set.lost) this.reply(this.thinking.serial, null, now);
    const p = this.step; let moved = false;
    // While a new order is being thought about, a reach that has begun is finished, walking stops and the companion turns to the player.
    const wait = this.thinking && this.thinking.why === 'order' && !['reach', 'place'].includes(this.phase);
    if (p && !wait) { const out = this.run(p, s, now, dt); moved = this.walked; if (out) this.ended(out, now); }
    else { this.hand = null; if (!this.busy && dist(this.x, this.z, s.player.x, s.player.z) < 0.6) moved = this.walk(s.player, 0.9, s, dt, now, true) !== 'there'; this.face(s.player, dt); }
    if (this.holding) { const h = this.hand || this.rest(); this.host.carry(this.holding, h.x, h.y, h.z); }
    this.walked = false; return moved;
  }
  rest() { return { x: this.x - Math.sin(this.yaw) * 0.25, y: this.y - 0.02, z: this.z - Math.cos(this.yaw) * 0.25 }; }        // where it holds a thing while it walks
  face(to, dt) { const want = Math.atan2(-(to.x - this.x), -(to.z - this.z)); let d = want - this.yaw; while (d > Math.PI) d -= 2 * Math.PI; while (d < -Math.PI) d += 2 * Math.PI; this.yaw += Math.max(-5 * dt, Math.min(5 * dt, d)); }
  // Returns "there", "going" or "no_way". The way is worked out again when the goal has moved, and twice a second because people walk.
  walk(to, reach, s, dt, now, away = false) {
    const w = { ...s, people: [{ x: s.player.x, z: s.player.z, r: away ? 0.8 : 0.45 }] };
    if (!this.path || now >= this.path.again || dist(to.x, to.z, this.path.x, this.path.z) > 0.1) { let points = route(this, to, reach, w);
      if (!points) {                                                      // is it the furniture, or only the player standing there? A person is asked for room and waited for
        this.path = null; if (!route(this, to, reach, { ...w, people: [] })) return 'no_way'; if (!away && !this.asksRoom) { this.asksRoom = true; this.host.say('借过一下。'); this.host.log('waits for room'); } this.face(to, dt); return 'going';
      }
      this.path = { points, x: to.x, z: to.z, again: now + 0.5 }; }
    let left = this.set.speed * dt; const pts = this.path.points;
    while (pts.length && left > 0) { const q = pts[0], d = dist(this.x, this.z, q.x, q.z); if (d > 1e-6) this.face(q, dt); if (d <= left) { this.x = q.x; this.z = q.z; left -= d; pts.shift(); } else { this.x += (q.x - this.x) * left / d; this.z += (q.z - this.z) * left / d; left = 0; } this.walked = true; }
    return pts.length ? 'going' : 'there';
  }
  // The hand goes out to a point over `pulse` seconds. A reach is never cut short by a thought.
  stretch(to, dt) { this.pulse = Math.min(1, this.pulse + dt / this.set.pulse); const r = this.rest(), k = this.pulse; this.hand = { x: r.x + (to.x - r.x) * k, y: r.y + (to.y - r.y) * k, z: r.z + (to.z - r.z) * k }; return this.pulse >= 1; }

  // One frame of a step. Returns '' while it goes on, "done", or why it cannot be done.
  run(p, s, now, dt) {
    const t = p.thing ? s.things.find(x => x.id === p.thing) : null; this.hand = null; if (t) p.named = t.name;
    if (p.do !== 'follow' && p.do !== 'wait' && now - this.since > this.set.stuck + (p.do === 'carry' ? this.set.stuck : 0)) return 'stuck';
    if (p.do === 'wait') return now - this.since >= p.seconds ? 'done' : '';
    if (p.do === 'follow') { const d = dist(this.x, this.z, s.player.x, s.player.z); if (d > 1.3 || this.path) { if (this.walk(s.player, this.set.near, s, dt, now) !== 'going') this.path = null; } else this.face(s.player, dt); return ''; }
    if (p.do === 'go') { const to = p.at === 'player' ? s.player : this.host.spot(p.at, ''); if (!to) return 'no_spot'; const g = this.walk(to, p.at === 'player' ? this.set.near : this.set.reach, s, dt, now); if (g === 'there') { this.face(s.player, dt); return 'done'; } return g === 'no_way' ? g : ''; }
    if (!t) return 'gone';
    if (this.holding !== t.id) {
      if (this.holding && p.do !== 'touch') return this.setDown(s, dt);                                                     // one thing at a time
      if (t.held === 'player') return 'player_has';
      if (this.guard.paused(t.id, now)) { if (!this.yielded) { this.yielded = true; this.host.say('你来。'); this.host.log('yields ' + t.id); } this.phase = 'walk'; this.pulse = 0; this.since += dt; this.face(t, dt); return ''; }
      this.yielded = false; if (t.frozen) { this.face(t, dt); return now - this.since > 6 ? 'frozen' : ''; }
      if (this.phase !== 'reach') { const g = this.walk(t, this.set.reach, s, dt, now); if (g === 'no_way') return g; if (g === 'going') return ''; this.phase = 'reach'; this.pulse = 0; }
      if (dist(this.x, this.z, t.x, t.z) > this.set.reach + 0.15) { this.phase = 'walk'; this.path = null; return ''; }        // it moved away meanwhile
      this.face(t, dt); if (!this.stretch(t, dt)) return '';
      if (p.do === 'touch') { this.host.touch(t.id); return 'done'; }
      if (p.do === 'collect') { this.host.collect(t.id); return 'done'; }
      p.from = t.on; if (!this.host.take(t.id)) return 'gone'; this.holding = t.id; this.phase = 'bring'; this.pulse = 0; this.path = null; this.host.log('took ' + t.id); if (p.do === 'hold') return 'done'; return '';
    }
    if (p.do === 'hold') return 'done'; if (p.do === 'collect' || p.do === 'touch') return p.do === 'collect' ? (this.host.collect(t.id), this.holding = '', 'done') : (this.host.touch(t.id), 'done');
    if (this.phase === 'reach') { this.phase = 'bring'; this.pulse = 0; }
    if (p.at === 'player') {                                              // offers it and waits until the player takes it; after a while puts it down there
      const g = this.walk(s.player, this.set.near, s, dt, now); if (g === 'no_way') return g; if (g === 'going') return ''; this.face(s.player, dt); this.phase = 'offer'; const d = Math.max(0.01, dist(this.x, this.z, s.player.x, s.player.z)), k = Math.min(0.45, d / 2) / d;
      this.stretch({ x: this.x + (s.player.x - this.x) * k, y: 1.05, z: this.z + (s.player.z - this.z) * k }, dt); if (this.pulse >= 1 && !p.offered) { p.offered = now; this.since = now; this.host.say('给你。'); this.host.log('offers ' + t.id); }
      return p.offered && now - p.offered > 10 ? this.setDown(s, dt) || 'done' : '';
    }
    if (!p.spot) { p.spot = this.host.spot(p.at, t.id); if (!p.spot) return 'no_spot'; }
    if (this.phase !== 'place') { const g = this.walk(p.spot, this.set.reach, s, dt, now); if (g === 'no_way') return g; if (g === 'going') return ''; this.phase = 'place'; this.pulse = 0; }
    this.face(p.spot, dt); if (!this.stretch(p.spot, dt)) return '';
    const q = p.spot; this.host.put(t.id, q.x, q.y, q.z, p.at); this.holding = ''; this.host.log('put ' + t.id + ' ' + p.at); return 'done';
  }
  setDown(s, dt) {                                                        // what is in the hand goes to the floor beside it
    const q = this.host.spot('floor', this.holding) || { x: this.x, y: 0, z: this.z }; this.host.put(this.holding, q.x, q.y, q.z, 'floor'); this.host.log('sets down ' + this.holding); this.holding = ''; this.phase = 'walk'; this.pulse = 0; this.path = null; return '';
  }
  // The player took what it was carrying, out of its hand.
  taken(id, now) {
    if (this.holding !== id) return; this.holding = ''; this.memory.event(now, '玩家从我手里拿走了' + this.name(id)); this.host.log('player took ' + id); const p = this.step;
    if (p && p.thing === id) this.ended(p.at === 'player' ? 'done' : 'player_has', now);
  }
  name(id) { const t = this.host.scene().things.find(x => x.id === id); return t ? t.name : id; }

  ended(out, now) {
    const p = this.step; p.result = out; const what = this.tell(p); if (out === 'done') { this.moves.push(what); this.did.push(p.do + ' ' + (p.named || '') + (p.at ? ' ' + p.at : '')); } this.memory.event(now, out === 'done' ? '做完：' + what : '没做成：' + what + '，' + (WHY[out] || out)); this.host.log((out === 'done' ? 'done ' : out + ' ') + [p.do, p.thing, p.at].filter(Boolean).join(' '));
    if (out === 'done' || out === 'player_has') {                         // what the player took into their own hands is theirs; the rest goes on
      this.i++; this.fresh(); if (this.i < this.steps.length) return; return this.over(now);
    }
    this.fresh(); if (this.holding && p.thing !== this.holding) this.setDown(this.host.scene(), 0);
    if (this.retries++ < this.set.retries) { this.memory.result('做到一半：' + what + '，' + (WHY[out] || out)); const left = this.steps.slice(this.i); this.steps = []; this.i = 0; return this.ask('step_failed', now, what + '：' + (WHY[out] || out), left); }
    this.give('没做成，' + (WHY[out] || out) + '。', now);
  }
  tell(p) { const at = !p.at ? '' : p.at === 'player' ? '给玩家' : p.at === 'here' ? '到玩家指的地方' : '到' + p.at.replace(/^surface:|^on:/, ''); return { carry: '把' + this.name(p.thing) + (p.from ? '从' + p.from.replace(/^surface:|^on:/, '') : '') + '拿' + at, collect: '捡起' + (p.named || p.thing), touch: '碰' + (p.named || p.thing), hold: '拿起' + this.name(p.thing), go: '走' + at, wait: '等着', follow: '跟着玩家' }[p.do]; }
  // The plan has run out. What it put somewhere must still be there; an order that needs another look gets one.
  over(now) {
    const s = this.host.scene(), last = new Map(); for (const p of this.steps) if (p.do === 'carry') last.set(p.thing, p);
    for (const [id, p] of last) { const t = s.things.find(x => x.id === id); if (p.result === 'done' && p.at !== 'player' && p.at !== 'here' && t && t.held === '' && !this.guard.paused(id, now) && t.on !== p.at && this.retries++ < this.set.retries) { this.steps = []; this.i = 0; return this.ask('not_there', now, this.name(id) + '不在该在的地方'); } }
    if (this.more && this.looks++ < this.set.looks) { this.memory.result('这几步做完了' + this.moves.map(m => '，' + m).join('')); this.steps = []; this.i = 0; return this.ask('look_again', now); }
    this.finish(now);
  }
  finish(now, quiet = false) { const p = this.steps[this.steps.length - 1]; this.ended_at = now; this.memory.result('做完了' + this.moves.map(m => '，' + m).join('')); this.steps = []; this.i = 0; this.more = false; this.host.log('finished'); if (!quiet) this.host.say(p && p.result === 'player_has' ? '好，这个你来。' : p && p.at === 'player' && p.do === 'carry' ? '拿好。' : p ? DONE[p.do] || '好了。' : '都好了。'); }
  give(text, now) { this.ended_at = now; this.memory.result('没做成'); this.steps = []; this.i = 0; this.more = false; this.host.log('gives up'); this.host.say(text); }
}
