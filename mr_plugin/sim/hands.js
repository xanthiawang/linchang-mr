// Reads hands without a controller. Input: for each hand the positions of 15 joints. Output: what the player did.
// The same logic exists in C# (Runtime/LinchangHands.cs); hands_test/ runs one set of motions through both.
//
//   pinch and hold (thumb tip to index tip), away from any prop   talk while it is held, send on release
//   close the hand around a thing within reach, or over one that it covers from afar   take hold of it, open the hand to let go
//   while holding a thing                                         it stays in the hand, also when a finger loosens or the camera loses the hand for a while
//     stretch the index finger and pull it back                   use: like a trigger
//     shake it to and fro, swing it, open and close the hand      shake, swing, squeeze: other ways in which a thing may start to work
//     open the hand in a quick movement                           drop, thrown: it flies away
//     open the hand and hold it still over a place                drop, put: it is put down there. Until then it lies on the open palm
//     pinch with the other fingers open                           talk, with the thing still in the hand
//   pinch a thing within reach and hold                           the same with two fingers, for small things
//   pinch a prop within reach and let go at once                  pick it up
//   thumbs up / thumbs down                                       yes / no to a rule the service offered; also events for rules
//   clap, fist, open palm, V sign                                 events for rules
//
// All distances are divided by the hand's own size (wrist to middle knuckle, about 9 cm for an adult), so a child's hand,
// a large hand and a hand seen by a webcam are read the same way.
export const JOINTS = ['wrist', 'thumbBase', 'thumbTip', 'indexBase', 'indexMid', 'indexTip', 'middleBase', 'middleMid', 'middleTip',
  'ringBase', 'ringMid', 'ringTip', 'littleBase', 'littleMid', 'littleTip'];
export const POSES = ['clap', 'thumbs_up', 'thumbs_down', 'fist', 'palm', 'victory'];     // those that can trigger a rule
export const SET = { pinchOn: 0.28, pinchOff: 0.45, pinchReach: 0.5, hold: 0.25, poseHold: 0.25, lost: 0.4, afterPinch: 0.3, clap: 0.25, settle: 0.06, gripOn: 0.92, gripClose: 0.2, gripOpen: 0.22, opened: 0.98, keepReach: 0.2, closing: 0.1, keepClosing: 0.6, patience: 0.3, still: 4, throwing: 8, follow: 0.3, swinging: 9, keepLost: 5, pull: 0.25, rearm: 0.2, zig: 0.35, shakeTime: 1.1, wideOpen: 0.95, armOut: 0.35, loose: 0.8 };
const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
const mid = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2];
// The hand's own size: wrist to middle knuckle, or what the width across the knuckles implies when a webcam sees the palm end-on.
export const size = j => Math.max(dist(j[0], j[6]), 1.45 * dist(j[3], j[12]));
export const pinchPoint = j => mid(j[2], j[5]);
export const palm = j => mid(j[0], j[6]);

// How open the hand is: the four fingertips' mean distance from the palm. About 1.4 flat, 1.0 relaxed, 0.8 around a cup, 0.4 a fist.
export function grip(j) { const p = palm(j); return (dist(j[5], p) + dist(j[8], p) + dist(j[11], p) + dist(j[14], p)) / 4 / Math.max(size(j), 1e-6); }
// The same without the index finger: a hand that holds a thing keeps these three closed while the index finger pulls a trigger.
export function hold3(j) { const p = palm(j); return (dist(j[8], p) + dist(j[11], p) + dist(j[14], p)) / 3 / Math.max(size(j), 1e-6); }
// The middle of the space the hand closes around: halfway between the palm and the fingertips.
export function gripPoint(j) { const p = palm(j); return [0, 1, 2].map(i => (p[i] + (j[5][i] + j[8][i] + j[11][i] + j[14][i]) / 4) / 2); }

// How far a finger is stretched: tip to wrist over middle joint to wrist. Above 1.1 it is out, below 1 it is curled.
const stretch = (j, base) => dist(j[base + 2], j[0]) / Math.max(dist(j[base + 1], j[0]), 1e-6);
export function pose(j) {
  const s = size(j); if (!(s > 1e-5)) return '';
  const f = [3, 6, 9, 12].map(b => stretch(j, b)); const out = f.map(v => v > 1.1), curled = f.map(v => v < 1.0);
  const away = dist(j[2], j[3]) / s, length = dist(j[2], j[1]); const up = length > 1e-6 ? (j[2][1] - j[1][1]) / length : 0;
  if (curled.every(Boolean)) return away > 0.55 && up > 0.7 ? 'thumbs_up' : away > 0.55 && up < -0.7 ? 'thumbs_down' : grip(j) < 0.72 && (away < 0.75 || Math.abs(up) < 0.4) ? 'fist' : '';      // a thumb at a slant is neither, nor is a hand around a cup
  if (out[0] && out[1] && curled[2] && curled[3]) return dist(j[5], j[8]) / s > 0.3 ? 'victory' : '';
  if (out.every(Boolean)) return away > 0.55 ? 'palm' : '';
  if (out[0] && curled[1] && curled[2] && curled[3]) return 'point';
  return '';
}
export function pinching(j, was) {
  const s = size(j); if (!(s > 1e-5)) return false;
  // In a fist the two tips are also close, but the index tip is then folded back to its own knuckle.
  return dist(j[2], j[5]) / s < (was ? SET.pinchOff : SET.pinchOn) && dist(j[5], j[3]) / s > (was ? SET.pinchReach * 0.7 : SET.pinchReach) && stretch(j, 3) > (was ? 0.7 : 0.8);
}

export class HandReader {
  // places(id, seconds): may a thing that has lain on the open, still hand for so long be put down here? seen: the same hands as a webcam sees them, flat. Its guess of
  // the distance jumps, so how the hand moves is then read from these.
  // talks: a pinch means talking. Off when the player is heard without it.
  constructor() { this.places = () => true; this.talks = true; this.seen = null; this.side = { left: this.fresh(), right: this.fresh() }; this.apartAt = -99; this.clapped = false; this.gap = 99; this.gapAt = -99; }
  // on: the hand holds a pinch or a thing. how: 'pinch' or 'grasp'. reach: the thing the open hand is at. wide: how open it was there. tight: how closed it is now. armed: the index finger is stretched while the others hold.
  fresh() { return { how: '', reach: '', reachAt: -99, wide: 0, tight: 9, armed: false, low: 0, high: 0, trail: [], unit: 0, speed: 0, fastAt: -99, top: 0, openAt: -1, zig: [], turns: [], gone: [0, 0, 0], talk: false, talkFirst: -1, graspFirst: -1, on: false, since: 0, ended: -99, mode: '', id: '', pose: '', poseSince: 0, told: '', seen: -99, first: -1, at: [0, 0, 0] }; }
  holds(side) { return this.side[side].mode === 'grab' ? this.side[side].id : ''; }
  reach(side) { return this.side[side].reach; }                   // the thing this hand would take if it closed now
  get talking() { const t = h => h.mode === 'talk' || h.talk; return t(this.side.left) ? 'left' : t(this.side.right) ? 'right' : ''; }

  // hands: { left: joints or null, right: joints or null }. near(point, grasp) returns the id of a prop within reach, or ''. grasp: the whole hand asks, which
  // may also take what it covers from afar; a pinch may not, because away from things it means talking.
  // Events: talk_start, talk_end, talk_cancel, tap, grab, carry, use, shake, swing, squeeze, drop (name: thrown, put, left or lost), pick, pass (the other hand takes the thing over), pose.
  // Returns a list of { type, side, id, name, point }.
  update(now, hands, near = () => '') {
    const out = []; const add = (type, side, more = {}) => out.push({ type, side, id: '', name: '', point: null, ...more });
    for (const side of ['left', 'right']) {
      const h = this.side[side], j = hands[side];
      if (!j) { if (h.talk && now - h.seen > SET.lost) { h.talk = false; add('talk_end', side, { point: h.at }); } if (h.on && now - h.seen > (h.mode === 'grab' ? SET.keepLost : SET.lost)) this.release(h, side, now, add, true); if (now - h.seen > SET.lost) { h.pose = ''; h.told = ''; } continue; }
      h.seen = now;
      // Taking hold with the whole hand. The hand has to be open when it reaches the thing and then close, so a fist that
      // passes through a thing, or a hand that rests beside it, takes nothing.
      const g = grip(j), at = gripPoint(j);
      if (h.on && h.how === 'grasp') {
        const three = hold3(j), index = dist(j[5], palm(j)) / Math.max(size(j), 1e-6) - three; h.tight = Math.min(h.tight, three); h.at = at;
        // Who takes a thing with a tight fist soon holds it more loosely. That is no opening hand: it has to be open, not only wider than before.
        const wide = three > Math.max(h.tight + SET.gripOpen, SET.opened);
        // With the index finger stretched out for the trigger the other fingers loosen as well. That is no opening hand yet.
        if (h.mode === 'grab') this.holding(h, side, j, now, add, !(wide && !(index > SET.armOut && three < SET.loose)), three, index);
        else if (wide) this.release(h, side, now, add, false);
      } else if (!h.on) {
        // A closing hand sinks a little, and what it covers from afar would change under it. What it was at when it began to close is what it takes.
        const closing = h.reach !== '' && h.wide - g > SET.closing; let id = near(at, true) || ''; if (closing && id !== h.reach) id = '';
        if (id) { if (id !== h.reach) { h.reach = id; h.wide = g; } h.reachAt = now; h.wide = Math.max(h.wide, g); } else if (now - h.reachAt > (closing ? SET.keepClosing : SET.keepReach)) h.reach = '';
        if (h.reach && g < SET.gripOn && h.wide - g > SET.gripClose) { if (h.graspFirst < 0) h.graspFirst = now; } else h.graspFirst = -1;
        if (h.graspFirst >= 0 && now - h.graspFirst >= SET.settle - 1e-9) { h.at = at; h.tight = hold3(j); this.take(h, side, h.reach, 'grasp', now, add); }
      }
      let is = h.how === 'grasp' && h.on ? false : pinching(j, h.on);
      // A closing fist looks like a pinch for an instant, so a pinch counts only after it has lasted two frames or so.
      if (!is) h.first = -1; else if (h.first < 0) h.first = now;
      if (is && !h.on && now - h.first < SET.settle - 1e-9) is = false;
      if (is) h.at = pinchPoint(j);
      if (is && !h.on) {
        const id = near(h.at) || '';
        if (id) { this.take(h, side, id, 'pinch', h.first, add); }
        else { h.on = true; h.how = 'pinch'; h.since = h.first; h.id = ''; if (this.talks && !this.talking) { h.mode = 'talk'; add('talk_start', side, { point: h.at }); } else h.mode = ''; }
      } else if (h.on && h.how === 'pinch' && h.mode === 'grab' && now - h.since >= SET.hold) this.holding(h, side, j, now, add, is, 0, 0);
      else if (!is && h.on && h.how === 'pinch') this.release(h, side, now, add, false);
      const p = h.on || now - h.ended < SET.afterPinch ? '' : pose(j);
      if (p !== h.pose) { h.pose = p; h.poseSince = now; }
      if (now - h.poseSince >= SET.poseHold - 1e-9 && h.told !== h.pose) { h.told = h.pose; if (h.pose && h.pose !== 'point') add('pose', side, { name: h.pose }); }
    }
    this.clap(now, hands, add); return out;
  }
  // A thing is in the hand. closed: the hand holds on to it. three and index as in update, 0 for a pinch.
  holding(h, side, j, now, add, closed, three, index) {
    const flat = this.seen && this.seen[side], m = flat || j, big = Math.max(size(m), 1e-6), p = palm(m), point = h.at; h.unit = h.unit ? h.unit + (big - h.unit) * 0.1 : big; const s = h.unit; if (h.trail.length) { const q = h.trail[h.trail.length - 1][1]; for (let a = 0; a < 3; a++) h.gone[a] += (p[a] - q[a]) / s; } h.trail.push([now, p]); while (h.trail.length > 2 && now - h.trail[0][0] > 0.11) h.trail.shift();
    const dt = now - h.trail[0][0]; if (dt > 0.02) h.speed = dist(p, h.trail[0][1]) / dt / s;
    if (h.how === 'grasp') {
      const pin = this.talks && three > SET.wideOpen && pinching(j, h.talk); if (!pin) h.talkFirst = -1; else if (h.talkFirst < 0) h.talkFirst = now;
      if (pin && !h.talk && !this.talking && now - h.talkFirst >= SET.settle * 2 - 1e-9) { h.talk = true; add('talk_start', side, { point: pinchPoint(j) }); h.talkAt = h.talkFirst; }
      else if (!pin && h.talk) { h.talk = false; add(now - h.talkAt >= SET.hold ? 'talk_end' : 'talk_cancel', side, { point: pinchPoint(j) }); }
      if (pin) { h.openAt = -1; add('carry', side, { id: h.id, point }); return; }
    }
    // A throw is quick while the hand is still closed, and the fingers open in the middle of it. Somebody who opens the hand first and then takes it away has let go.
    if (closed && h.openAt < 0 && h.speed > SET.throwing) h.fastAt = now;
    if (closed) { if (h.openAt >= 0 && now - h.openAt >= SET.settle - 1e-9) add('squeeze', side, { id: h.id, point }); h.openAt = -1; }
    else {
      if (h.openAt < 0) h.openAt = now;
      if (now - h.fastAt < SET.follow) return this.release(h, side, now, add, false, 'thrown');
      if (now - h.openAt >= SET.settle && h.speed > SET.throwing) return this.release(h, side, now, add, false, 'left');
      if (now - h.openAt >= SET.patience - 1e-9 && h.speed < SET.still && this.places(h.id, now - h.openAt)) return this.release(h, side, now, add, false, 'put');
    }
    add('carry', side, { id: h.id, point });
    // The trigger: the index finger comes out, then goes back by a quarter of a hand. It has to come out again before the next time.
    if (now - h.since < 0.3) { h.low = h.high = index; h.armed = index > SET.armOut; }
    else if (h.armed) { h.high = Math.max(h.high, index); if (h.high - index > SET.pull) { h.armed = false; h.low = index; if (closed) add('use', side, { id: h.id, point }); } }
    else { h.low = Math.min(h.low, index); if (index - h.low > SET.rearm) { h.armed = true; h.high = index; } }
    if (!closed) { h.top = 0; return; }
    // Shaken: three turns to and fro along one direction within a second. Swung: a quick movement that comes to an end.
    for (let a = 0; a < 3; a++) {
      const v = h.gone[a], z = h.zig[a] = h.zig[a] || { far: v, way: 0 }; if (z.way === 0) z.way = 1; if ((v - z.far) * z.way > 0) z.far = v;
      else if ((z.far - v) * z.way > SET.zig) { z.way = -z.way; z.far = v; h.turns.push([now, a]); h.turns = h.turns.filter(t => now - t[0] < SET.shakeTime); if (h.turns.filter(t => t[1] === a).length >= 3) { h.turns = []; add('shake', side, { id: h.id, point }); } }
    }
    if (h.speed > SET.swinging) h.top = Math.max(h.top, h.speed); else if (h.top && h.speed < h.top * 0.45) { h.top = 0; add('swing', side, { id: h.id, point }); }
  }
  take(h, side, id, how, since, add) {
    const other = this.side[side === 'left' ? 'right' : 'left']; const passed = other.mode === 'grab' && other.id === id;
    if (passed) other.mode = '';                                    // the thing changes hands; the first hand opens without dropping it
    Object.assign(h, { on: true, how, since, id, mode: 'grab', graspFirst: -1, armed: false, low: 0, high: 0, trail: [], unit: 0, speed: 0, fastAt: -99, top: 0, openAt: -1, zig: [], turns: [], gone: [0, 0, 0], talk: false, talkFirst: -1 }); add(passed ? 'pass' : 'grab', side, { id, point: h.at });
  }
  // how: thrown, put, left when the open hand is drawn away from it, or lost when the hand has not been seen for long.
  release(h, side, now, add, lost, how = lost ? 'lost' : 'put') {
    const long = now - h.since >= SET.hold || h.how === 'grasp';     // only a quick pinch picks a prop up
    if (h.mode === 'talk') add(long || lost ? 'talk_end' : 'talk_cancel', side, { point: h.at });
    if (h.mode === 'talk' && !long && !lost) add('tap', side, { point: h.at });
    if (h.mode === 'grab') add(long || lost ? 'drop' : 'pick', side, { id: h.id, point: h.at, name: long || lost ? how : '' });
    h.on = false; h.mode = ''; h.how = ''; h.id = ''; h.ended = now; h.reach = ''; h.graspFirst = -1; h.talk = false; h.openAt = -1;
  }
  // A clap: the palms come together quickly. Headsets often lose one hand at that moment, so losing a hand while the
  // palms are closing in counts as well.
  clap(now, hands, add) {
    if (this.side.left.mode === 'grab' || this.side.right.mode === 'grab') { this.apartAt = -99; this.gap = 99; return; }      // one hand reaching for what the other holds is no clap
    const l = hands.left, r = hands.right;
    if (l && r) {
      const g = dist(palm(l), palm(r)) / Math.max((size(l) + size(r)) / 2, 1e-6); const closing = g < this.gap;
      if (g > 2.2) this.apartAt = now; if (g > 1.6) this.clapped = false;
      if (g < 1.15 && now - this.apartAt < SET.clap && !this.clapped) { this.clapped = true; add('pose', 'both', { name: 'clap' }); }
      this.gap = g; this.gapAt = now; this.closing = closing;
    } else if (!this.clapped && this.closing && this.gap < 1.8 && now - this.gapAt < 0.12 && now - this.apartAt < SET.clap) { this.clapped = true; add('pose', 'both', { name: 'clap' }); }
  }
}
