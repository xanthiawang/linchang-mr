// Plays the game by itself after the rules have changed, to see whether it can still be finished. Setting itself a goal, playing and judging the result
// is how SIMA 2 practises (arXiv 2512.04797). There a model plays from pixels, a second model judges, and the first one is trained on it. Here nothing is
// trained: the rules and the story are known exactly, so fixed code plays three kinds of player in simulated time and reads the result from the state.
// The C# twin is Runtime/LinchangPlaytest.cs; playtest_test/run.py runs one set of cases through both.
import { RuleEngine } from './rules.js';
import { StoryEngine } from './story.js';
export const PLAYERS = [
  { id: 'asks', name: '会要东西的玩家', asks: true, tries: false },         // says 来三个… whenever nothing is left, and picks things up
  { id: 'tries', name: '什么都试的玩家', asks: true, tries: true },         // also does every gesture and touches everything
  { id: 'quiet', name: '不开口的玩家', asks: false, tries: true }];         // never asks for anything
const PICK = 2.5, ASK = 4, TRY = 3, STEP = 0.1;                             // seconds to walk to a prop and pick it up, between two wishes, between two gestures

// game: { rules, counts, manifest, story, beat, states: {id: number}, props: [model], models: [names a player may ask for] }
export function playOnce(game, who, seconds = 180) {
  const props = [...game.props], states = { ...game.states }, limit = game.manifest.limits.max_props_alive, max = game.manifest.limits.max_props_per_command; let tale = null, full = false, got = 0, wish = 0;
  const off = []; const engine = new RuleEngine({ alive: k => props.filter(p => !k || p === k).length, state: id => states[id] || 0, note: (r, why) => off.push({ name: r.name, why }),
    act(a, rule) { if (tale && a === rule.actions[0]) later.push(rule); if (a.op === 'spawn') add(a.model, a.count); else if (a.op === 'remove') for (let i = props.length - 1; i >= 0; i--) if (!a.kind || props[i] === a.kind) props.splice(i, 1); } }, game.manifest.limits.max_rules);
  const later = []; const add = (model, n) => { n = Math.max(1, Math.min(n || 1, max)); if (props.length + n > limit) { full = true; return false; } for (let i = 0; i < n; i++) props.push(model); return true; };
  for (const r of game.rules) if (!r.off) engine.add(r, 0); engine.counts = { ...game.counts };
  const raise = (e, kind, now) => { for (const s of game.manifest.states || []) if (s.changes_on === e) states[s.id] = (states[s.id] || 0) + 1; engine.raise(e, kind, now); };
  if (game.story) {
    const info = (id, onTarget) => ((onTarget ? game.manifest.target_effects : game.manifest.effects) || []).find(e => e.id === id);
    tale = new StoryEngine(game.story, { info, act: a => { if (a.op === 'spawn') add(a.model, a.count); else if (a.op === 'remove') props.length = 0; }, value: left => { const i = left.indexOf(':'), what = left.slice(0, i), name = left.slice(i + 1); return what === 'alive' ? props.filter(p => !name || p === name).length : what === 'state' ? states[name] || 0 : engine.counts[name] || 0; } });
    tale.beat = tale.find(game.beat || game.story.start); tale.path = [tale.beat.id]; tale.rulesChanged(engine.rules, 0);
  }
  const events = (game.manifest.events || []).map(e => e.id).filter(e => !['collect', 'spawn', 'timer'].includes(e)); let pick = PICK, ask = 1, tryAt = TRY, k = 0; const ended = () => tale && tale.beat && tale.beat.end;
  let now = 0; for (let n = 1; n * STEP <= seconds + 1e-9 && !ended(); n++) {
    now = n * STEP;
    if (!props.length) pick = Math.max(pick, now + PICK - STEP);            // there is nothing to walk to yet
    else if (now >= pick) { const model = props.shift(); got++; raise('collect', model, now); pick = now + PICK; }
    if (who.asks && !props.length && now >= ask && game.models.length) { const model = game.models[wish++ % game.models.length]; if (add(model, 3)) engine.raise('spawn', model, now); ask = now + ASK; }
    if (who.tries && events.length && now >= tryAt) { raise(events[k++ % events.length], '', now); tryAt = now + TRY; }
    engine.tick(now); while (later.length) tale.ruleFired(later.shift(), now); if (tale) tale.tick(now);
  }
  return { who: who.id, end: ended() ? tale.beat.id : '', title: ended() ? tale.beat.title : '', seconds: Math.round(now), got, full, off, fired: engine.rules.map(r => ({ name: r.name, fired: r.fired })) };
}

// Returns { ok, fine, text, runs, silent, off, full }. ok: the story can be finished. fine: nothing at all to report. text is one sentence for the player, in the words the companion says.
export function playtest(game, seconds = 180) {
  const runs = PLAYERS.map(p => playOnce(game, p, seconds)), won = runs.filter(r => r.end).sort((a, b) => a.seconds - b.seconds); const names = game.rules.filter(r => !r.off).map(r => r.name);
  const silent = names.filter(n => runs.every(r => !r.fired.some(f => f.name === n && f.fired))), off = names.filter(n => runs.some(r => r.off.some(o => o.name === n && o.why === 'too_fast'))), full = runs.some(r => r.full);
  const ok = !game.story || won.length > 0; const text = !ok ? '我试了一遍，这样玩不到结局。' : off.length ? `我试了一遍，规则「${off[0]}」触发太快，会自己停掉。` : silent.length ? `我试了一遍，规则「${silent[0]}」一直没触发过。` : full ? '我试了一遍，房间会堆满东西。' : won.length && won[0].seconds < 6 ? `我试了一遍，${won[0].seconds} 秒就到结局了，太容易。` : won.length ? `我试了一遍，能玩到结局，最快 ${won[0].seconds} 秒左右。` : '我试了一遍，没有问题。';
  const easy = !!won.length && won[0].seconds < 6; return { ok, text, runs, silent, off, full, fine: ok && !off.length && !silent.length && !full && !easy };
}

// ---------- a made world ----------
// Goes every way through a made story with the real story engine and the real powers, doing what each exit asks for: opening, giving, using, using on the
// character. world: as service/world.py returns it. Returns { ok, endings, paths, unseen, why }. The service has already checked the plan; this checks that
// the engines carry it out, for example that a shot from this very thing does reach the character.
export function playWorld(world, Powers, Quest) {
  const story = world.story, cards = Object.fromEntries(world.things.map(t => [t.card.id, t.card])), hidden = new Set(world.things.filter(t => t.hidden).map(t => t.card.id)); const endings = new Set(), seen = new Set(); let paths = 0, why = '';
  const tool = world.things.find(t => t.role === 'tool'), STEP = .1; const real = b => (b.next || []).filter(x => !x.conditions[0].left.startsWith('fired:'));
  const play = way => {                                                   // way: the exits to take, by number. Returns the beat it ends on, or null when an exit did not work
    let now = 0, base = {}; const who = { id: 'dummy_1', kind: 'character', x: 0, y: .6, z: -1, half: .4, r: .2, held: '', card: null }, scene = { player: { x: 0, z: 1.5 }, things: [who], solids: [], x0: -2, x1: 2, z0: -2, z1: 3 }, goal = { x: -1.4, z: 1.2 };
    const put = id => { if (cards[id] && !scene.things.some(t => t.id === id)) scene.things.push({ id, kind: 'object', x: 0, y: 1, z: 1, half: .1, held: '', card: cards[id], open: false }); }; for (const t of world.things) if (!hidden.has(t.card.id)) put(t.card.id);
    const powers = new Powers({ scene: () => scene, fx() {}, raise() {}, apply(w, id) { if (w.op === 'unlock') { const t = scene.things.find(x => x.id === id); t.open = true; if (t.card.lock.inside.card) put(t.card.lock.inside.card); } } });
    const quest = new Quest({ scene: () => scene, where: id => id === 'character' ? who : scene.things.find(t => t.id === id) || null, move(x, z) { who.x = x; who.z = z; }, count: n => powers.count(n), fx() {} });
    const tale = new StoryEngine(story, { info: () => null, act() {}, onBeat(b) { base = { ...powers.counts }; if (b.task && b.task.kind) quest.start({ ...b.task, ...(b.task.kind === 'escort' ? { goal } : {}) }, now); else quest.stop(); }, value: left => /^(opened|had):/.test(left) ? powers.counts[left] || 0 : (powers.counts[left] || 0) - (base[left] || 0) }); tale.start(now);
    const run = (s, each) => { const b = tale.beat; for (const end = now + s; now < end && tale.beat === b; now += STEP) { if (each) each(); powers.tick(now, STEP); quest.tick(now, STEP); tale.tick(now); } }; let first = true;
    for (const k of way) {
      const b = tale.beat, n = real(b)[k]; if (!n) return null; seen.add(b.id); const { left, right } = n.conditions[0], [what, id] = left.split(':'); if (first) { run(4.5); first = false; }
      const guard = d => { const to = quest.task && quest.task.kind === 'escort' ? who : scene.things.find(t => t.id === (quest.task || {}).target); if (to) for (const f of [...quest.foes]) if (f.state === 'come' && Math.hypot(f.x - to.x, f.z - to.z) < d) quest.hit(f.id, now); };
      if (what === 'opened') powers.touch(cards[id].lock.key, id, now); else if (what === 'had') powers.took(id); else if (what === 'fed') { run(3); quest.feed(now); }
      else if (what === 'given') { if (!scene.things.some(t => t.id === id)) return null; powers.give(id, 'dummy_1'); scene.things = scene.things.filter(t => t.id !== id); }
      else if (left === 'task:held') run(70, () => { guard(1.1); if (quest.task && quest.task.kind === 'escort') { const p = scene.player, near = Math.hypot(who.x - p.x, who.z - p.z) < 1.6, to = near ? goal : who, d = Math.hypot(to.x - p.x, to.z - p.z) || 1, k = Math.min(1, .08 / d); scene.player = { x: p.x + (to.x - p.x) * k, z: p.z + (to.z - p.z) * k }; } });
      else if (left === 'task:fell') run(70); else if (left === 'task:rest') run(20); else if (left === 'task:clue') quest.look(quest.task.clues.find(c => !quest.seen.has(c.id))?.id || '', now); else if (left === 'task:right') { quest.open(quest.task.right, now); const c = cards[quest.task.right]; if (c.lock.inside.card) put(c.lock.inside.card); } else if (left === 'task:wrong') quest.open(quest.task.places.find(p => p !== quest.task.right && !quest.tried.has(p)), now);
      else for (let i = 0; i < right; i++) { const with_ = what === 'hit' ? tool.card.id : id, me = scene.things.find(t => t.id === with_); if (!me) return null; if (what === 'hit' && tool.card.powers[0].how === 'touch') powers.touch(with_, 'dummy_1', now); else { me.x = who.x; me.z = who.z + (tool && tool.card.powers[0].how === 'burst' ? 1 : 2); powers.use(with_, now, { x: who.x, y: .8, z: me.z }, { x: 0, y: -.1, z: -1 }); } run(2.6); }
      if (tale.beat === b) run(5); if (tale.beat.id !== n.to) { why = why || `${b.title}：${left} 没有带到 ${n.to}，而是 ${tale.beat.id}`; return null; }
    }
    seen.add(tale.beat.id); return tale.beat;
  };
  const todo = [[]]; while (todo.length && paths < 60) { const way = todo.pop(), at = play(way); if (!at) continue; paths++; if (at.end) { endings.add(at.id); continue; } real(at).forEach((_, k) => todo.push([...way, k])); }
  // A way may fail because the plan never meant it: a thing given away earlier cannot be asked for. What counts is that every beat is seen.
  const unseen = story.beats.filter(b => !seen.has(b.id)).map(b => b.id); return { ok: endings.size >= 2 && !unseen.length, endings: [...endings], paths, unseen, why };
}
