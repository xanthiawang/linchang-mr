// The fixed interpreter for standing rules. It runs rules the service has already checked; it never runs code.
// The same logic exists in C# for the Unity SDK (Runtime/LinchangRules.cs), and rules_test/ runs one set of
// scenarios through both to keep them in step.
//
// A rule: { id, name, when: {event, kind, seconds, repeat}, conditions: [{left, cmp, right}], actions: [...], once, cooldown }
// host:   { act(action, rule), alive(kind) -> number, state(id) -> number, note(rule, why) }
const COMPARE = { '>=': (a, b) => a >= b, '<=': (a, b) => a <= b, '==': (a, b) => a === b, '>': (a, b) => a > b, '<': (a, b) => a < b, '!=': (a, b) => a !== b };

export class RuleEngine {
  constructor(host, maxRules = 8) { this.host = host; this.max = maxRules; this.rules = []; this.counts = {}; this.acting = false; this.pending = null; }

  add(rule, now) {
    if (this.rules.length >= this.max || this.rules.some(r => r.id === rule.id)) return false;
    this.rules.push({ ...rule, fired: 0, last: -Infinity, off: '', recent: [], next: rule.when.event === 'timer' ? now + rule.when.seconds : 0 });
    return true;
  }
  undo() { return this.rules.pop() || null; }                 // the newest rule
  clear() { const n = this.rules.length; this.rules = []; return n; }
  list() { return this.rules.map(r => ({ id: r.id, name: r.name })); }
  // A rule the service was unsure about waits here until the player says yes or no.
  offer(rule) { this.pending = rule; }
  confirm(now) { const r = this.pending; this.pending = null; return r && this.add(r, now) ? r : null; }
  decline() { this.pending = null; }

  // Something happened in the game. Returns how many rules fired.
  raise(event, kind, now) {
    if (this.acting) return 0;                                 // what a rule does never triggers rules, so there are no loops
    if (event === 'collect' && kind) this.counts[kind] = (this.counts[kind] || 0) + 1;
    let n = 0;
    for (const r of [...this.rules]) {
      if (r.off || r.when.event !== event || (r.when.kind && r.when.kind !== kind)) continue;
      if (now - r.last < r.cooldown) continue;
      if (this.holds(r)) { this.fire(r, now); n++; }
    }
    return n;
  }
  // Call every frame. Timer rules fire at most once per call, and a long pause does not cause a burst afterwards.
  tick(now) {
    if (this.acting) return 0;
    let n = 0;
    for (const r of [...this.rules]) {
      if (r.off || r.when.event !== 'timer' || now < r.next) continue;
      r.next = r.when.repeat ? (now - r.next > r.when.seconds ? now + r.when.seconds : r.next + r.when.seconds) : Infinity;
      if (this.holds(r)) { this.fire(r, now); n++; }
      if (!r.when.repeat && !r.off) r.off = 'done';
    }
    return n;
  }
  value(left) {
    const i = left.indexOf(':'); const what = left.slice(0, i), name = left.slice(i + 1);
    return what === 'count' ? (this.counts[name] || 0) : what === 'alive' ? this.host.alive(name) : what === 'state' ? this.host.state(name) : 0;
  }
  holds(r) { return r.conditions.every(c => COMPARE[c.cmp] && COMPARE[c.cmp](this.value(c.left), c.right)); }
  fire(r, now) {
    r.fired++; r.last = now; r.recent = r.recent.filter(t => now - t < 10); r.recent.push(now);
    if (r.recent.length > 20) { r.off = 'too_fast'; this.host.note && this.host.note(r, 'too_fast'); return; }   // more than 20 firings in 10 s: switched off
    this.acting = true;
    try { for (const a of r.actions) this.host.act(a, r); }
    catch (e) { r.off = 'error'; this.host.note && this.host.note(r, 'error'); }
    finally { this.acting = false; }
    if (r.once && !r.off) r.off = 'done';
  }
}
