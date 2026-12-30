// Plays the game by itself after the rules have changed, to see whether it can still be finished. The C# twin of sim/playtest.js, where it is explained.
// This file does not use UnityEngine, so mr_plugin/playtest_test/run.py can test it outside Unity.
using System;
using System.Collections.Generic;

namespace Linchang
{
    public class PlaytestGame
    {
        public List<Rule> rules = new List<Rule>(); public Dictionary<string, int> counts = new Dictionary<string, int>(); public Story story; public string beat = "";
        public Dictionary<string, double> states = new Dictionary<string, double>(); public List<string> props = new List<string>(), models = new List<string>();
        public List<string> events = new List<string>(); public Dictionary<string, string> changesOn = new Dictionary<string, string>();        // state id -> the event that raises it by one
        public Func<string, bool, float, string> meaning; public int maxAlive = 30, maxPerCommand = 10, maxRules = 8;
    }
    public class PlaytestRun { public string who = "", end = "", title = ""; public int seconds, got; public bool full; public List<string> tooFast = new List<string>(); public Dictionary<string, int> fired = new Dictionary<string, int>(); }
    /// ok: the story can be finished. fine: nothing at all to report.
    public class PlaytestResult { public bool ok, fine; public string text = ""; public List<PlaytestRun> runs = new List<PlaytestRun>(); public List<string> silent = new List<string>(), off = new List<string>(); public bool full; }

    public static class Playtest
    {
        const double Pick = 2.5, AskEvery = 4, TryEvery = 3, Tick = 0.1;
        static readonly string[] Special = { "collect", "spawn", "timer" };
        public static PlaytestResult Run(PlaytestGame game, double seconds = 180)
        {
            var o = new PlaytestResult(); o.runs.Add(Once(game, "asks", true, false, seconds)); o.runs.Add(Once(game, "tries", true, true, seconds)); o.runs.Add(Once(game, "quiet", false, true, seconds));
            PlaytestRun best = null; foreach (var r in o.runs) { if (r.end != "" && (best == null || r.seconds < best.seconds)) best = r; o.full |= r.full; }
            foreach (var rule in game.rules)
            {
                if (rule.off != "") continue; bool any = false, fast = false; foreach (var r in o.runs) { any |= r.fired.TryGetValue(rule.name, out var n) && n > 0; fast |= r.tooFast.Contains(rule.name); }
                if (!any) o.silent.Add(rule.name); if (fast) o.off.Add(rule.name);
            }
            o.ok = game.story == null || best != null;
            o.text = !o.ok ? "我试了一遍，这样玩不到结局。" : o.off.Count > 0 ? "我试了一遍，规则「" + o.off[0] + "」触发太快，会自己停掉。" : o.silent.Count > 0 ? "我试了一遍，规则「" + o.silent[0] + "」一直没触发过。" : o.full ? "我试了一遍，房间会堆满东西。" : best != null && best.seconds < 6 ? "我试了一遍，" + best.seconds + " 秒就到结局了，太容易。" : best != null ? "我试了一遍，能玩到结局，最快 " + best.seconds + " 秒左右。" : "我试了一遍，没有问题。";
            o.fine = o.ok && o.off.Count == 0 && o.silent.Count == 0 && !o.full && !(best != null && best.seconds < 6);
            return o;
        }
        static Rule Copy(Rule r) { return new Rule { id = r.id, name = r.name, text = r.text, when = r.when, conditions = r.conditions, actions = r.actions, once = r.once, cooldown = r.cooldown }; }

        static PlaytestRun Once(PlaytestGame game, string who, bool asks, bool tries, double seconds)
        {
            var run = new PlaytestRun { who = who }; var props = new List<string>(game.props); var states = new Dictionary<string, double>(game.states); var later = new List<Rule>(); StoryEngine tale = null; int wish = 0, k = 0;
            int Alive(string kind) { int n = 0; foreach (var p in props) if (string.IsNullOrEmpty(kind) || p == kind) n++; return n; }
            double State(string id) { return states.TryGetValue(id, out var v) ? v : 0; }
            bool Add(string model, int n) { n = Math.Max(1, Math.Min(n == 0 ? 1 : n, game.maxPerCommand)); if (props.Count + n > game.maxAlive) { run.full = true; return false; } for (int i = 0; i < n; i++) props.Add(model); return true; }
            var engine = new RuleEngine { MaxRules = game.maxRules, Alive = Alive, State = id => (float)State(id), Note = (r, why) => { if (why == "too_fast") run.tooFast.Add(r.name); } };
            engine.Act = (a, rule) => { if (tale != null && a == rule.actions[0]) later.Add(rule); if (a.op == "spawn") Add(a.model, a.count); else if (a.op == "remove") props.RemoveAll(p => string.IsNullOrEmpty(a.kind) || p == a.kind); };
            foreach (var r in game.rules) if (r.off == "") engine.Add(Copy(r), 0); foreach (var c in game.counts) engine.Counts[c.Key] = c.Value;
            void Raise(string e, string kind, double now) { foreach (var s in game.changesOn) if (s.Value == e) states[s.Key] = State(s.Key) + 1; engine.Raise(e, kind, now); }
            if (game.story != null)
            {
                tale = new StoryEngine(game.story) { Meaning = game.meaning, Act = (a, b) => { if (a.op == "spawn") Add(a.model, a.count); else if (a.op == "remove") props.Clear(); },
                    Value = left => { int i = left.IndexOf(':'); string what = left.Substring(0, i), name = left.Substring(i + 1); int v; return what == "alive" ? Alive(name) : what == "state" ? State(name) : engine.Counts.TryGetValue(name, out v) ? v : 0; } };
                tale.Resume(string.IsNullOrEmpty(game.beat) ? game.story.start : game.beat); tale.RulesChanged(engine.Rules, 0);
            }
            var events = game.events.FindAll(e => Array.IndexOf(Special, e) < 0); double pick = Pick, ask = 1, tryAt = TryEvery, t = 0; bool Ended() => tale != null && tale.Beat != null && tale.Beat.end;
            for (int n = 1; n * Tick <= seconds + 1e-9 && !Ended(); n++)
            {
                t = n * Tick;
                if (props.Count == 0) pick = Math.Max(pick, t + Pick - Tick);
                else if (t >= pick) { string model = props[0]; props.RemoveAt(0); run.got++; Raise("collect", model, t); pick = t + Pick; }
                if (asks && props.Count == 0 && t >= ask && game.models.Count > 0) { string model = game.models[wish++ % game.models.Count]; if (Add(model, 3)) engine.Raise("spawn", model, t); ask = t + AskEvery; }
                if (tries && events.Count > 0 && t >= tryAt) { Raise(events[k++ % events.Count], "", t); tryAt = t + TryEvery; }
                engine.Tick(t); while (later.Count > 0) { var r = later[0]; later.RemoveAt(0); tale.RuleFired(r, t); } if (tale != null) tale.Tick(t);
            }
            if (Ended()) { run.end = tale.Beat.id; run.title = tale.Beat.title; } run.seconds = (int)Math.Floor(t + 0.5); foreach (var r in engine.Rules) run.fired[r.name] = r.fired; return run;
        }
    }
}
