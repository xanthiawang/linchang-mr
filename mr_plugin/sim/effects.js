// What powers and made worlds look and sound like in the simulator: shots, rays, bursts, glows, weather, a new floor, a window in the wall, name labels.
// Only pictures and sounds. What happens is decided in powers.js and story.js.
import * as THREE from 'three';
const V = p => new THREE.Vector3(p.x, p.y, p.z);
const glow = (() => { const c = document.createElement('canvas'); c.width = c.height = 64; const g = c.getContext('2d'), r = g.createRadialGradient(32, 32, 0, 32, 32, 32); r.addColorStop(0, 'rgba(255,255,255,1)'); r.addColorStop(.35, 'rgba(255,255,255,.55)'); r.addColorStop(1, 'rgba(255,255,255,0)'); g.fillStyle = r; g.fillRect(0, 0, 64, 64); return new THREE.CanvasTexture(c); })();

// How each kind of weather moves: number, size, colour, speed [down, sideways], drift, whether it glows.
const WEATHER = { snow: [320, .035, '#ffffff', .35, .15, 1, false], rain: [420, .02, '#a9c9ff', 4.5, 0, 0, false], embers: [140, .035, '#ff9a4a', -.35, .2, 1, true], fireflies: [70, .06, '#e9ff8a', 0, .25, 3, true], bubbles: [90, .06, '#bfe9ff', -.3, .1, 1.5, false],
  stars: [160, .045, '#fff3b0', -.05, .05, 2, true], leaves: [90, .06, '#d99a4a', .4, .45, 2, false], dust: [180, .018, '#fff2d8', .02, .08, 1, true] };
const FLOOR = { grass: ['#5f9a4a', '#4c833a', '#7bb560'], sand: ['#e2c58d', '#d4b273', '#efd9a8'], water: ['#3f8fc4', '#2f78ab', '#7cc0e6'], stone: ['#8d8f96', '#75777f', '#a3a5ab'], snow: ['#eef4fb', '#dce7f2', '#ffffff'], wood: ['#9a6b43', '#7f5634', '#b5835a'], lava: ['#5a1d12', '#ff7a2a', '#ffb347'] };

export class Effects {
  constructor(scene, camera, lights) { this.scene = scene; this.camera = camera; this.lights = lights; this.home = { back: scene.background.clone(), sky: lights.sky.color.clone(), sun: lights.sun.color.clone() }; this.live = []; this.shots = new Map(); this.glows = new Map(); this.weather = null; this.floor = null; this.window = null; this.tint = null; this.audio = null; this.quiet = false; }
  add(o, life, step) { this.scene.add(o); this.live.push({ o, life, age: 0, step }); return o; }
  sprite(color, size, opacity = 1) { const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: glow, color, transparent: true, opacity, depthWrite: false, blending: THREE.AdditiveBlending })); s.scale.setScalar(size); return s; }
  sparks(at, color, n = 14, speed = 1.6) {
    for (let i = 0; i < n; i++) { const a = i / n * Math.PI * 2, u = Math.random() * 2 - .6, v = new THREE.Vector3(Math.cos(a), u, Math.sin(a)).multiplyScalar(speed * (.5 + Math.random() * .7)), s = this.sprite(color, .07); s.position.copy(at); this.add(s, .5 + Math.random() * .3, (e, k, dt) => { v.y -= 3 * dt; e.o.position.addScaledVector(v, dt); e.o.material.opacity = 1 - k; }); }
  }
  // ---------- powers ----------
  run(kind, d) {
    if (kind === 'shot') { const s = this.sprite(d.color, .16); s.position.copy(V(d)); s.add(this.sprite('#ffffff', .5)); this.scene.add(s); this.shots.set(d.shot, { s, v: new THREE.Vector3(d.dx, d.dy, d.dz).multiplyScalar(d.speed), color: d.color, trail: 0 }); this.sound('shot'); }
    else if (kind === 'end') { const q = this.shots.get(d.shot); if (q) { this.scene.remove(q.s); this.shots.delete(d.shot); } }
    else if (kind === 'beam') { const a = V(d), b = V(d.to), n = a.distanceTo(b); for (const [r, c, o] of [[.012, '#ffffff', .95], [.035, d.color, .45]]) { const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, n, 10, 1, true), new THREE.MeshBasicMaterial({ color: c, transparent: true, opacity: o, depthWrite: false, blending: THREE.AdditiveBlending })); m.position.copy(a).lerp(b, .5); m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.clone().sub(a).normalize()); this.add(m, .35, (e, k) => { e.o.material.opacity = o * (1 - k); }); } this.sound('beam'); }
    else if (kind === 'burst') { const m = new THREE.Mesh(new THREE.SphereGeometry(1, 28, 18), new THREE.MeshBasicMaterial({ color: d.color, transparent: true, opacity: d.quiet ? .1 : .3, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending })); m.position.copy(V(d)); const top = d.quiet ? .1 : .3; this.add(m, d.quiet ? .5 : .55, (e, k) => { e.o.scale.setScalar(.05 + d.radius * Math.sqrt(k)); e.o.material.opacity = top * (1 - k); }); if (!d.quiet) { this.sparks(V(d), d.color, 22, 2.4); this.sound('burst'); } }
    else if (kind === 'hit') { this.sparks(V(d), d.color); this.sound('hit'); } else if (kind === 'fizzle') this.sparks(V(d), d.color, 5, .6);
    else if (kind === 'light') { let g = this.glows.get(d.id); if (!g) { g = { l: new THREE.PointLight(d.color, 5, (d.range || 3) * 2.2, 1.4), s: this.sprite(d.color, .5, .7), until: 0 }; this.scene.add(g.l, g.s); this.glows.set(d.id, g); } g.until = this.now + (d.seconds || 1.6); }
    else if (kind === 'empty') this.sound('empty');
  }
  // ---------- the look of a made world ----------
  look(l) {
    if (!l) { this.scene.background.copy(this.home.back); this.lights.sky.color.copy(this.home.sky); this.lights.sun.color.copy(this.home.sun); this.setWeather('none'); this.setFloor('none'); this.setWindow(null); this.tint = null; return; }
    this.scene.background.set(l.sky).lerp(new THREE.Color('#1b1d23'), .55); this.base = new THREE.Color(l.light).lerp(new THREE.Color('#ffffff'), .35); this.lights.sky.color.copy(this.base); this.lights.sun.color.copy(this.base); this.setWeather(l.particles); this.setFloor(l.floor); this.setWindow(null, l.sky, l.light); this.weatherBase = l.particles;
  }
  // The story changes the light, and for a moment the air.
  mood(color, particles) { this.tint = new THREE.Color(color); if (particles) { this.setWeather(particles); clearTimeout(this.back); this.back = setTimeout(() => this.setWeather(this.weatherBase || 'none'), 9000); } }
  setWeather(kind) {
    if (this.weather) { this.scene.remove(this.weather.p); this.weather = null; } const w = WEATHER[kind]; if (!w) return; const [n, size, color, down, side, drift, lit] = w, pos = new Float32Array(n * 3), seed = new Float32Array(n);
    for (let i = 0; i < n; i++) { pos[i * 3] = Math.random() * 4 - 2; pos[i * 3 + 1] = Math.random() * 2.6; pos[i * 3 + 2] = Math.random() * 4.6 - 1.95; seed[i] = Math.random() * 6.28; }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); const p = new THREE.Points(g, new THREE.PointsMaterial({ map: glow, color, size, transparent: true, depthWrite: false, opacity: .9, blending: lit ? THREE.AdditiveBlending : THREE.NormalBlending })); this.scene.add(p); this.weather = { p, pos, seed, down, side, drift, n };
  }
  setFloor(kind) {
    if (this.floor) { this.scene.remove(this.floor); this.floor = null; } const c = FLOOR[kind]; if (!c) return; const cv = document.createElement('canvas'); cv.width = cv.height = 512; const g = cv.getContext('2d'); g.fillStyle = c[0]; g.fillRect(0, 0, 512, 512);
    if (kind === 'wood') for (let y = 0; y < 512; y += 64) { g.fillStyle = y / 64 % 2 ? c[1] : c[0]; g.fillRect(0, y, 512, 62); g.fillStyle = 'rgba(0,0,0,.25)'; g.fillRect(0, y + 62, 512, 2); g.fillRect((y * 5) % 512, y, 2, 62); }
    else if (kind === 'stone') for (let y = 0; y < 512; y += 86) for (let x = -60; x < 512; x += 120) { g.fillStyle = Math.random() < .5 ? c[1] : c[2]; g.beginPath(); g.roundRect(x + (y / 86 % 2) * 60, y, 114, 80, 14); g.fill(); }
    else for (let i = 0; i < 900; i++) { g.globalAlpha = .35; g.fillStyle = c[1 + i % 2]; const x = Math.random() * 512, y = Math.random() * 512; g.beginPath(); if (kind === 'grass') { g.moveTo(x, y); g.lineTo(x + 3, y - 14); g.lineTo(x + 6, y); } else g.ellipse(x, y, 4 + Math.random() * 22, 2 + Math.random() * 5, kind === 'lava' ? Math.random() * 3 : 0, 0, 6.3); g.fill(); }
    const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; const m = new THREE.Mesh(new THREE.PlaneGeometry(4, 4), new THREE.MeshStandardMaterial({ map: t, roughness: kind === 'water' ? .25 : .95, transparent: kind === 'water', opacity: kind === 'water' ? .85 : 1, emissive: kind === 'lava' ? '#ff5a1a' : '#000000', emissiveIntensity: .35 })); m.rotation.x = -Math.PI / 2; m.position.y = .004; m.userData.kind = kind; this.scene.add(m); this.floor = m;
  }
  // A big window in the wall behind the table. Until its picture is drawn it shows the colours of the sky.
  setWindow(texture, sky, light) {
    if (!texture && !sky) { if (this.window) { this.scene.remove(this.window); this.window = null; } return; } if (!texture) { const c = document.createElement('canvas'); c.width = 16; c.height = 128; const g = c.getContext('2d'), r = g.createLinearGradient(0, 0, 0, 128); r.addColorStop(0, sky); r.addColorStop(1, light); g.fillStyle = r; g.fillRect(0, 0, 16, 128); texture = new THREE.CanvasTexture(c); }
    texture.colorSpace = THREE.SRGBColorSpace; const W = 2.3, H = 1.3;
    if (!this.window) { const g = new THREE.Group(), frame = new THREE.MeshStandardMaterial({ color: '#f4f1ea', roughness: .6 }); const pane = new THREE.Mesh(new THREE.PlaneGeometry(W, H), new THREE.MeshBasicMaterial({ map: texture, toneMapped: false })); g.add(pane); g.userData.pane = pane; for (const [w, h, x, y] of [[W + .14, .07, 0, H / 2 + .035], [W + .14, .07, 0, -H / 2 - .035], [.07, H, -W / 2 - .035, 0], [.07, H, W / 2 + .035, 0], [.03, H, 0, 0]]) { const b = new THREE.Mesh(new THREE.BoxGeometry(w, h, .06), frame); b.position.set(x, y, .02); g.add(b); } g.position.set(.25, 1.72, -1.985); this.scene.add(g); this.window = g; }
    const im = texture.image, k = (im.width / im.height) / (W / H); texture.repeat.set(k > 1 ? 1 / k : 1, k > 1 ? 1 : k); texture.offset.set((1 - texture.repeat.x) / 2, (1 - texture.repeat.y) / 2); if (im.width < 32) { texture.repeat.set(1, 1); texture.offset.set(0, 0); }
    this.window.userData.pane.material.map = texture; this.window.userData.pane.material.needsUpdate = true;
  }
  label(text, big = false) {
    const c = document.createElement('canvas'), g = c.getContext('2d'), f = '500 40px "PingFang SC", Helvetica, sans-serif'; g.font = f; const w = Math.ceil(g.measureText(text).width) + 44; c.width = w; c.height = 64; g.font = f; g.fillStyle = 'rgba(255,255,255,.94)'; g.beginPath(); g.roundRect(2, 2, w - 4, 60, 30); g.fill(); g.lineWidth = 3; g.strokeStyle = '#111'; g.stroke(); g.fillStyle = '#111'; g.textBaseline = 'middle'; g.fillText(text, 22, 34);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, transparent: true, depthTest: false })); const h = big ? .1 : .075; s.scale.set(h * w / 64, h, 1); s.renderOrder = 8; return s;
  }
  sound(kind) {
    if (this.quiet) return; try { this.audio = this.audio || new AudioContext(); if (this.audio.state !== 'running') return; const a = this.audio, t = a.currentTime, o = a.createOscillator(), g = a.createGain(); const [type, from, to, len, vol] = { shot: ['triangle', 880, 220, .18, .08], beam: ['sawtooth', 1400, 500, .25, .04], burst: ['sine', 160, 40, .5, .2], hit: ['square', 520, 780, .12, .04], empty: ['sine', 200, 160, .1, .05], near: ['sine', 520, 720, .08, .05], open: ['triangle', 520, 1560, .5, .1], good: ['triangle', 660, 1320, .7, .1] }[kind] || ['sine', 440, 440, .1, .05];
      o.type = type; o.frequency.setValueAtTime(from, t); o.frequency.exponentialRampToValueAtTime(to, t + len); g.gain.setValueAtTime(vol, t); g.gain.exponentialRampToValueAtTime(.0001, t + len); o.connect(g).connect(a.destination); o.start(t); o.stop(t + len); } catch { /* no sound is no harm */ }
  }
  // where(id) gives the place of a prop that glows, or null when it is gone.
  tick(dt, now, where) {
    this.now = now; for (const e of [...this.live]) { e.age += dt; const k = Math.min(1, e.age / e.life); e.step(e, k, dt); if (k >= 1) { this.scene.remove(e.o); this.live.splice(this.live.indexOf(e), 1); } }
    for (const q of this.shots.values()) { q.s.position.addScaledVector(q.v, dt); q.trail += dt; if (q.trail > .02) { q.trail = 0; const s = this.sprite(q.color, .1, .6); s.position.copy(q.s.position); this.add(s, .25, (e, k) => { e.o.material.opacity = .6 * (1 - k); }); } }
    for (const [id, g] of this.glows) { const p = now < g.until && where(id); if (!p) { this.scene.remove(g.l, g.s); this.glows.delete(id); continue; } g.l.position.copy(p); g.s.position.copy(p); g.l.intensity = 5 + Math.sin(now * 13) * .5; }
    if (this.weather) { const w = this.weather, a = w.pos; for (let i = 0; i < w.n; i++) { const s = w.seed[i]; a[i * 3 + 1] -= w.down * dt * (.7 + (s % 1) * .6); a[i * 3] += Math.sin(now * w.drift + s) * w.side * dt; a[i * 3 + 2] += Math.cos(now * w.drift * .8 + s) * w.side * dt; if (w.down === 0) a[i * 3 + 1] += Math.sin(now * 1.3 + s * 2) * .12 * dt; if (a[i * 3 + 1] < 0) a[i * 3 + 1] += 2.6; if (a[i * 3 + 1] > 2.6) a[i * 3 + 1] -= 2.6; } w.p.geometry.attributes.position.needsUpdate = true; }
    if (this.floor && ['water', 'lava'].includes(this.floor.userData.kind)) this.floor.material.map.offset.set(Math.sin(now * .15) * .06, now * .012);
    if (this.tint) for (const l of [this.lights.sky, this.lights.sun]) l.color.lerp(this.tint, Math.min(1, dt * 1.5));
  }
}
