// The simulator's room without a picture: the same furniture, cubes and free places, for running the companion fast and without a browser.
export const SURFACES = [{ id: 'floor_1', label: 'floor', x: 0, y: 0, z: 0.6, w: 2.4, d: 1.2 }, { id: 'wall_1', label: 'wall', x: 0, y: 1.55, z: -2, w: 3, d: 0 }, { id: 'table_1', label: 'table', x: 0.6, y: 0.75, z: -0.9, w: 1.0, d: 0.4 }, { id: 'sofa_1', label: 'sofa', x: -1.1, y: 0.4, z: -1.45, w: 1.3, d: 0.4 }];
export const SOLIDS = [{ x: 0.6, z: -0.9, w: 1.2, d: 0.6 }, { x: -1.1, z: -1.55, w: 1.6, d: 0.85 }];
const far = (ax, az, bx, bz) => Math.sqrt((ax - bx) * (ax - bx) + (az - bz) * (az - bz));
export class World {
  constructor() {
    this.player = { x: 0, z: 2.2 }; this.pointed = null; this.collected = []; this.touched = []; this.log = []; this.said = []; this.asks = []; this.score = 0; this.agent = null; this.things = [];
    this.add('cube_1', '红色方块', 'object', 0.45, 0.82, -0.8, 'surface:table_1'); this.add('cube_2', '蓝色方块', 'object', 0.85, 0.82, -0.95, 'surface:table_1'); this.add('cube_3', '黄色方块', 'object', -0.35, 0.07, 0.2, 'surface:floor_1');
  }
  add(id, name, kind, x, y, z, on, half = 0.07) { this.things.push({ id, name, kind, x, y, z, half, held: '', on, frozen: false, reached: false }); }
  get(id) { return this.things.find(t => t.id === id); }
  scene() { return { player: this.player, things: this.things, solids: SOLIDS, x0: -1.8, x1: 1.8, z0: -1.8, z1: 2.8 }; }
  spot(at, id) {
    const t = id ? this.get(id) : null, half = t ? t.half : 0;
    if (at.startsWith('on:')) { const u = this.get(at.slice(3)); return u ? { x: u.x, y: u.y + u.half + half, z: u.z } : null; }
    if (at === 'here') return this.pointed ? { x: this.pointed.x, y: this.pointed.y + half, z: this.pointed.z } : null;
    const free = (x, z, y) => !this.things.some(o => o.id !== id && !o.held && Math.abs(o.y - y) < 0.3 && far(o.x, o.z, x, z) < 0.2);
    if (at === 'floor') {
      for (let k = 0; k < 8; k++) { const x = this.agent.x + 0.35 * Math.cos(k * Math.PI / 4), z = this.agent.z + 0.35 * Math.sin(k * Math.PI / 4); if (Math.abs(x) < 1.8 && z > -1.8 && z < 2.8 && !SOLIDS.some(s => Math.abs(x - s.x) < s.w / 2 + 0.05 && Math.abs(z - s.z) < s.d / 2 + 0.05) && free(x, z, half)) return { x, y: half, z }; }
      return { x: this.agent.x, y: half, z: this.agent.z };
    }
    const s = SURFACES.find(q => q.id === at.slice(8)); if (!s || s.label === 'wall') return null; if (!id) return { x: s.x, y: s.y, z: s.z }; let best = null, cost = Infinity;
    for (let a = -5; a <= 5; a++) for (let b = -2; b <= 2; b++) { const x = s.x + a * 0.21, z = s.z + b * 0.2; if (Math.abs(x - s.x) > s.w / 2 || Math.abs(z - s.z) > s.d / 2 + 1e-6 || !free(x, z, s.y + half)) continue; const k = Math.abs(a) + Math.abs(b) * 1.5; if (k < cost) { cost = k; best = { x, y: s.y + half, z }; } }
    return best;
  }
  take(id) { const t = this.get(id); if (!t || t.held) return false; t.held = 'me'; t.on = ''; return true; }
  carry(id, x, y, z) { const t = this.get(id); if (t) { t.x = x; t.y = y; t.z = z; } }
  put(id, x, y, z, at) { const t = this.get(id); t.held = ''; t.x = x; t.y = y; t.z = z; t.on = at === 'floor' || at === 'here' ? 'surface:floor_1' : at; }
  collect(id) { const t = this.get(id); this.things.splice(this.things.indexOf(t), 1); this.collected.push(id); this.score++; if (this.onCollect) this.onCollect(t); }
  touch(id) { this.touched.push(id); }
  playerTakes(id, now) { const t = this.get(id); const mine = t.held === 'me'; t.held = 'player'; t.on = 'player'; if (mine) this.agent.taken(id, now); }
  think(request) { this.asks.push(request); if (this.onThink) this.onThink(request); }
  say(text) { this.said.push(text); this.log.push('says ' + text); }
}
World.prototype.write = function (what) { this.log.push(what); };
// The companion's host is the world itself, with log() as a method.
export const hostOf = w => ({ scene: () => w.scene(), spot: (a, i) => w.spot(a, i), take: i => w.take(i), carry: (...a) => w.carry(...a), put: (...a) => w.put(...a), collect: i => w.collect(i), touch: i => w.touch(i), think: r => w.think(r), say: t => w.say(t), log: t => w.write(t) });
export const insideFurniture = a => SOLIDS.some(s => Math.abs(a.x - s.x) < s.w / 2 + 0.1 && Math.abs(a.z - s.z) < s.d / 2 + 0.1);
