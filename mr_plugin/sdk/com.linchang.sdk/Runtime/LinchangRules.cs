// The fixed interpreter for standing rules. It runs rules the Linchang service has already checked; it never runs code.
// This file does not use UnityEngine, so it is tested outside Unity: mr_plugin/rules_test/run.py runs one set of
// scenarios through this interpreter and through the JavaScript one in sim/rules.js and compares the results.
using System;
using System.Collections.Generic;

namespace Linchang
{
    [Serializable] public class RuleWhen { public string @event = ""; public string kind = ""; public float seconds = 0f; public bool repeat = false; }
    [Serializable] public class RuleCondition { public string left = ""; public string cmp = ""; public float right = 0f; }
    [Serializable] public class RuleAction
    {
        public string op = ""; public string effect = ""; public string target = ""; public float amount = 1f; public float seconds = 0f;
        public string model = ""; public int count = 1; public string at = "front"; public string kind = ""; public string text = ""; public string color = "";       // color only for op "look" of a made story
    }
    [Serializable] public class Rule
    {
        public string id = ""; public string name = ""; public string text = "";
        /// What the rule does, in one Chinese sentence built by the service from the checked rule.
        public string about = "";
        public RuleWhen when = new RuleWhen();
        public List<RuleCondition> conditions = new List<RuleCondition>();
        public List<RuleAction> actions = new List<RuleAction>();
        public bool once = false; public float cooldown = 0f;
        // Running state, not part of the rule the service sends.
        [NonSerialized] public int fired; [NonSerialized] public double last = double.NegativeInfinity; [NonSerialized] public double next;
        /// Empty while the rule is active. "done", "error" or "too_fast" once it has stopped.
        [NonSerialized] public string off = "";
        [NonSerialized] public List<double> recent = new List<double>();
    }

    public class RuleEngine
    {
        public readonly List<Rule> Rules = new List<Rule>();
        public int MaxRules = 8;
        /// A rule the service was unsure about. It starts only when the player says yes.
        public Rule Pending;
        /// Carries out one action of a rule that fired.
        public Action<RuleAction, Rule> Act;
        /// How many props of this model are in the scene now. An empty model means all props.
        public Func<string, int> Alive;
        /// The current value of a state the game registered.
        public Func<string, float> State;
        /// Called when a rule is switched off, with "error" or "too_fast".
        public Action<Rule, string> Note;
        readonly Dictionary<string, int> counts = new Dictionary<string, int>();
        /// How many props of each model the player has picked up.
        public Dictionary<string, int> Counts => counts;
        bool acting;

        public bool Add(Rule rule, double now)
        {
            if (rule == null || Rules.Count >= MaxRules) return false;
            foreach (var r in Rules) if (r.id == rule.id) return false;
            rule.fired = 0; rule.last = double.NegativeInfinity; rule.off = ""; rule.recent = new List<double>();
            rule.next = rule.when.@event == "timer" ? now + rule.when.seconds : 0;
            Rules.Add(rule); return true;
        }

        /// Removes the newest rule.
        public Rule Undo() { if (Rules.Count == 0) return null; var r = Rules[Rules.Count - 1]; Rules.RemoveAt(Rules.Count - 1); return r; }
        public int Clear() { int n = Rules.Count; Rules.Clear(); return n; }
        public void Offer(Rule rule) { Pending = rule; }
        public Rule Confirm(double now) { var r = Pending; Pending = null; return r != null && Add(r, now) ? r : null; }
        public void Decline() { Pending = null; }

        /// Something happened in the game. Returns how many rules fired.
        public int Raise(string eventId, string kind, double now)
        {
            if (acting) return 0;                               // what a rule does never triggers rules, so there are no loops
            if (eventId == "collect" && !string.IsNullOrEmpty(kind)) { counts.TryGetValue(kind, out var c); counts[kind] = c + 1; }
            int n = 0;
            foreach (var r in Rules.ToArray())
            {
                if (r.off != "" || r.when.@event != eventId || (r.when.kind != "" && r.when.kind != kind)) continue;
                if (now - r.last < r.cooldown) continue;
                if (Holds(r)) { Fire(r, now); n++; }
            }
            return n;
        }

        /// Call every frame. Timer rules fire at most once per call, and a long pause does not cause a burst afterwards.
        public int Tick(double now)
        {
            if (acting) return 0;
            int n = 0;
            foreach (var r in Rules.ToArray())
            {
                if (r.off != "" || r.when.@event != "timer" || now < r.next) continue;
                r.next = r.when.repeat ? (now - r.next > r.when.seconds ? now + r.when.seconds : r.next + r.when.seconds) : double.PositiveInfinity;
                if (Holds(r)) { Fire(r, now); n++; }
                if (!r.when.repeat && r.off == "") r.off = "done";
            }
            return n;
        }

        double Value(string left)
        {
            int i = left.IndexOf(':'); if (i < 0) return 0;
            string what = left.Substring(0, i), name = left.Substring(i + 1);
            if (what == "count") { counts.TryGetValue(name, out var c); return c; }
            if (what == "alive") return Alive != null ? Alive(name) : 0;
            if (what == "state") return State != null ? State(name) : 0;
            return 0;
        }

        public static bool Compare(double a, string cmp, double b)
        {
            switch (cmp)
            {
                case ">=": return a >= b; case "<=": return a <= b; case "==": return a == b;
                case ">": return a > b; case "<": return a < b; case "!=": return a != b; default: return false;
            }
        }

        /// The current value of count:, alive: or state:, as a condition reads it.
        public double Read(string left) { return Value(left); }

        bool Holds(Rule r) { foreach (var c in r.conditions) if (!Compare(Value(c.left), c.cmp, c.right)) return false; return true; }

        void Fire(Rule r, double now)
        {
            r.fired++; r.last = now; r.recent.RemoveAll(t => now - t >= 10); r.recent.Add(now);
            if (r.recent.Count > 20) { r.off = "too_fast"; Note?.Invoke(r, "too_fast"); return; }      // more than 20 firings in 10 s: switched off
            acting = true;
            try { foreach (var a in r.actions) Act?.Invoke(a, r); }
            catch (Exception) { r.off = "error"; Note?.Invoke(r, "error"); }
            finally { acting = false; }
            if (r.once && r.off == "") r.off = "done";
        }
    }
}
