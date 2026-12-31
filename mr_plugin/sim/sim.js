// A browser stand-in for the headset. The mouse is the controller ray, the room below stands in for the
// surfaces a PICO headset reports, and the requests are the ones the Unity SDK sends.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RuleEngine } from '/sim/rules.js';
import { StoryEngine } from '/sim/story.js';
import { HandReader, pose as poseOf } from '/sim/hands.js';
import { Companion } from '/sim/companion.js';
import { playtest, playWorld } from '/sim/playtest.js';
import { Powers } from '/sim/powers.js';
import { Effects } from '/sim/effects.js';
import { Quest } from '/sim/quest.js';
import { loadShapes, buildShape } from '/sim/shapes.js';
import { Voice } from '/sim/voice.js';
import { Guide } from '/sim/guide.js';
import { Ear } from '/sim/ear.js';
import { Headset, headsetHere, handShape } from '/sim/xr.js';

const $ = id => document.getElementById(id);
const canvas = $('view');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
const scene = new THREE.Scene(); scene.background = new THREE.Color('#1b1d23');
const camera = new THREE.PerspectiveCamera(62, 1, 0.05, 50);
const EYE = new THREE.Vector3(0, 1.6, 2.4); let yaw = 0, pitch = -0.22, jumpY = 0;
const hemi = new THREE.HemisphereLight('#ffffff', '#3a3a44', 1.5); scene.add(hemi);
const sun = new THREE.DirectionalLight('#ffffff', 1.6); sun.position.set(2, 4, 3); scene.add(sun); const fx = new Effects(scene, camera, { sky: hemi, sun });

// ---------- the room: what Scene Capture would report ----------
const SIZE = 0.3;                       // props are sized for a room, about 30 cm
const surfaces = []; const pickable = [];
function box(w, h, d, color, x, y, z) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), new THREE.MeshStandardMaterial({ color, roughness: 0.9 }));
  m.position.set(x, y, z); scene.add(m); return m;
}
function surface(id, label, mesh, center, normal, width, depth, along) {
  const s = { id, label, mesh, center: new THREE.Vector3(...center), normal: new THREE.Vector3(...normal), width, depth, along: new THREE.Vector3(...along) };
  mesh.userData.surface = s; surfaces.push(s); pickable.push(mesh); return s;
}
surface('floor_1', 'floor', box(4, 0.1, 4, '#6f6a64', 0, -0.05, 0), [0, 0, 0.6], [0, 1, 0], 2.4, 1.2, [1, 0, 0]);
surface('wall_1', 'wall', box(4, 2.6, 0.1, '#c9c4bb', 0, 1.3, -2.05), [0, 1.55, -2], [0, 0, 1], 3, 1, [1, 0, 0]);
surface('wall_2', 'wall', box(0.1, 2.6, 4, '#bdb8ae', -2.05, 1.3, 0), [-2, 1.55, 0], [1, 0, 0], 3, 1, [0, 0, 1]);
surface('table_1', 'table', box(1.2, 0.06, 0.6, '#a9825a', 0.6, 0.72, -0.9), [0.6, 0.75, -0.9], [0, 1, 0], 1.0, 0.4, [1, 0, 0]);
for (const [x, z] of [[0.05, -1.15], [1.15, -1.15], [0.05, -0.65], [1.15, -0.65]]) box(0.05, 0.7, 0.05, '#7d6145', x, 0.35, z);
surface('sofa_1', 'sofa', box(1.6, 0.4, 0.7, '#7689a0', -1.1, 0.2, -1.5), [-1.1, 0.4, -1.45], [0, 1, 0], 1.3, 0.4, [1, 0, 0]);
box(1.6, 0.5, 0.15, '#64768c', -1.1, 0.6, -1.9);

// ---------- one game object the game opened for pointing ----------
const dummy = new THREE.Mesh(new THREE.CapsuleGeometry(0.16, 0.5, 6, 16), new THREE.MeshStandardMaterial({ color: '#e86878' }));
dummy.userData.target = { id: 'dummy_1', name: '训练假人' }; scene.add(dummy); pickable.push(dummy);
let frozenUntil = 0, grownUntil = 0, dummyT = 0;
// The gestures a rule can use as a trigger, as the Unity SDK lists them.
const GESTURES = [['gesture_clap', '拍手', 'The player claps both hands once.', '拍手', '拍一下手', '拍拍手', '鼓掌'],
  ['gesture_thumbs_up', '竖起大拇指', 'The player shows a thumbs up.', '竖起大拇指', '竖大拇指', '比大拇指', '点赞'],
  ['gesture_thumbs_down', '大拇指朝下', 'The player shows a thumbs down.', '大拇指朝下', '拇指朝下'],
  ['gesture_fist', '握拳', 'The player closes a hand into a fist.', '握拳', '握紧拳头', '握拳头'],
  ['gesture_palm', '张开手掌', 'The player shows an open hand with all fingers spread.', '张开手掌', '张开手', '伸出手掌'],
  ['gesture_victory', '比剪刀手', 'The player makes a V sign with two fingers.', '比剪刀手', '剪刀手', '比耶', '比个耶']].map(([id, name, description, ...words]) => ({ id, name, description, words }));
// ---------- cubes: the game's own objects, which the player can take in the hand ----------
const blocks = new Map();
for (const [id, name, color, x, y, z] of [['cube_1', '红色方块', '#e0524d', 0.45, 0.82, -0.8], ['cube_2', '蓝色方块', '#4d86e0', 0.85, 0.82, -0.95], ['cube_3', '黄色方块', '#e6b93c', -0.35, 0.07, 0.2]]) {
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.14, 0.14), new THREE.MeshStandardMaterial({ color, roughness: 0.6 })); mesh.position.set(x, y, z); mesh.userData.target = { id, name };
  scene.add(mesh); pickable.push(mesh); blocks.set(id, { id, name, object: mesh, half: 0.07, frozenUntil: 0, grownUntil: 0 });
}
// What this stand-in game opens. The first block is what the player can ask for directly. The second block is what
// standing rules may use: events that can trigger a rule, numbers a condition can read, and the objects an action can name.
const MANIFEST = { game: 'MR 模拟房间', allow_spawn: true, limits: { max_props_per_command: 10, max_commands: 4, max_effect_seconds: 60, max_rules: 8, max_props_alive: 30 },
  effects: [{ id: 'jump', name: '跳一下', description: 'Makes the player jump once. amount is how high, 3 is very high.', instant: true, words: ['跳一下', '跳起来', '跳'] },
            { id: 'float', name: '飘起来', description: 'Lifts the player into the air for seconds, like flying slowly. amount is how high in metres, 1 is usual.', words: ['飘起来', '飞起来'] }, { id: 'fast', name: '跑得更快', description: 'Multiplies the walking speed of the player by amount for seconds. 2 is twice as fast.', words: ['跑得更快', '跑得快', '加速'] },
            { id: 'size', name: '变大变小', description: 'Changes how tall the player is by amount for seconds. 2 is a giant, 0.4 is tiny.', words: ['变大=2', '变小=0.4', '变成巨人=2'] }],
  target_effects: [{ id: 'freeze', name: '冻住', description: 'Stops the game object from moving for seconds.', words: ['冻住', '定住', '冻起来', '停住'], story: 'guard_weak' },
                   { id: 'grow', name: '变大变小', description: 'Multiplies the size of the game object by amount for seconds. 2 is twice as big.', words: ['变大=2', '变小=0.5', '放大=2', '缩小=0.5'], story: 'guard_strong', story_low: 'guard_weak' },
                   { id: 'spin', name: '转圈', description: 'Makes it spin round and get dizzy for seconds.', words: ['转圈', '晕倒'], story: 'guard_weak' }, { id: 'sleep', name: '睡着', description: 'It falls asleep for seconds.', words: ['睡着', '睡觉'], story: 'guard_weak' },
                   { id: 'dance', name: '跳舞', description: 'It dances for seconds.', words: ['跳舞'], story: 'guard_weak' }, { id: 'scare', name: '吓跑', description: 'It runs away and stays away for seconds.', words: ['吓跑', '逃跑'], story: 'guard_weak' }],
  targets: [{ id: 'dummy_1', name: '训练假人', words: ['假人'] }, ...[...blocks.values()].map(b => ({ id: b.id, name: b.name, words: [b.name.replace('色', '')] }))],
  events: [{ id: 'collect', name: '捡到道具', description: 'The player picks up a prop.' },
           { id: 'spawn', name: '出现道具', description: 'A prop appears because the player asked for it.' },
           { id: 'timer', name: '时间到', description: 'Time passes.' },
           { id: 'touch_dummy', name: '碰到训练假人', description: 'The player touches the training dummy.', words: ['碰到假人', '碰假人', '碰一下假人', '摸到假人'] },
           { id: 'use_prop', name: '用了道具', description: 'The player uses the thing in the hand, for example fires a gun or blows a horn.', words: ['开火', '开枪', '发射', '用道具', '使用道具'] }, { id: 'hit_character', name: '打中角色', description: 'What the player used reaches the character.', words: ['打中角色', '打中假人', '打中他', '打中它', '击中假人'] },
           { id: 'take_cube', name: '拿起方块', description: 'The player takes a cube in the hand.', words: ['拿起方块', '抓起方块', '抓住方块', '拿起一个方块', '拿到方块'] }, ...GESTURES],
  states: [{ id: 'score', name: '分数', description: "The player's score. It goes up by one each time the player picks up a prop.", changes_on: 'collect', words: ['分数', '得分'], unit: '分' }] };
let score = 0;

// ---------- pointing ----------
const ray = new THREE.Raycaster(); const mouse = new THREE.Vector2(0, 0);
const reticle = new THREE.Mesh(new THREE.RingGeometry(0.025, 0.04, 24), new THREE.MeshBasicMaterial({ color: '#ffd166', side: THREE.DoubleSide, depthTest: false }));
reticle.renderOrder = 9; scene.add(reticle);
const beam = new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3()]), new THREE.LineBasicMaterial({ color: '#ffd166', transparent: true, opacity: 0.5 }));
scene.add(beam);
let hover = { kind: 'none' }, locked = null, lockedPlace = null, hit = null;
const describe = p => p.kind === 'none' ? '无' : `${p.name}（${{ prop: '道具', target: '游戏物体', surface: '表面' }[p.kind]}）`;
function pick() {
  ray.setFromCamera(mouse, camera);
  const mine = mouseHeld(), h = ray.intersectObjects(pickable, true).find(x => { if (!mine) return true; let q = x.object; while (q && q !== mine.t.object) q = q.parent; return !q; }); hit = h || null;
  if (!h) { reticle.visible = false; return { kind: 'none' }; }
  let o = h.object; while (o && !o.userData.prop && !o.userData.target && !o.userData.surface) o = o.parent;
  reticle.visible = true; reticle.position.copy(h.point);
  const n = h.face ? h.face.normal.clone().transformDirection(h.object.matrixWorld) : new THREE.Vector3(0, 1, 0);
  reticle.lookAt(h.point.clone().add(n)); reticle.position.addScaledVector(n, 0.005);
  const hand = new THREE.Vector3(0.25, -0.3, -0.4).applyMatrix4(camera.matrixWorld);
  beam.geometry.setFromPoints([hand, h.point]); const plain = !!web && !headset.on || byHand() && !['left', 'right'].some(k => seen[k] && poseOf(seen[k]) === 'point'); beam.visible = !plain; reticle.visible = !plain;
  if (!o) return { kind: 'none' };
  if (o.userData.prop) return { kind: 'prop', id: o.userData.prop.id, name: o.userData.prop.name, point: h.point.clone(), normal: n };
  if (o.userData.target) return { kind: 'target', ...o.userData.target, point: h.point.clone(), normal: n };
  return { kind: 'surface', id: o.userData.surface.id, name: o.userData.surface.label, point: h.point.clone(), normal: n };
}
canvas.addEventListener('pointermove', e => {
  if (e.buttons & 2) { yaw -= e.movementX * 0.004; pitch = Math.max(-1.2, Math.min(0.6, pitch - e.movementY * 0.004)); }
  mouse.set(e.clientX / innerWidth * 2 - 1, -(e.clientY / innerHeight) * 2 + 1);
});
canvas.addEventListener('contextmenu', e => e.preventDefault());
// A click locks what the ray is on: a prop or game object as the thing, a surface as the place. A click on nothing clears both.
canvas.addEventListener('click', () => { if (dragged) return; if (web && !camOn && !headset.on) clickThing(); else lockHover(); });
// On the web page a mouse or a finger on the screen turns the head when it is drawn over the picture.
let dragged = false, downAt = null; canvas.addEventListener('pointerdown', e => { dragged = false; downAt = [e.clientX, e.clientY]; mouse.set(e.clientX / innerWidth * 2 - 1, -(e.clientY / innerHeight) * 2 + 1); }); addEventListener('pointerup', () => { downAt = null; });
canvas.addEventListener('pointermove', e => { if (!web || !downAt || !(e.buttons & 1)) return; if (!dragged && Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 9) dragged = true; if (dragged) { yaw += e.movementX * .0045; pitch = Math.max(-1.1, Math.min(.5, pitch + e.movementY * .0035)); } });
function lockHover() {
  if (hover.kind === 'none') { locked = null; lockedPlace = null; }
  else if (hover.kind === 'surface') lockedPlace = hover;
  else locked = hover;
}
addEventListener('keydown', e => { if (e.key === 'Escape') { locked = null; lockedPlace = null; } });

// ---------- props ----------
const loader = new GLTFLoader(); const cache = new Map(); const props = new Map(); let propN = 0;
function loadModel(name) {
  if (!cache.has(name)) cache.set(name, new Promise((ok, no) => loader.load(`/sim/glb/${name}.glb`, g => { g.scene.traverse(o => { if (o.isMesh && 'metalness' in o.material) { o.material.metalness = 0; o.material.metalnessMap = null; o.material.roughness = Math.max(.6, o.material.roughness); } }); ok(g.scene); }, undefined, no)        // there is nothing here for metal to reflect, so it would look black
 ));
  return cache.get(name).then(s => s.clone(true));
}
function fit(obj, size) {
  const b = new THREE.Box3().setFromObject(obj); const d = b.getSize(new THREE.Vector3()); const c = b.getCenter(new THREE.Vector3());
  const k = size / Math.max(d.x, d.y, d.z, 1e-3);
  obj.scale.multiplyScalar(k); obj.position.sub(c.multiplyScalar(k)); obj.position.y += d.y * k / 2;   // base at the holder's origin
}
function setBody(prop, model, color, primitive) {
  const place = body => { if (!props.has(prop.id)) return; if (prop.body) prop.holder.remove(prop.body); prop.body = body; prop.holder.add(body); };
  if (!prop.body || !model) {
    const geo = { cube: new THREE.BoxGeometry(1, 1, 1), capsule: new THREE.CapsuleGeometry(0.35, 0.5), cylinder: new THREE.CylinderGeometry(0.5, 0.5, 1) }[primitive] || new THREE.SphereGeometry(0.5, 20, 14);
    const body = buildShape(prop.shape, color) || new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: color || '#ffcc33' })); fit(body, SIZE); place(body);
  }
  if (model) loadModel(model).then(m => {
    if (color) m.traverse(o => { if (o.isMesh) { o.material = o.material.clone(); o.material.color.set(color); } });
    fit(m, SIZE); place(m);
  }).catch(() => say('模型没有加载：' + model, 'err'));
}
// Puts a prop on its spot: standing on a level surface, or centred on the spot on a wall.
// A thing the library does not have is being made. The simple shape is replaced by a picture card as soon as there is one, then by the model.
const working = new Map();
function watch(prop, id) {
  if (!working.has(id)) {
    working.set(id, { props: [], card: null }); const w = working.get(id); const get = path => fetch('/v1/job/' + id + path, { headers: { 'X-Linchang-Token': token } });
    const look = async () => {
      let j; try { j = await (await get('')).json(); } catch { j = { state: 'unknown' }; }
      w.state = j;
      if (j.image && !w.card) { w.card = await new Promise(async ok => new THREE.TextureLoader().load(URL.createObjectURL(await (await get('/image')).blob()), ok, undefined, () => ok(null))); if (w.card) { w.card.colorSpace = THREE.SRGBColorSpace; for (const p of w.props) card(p, w.card); } }
      if (j.state === 'done') { for (const p of w.props) if (props.has(p.id)) { p.model = j.model; if (!p.story) p.name = j.model; p.color = ''; setBody(p, j.model, p.role === 'place' ? p.color : '', 'sphere'); } say(`「${esc(j.zh)}」做好了，用了 ${Math.round(j.seconds / 60 * 10) / 10} 分钟，已加入模型库`, 'say'); if (!world) botSay(`${j.zh}的样子做好了。`, false); working.delete(id); }
      else if (j.state === 'failed' || j.state === 'refused' || j.error) { say(`没有做出来：${esc(j.why || j.error || '')}。占位留在原处`, 'err'); working.delete(id); }
      else setTimeout(look, 2000);
    }; look();
  }
  const w = working.get(id); w.props.push(prop); if (w.card) card(prop, w.card);
}
function card(prop, texture) {
  if (!props.has(prop.id)) return; const k = texture.image.width / texture.image.height, h = k > 1 ? SIZE / k : SIZE;
  const m = new THREE.Mesh(new THREE.PlaneGeometry(h * k, h), new THREE.MeshBasicMaterial({ map: texture, transparent: true, side: THREE.DoubleSide, alphaTest: 0.05 }));
  m.position.y = h / 2; m.userData.card = true; if (prop.body) prop.holder.remove(prop.body); prop.body = m; prop.holder.add(m);
}
function settle(prop, spot, normal) {
  prop.spot = spot.clone(); prop.holder.position.copy(spot);
  if (normal && Math.abs(normal.y) < 0.5) { prop.holder.position.addScaledVector(normal, 0.02); prop.holder.position.y -= SIZE * prop.holder.scale.y / 2; }
}
function addProp(c, position, normal) {
  const id = 'p' + (++propN); const holder = new THREE.Group();
  holder.scale.setScalar(c.scale || 1);
  const prop = { id, name: c.model || c.name, holder, body: null, model: c.model, shape: c.shape || '', color: c.model ? '' : c.color, onCollect: c.on_collect && c.on_collect.effect ? c.on_collect : null };
  settle(prop, position, normal);
  holder.userData.prop = prop; props.set(id, prop); scene.add(holder); pickable.push(holder);
  setBody(prop, c.model, prop.color, c.primitive); if (c.job) watch(prop, c.job); return prop;
}
function removeProp(prop, even = false) { if (prop.tag) scene.remove(prop.tag); magic.forget(prop.id); held.delete(prop.id); falling.delete(prop.id); lifted.delete(prop.id); offers.delete(prop.id); explained.delete(prop.id); scene.remove(prop.holder); props.delete(prop.id); pickable.splice(pickable.indexOf(prop.holder), 1); if (locked && locked.id === prop.id) locked = null; }
function clearProps() { for (const prop of [...props.values()]) if (!prop.story) removeProp(prop); }        // the story keeps its things

// ---------- carrying out commands: the same rules as the Unity SDK ----------
// Where a row of n props goes: a named surface, the pointed place, or in front of the player.
// Each prop takes the free spot nearest to its place in the row, so new props do not land inside old ones.
function spots(c, where, n, self) {
  const gap = SIZE * 1.3 * Math.max(1, c.scale || 1); const out = []; const up = new THREE.Vector3(0, 1, 0);
  let center, along, normal, halfW = 1.5, halfD = 0;
  const s = c.at && c.at.startsWith('surface:') ? surfaces.find(x => x.id === c.at.slice(8)) : null;
  if (s) { center = s.center; along = s.along; normal = s.normal; halfW = s.width / 2; halfD = s.depth / 2; }
  else if (c.at === 'pointer' && where && where.point) {
    center = where.point; normal = where.normal;
    along = Math.abs(normal.y) > 0.5 ? new THREE.Vector3(1, 0, 0).applyAxisAngle(up, yaw) : up.clone().cross(normal).normalize();
  } else if (c.at === 'pointer') return out;
  else {
    const fwd = new THREE.Vector3(0, 0, -1).applyAxisAngle(up, yaw);
    center = new THREE.Vector3(EYE.x, 0, EYE.z).addScaledVector(fwd, Math.min(c.distance || 3, 2.2)); along = new THREE.Vector3(1, 0, 0).applyAxisAngle(up, yaw); normal = up;
  }
  const deep = normal.clone().cross(along).normalize();
  const taken = [...props.values()].filter(q => q !== self && q.spot).map(q => q.spot);
  const free = p => !taken.some(t => t.distanceTo(p) < gap * 0.6);
  const step = n > 1 ? Math.min(gap, halfW * 2 / (n - 1)) : 0;
  const sideStep = gap * 0.75, deepStep = Math.min(gap * 0.75, halfD);       // a shallow surface still offers its front and back edge
  for (let i = 0; i < n; i++) {
    const base = center.clone().addScaledVector(along, (i - (n - 1) / 2) * step); let best = null, cost = Infinity;
    for (let a = -8; a <= 8; a++) for (let d = (deepStep ? -2 : 0); d <= (deepStep ? 2 : 0); d++) {
      const p = base.clone().addScaledVector(along, a * sideStep).addScaledVector(deep, d * deepStep); const rel = p.clone().sub(center);
      if (Math.abs(rel.dot(along)) > halfW + 1e-6 || Math.abs(rel.dot(deep)) > halfD + 1e-6 || !free(p)) continue;
      const k = Math.abs(a) + Math.abs(d) * 1.5; if (k < cost) { cost = k; best = p; }
    }
    const p = best || base; taken.push(p); out.push([p, normal]);
  }
  return out;
}
// ---------- standing rules ----------
const seconds = () => performance.now() / 1000;
const alive = kind => [...props.values()].filter(p => !kind || p.model === kind).length;
const engine = new RuleEngine({
  alive, state: id => id === 'score' ? score : 0,
  note: (rule, why) => say(`规则「${esc(rule.name)}」已停用：${why === 'too_fast' ? '触发得太频繁' : '执行出错'}`, 'err'),
  // What a rule may do. Each action goes through the same execute() as a spoken command, marked as coming from a rule.
  act(a, rule) {
    say(`规则「${esc(rule.name)}」触发`, 'rule'); if (tale && a === rule.actions[0]) setTimeout(() => tale.ruleFired(rule, seconds()));
    if (a.op === 'effect') execute({ op: 'effect', effect: a.effect, target: a.target, amount: a.amount, seconds: a.seconds }, null, null, true);
    else if (a.op === 'spawn') execute({ op: 'spawn', name: a.model, model: a.model, count: a.count, at: a.at, scale: 1, distance: 3 }, null, null, true);
    else if (a.op === 'remove') for (const p of [...props.values()]) { if (!p.story && (!a.kind || p.model === a.kind)) removeProp(p); }
    else if (a.op === 'say') say('<b>' + esc(a.text) + '</b>', 'rule');
  } }, MANIFEST.limits.max_rules);
// The player picks a prop up: it disappears, its own effect runs, the score goes up, and rules hear about it.
function collect(prop) {
  if (prop.story) return say(`「${esc(prop.name)}」是故事里的东西，按 F 拿起来用`, 'rule');
  removeProp(prop); score++;
  if (prop.onCollect) execute({ op: 'effect', effect: prop.onCollect.effect, amount: prop.onCollect.amount, seconds: prop.onCollect.seconds }, null, null, false);
  engine.raise('collect', prop.model || '', seconds());
}
// ---------- the story: it reacts when the player changes the rules ----------
let tale = null, lastGoal = ''; const said = [];
let countedFrom = {}; const COUNTED = /^(used|hit|given|task|fed):/;
async function startStory(url) { beginStory(await (await fetch(url)).json()); }
// fresh: what the player has done counts from the beginning of each beat, so 用一次 means once more now.
// The gatekeeper's first line is only written. On a slow network it was the first thing a new player heard, before the robot had said who it is.
let opening = true;
function beginStory(story) {
  said.length = 0; tale = new StoryEngine(story, {
    value(left) { if (COUNTED.test(left)) return (magic.counts[left] || 0) - (story.fresh ? countedFrom[left] || 0 : 0); if (/^(opened|had):/.test(left)) return magic.counts[left] || 0; const i = left.indexOf(':'), what = left.slice(0, i), name = left.slice(i + 1); return what === 'alive' ? alive(name) : what === 'state' ? (name === 'score' ? score : 0) : engine.counts[name] || 0; },
    info: (id, onTarget) => (onTarget ? MANIFEST.target_effects : MANIFEST.effects).find(e => e.id === id),
    act: a => a.op === 'look' ? fx.mood(a.color, a.text) : execute({ name: a.model, scale: 1, distance: 3, ...a, ...(a.op === 'remove' ? { op: 'remove_all' } : {}) }, null, null, true),
    onBeat: b => { countedFrom = { ...magic.counts }; if (b.task && b.task.kind) { const g = byRole('goal'), m = g && middle(thing(g.id)); quest.start({ ...b.task, ...(b.task.kind === 'escort' && m ? { goal: { x: m.x + .5, z: m.z } } : {}) }, seconds()); } else quest.stop(); storyLine(b.text); speak(b.text, !!world || !opening); if (world && b.goal && b.goal !== lastGoal) botSay(goalOf(b) + '。', false); lastGoal = b.goal; if (b.end) { fx.sound('good'); if (world) setTimeout(() => world && botSay(Guide.after[means() === 'say' ? 'say' : 'touch'][['lost', 'home', 'giveup'].includes(b.id) ? 0 : 1]), 6000); } say(`剧情：${esc(b.title)}`, 'rule'); } });
  tale.start(seconds()); opening = false;
}
// What the player has to do now, in the words that fit how one plays here.
const goalOf = b => b.task && b.task.kind === 'escort' && web && !camOn && !headset.on && byRole('goal') ? Guide.escort(byRole('goal').name).slice(0, -1) : b.goal;
function storyLine(text) { said.push(text); if (said.length > 8) said.shift(); const b = tale.beat; $('story').innerHTML = `<b>${esc(tale.story.title)}　${esc(b.title)}</b><div class="line">${esc(tale.story.speaker_name)}：“${esc(text)}”</div>` + (b.goal ? `<div class="goal">${esc(goalOf(b))}</div>` : ''); }
// The rules changed. The story moves at once; what the character says about this very rule comes from the language model a moment later.
async function rulesChanged(kind, rule) {
  tryOut(kind);
  if (!tale || tale.beat.end) return; tale.rulesChanged(engine.rules, seconds()); const beat = tale.beat; if (!rule || beat.end) return;
  try {
    const r = await fetch('/v1/story', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Linchang-Token': token }, body: JSON.stringify({
      story: { premise: tale.story.premise, speaker_name: tale.story.speaker_name }, beat: { title: beat.title, text: beat.text, goal: beat.goal }, change: { kind, about: rule.about || rule.text, name: rule.name }, said }) });
    const d = await r.json(); window.lastLine = d; if (d.line && tale.beat === beat) { storyLine(d.line); speak(d.line); }
  } catch { /* the written line of the beat stays */ }
}
// After a rule is added, the game is played through in simulated time before the player meets the result. The companion speaks up only when something is wrong.
function tryOut(kind) {
  if (kind !== 'rule_added') return; const t0 = performance.now(); const r = playtest({ rules: engine.rules, counts: engine.counts, manifest: MANIFEST, story: tale && !tale.beat.end && !world ? tale.story : null, beat: tale && tale.beat.id, states: { score }, props: [...props.values()].map(p => p.model).filter(Boolean), models: ['apple', 'star', 'coin'] });
  window.lastPlaytest = { ...r, ms: performance.now() - t0 }; if (r.fine) say(`${esc(r.text)}　${window.lastPlaytest.ms.toFixed(1)} ms`, 'bot'); else botSay(r.text + (r.ok ? '' : '说「撤销」就能去掉这条规则。'));
}
function touchDummy() { engine.raise('touch_dummy', '', seconds()); }
addEventListener('keydown', e => {
  if (e.code !== 'KeyE' || e.repeat || e.target === $('text')) return;
  if (hover.kind === 'prop' && props.has(hover.id)) collect(props.get(hover.id));
  else if (hover.kind === 'target' && hover.id === 'dummy_1') touchDummy(); else if (hover.id && hover.id.startsWith('foe_')) slap(hover.id);
});

function execute(c, pointing, place, fromRule = false) {
  const where = place && place.point ? place : pointing;           // "here" means the place when the player pointed at one after the thing
  if (c.op === 'world') { makeWorld(c.goal); return; } if (c.op === 'world_again') { playAgain(c.target); return; } if (c.op === 'help') { help(c); return; } if (c.op === 'put') { putAway(c.target, c.about === 'away'); return; } if (c.op === 'world_end') { leaveWorld(); return; } if (c.op === 'use') { const m = mouseHeld(); if (m) useKey(); else if (held.has(c.target)) useByHand(c.target); return; }
  if (c.op === 'spawn' && MANIFEST.allow_spawn) {
    const n = Math.max(1, Math.min(c.count || 1, MANIFEST.limits.max_props_per_command));
    if (props.size + n > MANIFEST.limits.max_props_alive) return fromRule ? say('房间里的道具已经到上限，没有再放', 'err') : tell(`房间里已经有 ${MANIFEST.limits.max_props_alive} 个道具，放不下了。说「把道具都删掉」可以清空。`, 'err');
    const near = c.asked && c.at === 'front' && n <= 3, made = near ? Array.from({ length: n }, (_, i) => { const p = addProp(c, nearSpot(i, n), new THREE.Vector3(0, 1, 0)); offer(p.id, i, n); return p; }) : spots(c, where, n).map(([p, nrm]) => addProp(c, p, nrm));
    c.greeted = near; if (c.asked) greet(made, c, near); else for (const p of made) giveCard(p, c.said || '');
    if (!fromRule) engine.raise('spawn', c.model || '', seconds());       // the engine ignores this while a rule is acting
  } else if (c.op === 'remove_all') { for (const p of [...props.values()]) if (!p.story && (!c.kind || p.model === c.kind)) removeProp(p); }
  else if (c.op === 'rule_add') { if (engine.add(c.rule, seconds())) rulesChanged('rule_added', c.rule); else tell('规则没有加上，已经有同样的规则，或者规则太多了。', 'err'); }
  else if (c.op === 'rule_offer') engine.offer(c.rule);
  else if (c.op === 'rule_confirm') { const r = engine.confirm(seconds()); if (r) rulesChanged('rule_added', r); else tell('现在没有等你确认的规则。', 'err'); }
  else if (c.op === 'rule_decline') engine.decline();
  else if (c.op === 'rule_undo') rulesChanged('rule_removed', engine.undo());
  else if (c.op === 'rule_clear') { const r = engine.rules[0]; engine.clear(); rulesChanged('rule_removed', r); }
  else if (c.op === 'move') {
    const prop = props.get(c.target); if (!prop) return;                    // only a prop this client created
    const spot = spots({ at: c.at, scale: prop.holder.scale.x }, place, 1, prop)[0];
    if (spot) { offers.delete(prop.id); settle(prop, spot[0], spot[1]); }
  } else if (c.op === 'modify') {
    const prop = props.get(c.target); if (!prop) return;                    // only a prop this client created
    if (c.remove) return removeProp(prop);
    if (c.scale && c.scale !== 1) prop.holder.scale.multiplyScalar(c.scale);
    if (c.model || c.color) {
      if (c.model) { prop.model = c.model; prop.name = c.model; prop.color = c.color || ''; } else prop.color = c.color;
      setBody(prop, prop.model, prop.color, 'sphere');
    }
  } else if (c.op === 'effect' && c.target) {
    if (!MANIFEST.target_effects.some(e => e.id === c.effect)) return;
    const until = performance.now() + c.seconds * 1000; const block = blocks.get(c.target);
    if (block) {                                                         // a frozen cube cannot be taken; a grown one is bigger to hold
      if (c.effect === 'freeze') block.frozenUntil = until;
      if (c.effect === 'grow') { block.grownUntil = until; block.object.scale.setScalar(Math.min(4, c.amount)); block.half = 0.07 * block.object.scale.x; if (!inHand(c.target)) drop(block, new THREE.Vector3()); }
      return;
    }
    if (c.target !== 'dummy_1') return;
    if (c.effect === 'freeze') frozenUntil = until;
    if (c.effect === 'grow') { grownUntil = until; dummy.scale.setScalar(Math.max(.35, Math.min(2.2, c.amount))); }
    if (['spin', 'sleep', 'dance', 'scare'].includes(c.effect)) charFx[c.effect] = { until };
  } else if (c.op === 'companion') botOrder(c, pointing, place);
  else if (c.op === 'effect' && c.effect === 'jump') jumpStart = { t: performance.now(), h: 0.35 * c.amount };
  else if (c.op === 'effect' && ['float', 'fast', 'size'].includes(c.effect)) playerFx[c.effect] = { until: performance.now() + c.seconds * 1000, amount: c.amount };
}
let jumpStart = null;

// ---------- talking to the service ----------
let token = '';
// What is true right now, in plain words, for questions such as 我拿到的是枪吗 or 蜜贼从哪边来. The service may answer from this and from nothing else.
const sideOf = (x, z) => { const a = Math.atan2(-(x - EYE.x), -(z - EYE.z)) - yaw, k = Math.atan2(Math.sin(a), Math.cos(a)) * 180 / Math.PI; return Guide.side(k); };
function facts() {
  const out = [], mine = [...held.keys()], how = id => { const c = (props.get(id) || {}).card; return c && c.tells ? '，用法是' + Guide.use(c.tells, byHand()).replace(/。$/, '') : ''; }; out.push(mine.length ? `玩家手里拿着${mine.map(i => nameOf(i) + how(i)).join('和')}` : '玩家手里没有东西');
  if (mine.length) out.push(Guide.aim(!!seen.webcam));
  if (world && tale) { out.push(`正在玩故事「${world.title}」，${world.premise}`, `玩家不是${world.speaker.name}，是来帮忙的人`, `${world.speaker.name}在${sideOf(dummy.position.x, dummy.position.z)}`, tale.beat.end ? '故事已经讲完了，说再来一次可以重玩' : '现在要做的是：' + tale.beat.goal); if (world.thief && world.thief.zh) out.push(flock.size ? `${world.thief.zh}正从${[...new Set([...flock.values()].filter(w => w.f.state === 'come').map(w => sideOf(w.f.x, w.f.z)))].join('和') || '远处'}飞来` : `${world.thief.zh}现在还没有来`, `赶走${world.thief.zh}，用道具对准它，或者用手拍它`); if (clues.length) out.push('读到的线索：' + clues.join('')); }
  else out.push('房间里有白色的帮手沐沐，还有一个红色的训练假人，可以拿它试道具，不危险', '现在没有在玩故事'); if (making) out.push('新故事正在编，还没好');
  for (const t of reachable().filter(t => !held.has(t.t.id)).slice(0, 9)) { const m = middle(t.t); out.push(`${t.name}在${sideOf(m.x, m.z)}${{ 'surface:table_1': '的桌子上', 'surface:sofa_1': '的沙发上', 'surface:floor_1': '的地上' }[standsOn(t.t)] || ''}${how(t.t.id)}`); } if (engine.rules.length) out.push('现在的规则：' + engine.rules.map(x => x.text).join('；')); return out.map(x => x.slice(0, 80));
}
const spokenWords = () => [...new Set([...(world ? [world.speaker.name, world.thief && world.thief.zh, ...world.things.map(t => t.card.zh)] : []), ...[...props.keys()].map(nameOf), '手枪', '机器人', BOT.name])].filter(w => w && /^[\u4e00-\u9fff]{2,8}$/.test(w));
// An answer to the player: said aloud by the companion, and written down.
function tell(text, cls = '') { if (cls) say(esc(text), cls); botSay(text, !cls); }
function say(html, cls = '') { const d = document.createElement('div'); d.className = cls; d.innerHTML = html; $('log').prepend(d); }
const esc = s => String(s).replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
const wire = p => p.kind === 'none' ? { kind: 'none' } : { kind: p.kind, id: p.id, name: p.name };
async function send(body, pointing, place) {
  pointing = pointing || { kind: 'none' }; const t0 = performance.now(); if (web && !web.ready) botSay('等我一下，我还在准备，马上就好。');
  $('status').textContent = '正在处理';
  const state = { x: EYE.x, y: 0, z: EYE.z, props_alive: props.size };
  const surf = surfaces.map(s => ({ id: s.id, label: s.label, width: s.width, depth: s.depth }));
  try {
    const r = await fetch('/v1/utterance', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Linchang-Token': token },
      body: JSON.stringify({ game: MANIFEST.game, manifest: MANIFEST, state, pointing: wire(pointing), place: wire(place || { kind: 'none' }), surfaces: surf, rules: engine.list(), rule_offered: !!engine.pending, companion: botWho(), in_world: !!world, holding: [...held.keys()].find(i => props.has(i)) || '', facts: facts(), words: spokenWords(), ...body }) });
    const d = await r.json();
    if (d.error) { tell(d.error, 'err'); return d; }
    // A pinch over a thing without a word was meant to take it.
    if (d.unheard) { const over = talkOver && (props.has(talkOver) || blocks.has(talkOver)) ? talkOver : ''; if (over && seconds() - hinted > 20) { hinted = seconds(); botSay(`想拿${nameOf(over)}的话，${Guide.take(byHand())}`); } else if (!d.silent && !camOn) botSay(d.say); else { fx.sound('empty'); say('没有听到清楚的话', 'err'); } return d; }
    for (const c of d.commands) { if (c.op === 'spawn') c.said = d.text; c.asked = true; execute(c, pointing, place); }
    if (d.say && !d.commands.some(c => ['companion', 'help', 'use', 'put'].includes(c.op) || c.op === 'spawn' && c.greeted)) botSay(d.say, false);
    d.round_trip_ms = Math.round(performance.now() - t0);
    say(`<b>${esc(d.text)}</b>　指着 ${esc(describe(pointing))}<br><span class="say">${esc(d.say)}</span><br><code>${esc(d.commands.map(c => c.op + ' ' + (c.model || c.effect || c.color || (c.op === 'spawn' ? c.name : '')) + (c.scale && c.scale !== 1 && c.op === 'modify' ? ' ×' + c.scale : '') + (c.target ? ' →' + c.target : '') + (c.at ? ' @' + c.at : '') + (c.remove ? ' remove' : '')).join('；') || '没有指令')}　${d.round_trip_ms} ms${d.timing.fast ? '，没有经过语言模型' : ''}</code>`);
    window.lastReply = d; return d;
  } catch (e) { say('服务没有响应：' + esc(e.message), 'err'); bubble.textContent = '我这边断线了，等一下再试。'; bubble.hidden = false; bubbleUntil = performance.now() + 5000; }
  finally { $('status').textContent = '就绪'; }
}
$('text').addEventListener('keydown', e => {
  if (e.key === 'Enter' && $('text').value.trim()) { send({ text: $('text').value.trim() }, locked || lockedPlace || { kind: 'none' }, locked ? lockedPlace : null); $('text').value = ''; }
  e.stopPropagation();
});

// What the player pointed at while speaking. The thing is the prop or game object the ray rested on longest;
// with none, it is the surface it rested on longest. The place is the surface it rested on longest after first reaching the thing.
function resolve(list) {
  const rank = items => { const m = new Map(); for (const x of items) { const k = x.p.kind + ':' + x.p.id; const e = m.get(k) || { ms: 0 }; e.ms += x.dt; e.p = x.p; m.set(k, e); } return [...m.values()].sort((a, b) => b.ms - a.ms); };
  const thing = rank(list.filter(x => x.p.kind !== 'surface')).filter(e => e.ms >= 150)[0];
  if (!thing) { const s = rank(list)[0]; return [s ? s.p : { kind: 'none' }, null]; }
  const start = list.findIndex(x => x.p.kind === thing.p.kind && x.p.id === thing.p.id);
  const place = rank(list.slice(start).filter(x => x.p.kind === 'surface')).filter(e => e.ms >= 150)[0];
  return [thing.p, place ? place.p : null];
}

// ---------- microphone: 16 kHz mono PCM16, as the SDK sends ----------
const WORKLET = `class R extends AudioWorkletProcessor{process(i){const x=i[0]&&i[0][0];if(x){const v=new Int16Array(x.length);for(let j=0;j<x.length;j++)v[j]=Math.max(-1,Math.min(1,x[j]))*32767;this.port.postMessage(v,[v.buffer])}return true}}registerProcessor('cap',R)`;
// On the web page there is no service: web/backend.js stands in for it and for the microphone and the hand finder.
const web = window.linchangWeb || null;
let rec = null, talkOver = '', hinted = -99; const samples = [];
// With bare hands the microphone stays open, so the first word is not lost while it opens. The last 0.3 s are kept in memory; nothing
// is sent until the player pinches, and only from 0.3 s before the pinch.
let ready = null; const PREROLL = 4800;
async function micReady() {
  if (web) { if (!web.hears) return tell('这个浏览器听不了说话，请打字，或者换 Chrome、Edge、Safari。', 'err'); return web.listen({ always: true, busy: () => !!voice.speaking || !!voice.now, start: () => { samples.length = 0; $('talk').classList.add('on'); }, text: t => { $('talk').classList.remove('on'); send({ text: t }, ...resolve(samples)); }, refused: () => say('没有允许使用麦克风，可以打字', 'err') }); }
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true } }); const ctx = new AudioContext({ sampleRate: 16000 });
  await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([WORKLET], { type: 'text/javascript' }))); const node = new AudioWorkletNode(ctx, 'cap'); const before = [];
  node.port.onmessage = e => { if (camOn) listen(e.data); if (rec && rec.warm) rec.chunks.push(e.data); else { before.push(e.data); let n = before.reduce((a, c) => a + c.length, 0); while (n - before[0].length > PREROLL) n -= before.shift().length; } };
  ctx.createMediaStreamSource(stream).connect(node); ready = { stream, ctx, before };
}
// While the hands are used the player simply speaks. The microphone is open, but only what sounds like speech is sent, and only to the service on this machine.
const ear = new Ear();
function listen(piece) {
  let e = 0; for (const v of piece) e += v * v; const what = ear.hear(Math.sqrt(e / piece.length) / 32768, piece.length / 16000, !!voice.speaking);
  if (what === 'start' && !rec) { voice.hold(true); talkOver = ''; rec = { warm: true, heard: true, chunks: ready.before.splice(0) }; samples.length = 0; $('talk').classList.add('on'); }
  else if (what === 'stop' && rec && rec.heard) stopTalk(); else if (what === 'drop' && rec && rec.heard) { voice.hold(false); rec = null; $('talk').classList.remove('on'); }
}
function micClose() { if (web) web.deaf(); if (ready) { ready.stream.getTracks().forEach(t => t.stop()); ready.ctx.close(); ready = null; } }
async function startTalk() {
  if (rec) return; voice.hold(true);
  if (web) { if (!web.hears) { voice.hold(false); return tell('这个浏览器听不了说话，请打字，或者换 Chrome、Edge、Safari。', 'err'); } rec = { web: true, text: '' }; samples.length = 0; $('talk').classList.add('on'); web.listen({ busy: () => false, text: t => { rec && (rec.text += t); }, end: () => { const w = rec; rec = null; voice.hold(false); $('talk').classList.remove('on'); if (w && w.text) send({ text: w.text }, ...resolve(samples)); else fx.sound('empty'); }, refused: () => { rec = null; voice.hold(false); $('talk').classList.remove('on'); say('没有允许使用麦克风，可以打字', 'err'); } }); return; }
  if (ready) { rec = { warm: true, chunks: ready.before.splice(0) }; samples.length = 0; $('talk').classList.add('on'); return; }
  rec = { chunks: [] }; samples.length = 0; $('talk').classList.add('on');
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true } });
    const ctx = new AudioContext({ sampleRate: 16000 });
    await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([WORKLET], { type: 'text/javascript' })));
    const node = new AudioWorkletNode(ctx, 'cap'); node.port.onmessage = e => rec && rec.chunks.push(e.data);
    ctx.createMediaStreamSource(stream).connect(node);
    if (!rec) { stream.getTracks().forEach(t => t.stop()); ctx.close(); return; }     // released before the microphone opened
    Object.assign(rec, { stream, ctx });
  } catch (e) { say('麦克风不可用：' + esc(e.message), 'err'); rec = null; voice.hold(false); $('talk').classList.remove('on'); }
}
function stopTalk() {
  if (rec && rec.web) return web.stop();
  if (!rec) return; voice.hold(false); const r = rec; rec = null; $('talk').classList.remove('on');
  if (!r.ctx && !r.warm) return;
  if (r.ctx) { r.stream.getTracks().forEach(t => t.stop()); r.ctx.close(); }
  const n = r.chunks.reduce((a, c) => a + c.length, 0); if (n < 4800) { if (byHand()) return fx.sound('empty'); return tell('说话时间太短，按住再说。', 'err'); }
  const pcm = new Int16Array(n); let o = 0; for (const c of r.chunks) { pcm.set(c, o); o += c.length; }
  const bytes = new Uint8Array(pcm.buffer); let bin = ''; for (let i = 0; i < bytes.length; i += 32768) bin += String.fromCharCode(...bytes.subarray(i, i + 32768));
  const [thing, place] = resolve(samples);
  send({ audio_b64: btoa(bin) }, thing, place);
}
$('talk').addEventListener('pointerdown', () => { talkOver = ''; startTalk(); }); addEventListener('pointerup', stopTalk);
addEventListener('keydown', e => { if (e.code === 'Space' && !e.repeat) { e.preventDefault(); talkOver = ''; startTalk(); } });
addEventListener('keyup', e => { if (e.code === 'Space') stopTalk(); });

function cancelTalk() { if (!rec) return; voice.hold(false); const r = rec; rec = null; $('talk').classList.remove('on'); if (r.ctx) { r.stream.getTracks().forEach(t => t.stop()); r.ctx.close(); } }

// ---------- bare hands: a webcam stands in for the headset's hand tracking ----------
// Frames go to the service on this machine, which finds the joints with macOS's own hand finder. Nothing is stored.
const hands = new HandReader(); let camOn = false; const seen = { left: null, right: null, aspect: 16 / 9, ms: 0 };
const smooth = { x: 0, y: 0, t: 0 };
const GESTURE_NAME = Object.fromEntries(GESTURES.map(g => [g.id.slice(8), g.name]));
// flat: the hands as the webcam sees them, for steering the far pointer. left and right: the same hands in the room, in metres.
function useHands(now, left, right, flat = {}) {
  seen.left = left; seen.right = right; seen.webcam = !!(flat.left || flat.right) || (seen.webcam && !left && !right);
  const side = hands.talking === 'right' ? (flat.left ? 'left' : 'right') : flat.right ? 'right' : 'left', j = flat[side];
  if (j) {
    // The hand that is not talking points. Its index knuckle steers, because the knuckle stays still when the fingers pinch.
    const [x, y] = [(j[0][0] + 2 * j[3][0]) / 3, (j[0][1] + 2 * j[3][1]) / 3];     // the middle 60% of the picture reaches the whole screen
    const target = [(x / seen.aspect - 0.5) / 0.3, (y - 0.5) / 0.3]; const dt = Math.min(0.2, now - smooth.t); smooth.t = now;
    const speed = Math.hypot(target[0] - smooth.x, target[1] - smooth.y); const k = 1 - Math.exp(-dt * (5 + 40 * speed));      // still hands are smoothed more
    smooth.x += (target[0] - smooth.x) * k; smooth.y += (target[1] - smooth.y) * k;
    mouse.set(Math.max(-1, Math.min(1, smooth.x)), Math.max(-1, Math.min(1, smooth.y)));
  }
  hands.seen = seen.webcam && (flat.left || flat.right) ? flat : null; for (const e of hands.update(now, { left, right }, inReach)) onHand(e, now);
  drawHands();
}

// ---------- taking things in the hand: the same rules as RegisterGrabbable in the Unity SDK ----------
const REACH = 0.05; const held = new Map(); const V3 = p => new THREE.Vector3(...p);
const thing = id => { const p = props.get(id); return p ? { id, object: p.holder, prop: p, half: SIZE * p.holder.scale.x / 2 } : blocks.get(id); };
const middle = t => t.prop ? new THREE.Vector3(0, t.half, 0).applyQuaternion(t.object.quaternion).add(t.object.position) : t.object.position.clone();
const inHand = id => held.has(id);
// What the hand covers as the player sees it, though it lies farther off than the arm reaches. Closing the whole hand over it takes it; a pinch there still means
// talking. What is measured is the distance on the screen between the middle of the hand and the middle of the thing, in half heights of the picture.
// only: look at these alone, [[id, middle, half]].
function covered(point, only = null, most = 4) {
  const eye = camera.position, p = V3(point).project(camera), a = camera.aspect, tan = Math.tan(camera.fov * Math.PI / 360); let best = Infinity, id = ''; if (p.z > 1) return '';
  const all = only ? [] : [...[...props.keys()].map(thing), ...blocks.values()].filter(t => !held.has(t.id) && !(t.frozenUntil > performance.now()) && !(bearer.holding === t.id && bearer.phase !== 'offer')).map(t => [t.id, middle(t), t.half]);
  for (const [i, m, half] of only || all) { const far = m.distanceTo(eye), q = m.clone().project(camera); if (q.z > 1 || far > most) continue; const d = Math.hypot((q.x - p.x) * a, q.y - p.y), r = half / (far * tan) + .11; const w = d - r * .4 + Math.min(far, 4) * .05 - (offers.has(i) ? .35 : 0); if (d < r && w < best) { best = w; id = i; } }
  return id;
}
// The character counts from its feet to its head.
const someone = () => [.2, .5, .75].map(y => ['dummy_1', dummy.position.clone().setY(y * dummy.scale.y), .2 * dummy.scale.y]), thieves = () => [...flock.values()].filter(w => w.f.state === 'come').map(w => [w.f.id, w.g.position.clone(), .15]);
// The same for a thing in the hand: what it or the hand itself covers.
function coveredBy(id, only, most) { const h = held.get(id), j = h && seen[h.side]; return covered(middle(thing(id)).toArray(), only, most) || (j ? covered(V3(j[0]).add(V3(j[6])).multiplyScalar(.5).toArray(), only, most) : ''); }
// A webcam tells neither how far away a hand is nor whether it points into the picture. So a thing works on what it covers for the player, like a finger held before one eye.
function aimed(id) {
  const from = middle(thing(id)), eye = camera.position, i = coveredBy(id, [...someone(), ...thieves()], 7) || coveredBy(id, null, 7); if (!i) return from.clone().sub(eye);
  return (i === 'dummy_1' ? dummy.position.clone() : flock.has(i) ? flock.get(i).g.position.clone() : middle(thing(i))).sub(from);
}
// The thing that the hand would take now has a ring around it, and one hears that the hand has got to it.
const rings = ['left', 'right'].map(side => { const m = new THREE.Mesh(new THREE.TorusGeometry(1, .035, 8, 40), new THREE.MeshBasicMaterial({ color: '#ffd166', depthTest: false, transparent: true })); m.renderOrder = 7; m.visible = false; scene.add(m); return { side, m, id: '' }; });
// While something that is aimed is in the hand, a red dot shows what it would hit.
const dot = new THREE.Mesh(new THREE.SphereGeometry(1, 16, 12), new THREE.MeshBasicMaterial({ color: '#ff3b30', depthTest: false, transparent: true, opacity: .95 })); dot.renderOrder = 8; dot.visible = false; scene.add(dot);
function drawDot() {
  const id = [...held.keys()].find(i => !held.get(i).mouse && isAimed(props.get(i))), j = id && seen[held.get(id).side]; dot.visible = !!j; if (!j) return; const from = middle(thing(id)), dir = (seen.webcam ? aimed(id) : helped(id, V3(j[6]).sub(V3(j[0])))).clone(), len = dir.length(); dir.normalize();
  const on = [...someone(), ...thieves()].find(([, m]) => m.clone().sub(from).normalize().angleTo(dir) < .04), hit_ = Object.assign(new THREE.Raycaster(from, dir, .2, 8), { camera }).intersectObjects(pickable, true).find(x => { let q = x.object; while (q && q !== thing(id).object) q = q.parent; return !q; }); dot.position.copy(on ? on[1] : hit_ ? hit_.point : from.clone().addScaledVector(dir, Math.max(len, 3))); dot.scale.setScalar(.012 * Math.max(1, dot.position.distanceTo(camera.position)) * (on ? 1.7 : 1)); dot.material.color.set(on ? '#30d158' : '#ff3b30');
}
let hitWords = 0, missWords = 0, lonely = 0; const felt = {};
// Something that works on everybody near does nothing that one can see when nobody is near. Then that is said.
function echo(id) { const c = (props.get(id) || {}).card, near = c && c.powers.some(p => p.when === 'use' && p.how === 'burst'); if (!near || world && !flock.size) return; const n = () => (magic.counts['hit:any'] || 0) + (magic.counts['task:stopped'] || 0), before = n(), used = () => magic.counts['used:' + c.id] || 0, u = used(); setTimeout(() => { if (used() > u && n() === before && lonely++ < 3) botSay(Guide.nobody); }, 900); }
// What a thing did to the figure or to the player is said the first times: a player may be looking elsewhere, and in a headset the player is not moved.
function sayWhat(c) { if (c.target && (world || c.target !== 'dummy_1')) return; const who = '红色的假人', key = c.by + (c.target ? 'x' : 'me') + c.effect; felt[key] = (felt[key] || 0) + 1; if (felt[key] > 2) return; const t = c.target ? Guide.did[c.effect] && who + Guide.did[c.effect] + '。' : Guide.you[c.effect]; if (t) botSay(t); }
function afterShot(id, before) { setTimeout(() => { if ((magic.counts['hit:any'] || 0) + (magic.counts['task:stopped'] || 0) > before) hitWords++; else if (missWords++ < 3) botSay(Guide.missed(!!seen.webcam)); }, 1300); }
function drawRings() { for (const g of rings) { const near_ = hands.holds(g.side) ? '' : hands.reach(g.side), id = near_ === 'robot' ? '' : near_, t = id && thing(id); g.m.visible = !!t; if (id !== g.id) { g.id = id; if (id) fx.sound('near'); } if (!t) continue; g.m.position.copy(middle(t)); g.m.scale.setScalar(t.half * 1.35 * (1 + .04 * Math.sin(performance.now() / 160))); g.m.quaternion.copy(camera.quaternion); } }
// The nearest thing whose surface is within reach of this point. A webcam only guesses how far away a hand is, so an error in that direction counts less.
function inReach(point, grasp = false) {
  let best = REACH, id = ''; const p = V3(point), away = new THREE.Vector3(-Math.sin(yaw), 0, -Math.cos(yaw)), k = seen.webcam ? 0.45 : 1;
  for (const t of [...[...props.keys()].map(thing), ...blocks.values()]) {
    if (bearer.holding === t.id && bearer.phase !== 'offer') continue;                 // what the companion carries is taken from it only when it offers it
    if (t.frozenUntil > performance.now()) continue;
    const rel = p.clone().sub(middle(t)); rel.addScaledVector(away, (k - 1) * rel.dot(away)); let d;
    if (t.prop) d = rel.length() - t.half;
    else { rel.applyQuaternion(t.object.quaternion.clone().invert()); d = Math.hypot(...rel.toArray().map(v => Math.max(0, Math.abs(v) - t.half))); }
    if (d < best || (d <= 0 && !id)) { best = d; id = t.id; }
  }
  if (id || !grasp) return id; const far = covered(point); return far || (covered(point, [.55, .8, 1.05].map(y => ['robot', new THREE.Vector3(bearer.x, y, bearer.z), .13]), 5) ? 'robot' : '');
}
function handTurn(side) {                                                // fingers forward, back of the hand up; the two hands are mirror images
  const j = seen[side], f = V3(j[6]).sub(V3(j[0])).normalize(), up = f.clone().cross(V3(j[3]).sub(V3(j[12]))).normalize().multiplyScalar(side === 'left' ? -1 : 1); if (up.lengthSq() < 0.5) return new THREE.Quaternion();
  return new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(f.clone().cross(up).normalize(), up, f.clone().negate()));
}
function take(e) {
  if (e.id === 'robot') return touchBot();
  const t = thing(e.id); if (!t || standsFast(t.prop)) return; if (t.prop && t.prop.role === 'note') setTimeout(() => readNote(t.prop)); if (bearer.holding === e.id) setTimeout(() => bearer.taken(e.id, seconds())); const back = handTurn(e.side).invert(); falling.delete(e.id);
  const h = { t, side: e.side, offset: t.object.position.clone().sub(V3(e.point)).applyQuaternion(back), turn: back.clone().multiply(t.object.quaternion), path: [], seat: null, at: seconds() }; held.set(e.id, h);
  // Nothing stops a hand from closing inside a virtual cube. Taken with the whole hand, the cube moves out until its surface lies against the palm.
  if (hands.side[e.side].how === 'grasp') { const j = seen[e.side], rel = middle(t).sub(V3(j[0]).add(V3(j[6])).multiplyScalar(0.5)).applyQuaternion(back); h.far = rel.length() - t.half > .14; const k = h.far ? 1 : .6; h.seat = new THREE.Vector3(-rel.x * k, -(t.half + 0.012) - rel.y, -rel.z * k); }
  if (e.type === 'pass') return say(`换到${e.side === 'left' ? '左' : '右'}手`, 'rule');
  say(`拿起了${esc(t.name || nameOf(e.id))}`, 'rule'); magic.took(e.id); firstTaken(e.id); if (!t.prop) engine.raise('take_cube', '', seconds());
}
// Something was done with the thing in the hand. It works when that is how such a thing starts: a gun by its trigger, a bell by shaking, a horn at the mouth.
let wrongWay = -99;
function started(how, id) {
  const p = props.get(id), c = p && p.card; if (!c) return; const mine = c.powers.filter(k => k.when === 'use'), name = nameOf(id), gone = () => { if (!props.has(id)) return; fx.sparks(middle(thing(id)), p.color || '#ffd9a0', 10, .6); fx.sound('good'); removeProp(p); botSay(`${name}${/水|汁|茶|酒|奶|咖啡|汤|药|可乐|饮料/.test(name) ? '喝完了' : '吃完了'}。`); };
  if (how === 'eat' && c.edible && !mine.some(k => k.start === 'eat') && !p.story) return gone();
  if (how === 'swing' && c.powers.some(k => k.when === 'touch')) { const to = coveredBy(id, [...someone(), ...thieves()], 3) || coveredBy(id, null, 3); if (to) return magic.touch(id, to, seconds()); }
  if (mine.some(k => (k.start || 'trigger') === how)) { if (useByHand(id) && how === 'eat' && !p.story) setTimeout(gone, 500); return; }
  if (how === 'trigger' && mine.length && seconds() - wrongWay > 12) { wrongWay = seconds(); botSay(Guide.use(c.tells, true)); }
}
// Where a thing has been lifted to. A headset knows where the head is; a webcam sees the face, and the hand beside it, in the same picture.
const zone = {};
function zoneOf(side) {
  if (seen.webcam) { const f = seen.face, q = seen.flat && seen.flat[side]; if (!f || performance.now() / 1000 - f.at > 4 || !q) return ''; const x = (q[0][0] + q[6][0]) / 2, y = (q[0][1] + q[6][1]) / 2, tall = f.top - f.low, dx = Math.abs(x - f.x) / tall, dy = (y - (f.low + tall * .22)) / tall; return dx > .85 ? '' : dy > .62 && dy < 1.7 ? 'head' : dy > -.62 && dy <= .62 ? 'mouth' : dy <= -.8 && dy > -2 ? 'body' : ''; }
  const h = [...held.values()].find(h => h.side === side); if (!h) return ''; const d = middle(h.t).sub(camera.position), flat = Math.hypot(d.x, d.z), r = h.t.half; return flat > .24 + r ? '' : d.y > .06 ? 'head' : d.y > -.26 ? 'mouth' : d.y > -.75 && flat < .2 + r ? 'body' : '';
}
function zoneTick(now) {
  for (const [id, h] of held) {
    if (h.mouse || !seen[h.side]) continue; const p = props.get(id), c = p && p.card; if (!c) continue; const z = zoneOf(h.side), s = zone[id] = zone[id] && zone[id].h === h ? zone[id] : { h, z, at: now, done: true };           // where it was taken does not count: it has to be brought there
    if (z !== s.z) { s.z = z; s.at = now; s.done = !z; }
    if (!s.done && now - s.at > (z === 'body' ? .8 : .45)) { s.done = true; for (const how of { mouth: ['blow', 'eat'], head: ['head'], body: ['body'] }[z]) if (c.powers.some(k => k.start === how) || how === 'eat' && c.edible) started(how, id); }
  }
}
// Nobody holds a hand as steady as a gun rest: a character or a thief less than 12 degrees off is what was meant.
function helped(id, dir) {
  if (!isAimed(props.get(id))) return dir; const from = middle(thing(id)); let best = 12 * Math.PI / 180, out = dir; for (const [, m] of [...someone(), ...thieves()]) { const v = m.clone().sub(from), a = v.angleTo(dir); if (v.length() < 7 && a < best) { best = a; out = v; } } return out;
}
// It works where the hand points. Returns whether anything happened.
function useByHand(id) { const h = held.get(id), j = h && seen[h.side]; if (!j) return false; if (isAimed(props.get(id))) afterShot(id, (magic.counts['hit:any'] || 0) + (magic.counts['task:stopped'] || 0)); else echo(id); return magic.use(id, seconds(), middle(thing(id)), seen.webcam ? aimed(id) : helped(id, V3(j[6]).sub(V3(j[0])))); }
// Which way a thing points, seen from above, in its own space: along its longer side, away from the end where its lower part, the grip, is. Models come in any direction.
function frontOf(p) {
  if (p.front !== undefined && p.frontOf === p.body) return p.front; p.frontOf = p.body; p.front = null; if (!p.body || p.body.userData.card) return null; const pts = [], v = new THREE.Vector3(), back = p.holder.matrixWorld.clone().invert(); p.holder.updateMatrixWorld(true); back.copy(p.holder.matrixWorld).invert();
  p.body.traverse(o => { const a = o.isMesh && o.geometry.attributes.position; if (!a) return; const m = back.clone().multiply(o.matrixWorld), step = Math.max(1, Math.floor(a.count / 1500)); for (let i = 0; i < a.count; i += step) pts.push(v.fromBufferAttribute(a, i).applyMatrix4(m).clone()); }); if (pts.length < 20) return null;
  const b = new THREE.Box3().setFromPoints(pts), c = b.getCenter(new THREE.Vector3()); let xx = 0, zz = 0, xz = 0; for (const q of pts) { const x = q.x - c.x, z = q.z - c.z; xx += x * x; zz += z * z; xz += x * z; } const t = .5 * Math.atan2(2 * xz, xx - zz), ax = Math.cos(t), az = Math.sin(t);
  const low = pts.filter(q => q.y < b.min.y + (b.max.y - b.min.y) * .35), at = low.reduce((n, q) => n + (q.x - c.x) * ax + (q.z - c.z) * az, 0) / Math.max(1, low.length), sign = at > 0 ? -1 : 1; return p.front = new THREE.Vector3(ax * sign, 0, az * sign);
}
// Things that are aimed lie in the hand as they should: a gun points where it shoots, its grip in the palm.
const isAimed = p => !!(p && p.card && p.card.powers.some(k => k.when === 'use' && ['shoot', 'beam'].includes(k.how) && ['trigger', 'swing'].includes(k.start || 'trigger')));
function aimInHand(h, id) {
  const p = props.get(id), front = isAimed(p) && frontOf(p), j = seen[h.side]; if (!front || !j) return false; const palm_ = V3(j[0]).add(V3(j[6])).multiplyScalar(.5);
  const f = seen.webcam ? palm_.clone().sub(camera.position).normalize() : V3(j[6]).sub(V3(j[0])).normalize(), up = seen.webcam ? new THREE.Vector3(0, 1, 0) : V3(j[3]).sub(V3(j[12])); up.addScaledVector(f, -up.dot(f)).normalize(); if (up.lengthSq() < .5) return false; const side = f.clone().cross(up);
  const to = new THREE.Matrix4().makeBasis(side, up, f.clone().negate()), own = new THREE.Matrix4().makeBasis(front.clone().cross(new THREE.Vector3(0, 1, 0)), new THREE.Vector3(0, 1, 0), front.clone().negate()); const q = new THREE.Quaternion().setFromRotationMatrix(to.multiply(own.transpose())), half = h.t.half, k = Math.min(1, (seconds() - h.at) / .28);
  const mid = palm_.addScaledVector(f, half * .45).addScaledVector(up, half * .35), o = h.t.object, was = middle(h.t); o.quaternion.slerp(q, seen.webcam ? .3 : .6); const m = was.lerp(mid, k); o.position.copy(m).sub(new THREE.Vector3(0, half, 0).applyQuaternion(o.quaternion)); return true;
}
function followHand(e, now) {
  const h = held.get(e.id); if (!h || h.side !== e.side || !seen[e.side]) return; let q = handTurn(e.side);
  if (h.last) q = h.last.slerp(q, seen.webcam ? 0.15 : 0.6); h.last = q.clone();                                      // a webcam sees the hand's turn badly, so it is followed slowly
  const seat = h.seat ? h.seat.clone().multiplyScalar(Math.min(1, (seconds() - h.at) / (h.far ? .28 : .15))) : new THREE.Vector3();
  if (!aimInHand(h, e.id)) { h.t.object.position.copy(h.offset).add(seat).applyQuaternion(q).add(V3(e.point)); h.t.object.quaternion.copy(q).multiply(h.turn); }
  h.path.push([now, V3(seen[e.side][0])]);                                // the wrist, because opening the fingers does not move it
  while (h.path.length > 2 && h.path[0][0] < now - 0.12) h.path.shift();
}
// Which place the hand covers: the top of the table or the sofa, the floor, or nothing. For a hand on a headset it is what lies under the thing.
function placeUnder(id) {
  const h = held.get(id), j = h && seen[h.side], m = middle(thing(id)); if (!seen.webcam) { const y = restHeight(thing(id), m, m.y); return { point: new THREE.Vector3(m.x, y, m.z), kind: m.y - thing(id).half - y < .45 ? 'top' : 'floor' }; }
  // Nobody aims a hand exactly: any part of it, or of the thing, in front of the table or the sofa means on top of it. The floor needs the palm itself.
  const eye = camera.position, look = v => { const k = new THREE.Raycaster(eye.clone(), v.clone().sub(eye).normalize(), .1, 5).intersectObjects(surfaces.map(s => s.mesh), false)[0]; return k ? { at: k.point, s: k.object.userData.surface } : null; };
  const palm_ = j ? V3(j[0]).add(V3(j[6])).multiplyScalar(.5) : m, tips = j ? [5, 8, 11].map(i => V3(j[i])) : [], hits = [palm_, ...tips.map(t => t.clone().add(palm_).multiplyScalar(.5)), m, ...tips].map(look).filter(Boolean), top = hits.find(k => ['table', 'sofa'].includes(k.s.label));
  if (top) { const s = top.s, x = Math.max(-s.width / 2, Math.min(s.width / 2, top.at.clone().sub(s.center).dot(s.along))), deep = s.normal.clone().cross(s.along), z = Math.max(-s.depth / 2, Math.min(s.depth / 2, top.at.clone().sub(s.center).dot(deep))); return { point: s.center.clone().addScaledVector(s.along, x).addScaledVector(deep, z), kind: 'top', name: { table: '桌子上', sofa: '沙发上' }[s.label] }; }
  return hits[0] && hits[0].s.label === 'floor' ? { point: hits[0].at, kind: 'floor', name: '地上' } : null;
}
// The hand lies open under the thing for some seconds: may it be put down here? A ring on the place closes meanwhile.
const markPlace = new THREE.Mesh(new THREE.RingGeometry(.8, 1, 40), new THREE.MeshBasicMaterial({ color: '#8fe3ff', transparent: true, opacity: .9, side: THREE.DoubleSide, depthTest: false })); markPlace.rotation.x = -Math.PI / 2; markPlace.renderOrder = 7; markPlace.visible = false; scene.add(markPlace); let markedAt = 0, palmTold = false;
hands.places = (id, secs) => {
  if (id === 'robot') return true;
  if (!held.has(id)) return true; if (!seen.webcam) return true; const t = thing(id); if (t && t.prop && coveredBy(id, someone(), 3)) return secs > .45;
  const u = placeUnder(id); if (!u) { if (secs > 1.6 && !palmTold) { palmTold = true; botSay(`${nameOf(id)}还在你手上。想放下就把手移到桌子前面，或者说，放下。`); } return false; } const need = u.kind === 'top' ? .8 : 1.6, k = Math.min(1, secs / need); markPlace.visible = true; markedAt = seconds(); markPlace.position.copy(u.point).setY(u.point.y + .01); markPlace.scale.setScalar(t.half * (2.2 - 1.2 * k)); return secs >= need;
};
// What this moment of the story asks for. Held out toward the character it is taken, also from some steps away: nobody bends down to a bear in the own living room.
const wanted = id => { const c = (props.get(id) || {}).card; return !!(world && c && tale && (tale.beat.next || []).some(x => x.conditions.some(k => k.left === 'given:' + c.id))); };
function letGo(id, how = '') {
  const h = held.get(id); if (!h) return; if (how === 'lost' || how === 'left' && seen.webcam) { held.delete(id); offer(id); return; }                // the hand is gone: the thing waits in front of the player
  if (how !== 'thrown' && !h.mouse && h.t.prop && (Math.hypot(middle(h.t).x - dummy.position.x, middle(h.t).z - dummy.position.z) < .42 && middle(h.t).y < 1.3 || seen.webcam && coveredBy(id, someone(), 3) || headset.on && wanted(id) && coveredBy(id, someone(), 2.6))) { giveTo(id); return; } 
  if (how === 'put' && seen.webcam) { const u = placeUnder(id); held.delete(id); if (!u) return offer(id); const m = u.point; setMiddle(h.t, m.x, m.y + h.t.half + .02, m.z); drop(h.t, new THREE.Vector3()); if (u.kind === 'top' || h.t.prop) botSay(`${nameOf(id)}放在${u.name}了。`); return; }
  held.delete(id); const a = h.path[0], b = h.path[h.path.length - 1]; let v = new THREE.Vector3();
  if (a && b[0] - a[0] > 0.02) v = b[1].clone().sub(a[1]).divideScalar(b[0] - a[0]).clampLength(0, 8);
  if (seen.webcam) { const away = new THREE.Vector3(-Math.sin(yaw), 0, -Math.cos(yaw)); v.addScaledVector(away, -v.dot(away)); if (how === 'thrown') { v.multiplyScalar(.6); v.addScaledVector(away, 2.2); v.y = Math.max(v.y, .6); } }      // a webcam's guess of the distance jumps when the hand opens
  if (how === 'thrown' && h.t.prop) discard(id); if (how !== 'thrown' && v.length() < (seen.webcam ? 0.8 : 0.35)) v.set(0, 0, 0); say(v.length() ? `扔出了${esc(h.t.name || h.t.prop.name)}` : `放下了${esc(h.t.name || h.t.prop.name)}`, 'rule'); if (v.length() > 0 && h.t.prop && h.t.prop.role === 'bait') setTimeout(() => feedThem(id), 500); drop(h.t, v, v.length() > 0);
}
// 放下 and 不要了, said with a thing in the hand.
function putAway(id, away) {
  if (!held.has(id)) id = [...held.keys()][0]; const h = held.get(id); if (!h) return botSay('你手里没有东西。'); const name = nameOf(id); if (h.mouse) putKey(true); else { held.delete(id); const m = middle(h.t), f = new THREE.Vector3(-Math.sin(yaw), 0, -Math.cos(yaw)); setMiddle(h.t, m.x + f.x * .4, m.y, m.z + f.z * .4); drop(h.t, new THREE.Vector3()); }
  if (away && h.t.prop) discard(id); else botSay(`${name}放下了。`);
}
// Thrown away means not wanted any more. What the story needs, a ball, and what works by being thrown are something else.
function discard(id) {
  const p = props.get(id); if (!p || p.story || p.card && p.card.powers.some(k => k.when === 'land') || /球/.test(nameOf(id))) return; const name = nameOf(id); botSay(`${name}扔掉了。`);
  setTimeout(() => { if (props.has(id) && !held.has(id) && !offers.has(id) && bearer.holding !== id) { fx.sparks(middle(thing(id)), '#ffffff', 14, 1); removeProp(p); } }, 3500);
}
const falling = new Map(); function drop(t, v, thrown = false) { falling.set(t.id, { t, v, thrown }); }
// What a falling thing can come to rest on: the floor, the table, the sofa and the other cubes.
function restHeight(t, p, from) {
  let y = 0; for (const [cx, cz, w, d, top] of [[0.6, -0.9, 1.2, 0.6, 0.75], [-1.1, -1.5, 1.6, 0.7, 0.4]]) if (Math.abs(p.x - cx) < w / 2 && Math.abs(p.z - cz) < d / 2 && from >= top - 0.03) y = Math.max(y, top);
  for (const o of blocks.values()) { const q = o.object.position; if (o.id !== t.id && !inHand(o.id) && !falling.has(o.id) && Math.abs(p.x - q.x) < o.half + t.half * 0.5 && Math.abs(p.z - q.z) < o.half + t.half * 0.5 && from >= q.y + o.half - 0.03) y = Math.max(y, q.y + o.half); }
  return y;
}
function fall(dt) {
  for (const [id, f] of falling) {
    const o = f.t.object, foot = f.t.prop ? 0 : f.t.half; const from = o.position.y - foot; f.v.y -= 9.8 * dt; o.position.addScaledVector(f.v, dt);
    for (const [k, lo, hi] of [['x', -2 + f.t.half, 2 - f.t.half], ['z', -2 + f.t.half, 2.8]]) if (o.position[k] < lo || o.position[k] > hi) { o.position[k] = Math.max(lo, Math.min(hi, o.position[k])); f.v[k] *= -0.2; }
    const met = f.thrown && f.t.prop && Math.hypot(o.position.x - dummy.position.x, o.position.z - dummy.position.z) < .2 * dummy.scale.x + f.t.half && o.position.y < .85 * dummy.scale.y; const y = restHeight(f.t, o.position, from); if (o.position.y - foot > y && !met) continue; if (met) { f.v.x *= -.2; f.v.z *= -.2; f.thrown = false; setTimeout(() => magic.land(id, seconds())); continue; }
    // Stand it on the side that is nearest to being down.
    const up = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]].map(a => V3(a).applyQuaternion(o.quaternion)).sort((a, b) => b.y - a.y)[0];
    o.quaternion.premultiply(new THREE.Quaternion().setFromUnitVectors(up, new THREE.Vector3(0, 1, 0))); o.position.y = y + foot; falling.delete(id); if (f.t.prop) f.t.prop.spot = o.position.clone(); if (f.thrown) setTimeout(() => magic.land(id, seconds()));
  }
  for (const b of blocks.values()) { if (b.grownUntil && performance.now() > b.grownUntil) { b.grownUntil = 0; b.object.scale.setScalar(1); b.half = 0.07; if (!inHand(b.id)) drop(b, new THREE.Vector3()); } }
  const near = new Set([hands.reach('left'), hands.reach('right'), hands.holds('left'), hands.holds('right')]);
  for (const b of blocks.values()) b.object.material.emissive.set(near.has(b.id) ? '#6a5a20' : b.frozenUntil > performance.now() ? '#205a7a' : '#000000');
}

// ---------- the companion: a small robot in the room, driven by companion.js ----------
const BOT = { name: '沐沐', words: ['木木', '木暮', '暮暮', '慕慕', '目目', '穆穆', '牧牧', '睦睦', '姆姆', '步步', 'MuMu', 'mumu', 'Mumu', 'MUMU'] }; const BLACK = new THREE.MeshStandardMaterial({ color: '#17181c', roughness: 0.4 }), WHITE = new THREE.MeshStandardMaterial({ color: '#f4f3ee', roughness: 0.55 });
const bot = new THREE.Group(); scene.add(bot); const botParts = {};
{ const add = (name, geo, mat, x, y, z) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); bot.add(m); return botParts[name] = m; };
  add('body', new THREE.CapsuleGeometry(0.12, 0.13, 8, 20), WHITE, 0, 0, 0); const head = add('head', new THREE.SphereGeometry(0.125, 28, 20), WHITE, 0, 0.24, 0); head.scale.set(1.12, 0.92, 0.98); add('face', new THREE.SphereGeometry(0.112, 28, 20, Math.PI * 1.2, Math.PI * 0.6, Math.PI * 0.32, Math.PI * 0.36), BLACK, 0, 0.24, -0.018).scale.set(1.12, 0.95, 1.06);
  const eye = new THREE.MeshBasicMaterial({ color: '#8fe3ff' }); for (const s of [-1, 1]) { add('eye' + s, new THREE.SphereGeometry(0.015, 12, 10), eye, s * 0.042, 0.25, -0.136).scale.set(1, 1.5, 0.5); }
  add('ring', new THREE.TorusGeometry(0.085, 0.01, 8, 28), new THREE.MeshBasicMaterial({ color: '#7dc8e8' }), 0, -0.2, 0).rotation.x = Math.PI / 2; add('light', new THREE.SphereGeometry(0.016, 12, 10), new THREE.MeshBasicMaterial({ color: '#7dc8e8' }), 0, 0.385, 0); add('stalk', new THREE.CylinderGeometry(0.004, 0.004, 0.04), BLACK, 0, 0.36, 0); }
const palms = [-1, 1].map(() => { const m = new THREE.Mesh(new THREE.SphereGeometry(0.036, 16, 12), WHITE); scene.add(m); return m; });
const bubble = document.createElement('div'); bubble.id = 'bubble'; bubble.hidden = true; document.body.append(bubble); let bubbleUntil = 0; const botLog = [];
const TOPS = { table_1: [0.6, -0.9, 1.0, 0.4], sofa_1: [-1.1, -1.45, 1.3, 0.4], floor_1: [0, 0.6, 2.4, 1.2] };
const reachable = () => [...[...props.keys()].map(thing).map(t => ({ t, name: nameOf(t.id), kind: t.prop.story ? 'object' : 'prop', words: (CN[t.prop.model] || []).slice(1, 6) })), ...[...blocks.values()].map(t => ({ t, name: t.name, kind: 'object', words: [t.name.replace('色', ''), t.name.replace('方块', '的')] }))];
// What it stands on: the companion's own word for the thing it put somewhere, else the surface under it.
function standsOn(t) {
  const h = held.get(t.id); if (h) return 'player'; if (bearer.holding === t.id) return ''; const m = middle(t), foot = m.y - t.half;
  for (const o of blocks.values()) { const q = o.object.position; if (o.id !== t.id && Math.abs(q.y + o.half - foot) < 0.03 && Math.abs(q.x - m.x) < o.half + t.half * 0.5 && Math.abs(q.z - m.z) < o.half + t.half * 0.5) return 'on:' + o.id; }
  return Math.abs(foot - 0.75) < 0.05 ? 'surface:table_1' : Math.abs(foot - 0.4) < 0.05 && m.z < -0.9 ? 'surface:sofa_1' : foot < 0.1 ? 'surface:floor_1' : '';
}
function botScene() {
  const near = new Set(['left', 'right'].flatMap(s => seen[s] ? [hands.reach(s), hands.holds(s)] : []).filter(Boolean)); const things = reachable().map(({ t, name, kind }) => { const m = middle(t); return { id: t.id, name, kind, x: m.x, y: m.y, z: m.z, half: t.half, held: held.has(t.id) ? 'player' : bearer.holding === t.id ? 'me' : '', on: standsOn(t), frozen: (t.frozenUntil || 0) > performance.now(), reached: near.has(t.id) }; });
  things.push({ id: 'dummy_1', name: world ? world.speaker.name : '训练假人', kind: 'character', x: dummy.position.x, y: dummy.position.y, z: dummy.position.z, half: 0.41 * dummy.scale.y, held: '', on: 'surface:floor_1', frozen: false, reached: false });
  return { player: { x: EYE.x, z: EYE.z }, things, solids: SOLID.map(([x, z, w, d]) => ({ x, z, w, d })), x0: -1.8, x1: 1.8, z0: -1.8, z1: 2.8 };
}
// A free place for a thing: its middle when it stands there.
function botSpot(at, id) {
  const t = id ? thing(id) : null, half = t ? t.half : 0; if (at.startsWith('on:')) { const u = thing(at.slice(3)); if (!u) return null; const m = middle(u); return { x: m.x, y: m.y + u.half + half, z: m.z }; }
  if (at.startsWith('to:')) return { x: dummy.position.x - .22, y: .62, z: dummy.position.z + .1 };
  if (at === 'here') return botHere ? { x: botHere.x, y: botHere.y + half, z: botHere.z } : null;
  const others = reachable().map(r => r.t).filter(o => o.id !== id && o.id !== bearer.holding && !held.has(o.id)); const free = (x, z, y) => !others.some(o => { const m = middle(o); return Math.abs(m.y - y) < 0.3 && Math.hypot(m.x - x, m.z - z) < (o.half + half) * 1.35; });
  if (at === 'floor') { for (let k = 0; k < 8; k++) { const x = bearer.x + 0.4 * Math.cos(k * Math.PI / 4), z = bearer.z + 0.4 * Math.sin(k * Math.PI / 4); if (Math.abs(x) < 1.8 && z > -1.8 && z < 2.8 && !SOLID.some(([cx, cz, w, d]) => Math.abs(x - cx) < w / 2 + half && Math.abs(z - cz) < d / 2 + half) && free(x, z, half)) return { x, y: half, z }; } return { x: bearer.x, y: half, z: bearer.z }; }
  const s = surfaces.find(q => 'surface:' + q.id === at), top = s && TOPS[s.id]; if (!top) return null; const [cx, cz, w, d] = top, y = s.center.y; if (!id) return { x: cx, y, z: cz }; const step = Math.max(0.07, half * .6); let best = null, cost = Infinity;
  for (let a = -10; a <= 10; a++) for (let b = -3; b <= 3; b++) { const x = cx + a * step, z = cz + b * step; if (Math.abs(x - cx) > w / 2 || Math.abs(z - cz) > d / 2 + 1e-6 || !free(x, z, y + half)) continue; const k = Math.abs(a) + Math.abs(b) * 1.5; if (k < cost) { cost = k; best = { x, y: y + half, z }; } }
  return best;
}
const setMiddle = (t, x, y, z) => { t.object.quaternion.identity(); t.object.position.set(x, t.prop ? y - t.half : y, z); };
const bearer = new Companion({ scene: botScene, spot: botSpot,
  take(id) { const t = thing(id); if (!t || held.has(id) || t.prop && t.prop.story && FIXED.includes(t.prop.role)) return false; falling.delete(id); if (t.prop) t.prop.spot = null; return true; },
  carry(id, x, y, z) { const t = thing(id); if (t) setMiddle(t, x, y, z); }, put(id, x, y, z, at) { const t = thing(id); if (!t) return; if (at.startsWith('to:')) { setTimeout(() => giveTo(id)); return; } setMiddle(t, x, y, z); if (t.prop) t.prop.spot = t.object.position.clone(); drop(t, new THREE.Vector3()); },
  collect(id) { if (props.has(id)) collect(props.get(id)); }, touch(id) { if (id === 'dummy_1') touchDummy(); },
  say: botSay, log(what) { botLog.push(what); if (botLog.length > 300) botLog.shift(); },
  async think(q) {
    let a = null; try { const r = await fetch('/v1/companion', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Linchang-Token': token }, body: JSON.stringify({ name: BOT.name, order: q.order, why: q.why, note: q.note, pointed: q.pointed, left: q.left, did: q.did, memory: q.memory, scene: botWire() }) }); a = await r.json(); if (a.error || a.kind === 'refused') a = null; } catch { /* counts as no answer */ }
    if (a) say(`${esc(BOT.name)}想：${esc(a.thought)}<br><code>${esc(a.steps.map(p => [p.do, p.thing, p.at].filter(Boolean).join(' ')).join('；') || a.kind)}　${a.ms} ms</code>`, 'bot'); bearer.reply(q.serial, a, seconds());
  } }, { x: -0.7, z: 0.9 });
let botHere = null;
const speech = document.createElement('div'); speech.id = 'speech'; speech.hidden = true; document.body.append(speech); let speechUntil = 0;
const voice = new Voice(async (text, who) => { const r = await fetch('/v1/voice', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Linchang-Token': token }, body: JSON.stringify({ text, name: who.name || '', look: who.look || '', temper: who.temper || '' }) }); return r.ok ? r.arrayBuffer() : null; },
  id => (id === 'character' ? dummy.position.clone().setY(.75) : new THREE.Vector3(bearer.x, 1.1, bearer.z)).applyMatrix4(camera.matrixWorldInverse).toArray());
for (const e of ['pointerdown', 'keydown']) addEventListener(e, () => voice.wake(), true);
if (window.linchangWeb) { voice.other = window.linchangWeb.say; let told = -99; window.linchangWeb.lost = () => { if (seconds() - told > 20) { told = seconds(); botSay(Guide.lost); } }; }
const showVoice = () => { $('voice').textContent = voice.on ? '声音开着' : '声音关着'; }; $('voice').addEventListener('click', e => { voice.toggle(); showVoice(); e.target.blur(); }); showVoice();
function speak(text, aloud = true) { if (aloud) voice.say(text, { id: 'character', name: world ? world.speaker.name : tale ? tale.story.speaker_name : '守门人', look: world ? world.speaker.look : '', temper: world ? world.speaker.temper : '' }); speech.textContent = text; speech.hidden = false; speechUntil = performance.now() + 2600 + text.length * 190; }
function drawSpeech() { if (performance.now() > speechUntil) { speech.hidden = true; return; } const v = new THREE.Vector3(dummy.position.x, dummy.position.y + .78 * dummy.scale.y, dummy.position.z).project(camera); speech.style.display = v.z < 1 ? '' : 'none'; speech.style.left = Math.max(180, Math.min(innerWidth - 180, (v.x + 1) / 2 * innerWidth)) + 'px'; speech.style.top = Math.max(150, (1 - v.y) / 2 * innerHeight) + 'px'; }
function botSay(text, log = true) { voice.say(text, { id: 'companion' }); bubble.textContent = text; bubble.hidden = false; bubbleUntil = performance.now() + 1800 + text.length * 160; if (log) say(`${esc(BOT.name)}：${esc(text)}`, 'bot'); }
const botWire = () => ({ things: botScene().things.map(t => ({ id: t.id, name: t.name, kind: t.kind, on: t.on, held: t.held, at: [t.x, t.y, t.z] })), surfaces: surfaces.map(s => ({ id: s.id, label: s.label })), player: [EYE.x, 0, EYE.z], me: [bearer.x, 0, bearer.z], facts: ['玩家的分数是 ' + score, ...(tale && tale.beat.goal ? ['现在的目标：' + tale.beat.goal] : [])] });
const botWho = () => ({ ...BOT, asked: seconds() - bearer.asked < 15, recent: bearer.recent(seconds()), things: [...reachable().map(r => ({ id: r.t.id, name: r.name, kind: r.kind, words: r.words, far: Math.hypot(middle(r.t).x - bearer.x, middle(r.t).z - bearer.z) })).sort((a, b) => a.far - b.far), { id: 'dummy_1', name: world ? world.speaker.name : '训练假人', kind: 'character', words: world ? ['他', '她', '它'] : ['假人'] }] });
function botOrder(c, pointing, place) {
  const p = [place, pointing].find(q => q && q.point); botHere = p ? p.point.clone() : null; const id = pointing && ['prop', 'target'].includes(pointing.kind) ? pointing.id : '';
  if (c.stop) bearer.stop(seconds()); else bearer.hear(c.goal, seconds(), c.steps && c.steps.length ? c.steps : null, id || (botHere ? 'here' : ''));
}
let botY = 0.9, botBob = 0, idle = 0;
// Without anything to do the robot does not stand in the way: in a story it waits in the gap between the sofa and the table, else at the player's left.
function stepAside(dt) {
  if (!(web || headset.on)) return; if (bearer.busy || bearer.holding || seconds() - wave < 2.5) { idle = 0; return; } idle += dt; if (idle < (world ? 1 : 3)) return;
  const [x, z] = world ? [-.45, -.75] : headset.on ? [-1.05, .1] : [-.95, .7], dx = x - bearer.x, dz = z - bearer.z, far = Math.hypot(dx, dz); if (far < .1) return; const k = Math.min(far, 1.1 * dt) / far; bearer.x += dx * k; bearer.z += dz * k; bearer.yaw = Math.atan2(-(EYE.x - bearer.x), -(EYE.z - bearer.z));
}
function drawBot(dt) {
  stepAside(dt);
  const moving = bearer.update(seconds()); botBob += dt * (moving ? 7 : 2.4); const low = bearer.hand ? Math.max(0.42, Math.min(1.05, bearer.hand.y + 0.18)) : 0.9; botY += (low - botY) * Math.min(1, dt * 5); bearer.y = botY;
  bot.position.set(bearer.x, botY + Math.sin(botBob) * 0.012, bearer.z); bot.rotation.set(moving ? -0.12 : 0, bearer.yaw, 0, 'YXZ'); const think = !!bearer.thinking; botParts.light.material.color.set(think ? '#ffd166' : '#7dc8e8'); botParts.light.scale.setScalar(think ? 1 + 0.5 * Math.sin(performance.now() / 120) : 1);
  const blink = performance.now() % 3700 < 130 ? 0.15 : 1.5; botParts['eye-1'].scale.y = botParts.eye1.scale.y = blink;
  const f = new THREE.Vector3(-Math.sin(bearer.yaw), 0, -Math.cos(bearer.yaw)), r = new THREE.Vector3(-f.z, 0, f.x), h = bearer.hand || (bearer.holding ? bearer.rest() : null), half = bearer.holding ? (thing(bearer.holding) || { half: 0.07 }).half : 0.05;
  palms.forEach((m, i) => { const s = i ? 1 : -1, up = seconds() - wave; if (i && up < 2.2 && !h) { m.position.lerp(new THREE.Vector3(bearer.x, botY + .3 + Math.sin(up * 11) * .05, bearer.z).addScaledVector(r, .26 + Math.cos(up * 11) * .05).addScaledVector(f, .05), Math.min(1, dt * 14)); return; } const to = h ? new THREE.Vector3(h.x, h.y, h.z).addScaledVector(r, s * (half + 0.025)) : new THREE.Vector3(bearer.x, botY - 0.06 + Math.sin(botBob + i * 2) * 0.012, bearer.z).addScaledVector(r, s * 0.19).addScaledVector(f, 0.03); m.position.lerp(to, Math.min(1, dt * 18)); });
  if (performance.now() > bubbleUntil && !think) bubble.hidden = true; else { if (think && performance.now() > bubbleUntil) { bubble.textContent = '……'; bubble.hidden = false; } const v = new THREE.Vector3(bearer.x, botY + 0.52, bearer.z).project(camera); bubble.style.display = v.z < 1 ? '' : 'none'; bubble.style.left = Math.max(140, Math.min(innerWidth - 140, (v.x + 1) / 2 * innerWidth)) + 'px'; bubble.style.top = Math.max(150, Math.min(innerHeight - 160, (1 - v.y) / 2 * innerHeight)) + 'px'; }
}

// ---------- what props can do, and made worlds ----------
const magic = new Powers({ scene: magicScene, fx: (k, d) => fx.run(k, d), raise: (e, kind) => engine.raise(e, kind, seconds()), apply: applyPower });
const cards = new Map(); let lastSaid = '';
function magicScene() { const s = botScene(); for (const t of s.things) { const p = props.get(t.id); t.card = p && p.card || null; t.open = !!(p && p.open); if (t.id === 'dummy_1') t.r = 0.2 * dummy.scale.x; } for (const w of flock.values()) if (w.f.state === 'come') s.things.push({ id: w.f.id, name: world.thief.zh, kind: 'foe', x: w.g.position.x, y: w.g.position.y, z: w.g.position.z, half: .15, r: .17, held: '', card: null }); return s; }
// Asks what a new prop does. The answer comes some seconds later, long before a new model is finished, so the placeholder already works.
// Within the reach of an arm, a little below the eyes. A thing the player asked for waits there until it is taken, and comes along when the player walks or turns.
const offers = new Map(); const byHand = () => camOn || headset.on || !!(seen.left || seen.right); let lessons = 0, nagged = 0;
function nearSpot(i, n) { const f = new THREE.Vector3(-Math.sin(yaw), 0, -Math.cos(yaw)), r = new THREE.Vector3(-f.z, 0, f.x); if (headset.on) return EYE.clone().addScaledVector(f, .46).addScaledVector(r, .12 + (i - (n - 1) / 2) * .26).setY(EYE.y - .38); const p = EYE.clone().addScaledVector(f, .78).addScaledVector(r, .1 + (i - (n - 1) / 2) * .34); p.x = Math.max(-1.8, Math.min(1.8, p.x)); p.z = Math.max(-1.6, p.z); p.y = EYE.y - .5; return p; }
function offer(id, i = 0, n = 1) { trace('offered ' + nameOf(id)); falling.delete(id); lifted.delete(id); { const busy = new Set([...offers].filter(([k]) => k !== id && n === 1).map(([, o]) => o.i + .5 - o.n / 2)); if (n === 1) while (busy.has(i) && Math.abs(i) < 3) i = i > 0 ? -i : -i + 1; } offers.set(id, { i, n, at: seconds(), go: true, asked: false }); const p = props.get(id); if (p) p.spot = null; }
// Turns a thing that is aimed so that its front looks along x, z.
function faceTo(t, x, z) { const g = t.prop && isAimed(t.prop) && frontOf(t.prop); if (!g) return false; t.object.quaternion.setFromAxisAngle(new THREE.Vector3(0, 1, 0), Math.atan2(g.z, g.x) - Math.atan2(z, x)); return true; }
function offerTick(dt) {
  for (const [id, o] of offers) {
    const t = thing(id); if (!t || held.has(id) || bearer.holding === id || falling.has(id) || lifted.has(id)) { offers.delete(id); continue; }
    const aside = seconds() - o.at > 20 && o.asked, to = nearSpot(o.i, o.n); to.y += t.half; if (aside) { const f = new THREE.Vector3(-Math.sin(yaw), 0, -Math.cos(yaw)); to.addScaledVector(new THREE.Vector3(-f.z, 0, f.x), .42).setY(to.y - .16); }                 // nobody took it: it keeps out of the way, but near
    const m = middle(t), far = m.distanceTo(to); if (far > .5) o.go = true; else if (far < .03) o.go = false; if (o.go) m.lerp(to, Math.min(1, dt * 4)); setMiddle(t, m.x, m.y + Math.sin(seconds() * 2.2 + o.i) * .0006, m.z); { const a = yaw + .6; faceTo(t, -Math.sin(a), -Math.cos(a)); }          // its side is seen, and it does not point at the player
    const wait = seconds() - o.at; if (!o.asked && wait > 24 && !voice.held && !voice.now) { o.asked = true; if (o.i === 0 && nagged < 2) { nagged++; botSay(`${nameOf(id)}还在你面前。${Guide.take(byHand())}`); } } 
  }
}
// Says that it is there, how it is taken and how it is used. The function is known some seconds later than the thing itself.
const explained = new Map();
async function greet(made, c, near) {
  const p = made[0]; if (!p) return; const name = c.zh || nameOf(p.id); if (near) { botSay(Guide.arrived(name, made.length > 1, byHand(), lessons < 3)); lessons++; }
  const cards = await Promise.all(made.map(q => giveCard(q, c.said || ''))), k = cards[0]; if (!props.has(p.id) || !k) return;
  if (k.powers.length) { for (const q of made) explained.set(q.id, seconds()); botSay(Guide.usage(name, k.tells, byHand())); } else if (k.edible && !k.missing) botSay(Guide.eat(name, byHand())); else if (!c.model && !k.missing) botSay(Guide.plain(name));
  if (c.job && working.has(c.job)) botSay(Guide.making);
}
// The first time a thing is in the hand the player hears what it does, unless that was said a moment ago.
function firstTaken(id) { if (blocks.has(id) && !explained.has(id)) { explained.set(id, 0); return botSay(`${nameOf(id)}拿到了。`); } const k = (props.get(id) || {}).card, was = explained.get(id); if (!k || !k.tells || props.get(id).role === 'note' || was === 0) return; explained.set(id, 0); botSay(was && seconds() - was < 40 ? `${nameOf(id)}拿到了。` : `${nameOf(id)}拿到了。${Guide.use(k.tells, byHand())}`); }
// The player is stuck: service/helping.py says about what.
let known = false, shy = -99;
function introduce() { if (known) return; known = true; setTimeout(() => { wave = seconds(); botSay(Guide.hello(BOT.name)); }, 900); }
function touchBot() { if (seconds() - shy < 8) return; shy = seconds(); wave = seconds(); botSay(['我是沐沐，不用拿我。你说要什么，我变给你。', '哎，别抓我，我自己会走。要我搬东西就说一声。', '我在呢。想让我做什么？'][Math.floor(Math.random() * 3)]); }
let wave = -99;
const means = () => headset.on ? web && !web.hears ? 'board' : 'say' : web && !camOn ? 'page' : 'say';
function help(c) {
  if (c.about === 'robot') { wave = seconds(); return botSay(Guide.robot(BOT.name)); }
  if (c.about === 'goal') { const b = tale && tale.beat; return botSay(world && b && b.goal ? goalOf(b) + '。' : world ? Guide.over[means()] : Guide.free[means()]); }
  if (c.about === 'put') { const m = [...held.keys()][0]; return m ? putAway(m, false) : botSay('你手里现在没有东西。想放下手里的，就张开手停在桌子前，或者说，放下。'); }
  const mine = [...held.keys()][0], id = c.target && thing(c.target) ? c.target : mine || (locked && thing(locked.id) ? locked.id : '') || [...props.keys()].filter(i => !FIXED.includes(props.get(i).role)).pop() || '';
  if (!id) return botSay('你面前还没有道具。想要什么就告诉我，比如，来一把冰冻枪。'); const p = props.get(id), k = p && p.card, name = nameOf(id), how = k && k.tells ? Guide.use(k.tells, byHand()) : p ? Guide.plain(name) : `${name}可以拿起来，也可以扔。`; explained.set(id, seconds());
  if (held.has(id)) return botSay(`${name}就在你手里。${how}`);
  if (p && p.story && FIXED.includes(p.role)) return botSay(`${name}在${{ box: '左边的地上', goal: '左边', place: '前面的地上' }[p.role]}，不用拿起来。${p.open ? '它已经打开了。' : k.tells + '。'}`);
  if (bearer.holding === id) return botSay(`${name}在我手里，伸手来拿就行。`);
  offer(id); botSay(c.about === 'use' ? `${how}我把${name}拿到你面前了，${Guide.take(byHand())}` : `${name}我拿到你面前了。${Guide.take(byHand())}`);
}
async function giveCard(prop, text) {
  const name = prop.model || prop.name, key = name + '|' + text; if (!cards.has(key)) cards.set(key, fetch('/v1/card', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Linchang-Token': token }, body: JSON.stringify({ name, text, manifest: MANIFEST }) }).then(r => r.json()).then(c => c.error ? null : c).catch(() => null));
  const first = cards.get(key).told !== true; cards.get(key).told = true; const c = await cards.get(key); if (!c || !props.has(prop.id)) return null; prop.card = c; if (!first) return c;
  if (c.powers.length) say(`「${esc(nameOf(prop.id))}」有功能了：${esc(c.tells)}`, 'say'); if (c.missing) botSay(`这个游戏里做不到${c.missing}，先当摆设。`); return c;
}
const playerFx = {}, charFx = {}; const on = (o, k) => o[k] && o[k].until > performance.now() ? o[k] : null; const lifted = new Map();
function applyPower(w, id, card, p, from) {
  if (id.startsWith('foe_')) { slap(id); return; }
  const at = new THREE.Vector3(from.x, from.y, from.z);
  if (w.op === 'effect') sayWhat({ effect: w.effect, target: id === 'player' ? '' : id, by: card && card.id });
  if (w.op === 'effect') return execute(id === 'player' ? { op: 'effect', effect: w.effect, amount: w.amount, seconds: w.seconds } : { op: 'effect', effect: w.effect, target: id, amount: w.amount, seconds: w.seconds }, null, null, true);
  if (w.op === 'say') return botSay(w.text); if (w.op === 'spawn') { for (let i = 0; i < w.count; i++) { const a = i / w.count * 6.28, x = Math.max(-1.8, Math.min(1.8, at.x + Math.cos(a) * .3)), z = Math.max(-1.7, Math.min(2.6, at.z + Math.sin(a) * .3)); if (props.size >= MANIFEST.limits.max_props_alive) return; const q = addProp({ name: w.model, model: w.model, scale: .8 }, new THREE.Vector3(x, Math.max(at.y, .3), z), new THREE.Vector3(0, 1, 0)); drop(thing(q.id), new THREE.Vector3(Math.cos(a) * .6, 1.6, Math.sin(a) * .6)); giveCard(q, ''); } return; }
  if (w.op === 'unlock') return openBox(props.get(id)); const t = thing(id), prop = props.get(id); if (!t) return;
  if (w.op === 'push' || w.op === 'pull') { const v = middle(t).sub(at); if (w.op === 'pull') { const to = p && p.when === 'land' ? at : EYE.clone().setY(.6); v.copy(to).sub(middle(t)); } v.y = 0; if (v.length() < .05) v.set(Math.random() - .5, 0, Math.random() - .5); v.normalize().multiplyScalar(w.op === 'push' ? .9 + w.amount * .7 : .6 + w.amount * .35).setY(w.op === 'push' ? 1.4 : .9); return drop(t, v); }
  if (w.op === 'lift') { falling.delete(id); lifted.set(id, { t, until: seconds() + 4, top: middle(t).y + .35 * w.amount }); return; }
  if (!prop || prop.story) return;                                         // what the story needs cannot be made to vanish or turned into something else
  if (w.op === 'remove') { fx.sparks(middle(t), p ? p.color : '#ffffff'); return removeProp(prop); }
  if (w.op === 'tint') { prop.color = w.color; setBody(prop, prop.model, w.color, 'sphere'); } else if (w.op === 'scale') prop.holder.scale.setScalar(Math.max(.25, Math.min(3, prop.holder.scale.x * w.amount)));
  else if (w.op === 'turn') { fx.sparks(middle(t), p ? p.color : '#ffffff'); prop.model = w.model; prop.name = w.model; prop.color = ''; prop.card = null; magic.forget(id); setBody(prop, w.model, '', 'sphere'); giveCard(prop, ''); }
}

// ---------- the mouse as a hand: F takes and uses, G gives or puts down, T throws ----------
const mouseHeld = () => [...held.values()].find(h => h.mouse) || null; let poke = null;
const reachTo = id => { const m = id === 'dummy_1' ? dummy.position : flock.has(id) ? flock.get(id).g.position : middle(thing(id)); return Math.hypot(m.x - EYE.x, m.z - EYE.z); };
const isKey = (id, box) => { const a = props.get(id), b = props.get(box); return !!(a && b && a.card && b.card && b.card.lock && b.card.lock.key === a.card.id && !b.open); };
function mouseTake(id) {
  const t = thing(id); if (!t || held.has(id) || bearer.holding === id && bearer.phase !== 'offer') return; if (standsFast(props.get(id))) return; if (mouseHeld()) putKey(true); if (bearer.holding === id) setTimeout(() => bearer.taken(id, seconds())); falling.delete(id); lifted.delete(id); held.set(id, { t, side: 'mouse', path: [], mouse: true });
  magic.took(id); firstTaken(id); if (!t.prop) engine.raise('take_cube', '', seconds()); say(`拿起了${esc(nameOf(id))}`, 'rule'); locked = null; if (props.get(id) && props.get(id).role === 'note') readNote(props.get(id));
}
// A chest, a gate or a flowerpot of the story stays where it is. A flowerpot is opened instead.
function standsFast(p) { if (!p || !p.story || !FIXED.includes(p.role)) return false; if (p.role === 'place') openPlace(p); else tell(p.open ? `${p.name}已经打开了。` : `${p.name}${p.card.tells}。`, 'rule'); return true; }
const nameOf = id => { const p = props.get(id), b = blocks.get(id); return p ? p.card && p.card.zh || (CN[p.model] || [/^new_/.test(p.name) ? '新道具' : p.name])[0] : b ? b.name : id; };
function useKey() {
  if (hover.kind === 'prop' && (props.get(hover.id) || {}).role === 'place') return openPlace(props.get(hover.id)); if (!mouseHeld() && hover.id && hover.id.startsWith('foe_')) return void slap(hover.id);
  const h = mouseHeld(); if (!h) { if (hover.kind === 'prop' || blocks.has(hover.id)) reachTo(hover.id) < ARM ? mouseTake(hover.id) : tell('再走近一点才够得到。', 'err'); return; }
  const id = h.t.id, card = (props.get(id) || {}).card, to = hover.kind === 'prop' || hover.kind === 'target' ? hover.id : ''; const from = middle(h.t), aim = hit ? hit.point.clone() : from.clone().add(camera.getWorldDirection(new THREE.Vector3()).multiplyScalar(5));
  if (to && (isKey(id, to) || card && !card.powers.some(p => p.when === 'use') && card.powers.some(p => p.when === 'touch'))) { if (reachTo(to) < ARM - .2) poke = { id, to, t: 0, done: false }; else tell('再走近一点才够得到。', 'err'); return; }
  if (!isAimed(props.get(id))) echo(id); else if (web) { const n = () => (magic.counts['hit:any'] || 0) + (magic.counts['task:stopped'] || 0), before = n(); setTimeout(() => { if (n() === before && missWords++ < 3) botSay(Guide.missedClick); }, 1300); } if (!magic.use(id, seconds(), from, aim.sub(from))) botSay(card && card.tells ? Guide.use(card.tells, false) : Guide.plain(nameOf(id)));
}
// Beside a thing is meant for the thing: what lies flat or flies is hard to hit exactly. Within 40 points of its middle, or as far as it reaches.
function clickNear() {
  let best = null, least = 1e9; const all = [...[...props.keys()].map(thing), ...blocks.values()].filter(t => t && !held.has(t.id)).map(t => [t.id, middle(t), t.half, t.prop ? 'prop' : 'target']); for (const w of flock.values()) if (w.f.state === 'come') all.push([w.f.id, w.g.position.clone(), .2, 'target']); all.push(['dummy_1', dummy.position.clone(), .35, 'target']);
  for (const [id, m, r, kind] of all) { const q = m.clone().project(camera); if (q.z > 1) continue; const d = Math.hypot((q.x - mouse.x) * innerWidth / 2, (q.y - mouse.y) * innerHeight / 2), reach = Math.max(40, r / (m.distanceTo(camera.position) * Math.tan(camera.fov * Math.PI / 360)) * innerHeight / 2); if (d < reach && d < least) { least = d; best = { kind, id, name: nameOf(id), point: m }; } } return best;
}
// One click does what is meant: it takes a thing, uses what is in the hand on what was clicked, gives it, or puts it down.
function clickThing() {
  hover = pick(); if (hover.kind === 'surface' || hover.kind === 'none') { const q = clickNear(); if (q) { hover = q; hit = { point: q.point }; } } if (hit && hit.object) { let o = hit.object; while (o && o !== bot) o = o.parent; if (o) return touchBot(); } { const q = props.get(hover.id); if (led() && q && q.role === 'goal') { leader = leader || { x: charAt.x, z: charAt.z }; if (!leader.go) { leader.go = true; speak('好，我们走吧！'); fx.sound('good'); } return; } } const h = mouseHeld(); if (!h) return useKey(); const id = h.t.id, p = props.get(id), c = p && p.card, uses = !!c && c.powers.some(x => x.when === 'use');
  if (c && c.edible && !uses && !p.story) return started('eat', id); if (isAimed(p) || isKey(id, hover.id)) return useKey(); if (hover.id && hover.id.startsWith('foe_') && p && p.role === 'bait') return putKey(); if (uses) return useKey(); if (hover.id === 'dummy_1' || hover.kind === 'surface') return putKey(); useKey();
}
const ARM = web ? 9 : 2.8;                       // the web page has no legs worth the name, so everything in the room can be reached
function putKey(quiet = false) {
  const h = mouseHeld(); if (!h) return; const id = h.t.id; if (!quiet && hover.id && hover.id.startsWith('foe_') && feedThem(id)) return; if (!quiet && hover.kind === 'target' && hover.id === 'dummy_1') { if (reachTo('dummy_1') < ARM) { giveTo(id); return; } return tell('再走近一点才够得到。', 'err'); }
  held.delete(id); const q = !quiet && hit && hover.kind === 'surface' && hit.point.distanceTo(EYE) < 3.2 ? hit.point : null; if (q) setMiddle(thing(id), q.x, q.y + h.t.half + .05, q.z); drop(thing(id), new THREE.Vector3()); say(`放下了${esc(nameOf(id))}`, 'rule');
}
function throwKey() { const h = mouseHeld(); if (!h) return; const id = h.t.id; if (props.get(id) && props.get(id).role === 'bait' && quest.busy && quest.task.kind === 'guard') setTimeout(() => feedThem(id), 650); const v = (hit ? hit.point.clone() : middle(h.t).add(camera.getWorldDirection(new THREE.Vector3()).multiplyScalar(4))).sub(middle(h.t)); held.delete(id); const T = Math.max(.35, Math.min(.8, v.length() / 5)); drop(thing(id), new THREE.Vector3(v.x / T, v.y / T + 4.9 * T, v.z / T), true); say(`扔出了${esc(nameOf(id))}`, 'rule'); }
addEventListener('keydown', e => { if (e.target === $('text') || e.repeat) return; if (e.code === 'KeyF') useKey(); else if (e.code === 'KeyG') putKey(); else if (e.code === 'KeyT') throwKey(); });
function giveTo(id) {
  const p = props.get(id); held.delete(id); if (bearer.holding === id) bearer.holding = '';
  // Only what this moment of the story asks for is taken; everything else the player may still need.
  if (world && p && p.story && !(tale.beat.next || []).some(x => x.conditions.some(c => c.left === 'given:' + p.card.id))) { speak(`${p.name}？这个你先自己留着吧。`); if (byHand()) offer(id); else drop(thing(id), new THREE.Vector3(-.5, .8, .7)); return; }       // what the player still needs is not taken away
  if (!magic.give(id, 'dummy_1')) return; say(`把${esc(nameOf(id))}交给了${esc(world ? world.speaker.name : '训练假人')}`, 'rule'); fx.sparks(dummy.position.clone().setY(.6), '#ffe08a', 18, 1.2); fx.sound('good');
  if (p && (world || p.story)) removeProp(p); else if (thing(id)) drop(thing(id), new THREE.Vector3());
}
// A thing in the hand that comes against another thing works on it: a key on a box, a brush on an apple.
let touchAt = 0, over = { id: '', to: '', at: 0 }; function handTouch(now) {
  // With a webcam: held over the other thing for a moment.
  if (seen.webcam) for (const [id, h] of held) { const c = (props.get(id) || {}).card; if (h.mouse || !c) continue; const works = c.powers.some(p => p.when === 'touch'), to = works && coveredBy(id, [...someone(), ...thieves()], 3) || coveredBy(id, null, 3); if (!to || !works && !isKey(id, to)) { if (over.id === id) over = { id: '', to: '', at: 0 }; continue; } if (over.id !== id || over.to !== to) over = { id, to, at: now }; else if (now - over.at > .45) { over.at = now + 1.2; magic.touch(id, to, now); } }
  if (now < touchAt) return; touchAt = now + .12; for (const [id, h] of held) { const p = props.get(id); if (h.mouse || !p || !p.card) continue; const a = middle(thing(id)), ra = thing(id).half; for (const t of magicScene().things) if (t.id !== id && !t.held && Math.hypot(t.x - a.x, t.z - a.z) < (t.r || t.half) + ra + .05 && Math.abs(t.y - a.y) < t.half + ra + .05) magic.touch(id, t.id, now); }
}
function carryByMouse(dt) {
  const h = mouseHeld(); if (!h) { poke = null; return; } const t = thing(h.t.id); if (!t) { held.delete(h.t.id); return; } h.t = t; const at = new THREE.Vector3(.27, -.25, -.62).applyMatrix4(camera.matrixWorld);
  if (poke && poke.id === t.id) { poke.t += dt / .45; const k = Math.sin(Math.min(1, poke.t) * Math.PI), to = poke.to === 'dummy_1' ? dummy.position.clone() : thing(poke.to) ? middle(thing(poke.to)) : at; at.lerp(to, k * .85); if (poke.t >= .5 && !poke.done) { poke.done = true; magic.touch(t.id, poke.to, seconds()); } if (poke.t >= 1) poke = null; }
  setMiddle(t, at.x, at.y, at.z); t.object.rotation.set(0, yaw, 0); const to = hit ? hit.point.clone().sub(at) : new THREE.Vector3(-Math.sin(yaw), 0, -Math.cos(yaw)); faceTo(t, to.x, to.z);
}

// ---------- a made world: its things, its character, its look, its story ----------
let world = null, worldN = 0, making = false; const actor = new THREE.Group(); dummy.add(actor); const plate = web ? fx.label('训练假人', true) : null; if (plate) { plate.position.y = .62; dummy.add(plate); } const auth = () => ({ headers: { 'X-Linchang-Token': token } });
const OWN = { who_bear: '#b5793f', who_cat: '#e0964a', who_rabbit: '#e9dccb', who_bird: '#4a5a78', who_wizard: '#9a78c8', who_captain: '#d9785a', who_crown: '#e79ab0', who_robot: '#7dc8e8', who_dragon: '#6fae5c', who_snow: '#d9534a', who_cap: '#c99b6a', ghost: '#e6e4f2' };
async function makeWorld(ask) {
  if (making) return botSay('上一个故事还在做，等我一下。'); making = true; let told = '';
  try {
    for (let turn = 0; turn < 2; turn++) {
      let w = await (await fetch('/v1/world', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Linchang-Token': token }, body: JSON.stringify({ ask, manifest: MANIFEST }) })).json(); if (w.error) return botSay(w.error);
      while (!['done', 'refused'].includes(w.state)) { if (w.say && w.say !== told) botSay(told = w.say); await new Promise(ok => setTimeout(ok, 700)); w = await (await fetch('/v1/world/' + w.id, auth())).json(); if (w.error) return botSay('故事没有做出来，再说一次试试。'); }
      if (w.state === 'refused') return botSay(w.say); const tried = playWorld(w.world, Powers, Quest); window.lastWorldTry = tried; if (!tried.ok) { console.warn('a made world could not be played to the end', tried); continue; }
      say(`我先自己玩了一遍，${tried.paths} 种走法，${tried.endings.length} 个结局都到得了　${w.seconds} 秒做好`, 'bot'); w.world.id = w.id; fetch('/v1/worlds/' + w.id, { method: 'POST', ...auth() }).then(showTold).catch(() => {}); enterWorld(w.world, /没编成|编不了/.test(w.say || '') ? w.say : ''); return;
    }
    botSay('这个故事我没写通，换个说法再试一次。');
  } catch (e) { botSay('故事没有做出来：' + e.message); } finally { making = false; }
}
// A story that has been played starts again at once, with the models that have been finished since. No id: the one that is on now.
async function playAgain(id) {
  id = id || world && world.id; if (!id) { if (world) enterWorld(world); return; }
  try { const w = await (await fetch('/v1/worlds/' + id, auth())).json(); if (w.error) return botSay('这个故事找不到了。'); w.world.id = id; enterWorld(w.world); showTold(); } catch { botSay('这个故事没有打开，再说一次试试。'); }
}
async function showTold() {
  let l = []; try { l = (await (await fetch('/v1/worlds', auth())).json()).worlds || []; } catch { return; }
  $('told').hidden = !l.length; $('told').innerHTML = '玩过的故事　'; for (const w of l.slice(0, 4)) { const b = document.createElement('button'); b.textContent = w.title; b.title = w.premise; b.dataset.id = w.id; b.addEventListener('click', () => { b.blur(); playAgain(w.id); }); $('told').append(b); }
}
// Tells when a picture and then a model that were ordered are ready. Stops when the player has left that world.
async function follow(job, n, picture, model) {
  if (!job) return; let shown = false; for (;;) {
    if (n !== worldN) return; let j; try { j = await (await fetch('/v1/job/' + job, auth())).json(); } catch { return; } if (j.error) return;
    if (j.image && !shown) { shown = true; const url = URL.createObjectURL(await (await fetch(`/v1/job/${job}/image`, auth())).blob()); new THREE.TextureLoader().load(url, t => { t.colorSpace = THREE.SRGBColorSpace; if (n === worldN) picture(t); }); }
    if (j.state === 'done') { if (j.model && model && n === worldN) model(j.model); return; } if (j.state === 'failed' || j.state === 'refused') return; await new Promise(ok => setTimeout(ok, 2500));
  }
}
const BIG = { box: 1.2, key: .6, tool: .85, trick: .8, wish: .8, goal: 3.4, place: 1.1, note: .6, bait: .75, treat: .7 }, FIXED = ['box', 'goal', 'place'];
function addStory(t, x, y, z) { const p = addProp({ name: t.card.id, model: t.card.model, shape: t.shape, color: t.color, scale: BIG[t.role] || .8, job: t.card.model ? '' : t.job }, new THREE.Vector3(x, y, z), new THREE.Vector3(0, 1, 0)); p.card = t.card; p.story = true; p.name = t.card.zh; p.role = t.role; if (t.role === 'place') p.color = t.color; p.tag = fx.label(t.card.zh); scene.add(p.tag); return p; }
// first: what the player has to hear before the story begins, for example that it is not the one that was asked for
function enterWorld(w, first = '') {
  leaveWorld(false); const n = ++worldN; world = w; voice.hush(); if (first) botSay(first); if (props.size) botSay('进故事了，刚才的东西我先收起来。'); clearProps(); if (engine.rules.length) engine.clear(); for (const k of Object.keys(magic.counts)) delete magic.counts[k]; fx.look(w.look); const get = r => w.things.find(t => t.role === r);
  let c = 0; for (const b of blocks.values()) { b.home = b.home || b.object.position.toArray(); held.delete(b.id); falling.delete(b.id); setMiddle(b, -1.62 + .3 * c++, b.half, 2.55); }         // the room's own cubes make place
  clues = []; showClues(); thiefLook = null; quest.stop(); Object.assign(charAt, w.kind === 'escort' ? { x: 1.3, z: -.1 } : { x: .82, z: .35 });
  const FLOOR = { box: [[-1.3, -.45]], wish: [[-.25, .45]], goal: [[-1.5, 1.05]], place: [[-1.05, .15], [-.4, .15], [.25, .15]] }, ON = { tool: 'surface:table_1', trick: 'surface:table_1', bait: 'surface:table_1', key: 'surface:sofa_1', treat: 'surface:sofa_1' }; const nth = {};
  for (const t of w.things) {
    if (t.hidden) continue; const k = nth[t.role] = (nth[t.role] ?? -1) + 1, on = t.role === 'note' ? ['surface:sofa_1', 'surface:table_1'][k] : ON[t.role]; if (!on) { const [x, z] = (FLOOR[t.role] || [[0, .8]])[k]; addStory(t, x, 0, z); continue; }
    const p = addStory(t, 0, 5, 0), s = botSpot(on, p.id) || botSpot('surface:table_1', p.id) || botSpot('surface:sofa_1', p.id) || { x: .3 + (n % 1 + c++ * .3) % 1.2, y: thing(p.id).half, z: .7 }; setMiddle(thing(p.id), s.x, s.y, s.z); p.spot = p.holder.position.clone();
  }
  const goal = byRole('goal'); if (goal) goal.holder.rotation.y = .9;
  if (w.thief && w.thief.zh) { if (w.thief.model) loadModel(w.thief.model).then(m => { thiefLook = () => m.clone(true); }).catch(() => {}); follow(w.thief.job, n, t => { thiefLook = () => new THREE.Mesh(new THREE.PlaneGeometry(t.image.width / t.image.height, 1), new THREE.MeshBasicMaterial({ map: t, transparent: true, alphaTest: .05, side: THREE.DoubleSide, toneMapped: false })); }, name => loadModel(name).then(m => { thiefLook = () => m.clone(true); }).catch(() => {})); }
  // Seen from a little higher, so that what stands on the floor before the player is not behind the buttons.
  if (web && !headset.on) { EYE.set(0, 1.6, 2.6); yaw = 0; pitch = -.36; }
  // The character: until its picture is there, a shape with eyes and a name.
  if (plate) plate.visible = false; actor.clear(); document.body.classList.add('inworld'); const eyes = new THREE.Group(); for (const s of [-1, 1]) { const e = new THREE.Mesh(new THREE.SphereGeometry(.028, 14, 10), new THREE.MeshBasicMaterial({ color: '#111' })); e.position.set(s * .06, .2, .145); eyes.add(e); } actor.userData.color = new THREE.Color(w.look.light).lerp(new THREE.Color('#ff8a7a'), .45); const figure = buildShape(w.speaker.shape, OWN[w.speaker.shape] || actor.userData.color); if (figure) { fit(figure, .95); figure.rotation.y = Math.PI; figure.position.y = -.41; actor.add(figure); } else actor.add(eyes); dummy.material.visible = !figure; const tag = fx.label(w.speaker.name, true); tag.position.y = .62; dummy.add(tag); actor.userData.tag = tag; const target = MANIFEST.targets.find(t => t.id === 'dummy_1'); target.name = w.speaker.name; target.words = [w.speaker.name, '他', '她']; dummy.userData.target.name = w.speaker.name;
  const dress = name => loadModel(name).then(m => { if (n !== worldN) return; fit(m, .95); const g = new THREE.Group(); g.add(m); g.position.y = -.41; actor.clear(); actor.add(g); dummy.material.visible = false; }).catch(() => {});
  if (w.look.picture) new THREE.TextureLoader().load(w.look.picture, t => n === worldN && fx.setWindow(t)); if (w.speaker.model) dress(w.speaker.model);          // a world that was kept, with everything already made
  follow(w.look.job, n, t => fx.setWindow(t), null);
  follow(w.speaker.job, n, t => { const k = t.image.width / t.image.height, m = new THREE.Mesh(new THREE.PlaneGeometry(.95 * k, .95), new THREE.MeshBasicMaterial({ map: t, transparent: true, alphaTest: .05, side: THREE.DoubleSide, toneMapped: false })); m.position.y = .065; actor.clear(); actor.add(m); dummy.material.visible = false; },
    dress);
  $('worldname').textContent = w.title; beginStory(w.story);
}
function leaveWorld(back = true) {
  if (!world) return; quest.stop(); clues = []; showClues(); world = null; worldN++; for (const p of [...props.values()]) if (p.story) removeProp(p, true); fx.look(null); actor.clear(); if (plate) plate.visible = true; document.body.classList.remove('inworld'); dummy.material.visible = true; if (actor.userData.tag) dummy.remove(actor.userData.tag); const target = MANIFEST.targets.find(t => t.id === 'dummy_1'); target.name = '训练假人'; target.words = ['假人']; dummy.userData.target.name = '训练假人'; $('worldname').textContent = ''; dummy.rotation.set(0, 0, 0); for (const b of blocks.values()) if (b.home) { setMiddle(b, ...b.home); b.home = null; } if (back) { if (web) { tale = null; $('story').innerHTML = ''; speech.hidden = true; speechUntil = 0; } else startStory('/sim/story_gate.json'); }
}
function openBox(prop, again = false) {
  if (!prop || prop.open && !again) return; prop.open = true; const t = thing(prop.id), m = middle(t); fx.run('burst', { x: m.x, y: m.y, z: m.z, radius: .7, color: '#ffd166' }); fx.sound('open'); fx.run('light', { id: prop.id, color: '#ffd166', range: 2, seconds: 12 }); if (prop.role === 'goal') { prop.holder.rotation.y += 1.1; return; } const inside = prop.card.lock.inside; say(`${esc(nameOf(prop.id))}打开了`, 'rule');
  const t2 = world && world.things.find(x => x.card.id === inside.card); if (t2) { const p = addStory(t2, m.x, m.y + t.half + .1, m.z); lifted.set(p.id, { t: thing(p.id), until: seconds() + 2.2, top: m.y + t.half + .35, then: new THREE.Vector3(.5, .8, 1.1) }); } else if (inside.model) applyPower({ op: 'spawn', model: inside.model, count: inside.count }, '', prop.card, null, m);
}
function worldTick(dt, now) {
  lead(dt); if (world) questTick(dt, now); zoneTick(now); if (seconds() - markedAt > .15) markPlace.visible = false; offerTick(dt); carryByMouse(dt); handTouch(now); magic.tick(now, dt, [...held.keys()]); for (const [id, l] of lifted) { const t = thing(id); if (!t || held.has(id) || bearer.holding === id) { lifted.delete(id); continue; } const m = middle(t); setMiddle(t, m.x, m.y + (l.top + Math.sin(now * 2.2) * .03 - m.y) * Math.min(1, dt * 2.5), m.z); t.object.rotation.y += dt; if (now > l.until) { lifted.delete(id); t.object.rotation.set(0, 0, 0); drop(t, l.then || new THREE.Vector3()); } }
  fx.tick(dt, now, id => { const t = thing(id); return t && (!props.get(id) || props.has(id)) ? middle(t) : null; }); for (const p of props.values()) if (p.tag) { const m = middle(thing(p.id)); p.tag.position.set(m.x, m.y + thing(p.id).half + .09, m.z); p.tag.visible = !(mouseHeld() && mouseHeld().t.id === p.id); }
  const h = mouseHeld(), id = h ? h.t.id : [...held.keys()][0], c = id && (props.get(id) || {}).card, text = id ? `手里是${nameOf(id)}。${c && c.tells ? c.tells + '。' : ''}` + (h ? '<kbd>F</kbd> 用　<kbd>G</kbd> 放下或交给对方　<kbd>T</kbd> 扔' : '') : hover.kind === 'prop' || blocks.has(hover.id) ? `<kbd>F</kbd> 拿起${esc(nameOf(hover.id))}` : ''; if (text !== worldTick.text) { worldTick.text = text; $('inhand').innerHTML = text; $('inhand').hidden = !text; }
}
// ---------- thieves, a companion on the way, and things to find: what quest.js decides, shown and played ----------
// On the web page nobody walks ahead of the character. A click on the gate sends an unseen leader there, a little at a time, and the character goes after it as it would after the player.
let leader = null; const led = () => web && !camOn && !headset.on && !!world && !!quest.task && quest.task.kind === 'escort';
function questScene() { const s = botScene(); if (led()) { leader = leader || { x: charAt.x, z: charAt.z, go: false }; s.player = { x: leader.x, z: leader.z }; } return s; }
function lead(dt) { if (!led()) { leader = null; return; } if (!leader || !leader.go) return; const g = quest.task.goal, dx = g.x - leader.x, dz = g.z - leader.z, far = Math.hypot(dx, dz); if (far < .25 || Math.hypot(leader.x - charAt.x, leader.z - charAt.z) > 1.25) return; const k = Math.min(far, .6 * dt) / far; leader.x += dx * k; leader.z += dz * k; }
const quest = new Quest({ scene: questScene, where: whereIs, move(x, z) { charAt.x = x; charAt.z = z; }, count: n => magic.count(n), fx: questFx }); const flock = new Map(); const charAt = { x: .82, z: .35 }; let clues = [];
const storyProp = id => [...props.values()].find(p => p.story && p.card.id === id); const byRole = r => [...props.values()].find(p => p.story && p.role === r);
function whereIs(id) { if (id === 'character') return { x: charAt.x, y: .55, z: charAt.z }; const p = storyProp(id); if (!p) return null; const m = middle(thing(p.id)); return { x: m.x, y: m.y, z: m.z }; }
function questFx(kind, f) {
  if (kind === 'foe') { const g = new THREE.Group(), body = thiefLook ? thiefLook() : buildShape(world.thief.shape, '#6a5b8f'); fit(body, .3); body.position.y -= .14; g.add(body); g.position.set(f.x, f.y, f.z); g.userData.target = { id: f.id, name: world.thief.zh }; scene.add(g); pickable.push(g); flock.set(f.id, { g, f, body, t: 0 }); fx.sound('beam'); if (seconds() - calledAt > 7) { calledAt = seconds(); botSay(`${sideOf(f.x, f.z)}来了一个${world.thief.zh}！`); } return; }
  const w = f && flock.get(f.id);
  if (kind === 'gone' && w) { scene.remove(w.g); pickable.splice(pickable.indexOf(w.g), 1); flock.delete(f.id); } else if (kind === 'stopped' && w) { fx.sparks(w.g.position, '#ffffff', 12, 1.5); fx.sound('hit'); }
  else if (kind === 'took' && w) { fx.sparks(w.g.position, '#ff7b54', 16, 1.6); fx.sound('burst'); if (quest.task && quest.task.kind === 'guard' && quest.lost <= quest.task.most) botSay(Guide.stolen); } else if (kind === 'fed') { for (const x of flock.values()) fx.sparks(x.g.position, '#ff9fd0', 16, 1); fx.sound('good'); }
  else if (kind === 'wait') speak('等等我，别走那么快！'); else if (kind === 'scared') { speak(`哇，${world.thief.zh}！别过来！`); charFx.scareStill = { until: performance.now() + 2200 }; }
  else if (kind === 'right') { const p = storyProp(f); if (p) { p.open = true; openBox(p, true); } } else if (kind === 'wrong') { const p = storyProp(f); if (p) { p.open = true; const m = middle(thing(p.id)); fx.sparks(m, '#9aa0ad', 14, .8); fx.sound('empty'); tell(`${p.name}是空的。`, 'rule'); p.holder.rotation.z = .5; } }
}
const slap = id => quest.hit(id, seconds());
function openPlace(p) { if (reachTo(p.id) > ARM) return tell('再走近一点才够得到。', 'err'); if (!quest.open(p.card.id, seconds()) && !p.open) tell('先听听它怎么说。', 'rule'); }
function readNote(p) { const text = quest.look(p.card.id, seconds()); if (!text) return; if (!clues.includes(text)) clues.push(text); botSay(`${p.name}上写着：${text}`); showClues(); }
function showClues() { $('clues').hidden = !clues.length; $('clues').innerHTML = '<b>线索</b>' + clues.map(c => `<div>${esc(c)}</div>`).join(''); }
function feedThem(id) { const p = props.get(id); if (!p || p.role !== 'bait' || !quest.feed(seconds())) return false; held.delete(id); removeProp(p); return true; }
const swing = { left: null, right: null }; let waitFrom = 0, calledAt = -99;
function questTick(dt, now) {
  const talking = voice.held || voice.speaking || voice.now, explaining = talking && now - waitFrom < 14; if (!talking) waitFrom = now; if (quest.busy && explaining && (voice.held || !flock.size)) quest.wait(dt); else quest.tick(now, dt); for (const w of flock.values()) { w.t += dt; w.g.position.set(w.f.x, w.f.y + Math.sin(w.t * 5) * .05, w.f.z); w.g.rotation.y = Math.atan2(w.f.ax, w.f.az); w.g.rotation.z = Math.sin(w.t * 11) * .14; w.g.scale.setScalar(w.f.state === 'took' ? 1.25 : 1); }
  for (const side of ['left', 'right']) { const j = seen[side]; if (!j) { swing[side] = null; continue; } const a = V3(j[0]).add(V3(j[6])).multiplyScalar(.5);
    if (seen.webcam) { const q = a.clone().project(camera), was = swing[side], fast = was ? Math.hypot((q.x - was.x) * camera.aspect, q.y - was.y) / Math.max(now - was.t, .001) : 0; swing[side] = { x: q.x, y: q.y, t: now }; const id = fast > 1.1 && covered(a.toArray(), thieves(), 5), mine = [...held.entries()].find(([, x]) => x.side === side); if (id && !(mine && feedThem(mine[0]))) slap(id); } for (const w of flock.values()) if (w.f.state === 'come' && a.distanceTo(w.g.position) < .2) { const h = [...held.entries()].find(([, x]) => x.side === side); if (!(h && feedThem(h[0]))) slap(w.f.id); } }
  const t = quest.task, live = quest.busy && t.kind !== 'find', text = !live ? '' : t.kind === 'rest' ? `歇一下，还有 ${Math.ceil(quest.left(now))} 秒` : t.kind === 'guard' ? `还要守 ${Math.ceil(quest.left(now))} 秒，被拿走 ${quest.lost} 次，最多 ${t.most} 次` : `带它到${byRole('goal') ? byRole('goal').name : '门口'}，被吓到 ${quest.lost} 次，最多 ${t.most} 次`; if (questTick.text !== text) { questTick.text = text; $('task').textContent = text; $('task').hidden = !text; }
}
let thiefLook = null;
// Where the character stands and how it moves: it faces the player, and shows what has been done to it.
let scaredTo = 0; function moveDummy(now, dt) {
  const frozen = now < frozenUntil; if (!world) { if (!frozen) dummyT += dt; dummy.position.set(1.2 + Math.sin(dummyT * 0.9) * 0.5, 0.41 * dummy.scale.y, 0.4); } else dummy.position.set(charAt.x, .41 * dummy.scale.y + (frozen ? 0 : Math.abs(Math.sin(now / 700)) * .012), charAt.z); if (on(charFx, 'scareStill')) dummy.position.x += Math.sin(now / 22) * .014;
  const sleep = on(charFx, 'sleep'), spin = on(charFx, 'spin'), dance = on(charFx, 'dance'), scare = on(charFx, 'scare'); scaredTo += ((scare ? 1 : 0) - scaredTo) * Math.min(1, dt * 5); if (scaredTo > .01) { dummy.position.x += (1.62 - dummy.position.x) * scaredTo; dummy.position.z += (-.35 - dummy.position.z) * scaredTo; if (scare) dummy.position.x += Math.sin(now / 25) * .012; }
  const face = Math.atan2(EYE.x - dummy.position.x, EYE.z - dummy.position.z); if (spin && !frozen) dummy.rotation.set(0, dummy.rotation.y + dt * 9, Math.sin(now / 200) * .15); else { dummy.rotation.y = world ? face : 0; dummy.rotation.z = dance ? Math.sin(now / 130) * .28 : 0; dummy.rotation.x = 0; if (dance) dummy.position.y += Math.abs(Math.sin(now / 130)) * .1; }
  if (sleep) { dummy.rotation.z = 1.25; dummy.position.y = .2 * dummy.scale.y; if (now % 900 < dt * 1000) { const z = fx.label('Z'); z.position.set(dummy.position.x, .6, dummy.position.z); z.scale.multiplyScalar(.8); fx.add(z, 1.4, (e, k, d) => { e.o.position.y += d * .35; e.o.material.opacity = 1 - k; }); } }
  dummy.material.color.set(frozen ? '#9fd8ff' : world ? actor.userData.color : '#e86878'); actor.traverse(o => { if (o.isMesh && o.material.emissive) o.material.emissive.set(frozen ? '#2f7fae' : '#000000'); if (o.isMesh && o.material.color && o.material.map) o.material.color.set(frozen ? '#8fd0ff' : '#ffffff'); });
}

// ---------- the hands in the room ----------
const drawn = {}; const BONES = [[0, 1], [1, 2], [0, 3], [3, 4], [4, 5], [0, 6], [6, 7], [7, 8], [0, 9], [9, 10], [10, 11], [0, 12], [12, 13], [13, 14], [3, 6], [6, 9], [9, 12]];
for (const side of ['left', 'right']) {
  const g = new THREE.Group(); g.visible = false; const m = new THREE.MeshStandardMaterial({ color: '#f1c9a5', roughness: 0.7, transparent: true, opacity: 0.85 });
  // The real hand is always seen in front in mixed reality, so the drawn one is not hidden by what it holds.
  m.depthTest = false; g.renderOrder = 5;
  const balls = Array.from({ length: 15 }, (_, i) => { const b = new THREE.Mesh(new THREE.SphereGeometry(i ? 0.009 : 0.018, 12, 8), m); b.renderOrder = 5; g.add(b); return b; });
  const bones = BONES.map(() => { const b = new THREE.Mesh(new THREE.CylinderGeometry(0.008, 0.008, 1, 8), m); b.renderOrder = 5; g.add(b); return b; }); scene.add(g); drawn[side] = { g, m, balls, bones };
}
function drawHands() {
  for (const side of ['left', 'right']) {
    const d = drawn[side], j = seen[side]; d.g.visible = !!j; if (!j) continue; d.balls.forEach((b, i) => { b.position.set(...j[i]); b.scale.setScalar(headset.on ? 1.35 : 1); });
    d.m.color.set(hands.holds(side) ? '#9be29b' : hands.reach(side) ? '#ffd166' : '#f1c9a5');
    BONES.forEach(([a, b], i) => { const p = V3(j[a]), q = V3(j[b]), v = q.clone().sub(p), n = Math.max(v.length(), 1e-5); d.bones[i].position.copy(p).addScaledVector(v, 0.5); d.bones[i].scale.set(headset.on ? 1.5 : 1, n, headset.on ? 1.5 : 1); d.bones[i].quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), v.divideScalar(n)); });
  }
}
function onHand(e, now) {
  handLog.push(e); if (handLog.length > 400) handLog.shift(); if (e.type !== 'carry') trace(`${e.type} ${e.side} ${e.id ? nameOf(e.id) : ''} ${e.name}` + (e.type === 'drop' ? ` speed ${hands.side[e.side].speed.toFixed(1)}` : ''));
  if (e.type === 'talk_start') { talkOver = [hands.reach(e.side), covered(e.point)].find(i => i && i !== 'robot') || ''; startTalk(); } else if (e.type === 'talk_end') stopTalk(); else if (e.type === 'talk_cancel') cancelTalk();
  else if (e.type === 'tap') lockHover();
  else if (e.type === 'grab' || e.type === 'pass') take(e);
  else if (e.type === 'carry') followHand(e, now);
  else if (e.type === 'use') started('trigger', e.id);
  else if (e.type === 'pick') { if (props.has(e.id) && !props.get(e.id).story) { held.delete(e.id); collect(props.get(e.id)); } else letGo(e.id); }
  else if (e.type === 'drop') letGo(e.id, e.name); else if (['shake', 'swing', 'squeeze'].includes(e.type)) started(e.type, e.id);
  else if (e.type === 'pose') {
    if (engine.pending && e.name === 'thumbs_up') { const r = engine.confirm(seconds()); if (r) { tell('好，规则加上了。', 'rule'); rulesChanged('rule_added', r); } }
    else if (engine.pending && e.name === 'thumbs_down') { engine.decline(); tell('好，这条规则不加。', 'rule'); }
    else engine.raise('gesture_' + e.name, '', seconds());
  }
}
const handLog = [], tracing = [];
// The names of what the hands did go to a file on this machine, so that a try can be looked at afterwards.
function trace(what) { tracing.push(what); if (tracing.length === 1) setTimeout(() => { const rows = tracing.splice(0); fetch('/sim/trace', { method: 'POST', headers: { 'X-Linchang-Token': token }, body: JSON.stringify(rows) }).catch(() => {}); }, 1500); }
addEventListener('error', e => trace('error ' + e.message));
async function handsOn() {
  if (!web && await headsetHere()) return enterHeadset().catch(e => say('没有进入混合现实：' + esc(e.message), 'err'));
  if (camOn) { camOn = false; hands.talks = true; if (rec && rec.heard) cancelTalk(); $('cam').hidden = true; $('hands').classList.remove('on'); micClose(); useHands(performance.now() / 1000, null, null); $('video').srcObject?.getTracks().forEach(t => t.stop()); return; }
  let stream; try { stream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 360, facingMode: 'user' } }); }
  // Without a camera one still plays, by voice or by typing.
  catch (e) { say('摄像头不可用：' + esc(e.message), 'err'); if (!web) return introduce(); micReady().catch(() => {}); if (!known) { known = true; setTimeout(() => { wave = seconds(); botSay(Guide.noCamera); }, 900); } return; }
  micReady().catch(e => say('麦克风不可用：' + esc(e.message), 'err'));
  camOn = true; hands.talks = false; introduce(); $('cam').hidden = false; $('hands').classList.add('on'); const v = $('video'); v.srcObject = stream; await v.play();
  const shot = document.createElement('canvas'), g = shot.getContext('2d'), bones = $('bones');
  while (camOn) {
    const t0 = performance.now(); shot.width = 640; shot.height = Math.round(640 * v.videoHeight / Math.max(v.videoWidth, 1)); g.drawImage(v, 0, 0, shot.width, shot.height);
    const jpeg = await new Promise(ok => shot.toBlob(ok, 'image/jpeg', 0.7));
    try {
      const d = web ? await web.find(v) : await (await fetch('/sim/hands', { method: 'POST', headers: { 'X-Linchang-Token': token }, body: jpeg })).json();
      if (d.error) { say(esc(d.error), 'err'); handsOn(); return; }
      takeFrame(t0 / 1000, d); drawBones(bones, d, shot.width / shot.height);
      $('handinfo').textContent = [seen.left && '左手 ' + (GESTURE_NAME[poseOf(seen.left)] || ''), seen.right && '右手 ' + (GESTURE_NAME[poseOf(seen.right)] || '')].filter(Boolean).join('　') || '没有看到手';
      seen.ms = Math.round(performance.now() - t0);
    } catch (e) { say('手势服务没有响应：' + esc(e.message), 'err'); handsOn(); return; }
    await new Promise(requestAnimationFrame);
  }
}
// Turns what the hand finder returned into hands in the room. A webcam gives no depth, so the distance comes from how large the hand looks:
// the bones of the palm have known lengths, and the one that looks longest is the one least tilted away. Reaching toward the screen
// reaches into the room; where the hand rests (the farthest it has been lately) is 50 cm in front of the player.
const FOCAL = 0.5 / Math.tan(32 * Math.PI / 180), PALM = [[0, 6, 0.095], [0, 3, 0.095], [0, 12, 0.088], [3, 12, 0.065]]; const depth = { left: 0, right: 0, rest: 0 };
function toRoom(side, j, aspect) {
  const f = FOCAL * aspect; const d = Math.min(...PALM.map(([a, b, m]) => f * m / Math.max(Math.hypot(j[a][0] - j[b][0], j[a][1] - j[b][1]), 1e-4)));
  depth[side] = depth[side] ? depth[side] + (d - depth[side]) * 0.35 : d; const z = depth[side]; depth.rest = depth.rest ? Math.max(z, depth.rest - 0.0004) : z;
  // Where the palm is in the camera's picture is where it is on the screen, whatever the guess of its distance does while the hand opens and closes. The middle two
  // thirds of the picture reach the whole screen.
  const forward = Math.min(1.15, 0.5 + (depth.rest - z) * 1.8), k = z / f, turn = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), yaw), m = [(j[0][0] + j[6][0]) / 2, (j[0][1] + j[6][1]) / 2], unit = 2 * 1.5 * forward * Math.tan(camera.fov * Math.PI / 360);
  const at = new THREE.Vector3((m[0] - aspect / 2) * unit, (m[1] - 0.5) * unit, -forward).applyAxisAngle(new THREE.Vector3(1, 0, 0), pitch);
  return j.map(p => new THREE.Vector3((p[0] - m[0]) * k, (p[1] - m[1]) * k, 0).add(at).applyQuaternion(turn).add(EYE).toArray());
}
function takeFrame(now, d) {
  seen.aspect = d.aspect; const flat = { left: null, right: null }, room = { left: null, right: null };
  for (const h of d.hands.filter(h => h.weakest > 0.2).sort((a, b) => b.confidence - a.confidence)) {
    const j = h.joints.map(([x, y]) => [(1 - x) * d.aspect, y, 0]); let side = h.side || (j[0][0] / d.aspect > 0.5 ? 'right' : 'left');
    if (flat[side]) side = side === 'left' ? 'right' : 'left'; if (!flat[side]) { flat[side] = j; room[side] = toRoom(side, j, d.aspect); }
  }
  if (d.face && d.face.length === 3) seen.face = { x: (1 - d.face[0]) * d.aspect, low: d.face[1], top: d.face[2], at: performance.now() / 1000 }; seen.flat = flat;
  useHands(now, room.left, room.right, flat);
}
function drawBones(c, d, aspect) {
  c.width = 300; c.height = Math.round(300 / aspect); const g = c.getContext('2d'); g.fillStyle = '#ffd166'; g.strokeStyle = '#ffd166';
  for (const h of d.hands) for (const base of [0, 3, 6, 9, 12]) {
    g.beginPath(); const pts = base ? [0, base, base + 1, base + 2] : [0, 1, 2];
    pts.forEach((k, i) => { const [x, y] = h.joints[k]; g[i ? 'lineTo' : 'moveTo'](x * c.width, (1 - y) * c.height); }); g.stroke();
    pts.forEach(k => { const [x, y] = h.joints[k]; g.fillRect(x * c.width - 2, (1 - y) * c.height - 2, 4, 4); });
  }
}
$('hands').addEventListener('click', handsOn); $('sample').addEventListener('click', async e => { e.target.blur(); enterWorld(await (await fetch('/sim/worlds/pirate.json')).json()); });

// ---------- walking: W A S D, where a headset would simply follow the player's steps ----------
const keys = new Set(); addEventListener('keydown', e => { if (e.target !== $('text') && /^(Key[WASDC]|Arrow\w+)$/.test(e.code)) keys.add(e.code); }); addEventListener('keyup', e => keys.delete(e.code)); addEventListener('blur', () => keys.clear());
const SOLID = [[0.6, -0.9, 1.2, 0.6], [-1.1, -1.55, 1.6, 0.85]];             // the table and the sofa, which the player walks around
function walk(dt) {
  yaw += ((keys.has('ArrowLeft') ? 1 : 0) - (keys.has('ArrowRight') ? 1 : 0)) * 1.6 * dt; pitch = Math.max(-1.2, Math.min(0.6, pitch + ((keys.has('ArrowUp') ? 1 : 0) - (keys.has('ArrowDown') ? 1 : 0)) * dt));
  EYE.y += ((keys.has('KeyC') ? 0.95 : 1.6) - EYE.y) * Math.min(1, 8 * dt);
  const f = (keys.has('KeyW') ? 1 : 0) - (keys.has('KeyS') ? 1 : 0), r = (keys.has('KeyD') ? 1 : 0) - (keys.has('KeyA') ? 1 : 0); if (!f && !r) return;
  const n = Math.hypot(f, r), s = 1.5 * (on(playerFx, 'fast') ? on(playerFx, 'fast').amount : 1) * dt / n, dx = (-Math.sin(yaw) * f + Math.cos(yaw) * r) * s, dz = (-Math.cos(yaw) * f - Math.sin(yaw) * r) * s;
  const free = (x, z) => Math.abs(x) < 1.8 && z > -1.8 && z < 2.8 && !SOLID.some(([cx, cz, w, d]) => Math.abs(x - cx) < w / 2 + 0.15 && Math.abs(z - cz) < d / 2 + 0.15);
  if (free(EYE.x + dx, EYE.z)) EYE.x += dx; if (free(EYE.x, EYE.z + dz)) EYE.z += dz;
}

// ---------- loop ----------
let floatY = 0, tall = 1, last = performance.now(), lastPanel = null, lastScore = 0;
function frame(now, xr) {
  if (headset.on) now = performance.now(); const dt = Math.max(0, now - last); last = now; const at = headset.on && xr ? headset.head(xr) : null;
  const w = innerWidth, h = innerHeight;
  if (!headset.on && (canvas.width !== Math.floor(w * renderer.getPixelRatio()) || canvas.height !== Math.floor(h * renderer.getPixelRatio()))) { renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); }
  if (jumpStart) { const t = (now - jumpStart.t) / 900; jumpY = t >= 1 ? 0 : jumpStart.h * 4 * t * (1 - t); if (t >= 1) jumpStart = null; }
  if (!headset.on) walk(Math.min(dt, 100) / 1000); else if (at) { EYE.copy(at.eye); yaw = at.yaw; pitch = at.pitch; } voice.tick(); fall(Math.min(dt, 50) / 1000); drawBot(Math.min(dt, 100) / 1000); drawSpeech();
  { const f = on(playerFx, 'float'), z = on(playerFx, 'size'); floatY += ((f ? Math.min(1.1, f.amount) + Math.sin(now / 600) * .05 : 0) - floatY) * Math.min(1, dt / 500); tall += ((z ? Math.max(.25, Math.min(1.55, z.amount)) : 1) - tall) * Math.min(1, dt / 350); }
  // In a headset the picture must follow the head and nothing else. What lifts the player makes the things of the game sink a little there; the real room stays still.
  if (headset.on) { headset.raise((jumpY + floatY) * .5); if (at) { camera.position.copy(EYE); camera.quaternion.copy(at.turn); camera.updateMatrixWorld(); } inHeadset(xr, now / 1000, Math.min(dt, 100) / 1000); } else { camera.position.set(EYE.x, EYE.y * tall + jumpY + floatY, EYE.z); camera.rotation.set(pitch, yaw, 0, 'YXZ'); camera.updateMatrixWorld(); }
  if (grownUntil && now > grownUntil) { dummy.scale.setScalar(1); grownUntil = 0; }
  moveDummy(now, Math.min(dt, 100) / 1000); hover = pick(); worldTick(Math.min(dt, 100) / 1000, now / 1000);
  engine.tick(now / 1000); if (tale) tale.tick(now / 1000);
  drawRings(); drawDot(); for (const p of props.values()) if (p.body && p.body.userData.card) p.body.rotation.y = yaw;           // the picture faces the player
  const panel = engine.rules.map(x => `<div class="${x.off ? 'off' : ''}">${esc(x.name)}　${esc(x.text)}　已触发 ${x.fired} 次${x.off ? '　' + ({ done: '已完成', error: '出错停用', too_fast: '过快停用' }[x.off] || '') : ''}</div>`).join('')
    + (engine.pending ? `<div class="wait">等你确认：${esc(engine.pending.text)}　说“就这样”或“不要”</div>` : '');
  if (panel !== lastPanel) { lastPanel = panel; $('rules').innerHTML = `<b>规则 ${engine.rules.length} 条　分数 ${score}</b>` + (panel || '<div class="off">还没有规则。试试「每次捡到星星就让我跳一下」</div>'); }
  else if (score !== lastScore) { lastScore = score; lastPanel = ''; }
  if ((rec || web && (camOn || headset.on)) && hover.kind !== 'none') { samples.push({ p: hover, dt }); if (samples.length > 900) samples.shift(); }
  $('point').textContent = describe(hover) + (locked ? '　已锁定 ' + describe(locked) : '') + (lockedPlace ? '　位置 ' + describe(lockedPlace) : '');
  renderer.render(scene, camera);
}

// ---------- the same room in a headset ----------
const headset = new Headset({ renderer, scene, z: 1.6, hide: surfaces.filter(s => ['floor', 'wall'].includes(s.label)).map(s => s.mesh), choose: chosen,
  left(told) { dispatchEvent(new Event('headsetleft')); showTrip(told); useHands(performance.now() / 1000, null, null); hands.talks = !camOn; micClose(); solidHands(false); camera.fov = 62; camera.near = .05; EYE.set(0, 1.6, 2.4); yaw = 0; pitch = -.22; canvas.width = 1; } });
// The real hand is seen anyway. The drawn one only hides what lies behind it, so that a cup is in the hand and not in front of it.
function solidHands(yes) { for (const d of Object.values(drawn)) { Object.assign(d.m, { colorWrite: !yes, depthTest: yes, depthWrite: true, transparent: !yes }); d.m.needsUpdate = true; for (const o of [...d.balls, ...d.bones]) o.renderOrder = yes ? -10 : 5; } }
let blind = 0;
async function enterHeadset() {
  await headset.enter(); hands.talks = false; solidHands(true); voice.wake(); blind = seconds() + 10; if (!bearer.holding) Object.assign(bearer, { x: -1.05, z: .1 }); let heard = web ? !!web.hears : true;
  // Who cannot be heard is shown the board at once, without the promise that one only has to speak.
  // A browser may say that it hears and then fail every time, which shows within two seconds.
  let met = false; const deaf = () => { heard = false; if (web) web.hears = false; if (met) botSay(Guide.deaf); }; setTimeout(() => { met = true; if (heard) return introduce(); if (known) return botSay(Guide.deaf); known = true; wave = seconds(); botSay(Guide.board(BOT.name)); }, heard ? 1500 : 900); if (heard && web) web.listen({ always: true, busy: () => !!voice.speaking || !!voice.now, start: () => { samples.length = 0; }, text: t => send({ text: t }, ...resolve(samples)), refused: deaf }); else if (heard) micReady().catch(deaf);
}
// What stands on the board. It changes with where the player is, and a story brings its own.
const SAY = { things: ['来一把手枪', '来一把冰冻枪', '来一根魔法棒', '来一个铃铛', '来一个喇叭', '给我来杯奶茶'], stories: ['讲一个海盗的故事', '帮小熊守住蜂蜜', '护送小企鹅回家', '讲一个侦探找东西的故事', '讲一个新的故事', '每次我拍手就来一个星星'], help: ['现在要干什么', '这个怎么用', '沐沐，把红色方块给我', '不要了', '撤销', '房间摆正'] };
const PAGES = [['things', '想要什么'], ['stories', '玩什么'], ['help', '问沐沐']]; let leaf = 0;
function board() {
  const task = $('task').textContent, foot = web && !web.hears ? '用食指点一下，就等于说了这句话' : '直接说话就行，也可以用食指点';
  if (engine.pending) return ['要加这条规则吗？' + engine.pending.text, foot, ['就这样', '不要']];
  if (world && tale) return [(task ? task + '。' : '') + (tale.beat.end ? '故事讲完了' : goalOf(tale.beat)), clues.length ? clues[clues.length - 1].slice(0, 30) : foot, [headset.on && [...held.keys()].some(wanted) ? '交给' + world.speaker.name : '现在要干什么', '这个怎么用', '来一把冰冻枪', '再来一次', '结束故事', '房间摆正']];
  return [PAGES[leaf][1], foot, [...SAY[PAGES[leaf][0]], '换一页', '退出']];
}
function chosen(text) {
  fx.sound('open'); trace('board ' + text); if (text === '换一页') { leaf = (leaf + 1) % PAGES.length; return; } if (text === '退出') return headset.leave(); if (world && text === '交给' + world.speaker.name) { const id = [...held.keys()].find(wanted); if (id) giveTo(id); return; } if (text === '房间摆正') return headset.recentre(); send({ text }, ...resolve(samples));
}
// What the headset gave us, on the page after leaving. It helps whoever reports what did not work.
function showTrip(told) {
  const d = document.createElement('dialog'), b = document.createElement('button'), t = document.createElement('p'); d.id = 'trip'; d.style.cssText = 'max-width:640px;border:1.5px solid #111;border-radius:22px;padding:22px 26px;font:16px/1.7 Helvetica,"PingFang SC","Noto Sans SC",sans-serif;color:#111;background:#fff'; t.style.cssText = 'white-space:pre-line;margin:0 0 14px;overflow-wrap:anywhere'; b.style.cssText = 'font:inherit;padding:8px 22px;border-radius:99px;border:1px solid #111;background:#111;color:#fff';
  t.textContent = ['这次的情况', ...told, web ? `听说话 ${web.hears ? '可以' : '不行'}` : '', ...troubles].filter(Boolean).join('\n'); b.textContent = '关掉'; b.onclick = () => d.remove(); d.append(t, b); document.body.append(d); d.showModal();
}
const troubles = []; addEventListener('error', e => troubles.length < 5 && troubles.push('出错 ' + e.message)); addEventListener('unhandledrejection', e => troubles.length < 5 && troubles.push('出错 ' + (e.reason && e.reason.message || e.reason)));
const ends = side => seen[side] ? V3(seen[side][5]) : null;
function inHeadset(xr, now, dt) {
  const P = camera.projectionMatrix.elements; camera.aspect = P[5] / P[0]; camera.fov = 2 * Math.atan(1 / P[5]) * 180 / Math.PI; if (!xr || !headset.space) return; const h = headset.hands(xr, now); useHands(now, h.left, h.right);
  if (h.left || h.right) blind = Infinity; else if (blind !== Infinity && seconds() > blind) { blind = seconds() + 30; botSay(Guide.blind); }
  // What the player points at: what a stretched finger covers, else what stands in the middle of the view.
  const side = ['right', 'left'].find(k => seen[k] && poseOf(seen[k]) === 'point'), p = side && ends(side).project(camera); mouse.set(p ? p.x : 0, p ? p.y : 0);
  headset.board.follow(EYE.clone().setY(EYE.y - (headset.up || 0)), yaw, dt); headset.board.fill(...board()); headset.board.touch({ left: ends('left'), right: ends('right') }, now);
  headset.says.character.show(speech.hidden ? '' : speech.textContent, new THREE.Vector3(dummy.position.x, dummy.position.y + .72 * dummy.scale.y, dummy.position.z), EYE); headset.says.companion.show(bubble.hidden ? '' : bubble.textContent, new THREE.Vector3(bearer.x, botY + .42, bearer.z), EYE);
  if (fx.floor) { fx.floor.material.transparent = true; fx.floor.material.opacity = .5; }        // the real floor stays to be seen
}

// ---------- the web page for somebody who sees it for the first time: things to say as buttons, and four arrows to look round and walk ----------
if (web) {
  Guide.button = '点一下它，就能拿起来。'; Guide.press = short => /扣食指|挥一下/.test(short) ? '拿着它点一下目标' : '拿着它再点一下'; document.body.classList.add('web');
  const chips = document.createElement('div'), pad = document.createElement('div'); chips.id = 'chips'; pad.id = 'pad'; document.body.append(chips, pad); let key = '';
  for (const [sign, code, what] of [['↰', 'ArrowLeft', '向左转'], ['↑', 'KeyW', '往前走'], ['↱', 'ArrowRight', '向右转'], ['↓', 'KeyS', '往后退']]) { const b = document.createElement('button'); b.textContent = sign; b.title = b.ariaLabel = what; b.addEventListener('pointerdown', e => { e.preventDefault(); keys.add(code); }); for (const x of ['pointerup', 'pointerleave', 'pointercancel']) b.addEventListener(x, () => keys.delete(code)); pad.append(b); }
  const mine = () => [...held.keys()].find(i => props.has(i) || blocks.has(i));
  setInterval(() => {
    if (headset.on) return; const [head, , list] = board(), id = mine(), all = [...(id && held.get(id).mouse ? ['放下', '扔掉', ...(world ? ['交给' + world.speaker.name] : [])] : []), ...list.filter(t => !['房间摆正', '退出'].includes(t))], k = head + '|' + all.join('|'); canvas.style.cursor = ['prop', 'target'].includes(hover.kind) ? 'pointer' : 'grab'; $('rules').hidden = !engine.rules.length; $('story').hidden = !world; if (k === key) return; key = k; chips.replaceChildren();
    if (!world && !engine.pending) { const s = document.createElement('span'); s.textContent = head; chips.append(s); } else if (engine.pending) { const s = document.createElement('span'); s.textContent = head; chips.append(s); }
    for (const t of all) { const b = document.createElement('button'); b.textContent = t; if (['放下', '扔掉'].includes(t) || t.startsWith('交给')) b.className = 'hand'; b.addEventListener('click', () => { voice.wake(); const now = mine(); if (t === '放下') { if (now) putKey(true); } else if (t === '扔掉') { if (now) putAway(now, true); } else if (world && t === '交给' + world.speaker.name) { if (now) giveTo(now); } else chosen(t); }); chips.append(b); }
  }, 200);
}
renderer.setAnimationLoop(frame);

// For automated checks: the same paths the keyboard and mouse use.
window.sim = { yaw: () => yaw, headset, headsetHere, handShape, enterHeadset, chosen, botSay, introduce, frontOf, zoneOf, started, placeUnder, offers, covered, coveredBy, someone, aimed, help, byHand, voice, playAgain, actor, quest, flock, whereTarget: () => quest.task && whereIs(quest.task.kind === 'escort' ? 'character' : quest.task.target), charAt, slap, openPlace, byRole, feedThem, clues: () => clues, magic, fx, cards, world: () => world, makeWorld, enterWorld, leaveWorld, mouseTake, useKey, putKey, throwKey, giveTo, hoverIs: () => hover, playerFx, charFx, nameOf, thing, middle, dummy, lifted, bot: bearer, botLog, botScene, hands3d: () => seen, useHands, blocks, held, falling, eye: EYE, look: (y, p) => { yaw = y; pitch = p; }, story: () => tale, said, working, takeFrame, handLog, hands, send, props, surfaces, resolve, clearProps, engine, collect: id => props.has(id) && collect(props.get(id)), touchDummy, score: () => score, lockPlace(p) { lockedPlace = p; }, pointAt(x, y) { mouse.set(x, y); scene.updateMatrixWorld(true); camera.updateMatrixWorld(); return pick(); }, lock(p) { locked = p; }, state: () => ({ props: [...props.values()].map(p => ({ id: p.id, name: p.name, model: p.model, color: p.color, scale: +p.holder.scale.x.toFixed(2), pos: p.holder.position.toArray().map(v => +v.toFixed(2)), spot: (p.spot || p.holder.position).toArray().map(v => +v.toFixed(2)), waits: offers.has(p.id), loaded: !!(p.body && !p.body.isMesh) })), frozen: performance.now() < frozenUntil, dummyScale: dummy.scale.x }),
  project(v) { const p = v.clone().project(camera); return [p.x, p.y]; } };

loadShapes(); const CN = {}; fetch('/sim/names.json').then(r => r.json()).then(d => Object.assign(CN, d)).catch(() => {});
fetch('/sim/token').then(r => r.json()).then(d => { token = d.token || ''; showTold(); if (!web) startStory('/sim/story_gate.json'); return fetch('/v1/health', { headers: { 'X-Linchang-Token': token } }); })
  .then(r => r.json()).then(d => { $('status').textContent = d.ok ? `就绪。模型库 ${d.models} 个，语音识别${d.asr ? '已加载' : '没有加载，只能打字'}` : '服务拒绝了连接'; })
  .catch(() => { $('status').textContent = '没有连上服务'; });
