// Lets the story react when the player changes the rules of the game. The C# twin of sim/story.js, where it is explained.
// This file does not use UnityEngine, so mr_plugin/story_test/run.py can test it outside Unity.
using System;
using System.Collections.Generic;

namespace Linchang
{
    [Serializable] public class StoryNext { public string to = ""; public List<RuleCondition> conditions = new List<RuleCondition>(); }
    // What the player has to do on a beat of a made story: see LinchangQuest.cs. An empty kind means nothing.
    [Serializable] public class QuestGoal { public double x, z; }
    [Serializable] public class QuestClue { public string id = "", text = ""; }
    [Serializable] public class QuestTask { public string kind = "", target = "", right = ""; public double seconds, every = 5, speed = 0.45, first = 2, pace = 0.75; public int most = 2; public QuestGoal goal = new QuestGoal(); public List<string> places = new List<string>(); public List<QuestClue> clues = new List<QuestClue>(); public QuestTask To(QuestGoal at) { var t = (QuestTask)MemberwiseClone(); t.goal = at; return t; } }
    [Serializable] public class StoryBeat { public string id = "", title = "", text = "", goal = ""; public QuestTask task = new QuestTask(); public List<StoryNext> next = new List<StoryNext>(); public List<RuleAction> actions = new List<RuleAction>(); public bool end; }
    /// speaker is the id of a registered target, speaker_name what the player calls it.
    [Serializable] public class Story { public string id = "", title = "", premise = "", speaker = "", speaker_name = "", start = ""; public List<StoryBeat> beats = new List<StoryBeat>(); }

    public class StoryEngine
    {
        public const double Dwell = 4;          // seconds a beat stays before the next one may follow, so each can be read
        public readonly Story Story; public StoryBeat Beat; public readonly List<string> Path = new List<string>();
        /// Reads what a rule condition can read: count:, alive: and state:.
        public Func<string, double> Value;
        /// The story meaning the game declared for an effect: (effect, acts on a target, amount) gives a tag or "".
        public Func<string, bool, float, string> Meaning;
        public Action<RuleAction, StoryBeat> Act;
        /// (new beat, beat before or null, why: start, rule, fired, time)
        public Action<StoryBeat, StoryBeat, string> OnBeat;
        readonly Dictionary<string, int> active = new Dictionary<string, int>(), fired = new Dictionary<string, int>(); double at;

        public StoryEngine(Story story) { Story = story; }
        public void Start(double now) { Enter(Story.start, now, "start"); }
        /// Goes on from a beat without entering it: nothing is said and nothing is done. The playtest uses it.
        public void Resume(string id) { foreach (var x in Story.beats) if (x.id == id) { Beat = x; at = 0; Path.Clear(); Path.Add(id); return; } }

        /// What a rule means for the story, from what it does.
        public List<string> TagsOf(Rule rule)
        {
            var t = new List<string>(); void Add(string s) { if (!string.IsNullOrEmpty(s) && !t.Contains(s)) t.Add(s); }
            if (rule.when.@event == "timer") Add("clock");
            foreach (var a in rule.actions)
            {
                if (a.op == "spawn") Add("gifts"); else if (a.op == "remove") Add("loss"); else if (a.op == "say") Add("voice");
                else if (a.op == "effect") { bool target = !string.IsNullOrEmpty(a.target); var m = Meaning != null ? Meaning(a.effect, target, a.amount) : ""; Add(!string.IsNullOrEmpty(m) ? m : target ? "" : "player_power"); }
            }
            return t;
        }

        void Enter(string id, double now, string why)
        {
            StoryBeat b = null; foreach (var x in Story.beats) if (x.id == id) { b = x; break; }
            if (b == null) return;
            var from = Beat; Beat = b; at = now; Path.Add(id);
            OnBeat?.Invoke(b, from, why); foreach (var a in b.actions) Act?.Invoke(a, b);
        }

        double Read(string left)
        {
            int i = left.IndexOf(':'); if (i < 0) return 0; string what = left.Substring(0, i), name = left.Substring(i + 1); int v;
            if (what == "active") return active.TryGetValue(name, out v) ? v : 0;
            if (what == "fired") return fired.TryGetValue(name, out v) ? v : 0;
            return Value != null ? Value(left) : 0;
        }

        /// Call after a rule was added, confirmed, taken back or cleared, with the rules now on.
        public StoryBeat RulesChanged(IEnumerable<Rule> rules, double now)
        {
            active.Clear();
            foreach (var r in rules) if (r.off == "" || r.off == "done") foreach (var t in TagsOf(r)) { active.TryGetValue(t, out var n); active[t] = n + 1; }
            return Check(now, "rule");
        }
        public StoryBeat RuleFired(Rule rule, double now) { foreach (var t in TagsOf(rule)) { fired.TryGetValue(t, out var n); fired[t] = n + 1; } return Check(now, "fired"); }
        public StoryBeat Tick(double now) { return Check(now, "time"); }

        StoryBeat Check(double now, string why)
        {
            if (Beat == null || Beat.end || (now - at < Dwell && Path.Count > 1)) return null;
            foreach (var n in Beat.next)
            {
                if (n.conditions.Count == 0) continue; bool all = true;
                foreach (var c in n.conditions) if (!RuleEngine.Compare(Read(c.left), c.cmp, c.right)) { all = false; break; }
                if (all) { Enter(n.to, now, why); return Beat; }
            }
            return null;
        }
    }
}
