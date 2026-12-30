// Builds the simple shapes of LinchangShapes.json for the simulator. Runtime/LinchangShapes.cs does the same in Unity.
import * as THREE from 'three';
const DEG = Math.PI / 180, all = new Map(); let ready = null;
export const loadShapes = () => ready = ready || fetch('/sim/shapes.json').then(r => r.json()).then(d => { for (const s of d.shapes) all.set(s.name, s.parts); }).catch(() => {});
const GEO = { cube: () => new THREE.BoxGeometry(1, 1, 1), ball: () => new THREE.SphereGeometry(.5, 22, 16), tube: () => new THREE.CylinderGeometry(.5, .5, 1, 24), cone: () => new THREE.ConeGeometry(.5, 1, 24), pill: () => new THREE.CapsuleGeometry(.5, 1, 8, 20), ring: () => new THREE.TorusGeometry(.42, .08, 10, 28) }, made = {};
// Returns a group one unit high with its foot at 0, or null for a name that is not known.
export function buildShape(name, color) {
  const parts = all.get(name); if (!parts) return null; const own = new THREE.Color(color || '#ffcc33'), tones = [own, own.clone().multiplyScalar(.62), new THREE.Color('#33343d'), own.clone().lerp(new THREE.Color('#ffffff'), .75), new THREE.Color('#c9ccd4'), new THREE.Color('#e8b84a')], mats = tones.map(c => new THREE.MeshStandardMaterial({ color: c, roughness: .62 })); const g = new THREE.Group();
  for (const p of parts) { const m = new THREE.Mesh(made[p.block] = made[p.block] || GEO[p.block](), mats[p.tone]); m.position.set(...p.at); const [x, y, z] = p.size; if (p.block === 'ring') m.scale.set(x, z, y / .16); else if (p.block === 'pill') m.scale.set(x, y / 2, z); else m.scale.set(x, y, z); m.rotation.set(p.turn[0] * DEG, p.turn[1] * DEG, p.turn[2] * DEG); g.add(m); }
  return g;
}
