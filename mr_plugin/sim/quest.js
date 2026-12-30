// What the player has to do on a beat of a made story besides using and giving things: hold out against thieves, lead the character somewhere, or find out
// where something is hidden. The C# twin is Runtime/LinchangQuest.cs; quest_test/run.py runs one set of scenarios through both. No Three.js in here.
//
// task: { kind: guard,  seconds, every, most, speed, target }          thieves fly in and make for the target. Each one that gets there takes something.
//       { kind: escort, goal: {x, z}, every, most, speed, pace }             the character walks after the player to the goal; thieves frighten it on the way.
//       { kind: find,   places: [ids], right, clues: [{ id, text }] }  one of the places holds it; each clue rules something out.
//       { kind: rest,   seconds }                                      a pause that ends by itself.
// Counters for the story: task:held, task:fell, task:rest, task:clue, task:right, task:wrong, task:stopped, fed:foe.
import { route } from './companion.js';
const far = (ax, az, bx, bz) => Math.sqrt((ax - bx) * (ax - bx) + (az - bz) * (az - bz));
export const HOVER = 1.0, NEAR = 0.38, LEASH = 2.3, CLOSE = 0.85, STUNNED = 2.5, SIDES = [0.35, -0.6, 0.9, -0.2, -1.1, 0.6, 1.25, -0.85];

export class Quest {
  // host: scene() -> { player: {x, z}, things, solids, x0, x1, z0, z1 }   where(id) -> {x, y, z} of the character or a thing, or null
  //       move(x, z)   puts the character there      count(name)          fx(kind, foe or place)   foe, stopped, took, fed, wait, scared, clue, right, wrong
  constructor(host) { this.host = host; this.foes = []; this.serial = 0; this.stop(); }
  stop() { this.task = null; for (const f of this.foes) this.host.fx('gone', f); this.foes = []; this.lost = 0; this.path = null; this.scared = -1; this.done = false; this.seen = new Set(); this.tried = new Set(); this.waits = false; }
  // Looking for something goes on from beat to beat: what has been read and opened stays so.
  start(task, now) { if (task.kind === 'find' && this.task && this.task.kind === 'find') { this.done = false; return; } this.stop(); this.task = task; this.from = now; this.next = now + (task.first ?? 2); }
  get busy() { return !!this.task && !this.done; }
  left(now) { return this.busy && this.task.seconds ? Math.max(0, this.task.seconds - (now - this.from)) : 0; }
  end(name, now) { this.done = true; for (const f of this.foes) if (f.state === 'come') { f.state = 'flee'; f.until = now + 1.2; } this.host.count('task:' + name); }

  // Something of the player's reached a thief: a shot, a burst, a push, a slap. It turns round and is gone.
  hit(id, now) { const f = this.foes.find(x => x.id === id); if (!f || f.state !== 'come') return false; f.state = 'flee'; f.until = now + 1.2; this.host.count('task:stopped'); this.host.fx('stopped', f); return true; }
  // What they really want was given to one of them, or thrown among them.
  feed(now) { if (!this.busy) return false; for (const f of this.foes) if (f.state === 'come') { f.state = 'fed'; f.until = now + 3; } this.done = true; this.host.fx('fed', null); this.host.count('fed:foe'); return true; }
  // The player has taken a clue in the hand.
  look(id, now) { const t = this.task; if (!t || t.kind !== 'find') return ''; const c = t.clues.find(x => x.id === id); if (!c) return ''; if (!this.seen.has(id)) { this.seen.add(id); this.host.count('task:clue'); } this.host.fx('clue', c); return c.text; }
  // The player opens one of the places.
  open(id, now) { const t = this.task; if (!t || t.kind !== 'find' || this.done || !t.places.includes(id) || this.tried.has(id)) return ''; this.tried.add(id); if (id === t.right) { this.done = true; this.host.count('task:right'); this.host.fx('right', id); return 'right'; } this.host.count('task:wrong'); this.host.fx('wrong', id); return 'wrong'; }

  // Nothing happens for this long: somebody is explaining, or the player is asking.
  wait(dt) { this.from += dt; this.next += dt; if (this.scared > 0) this.scared += dt; for (const f of this.foes) f.until += dt; }

  tick(now, dt) {
    for (const f of [...this.foes]) if (f.state !== 'come') { if (f.state === 'flee') { f.x += f.ax * 1.6 * dt; f.z += f.az * 1.6 * dt; f.y += 0.5 * dt; } if (now >= f.until) { this.foes.splice(this.foes.indexOf(f), 1); this.host.fx('gone', f); } }
    const t = this.task; if (!t || this.done) return; if (t.kind === 'rest') { if (now - this.from >= t.seconds) this.end('rest', now); return; } if (t.kind === 'find') return;
    const s = this.host.scene(); if (t.kind === 'escort' && this.lead(t, s, now, dt)) return; if (t.kind === 'guard' && now - this.from >= t.seconds) { this.end('held', now); return; }
    if (now >= this.next && !(t.kind === 'guard' && t.seconds - (now - this.from) < 3)) { this.next = now + t.every; this.come(t, s); }
    const to = this.host.where(t.kind === 'escort' ? 'character' : t.target); if (!to) return;
    for (const f of [...this.foes]) {
      if (f.state !== 'come') continue; const d = far(f.x, f.z, to.x, to.z); if (d > 1e-6) { f.ax = -(to.x - f.x) / d; f.az = -(to.z - f.z) / d; } const step = Math.min(t.speed * dt, d); f.x -= f.ax * step; f.z -= f.az * step; f.y += (Math.max(to.y, 0.5) - f.y) * Math.min(1, dt * (d < 1.2 ? 1.5 : 0.2));
      if (d - step <= NEAR) {
        f.state = 'took'; f.until = now + 0.8; this.lost++; this.host.fx('took', f); if (t.kind === 'escort') { this.scared = now + STUNNED; this.host.fx('scared', f); } if (this.lost > t.most) { this.end('fell', now); return; }
      }
    }
  }
  // Thieves come from behind the thing they want, as the player sees it, a little more to the left or right each time, so that a player who watches over it sees them
  // coming. On the way with the character they come from ahead.
  come(t, s) {
    const n = ++this.serial, to = this.host.where(t.kind === 'escort' ? 'character' : t.target) || { x: 0, z: 0 }, p = s.player, ahead = t.kind === 'escort' ? Math.atan2(t.goal.z - to.z, t.goal.x - to.x) : Math.atan2(to.z - p.z, to.x - p.x); let x = to.x, z = to.z, best = -1;
    for (let k = 0; k < SIDES.length && best < 1.5; k++) { const a = ahead + SIDES[(n - 1 + k) % SIDES.length], u = Math.max(s.x0 - 0.3, Math.min(s.x1 + 0.3, to.x + Math.cos(a) * 2.1)), v = Math.max(s.z0 - 0.3, Math.min(s.z1 + 0.3, to.z + Math.sin(a) * 2.1)), d = far(u, v, to.x, to.z); if (d > best) { best = d; x = u; z = v; } }
    const f = { id: 'foe_' + n, x, y: HOVER + 0.35, z, ax: 0, az: 0, state: 'come', until: 0 }; this.foes.push(f); this.host.fx('foe', f);
  }
  // The character walks after the player while the player is near and leads on. Returns true when it is there.
  lead(t, s, now, dt) {
    const c = this.host.where('character'); if (!c) return false; if (far(c.x, c.z, t.goal.x, t.goal.z) <= 0.55) { this.end('held', now); return true; } if (now < this.scared) return false;
    const p = s.player, d = far(c.x, c.z, p.x, p.z); const waits = d > LEASH; if (waits !== this.waits) { this.waits = waits; if (waits) this.host.fx('wait', null); } if (waits) { this.path = null; return false; }
    // Close to the goal it goes there by itself; otherwise it keeps a step behind the player.
    const home = far(p.x, p.z, t.goal.x, t.goal.z) < 1.2, to = home ? t.goal : p, stop = home ? 0.3 : CLOSE; if (!home && d <= stop) { this.path = null; return false; }
    if (!this.path || now >= this.path.again) { const pts = route(c, to, stop, { ...s, people: home ? [] : [{ x: p.x, z: p.z, r: 0.45 }] }); this.path = { pts: pts || [], again: now + 0.5 }; }
    let left = (t.pace ?? 0.75) * dt, x = c.x, z = c.z; const pts = this.path.pts; while (pts.length && left > 0) { const q = pts[0], k = far(x, z, q.x, q.z); if (k <= left) { x = q.x; z = q.z; left -= k; pts.shift(); } else { x += (q.x - x) * left / k; z += (q.z - z) * left / k; left = 0; } } this.host.move(x, z); return false;
  }
}
