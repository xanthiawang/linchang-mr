// Lets the story react when the player changes the rules of the game. The C# twin is Runtime/LinchangStory.cs; story_test/ runs
// one set of scenarios through both.
//
// The story is data: beats, and for each beat the conditions that lead to the next one. Which way the story goes is decided here,
// by fixed code, the moment a rule is added, fires or is taken back. The language model never chooses a beat; it only writes the
// line a character says about the change, and that line arrives a second later.
//
// story:  { id, title, premise, speaker, speaker_name, start, beats: [{ id, title, text, goal, next: [{ to, conditions }], actions, end }] }
// A condition is the same as in a rule: { left, cmp, right }. left can be anything a rule can read, and also
//   active:<tag>  how many rules with this meaning are switched on now      fired:<tag>  how often rules with this meaning have fired
// A rule's meaning comes from what the game declared for its effects ("story", and "story_low" for an amount below 1), and
// from its kind: gifts (creates props), loss (removes props), voice (shows text), clock (runs on time), player_power (acts on the player).
const COMPARE = { '>=': (a, b) => a >= b, '<=': (a, b) => a <= b, '==': (a, b) => a === b, '>': (a, b) => a > b, '<': (a, b) => a < b, '!=': (a, b) => a !== b };
export const DWELL = 4;                       // seconds a beat stays before the next one may follow, so each can be read

// What a rule means for the story, from what it does. info(effect, onTarget) returns the manifest entry of an effect.
export function tagsOf(rule, info) {
  const t = new Set(); if (rule.when.event === 'timer') t.add('clock');
  for (const a of rule.actions) {
    if (a.op === 'spawn') t.add('gifts'); else if (a.op === 'remove') t.add('loss'); else if (a.op === 'say') t.add('voice');
    else if (a.op === 'effect') { const e = info(a.effect, !!a.target) || {}; const tag = (a.amount < 1 && e.story_low) || e.story || (a.target ? '' : 'player_power'); if (tag) t.add(tag); }
  }
  return [...t];
}

export class StoryEngine {
  // host: { value(left), info(effect, onTarget), act(action, beat), onBeat(beat, from, why) }
  constructor(story, host) { this.story = story; this.host = host; this.fired = {}; this.active = {}; this.path = []; this.at = 0; this.beat = null; }
  start(now) { this.enter(this.story.start, now, 'start'); }
  find(id) { return this.story.beats.find(b => b.id === id) || null; }
  enter(id, now, why) {
    const b = this.find(id); if (!b) return; const from = this.beat; this.beat = b; this.at = now; this.path.push(id);
    this.host.onBeat && this.host.onBeat(b, from, why); for (const a of b.actions || []) this.host.act(a, b);
  }
  value(left) {
    const i = left.indexOf(':'), what = left.slice(0, i), name = left.slice(i + 1);
    return what === 'active' ? this.active[name] || 0 : what === 'fired' ? this.fired[name] || 0 : this.host.value(left);
  }
  // Call after a rule was added, confirmed, taken back or cleared, with the rules now on.
  rulesChanged(rules, now) {
    this.active = {}; for (const r of rules) if (!r.off || r.off === 'done') for (const t of tagsOf(r, this.host.info)) this.active[t] = (this.active[t] || 0) + 1;
    return this.check(now, 'rule');
  }
  ruleFired(rule, now) { for (const t of tagsOf(rule, this.host.info)) this.fired[t] = (this.fired[t] || 0) + 1; return this.check(now, 'fired'); }
  tick(now) { return this.check(now, 'time'); }
  check(now, why) {
    if (!this.beat || this.beat.end || (now - this.at < DWELL && this.path.length > 1)) return null;
    for (const n of this.beat.next || []) if ((n.conditions || []).length && n.conditions.every(c => COMPARE[c.cmp] && COMPARE[c.cmp](this.value(c.left), c.right))) { this.enter(n.to, now, why); return this.beat; }
    return null;
  }
}
