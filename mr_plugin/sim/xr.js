// The room in a headset whose browser knows WebXR, such as the one of the PICO 4 Ultra. The player sees the real room, the things of the game stand in it, and the
// headset's own hand tracking takes the place of the webcam. Nothing here decides what happens in the game: it gives the place of the head and 15 joints of each hand,
// which hands.js reads as before, and shows as pictures in the room what the flat page shows as text.
import * as THREE from 'three';

// The joints of hands.js by their names in WebXR.
const JOINTS = ['wrist', 'thumb-phalanx-proximal', 'thumb-tip', ...['index-finger', 'middle-finger', 'ring-finger', 'pinky-finger'].flatMap(f => [`${f}-phalanx-proximal`, `${f}-phalanx-intermediate`, `${f}-tip`])];
const V = (x, y, z) => new THREE.Vector3(x, y, z), FONT = '"PingFang SC","Noto Sans SC","Microsoft YaHei",sans-serif';

// A model hand in metres: the wrist at the origin, the fingers along y, the thumb of the right hand on the side of -x, the palm facing -z. For players who hold controllers,
// and for the pretend headset of the tests.
const BASE = [[-.024, .092], [0, .095], [.021, .09], [.04, .08]], FAN = [-.25, -.03, .1, .25];
const SHAPES = { open: ['out', 'out', 'out', 'out', 'side'], fist: ['curl', 'curl', 'curl', 'curl', 'across'], around: ['wrap', 'wrap', 'wrap', 'wrap', 'side'], trigger: ['out', 'wrap', 'wrap', 'wrap', 'side'], point: ['out', 'curl', 'curl', 'curl', 'across'], relaxed: ['half', 'half', 'half', 'half', 'near'] };
const THUMB = { side: [-.09, .05, .005], across: [0, .062, .048], near: [-.045, .085, .02] };
export function handShape(name, side = 'right') {
  const f = SHAPES[name], out = [[0, 0, 0], [-.03, .035, .005], THUMB[f[4]]];
  BASE.forEach(([x, y], i) => { const a = name === 'fist' ? 0 : FAN[i], s = f[i]; out.push([x, y, 0], ...(s === 'out' ? [[x + .04 * a, y + .04, 0], [x + .085 * a, y + .085, 0]] : s === 'curl' ? [[x, y + .018, .036], [x, y - .028, .034]] : s === 'wrap' ? [[x + .02 * a, y + .03, .024], [x, y + .005, .062]] : [[x, y + .032, .024], [x, y + .03, .062]])); });
  return out.map(([x, y, z]) => [side === 'left' ? -x : x, y, -z]);
}

export async function headsetHere() {
  const ua = navigator.userAgent; if (/Android.*Mobile/.test(ua) && !/pico|oculus|quest/i.test(ua)) return false;                 // a telephone can show things in its camera picture, but sees no hands
  // 'immersive-ar' shows the real room. An older headset may only know 'immersive-vr': then the pretend room is there instead.
  try { if (!navigator.xr) return false; if (await navigator.xr.isSessionSupported('immersive-ar')) return 'immersive-ar'; return /pico|oculus|quest/i.test(ua) && await navigator.xr.isSessionSupported('immersive-vr') ? 'immersive-vr' : false; } catch { return false; }
}

// ---------- text in the room ----------
function lines(g, text, width) { const out = []; let l = ''; for (const ch of text) { if (g.measureText(l + ch).width > width && l && !/[，。！？、：；」）]/.test(ch)) { out.push(l); l = ''; } l += ch; } if (l) out.push(l); return out; }
class Bubble {
  constructor(scene) { this.c = document.createElement('canvas'); this.c.width = 640; this.c.height = 320; this.t = new THREE.CanvasTexture(this.c); this.t.colorSpace = THREE.SRGBColorSpace; this.s = new THREE.Sprite(new THREE.SpriteMaterial({ map: this.t, transparent: true, depthTest: false })); this.s.renderOrder = 11; this.s.visible = false; this.text = null; scene.add(this.s); }
  show(text, at, eye) {
    this.s.visible = !!text; if (!text) { this.text = null; return; }
    if (text !== this.text) { this.text = text; const g = this.c.getContext('2d'); g.clearRect(0, 0, 640, 320); g.font = `500 38px ${FONT}`; const l = lines(g, text, 560).slice(0, 5), w = Math.max(...l.map(x => g.measureText(x).width)) + 60, h = l.length * 50 + 34, x = (640 - w) / 2, y = 320 - h; g.fillStyle = 'rgba(255,255,255,.95)'; g.beginPath(); g.roundRect(x, y, w, h - 2, 26); g.fill(); g.strokeStyle = '#111'; g.lineWidth = 3; g.stroke(); g.fillStyle = '#111'; g.textBaseline = 'middle'; l.forEach((v, i) => g.fillText(v, x + 30, y + 42 + i * 50)); this.t.needsUpdate = true; }
    // As large to the eye wherever the speaker stands.
    const k = Math.max(.5, Math.min(3, at.distanceTo(eye))) * .36; this.s.scale.set(k, k / 2, 1); this.s.position.copy(at); this.s.position.y += k / 4;
  }
}

// ---------- a board at the left hand with things to say, touched with a fingertip. For browsers that cannot hear, and for whoever does not know what to say. ----------
const W = .42, H = .33, PX = 2200;
export class Board {
  constructor(scene, choose) {
    this.choose = choose; this.c = document.createElement('canvas'); this.c.width = W * PX; this.c.height = H * PX; this.t = new THREE.CanvasTexture(this.c); this.t.colorSpace = THREE.SRGBColorSpace; this.t.anisotropy = 4;
    this.m = new THREE.Mesh(new THREE.PlaneGeometry(W, H), new THREE.MeshBasicMaterial({ map: this.t, transparent: true, side: THREE.DoubleSide, toneMapped: false })); this.m.renderOrder = 3; this.m.visible = false; scene.add(this.m); this.key = ''; this.at = null; this.before = {}; this.quiet = 0; this.under = -1; this.buttons = []; this.go = true;
  }
  // head: the line above the buttons. foot: a small line below. list: [what stands on the button, ...]
  fill(head, foot, list) {
    const key = [head, foot, this.under, ...list].join('|'); if (key === this.key) return; this.key = key; const g = this.c.getContext('2d'), w = this.c.width, h = this.c.height; g.clearRect(0, 0, w, h); g.fillStyle = 'rgba(255,255,255,.96)'; g.beginPath(); g.roundRect(4, 4, w - 8, h - 8, 44); g.fill(); g.strokeStyle = '#111'; g.lineWidth = 4; g.stroke();
    g.fillStyle = '#111'; g.textBaseline = 'middle'; g.textAlign = 'left'; g.font = `500 34px ${FONT}`; lines(g, head, w - 90).slice(0, 2).forEach((l, i) => g.fillText(l, 44, 52 + i * 44)); g.font = `400 26px ${FONT}`; g.fillStyle = '#666'; g.fillText(foot, 44, h - 36);
    const top = 124, rows = Math.ceil(list.length / 2), high = (h - top - 72) / Math.max(rows, 1), wide = (w - 88 - 20) / 2; this.buttons = list.map((text, i) => ({ text, x: 44 + (i % 2) * (wide + 20), y: top + (i >> 1) * high, w: wide, h: high - 16 }));
    this.buttons.forEach((b, i) => { g.beginPath(); g.roundRect(b.x, b.y, b.w, b.h, b.h / 2); g.fillStyle = i === this.under ? '#FDDE03' : '#fff'; g.fill(); g.strokeStyle = '#111'; g.lineWidth = 3; g.stroke(); g.fillStyle = '#111'; g.textAlign = 'center'; let size = 32; do g.font = `500 ${size}px ${FONT}`; while (g.measureText(b.text).width > b.w - 36 && --size > 18); g.fillText(b.text, b.x + b.w / 2, b.y + b.h / 2); }); this.t.needsUpdate = true;
  }
  // Low, like a tray before the chest, so that it hides nothing of the room. It stays where it is while the player looks at it, and comes along when the player has walked or turned away.
  follow(eye, yaw, dt) {
    const f = V(-Math.sin(yaw), 0, -Math.cos(yaw)), r = V(-f.z, 0, f.x), to = eye.clone().addScaledVector(f, .34).addScaledVector(r, -.4).setY(eye.y - .42); if (!this.at) this.at = to.clone(); const far = this.at.distanceTo(to); if (far > .45) this.go = true; else if (far < .04) this.go = false; if (this.go) this.at.lerp(to, Math.min(1, dt * 4));
    this.m.position.copy(this.at); this.m.lookAt(eye);
  }
  spot(x, y) { return this.m.localToWorld(V((x / this.c.width - .5) * W, (.5 - y / this.c.height) * H, 0)); }
  // tips: { left, right }, the ends of the index fingers or null. A button counts when the finger comes through it from the front.
  touch(tips, now) {
    this.m.updateMatrixWorld(); let under = -1;
    for (const side of ['left', 'right']) {
      const p = tips[side] && this.m.worldToLocal(tips[side].clone()), was = this.before[side]; this.before[side] = p ? p.z : null; if (!p || Math.abs(p.x) > W / 2 || Math.abs(p.y) > H / 2 || p.z > .09 || p.z < -.05) continue;
      const x = (p.x / W + .5) * this.c.width, y = (.5 - p.y / H) * this.c.height, i = this.buttons.findIndex(b => x > b.x && x < b.x + b.w && y > b.y && y < b.y + b.h); if (i < 0) continue; under = i;
      if (p.z < .008 && was !== null && was !== undefined && was >= .008 && now > this.quiet) { this.quiet = now + .9; this.choose(this.buttons[i].text); }
    }
    this.under = under;
  }
}

export class Headset {
  // hide: what the real room takes the place of. z: how far from the middle of the game's room the player begins.
  constructor({ renderer, scene, hide, z, choose, left }) { Object.assign(this, { renderer, hide, z, left }); this.on = false; this.space = null; this.was = {}; this.board = new Board(scene, choose); this.says = { character: new Bubble(scene), companion: new Bubble(scene) }; }
  async enter() {
    if (this.on) return; const xr = this.renderer.xr, mode = await headsetHere() || 'immersive-ar', s = await navigator.xr.requestSession(mode, { requiredFeatures: ['local-floor'], optionalFeatures: ['hand-tracking'] });
    xr.enabled = true; xr.setReferenceSpaceType('local-floor'); await xr.setSession(s); this.base = xr.getReferenceSpace(); this.space = null; this.on = true; for (const m of this.hide) m.visible = mode !== 'immersive-ar'; this.seen = { mode, blend: s.environmentBlendMode, features: [...(s.enabledFeatures || [])], from: performance.now(), frames: 0, hands: 0, parts: 0, controllers: 0, kinds: new Set() }; this.board.m.visible = true; this.board.at = null;
    s.addEventListener('end', () => { this.on = false; xr.setReferenceSpace(null); xr.enabled = false; for (const m of this.hide) m.visible = true; this.board.m.visible = false; for (const b of Object.values(this.says)) b.show(''); this.left(this.report()); });
  }
  leave() { const s = this.renderer.xr.getSession(); if (s) s.end(); }
  recentre() { this.space = null; this.board.at = null; }
  // up: how much higher the player is in the game than in the real room, in metres.
  raise(up) { if (!this.space || Math.abs(up - this.up) < .004) return; this.up = up; this.space = this.home.getOffsetReferenceSpace(new XRRigidTransform({ x: 0, y: -up, z: 0 })); this.renderer.xr.setReferenceSpace(this.space); }
  // The place of the head in the game's room. Where the player stands and looks when it begins is the front.
  head(frame) {
    if (!this.space) {
      const v = frame.getViewerPose(this.base); if (!v) return null; const p = v.transform.position, q = v.transform.orientation, a = new THREE.Euler().setFromQuaternion(new THREE.Quaternion(q.x, q.y, q.z, q.w), 'YXZ').y, back = V(0, 0, this.z).applyAxisAngle(V(0, 1, 0), a);
      this.space = this.base.getOffsetReferenceSpace(new XRRigidTransform({ x: p.x - back.x, y: 0, z: p.z - back.z }, { x: 0, y: Math.sin(a / 2), z: 0, w: Math.cos(a / 2) })); this.home = this.space; this.up = 0; this.renderer.xr.setReferenceSpace(this.space);
    }
    const v = frame.getViewerPose(this.space); if (!v) return null; const { position: p, orientation: q } = v.transform, turn = new THREE.Quaternion(q.x, q.y, q.z, q.w), e = new THREE.Euler().setFromQuaternion(turn, 'YXZ'); return { eye: V(p.x, p.y, p.z), turn, yaw: e.y, pitch: e.x };
  }
  hands(frame, now) {
    const out = { left: null, right: null }, n = this.seen; this.controllers = false; n.frames++;
    for (const src of frame.session.inputSources) {
      const side = src.handedness; if (!(side in out)) continue;
      if (src.hand) { const j = JOINTS.map(n => { const s = src.hand.get(n), p = s && frame.getJointPose(s, this.space); return p && [p.transform.position.x, p.transform.position.y, p.transform.position.z]; }); if (j.every(Boolean)) out[side] = j; else if (j.some(Boolean)) n.parts++; }
      else if (src.gamepad && (src.gripSpace || src.targetRaySpace)) { this.controllers = true; out[side] = this.controller(src, side, frame, now); }
      n.kinds.add(`${side} ${src.hand ? 'hand' : 'controller'} ${(src.profiles || [])[0] || ''}`);
    }
    if (out.left || out.right) { if (this.controllers) n.controllers++; else n.hands++; } return out;
  }
  // For the first tries on a real device: what it gave us. Shown on the page after leaving, sent nowhere.
  report() {
    const n = this.seen, s = (performance.now() - n.from) / 1000, part = k => n.frames ? Math.round(k / n.frames * 100) + '%' : '0%';
    return [`模式 ${n.mode}，叠加方式 ${n.blend || '没有说'}`, `开了的功能 ${n.features.join('、') || '没有说'}`, `玩了 ${Math.round(s)} 秒，每秒 ${Math.round(n.frames / Math.max(s, .1))} 帧`, `看到手的时间 ${part(n.hands)}，关节不全 ${n.parts} 次，手柄 ${part(n.controllers)}`, `输入 ${[...n.kinds].join('，') || '一个都没有'}`, navigator.userAgent];
  }
  // A controller moves a model hand: the side button closes it, the trigger pulls the index finger.
  controller(src, side, frame, now) {
    const at = frame.getPose(src.gripSpace || src.targetRaySpace, this.space), ray = frame.getPose(src.targetRaySpace, this.space); if (!at || !ray) return null; const b = src.gamepad.buttons, down = k => !!(b[k] && (b[k].pressed || b[k].value > .5)), w = this.was[side] = this.was[side] || { shape: handShape('open', side), since: 0 };
    if (down(1) || down(0)) w.since = w.since || now; else w.since = 0; const goal = handShape(!w.since ? 'open' : down(1) && now - w.since > .4 && !down(0) ? 'trigger' : 'around', side); w.shape = w.shape.map((p, i) => p.map((v, k) => v + (goal[i][k] - v) * .35));
    const q = new THREE.Quaternion(...['x', 'y', 'z', 'w'].map(k => ray.transform.orientation[k])), up = side === 'right' ? -1 : 1, m = new THREE.Matrix4().makeBasis(V(0, up, 0), V(0, 0, -1), V(-up, 0, 0)), o = at.transform.position; return w.shape.map(p => V(...p).applyMatrix4(m).add(V(0, 0, .06)).applyQuaternion(q).add(V(o.x, o.y, o.z)).toArray());
  }
}
