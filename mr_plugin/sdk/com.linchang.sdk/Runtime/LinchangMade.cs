// A made world as the service returns it, and playing one through before the player goes in. The C# twin of playWorld in sim/playtest.js, where it is explained.
// This file does not use UnityEngine, so mr_plugin/world_test/run.py can test it outside Unity.
using System;
using System.Collections.Generic;

namespace Linchang
{
    [Serializable] public class WorldSpeaker { public string name = "", look = "", temper = "", job = "", model = "", shape = ""; }
    [Serializable] public class WorldThief { public string zh = "", look = "", shape = "", job = "", model = ""; }
    [Serializable] public class WorldLook { public string sky = "#8fb8de", light = "#ffffff", particles = "none", floor = "none", window = "", job = ""; }
    /// role: wish, box, key, tool, trick, bait, goal, treat, place or note. shape: a name of LinchangShapes, shown until the model is there.
    [Serializable] public class WorldThing { public string role = "", look = "", job = "", shape = "", color = ""; public bool hidden; public PropCard card = new PropCard(); }
    /// kind: wish, guard, escort or riddle.
    [Serializable] public class MadeWorld { public string id = "", kind = "wish", title = "", premise = ""; public WorldSpeaker speaker = new WorldSpeaker(); public WorldThief thief = new WorldThief(); public WorldLook look = new WorldLook(); public List<WorldThing> things = new List<WorldThing>(); public Story story = new Story(); }
    public class WorldTry { public bool ok; public int paths; public List<string> endings = new List<string>(), unseen = new List<string>(); public string why = ""; }

    public static class WorldPlay
    {
        const double Step = 0.1;
        static List<StoryNext> Real(StoryBeat b) { return b.next.FindAll(x => !x.conditions[0].left.StartsWith("fired:")); }

        /// Goes every way through the story with the real engines. ok: at least two endings, and every moment of the story was seen.
        public static WorldTry Try(MadeWorld world)
        {
            var o = new WorldTry(); var seen = new HashSet<string>(); var todo = new Stack<List<int>>(); todo.Push(new List<int>());
            while (todo.Count > 0 && o.paths < 60)
            {
                var way = todo.Pop(); var at = One(world, way, seen, o); if (at == null) continue; o.paths++; if (at.end) { if (!o.endings.Contains(at.id)) o.endings.Add(at.id); continue; }
                for (int k = 0; k < Real(at).Count; k++) todo.Push(new List<int>(way) { k });
            }
            foreach (var b in world.story.beats) if (!seen.Contains(b.id)) o.unseen.Add(b.id); o.ok = o.endings.Count >= 2 && o.unseen.Count == 0; return o;
        }

        // way: the exits to take, by number. Returns the beat it ends on, or null when an exit did not work.
        static StoryBeat One(MadeWorld world, List<int> way, HashSet<string> seen, WorldTry o)
        {
            double now = 0; var was = new Dictionary<string, int>(); var cards = new Dictionary<string, PropCard>(); foreach (var t in world.things) cards[t.card.id] = t.card;
            var who = new SceneThing { id = "dummy_1", kind = "character", x = 0, y = .6, z = -1, half = .4, r = .2 }; var scene = new SceneNow { player = new Spot(0, 0, 1.5), x0 = -2, x1 = 2, z0 = -2, z1 = 3 }; scene.things.Add(who); var goal = new QuestGoal { x = -1.4, z = 1.2 };
            void Put(string id) { if (cards.TryGetValue(id, out var c) && scene.Find(id) == null) scene.things.Add(new SceneThing { id = id, kind = "object", x = 0, y = 1, z = 1, half = .1, card = c }); }
            foreach (var t in world.things) if (!t.hidden) Put(t.card.id);
            var powers = new Powers { Scene = () => scene }; powers.Apply = (w, id, card, p, from) => { if (w.op != "unlock") return; var t = scene.Find(id); t.open = true; if (t.card.@lock.inside.card != "") Put(t.card.@lock.inside.card); };
            Spot Where(string id) { var t = id == "character" ? who : scene.Find(id); return t == null ? null : new Spot(t.x, t.y, t.z); }
            var quest = new Quest { Scene = () => scene, Where = Where, Move = (x, z) => { who.x = x; who.z = z; }, Count = powers.Count };
            int N(Dictionary<string, int> d, string k) { return d.TryGetValue(k, out var v) ? v : 0; }
            var tale = new StoryEngine(world.story) { Value = left => left.StartsWith("opened:") || left.StartsWith("had:") ? N(powers.Counts, left) : N(powers.Counts, left) - N(was, left) };
            tale.OnBeat = (b, from, why) => { was = new Dictionary<string, int>(powers.Counts); if (b.task != null && b.task.kind != "") quest.Start(b.task.kind == "escort" ? b.task.To(goal) : b.task, now); else quest.Stop(); }; tale.Start(now); var none = new string[0];
            void Run(double s, Action each = null) { var b = tale.Beat; for (double end = now + s; now < end && tale.Beat == b; now += Step) { each?.Invoke(); powers.Tick(now, Step, none); quest.Tick(now, Step); tale.Tick(now); } }
            void Guard(double d) { var to = quest.Task != null && quest.Task.kind == "escort" ? who : scene.Find(quest.Task != null ? quest.Task.target : ""); if (to != null) foreach (var f in quest.Foes.ToArray()) if (f.state == "come" && CompanionRoute.Dist(f.x, f.z, to.x, to.z) < d) quest.Hit(f.id, now); }
            // Ahead of the character on the way to the gate, but never too far from it.
            void Lead() { var p = scene.player; bool near = CompanionRoute.Dist(who.x, who.z, p.x, p.z) < 1.6; double tx = near ? goal.x : who.x, tz = near ? goal.z : who.z, d = CompanionRoute.Dist(tx, tz, p.x, p.z), k; if (d == 0) d = 1; k = Math.Min(1, .08 / d); scene.player = new Spot(p.x + (tx - p.x) * k, 0, p.z + (tz - p.z) * k); }
            var tool = world.things.Find(t => t.role == "tool"); string how = tool != null && tool.card.powers.Count > 0 ? tool.card.powers[0].how : ""; bool first = true;
            foreach (int k in way)
            {
                var b = tale.Beat; var all = Real(b); if (k >= all.Count) return null; var n = all[k]; seen.Add(b.id); string left = n.conditions[0].left; int cut = left.IndexOf(':'); string what = left.Substring(0, cut), id = left.Substring(cut + 1); if (first) { Run(4.5); first = false; }
                if (what == "opened") powers.Touch(cards[id].@lock.key, id, now); else if (what == "had") powers.Took(id); else if (what == "fed") { Run(3); quest.Feed(now); }
                else if (what == "given") { if (scene.Find(id) == null) return null; powers.Give(id, "dummy_1"); scene.things.RemoveAll(t => t.id == id); }
                else if (left == "task:held") Run(70, () => { Guard(1.1); if (quest.Task != null && quest.Task.kind == "escort") Lead(); });
                else if (left == "task:fell") Run(70); else if (left == "task:rest") Run(20); else if (left == "task:clue") { var c = quest.Task.clues.Find(x => !quest.Seen.Contains(x.id)); quest.Look(c != null ? c.id : "", now); }
                else if (left == "task:right") { quest.Open(quest.Task.right, now); var c = cards[quest.Task.right]; if (c.@lock.inside.card != "") Put(c.@lock.inside.card); } else if (left == "task:wrong") quest.Open(quest.Task.places.Find(p => p != quest.Task.right && !quest.Tried.Contains(p)), now);
                else for (int i = 0; i < n.conditions[0].right; i++)
                {
                    string with = what == "hit" ? tool.card.id : id; var me = scene.Find(with); if (me == null) return null;
                    if (what == "hit" && how == "touch") powers.Touch(with, "dummy_1", now); else { me.x = who.x; me.z = who.z + (how == "burst" ? 1 : 2); powers.Use(with, now, new Spot(who.x, .8, me.z), new Spot(0, -.1, -1)); }
                    Run(2.6);
                }
                if (tale.Beat == b) Run(5); if (tale.Beat.id != n.to) { if (o.why == "") o.why = b.title + "：" + left + " 没有带到 " + n.to + "，而是 " + tale.Beat.id; return null; }
            }
            seen.Add(tale.Beat.id); return tale.Beat;
        }
    }
}
