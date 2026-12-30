// What a prop can do. The C# twin of sim/powers.js, where cards, powers and counters are explained.
// This file does not use UnityEngine, so mr_plugin/powers_test/run.py can test it outside Unity.
using System;
using System.Collections.Generic;

namespace Linchang
{
    [Serializable] public class PowerWhat { public string op = "", effect = "", model = "", color = "", text = ""; public float amount = 1f, seconds = 3f; public int count = 1; }
    [Serializable] public class Power { public string when = "", how = "", start = "", color = "#ffcc33"; public float range = 5f, speed = 6f, radius = 0f, seconds = 3f, cooldown = 0.4f; public int uses = 0; public List<PowerWhat> what = new List<PowerWhat>(); }
    [Serializable] public class CardInside { public string model = "", card = ""; public int count = 1; }
    [Serializable] public class CardLock { public string key = ""; public CardInside inside = new CardInside(); }
    // start: how the hand makes a power with when "use" work: trigger, shake, swing, blow, eat, head, body or squeeze. See START in service/powers.py.
    /// The powers of one kind of prop. lock with an empty key means it is not locked.
    [Serializable] public class PropCard { public string id = "", zh = "", model = "", tells = "", missing = ""; public bool edible; public List<Power> powers = new List<Power>(); public CardLock @lock = new CardLock(); }
    public class PowerShot { public int n; public Power p; public SceneThing from; public double x, y, z, dx, dy, dz, gone; public bool done; }

    public class Powers
    {
        const double Step = 0.05, Shot = 0.05;
        public Func<SceneNow> Scene;
        /// Does one thing: (what, id of the thing, "player" or "", card, power, where the power came from).
        public Action<PowerWhat, string, PropCard, Power, Spot> Apply;
        /// For the picture and the sound: (shot, beam, burst, light, hit, fizzle or empty; id of the prop or number of the shot; where; to or direction; colour; size).
        public Action<string, string, Spot, Spot, string, double> Fx;
        /// Tells the rules: (event, card id).
        public Action<string, string> Raise;
        public readonly Dictionary<string, int> Counts = new Dictionary<string, int>(); public List<PowerShot> Shots = new List<PowerShot>();
        class Used { public double next = -1; public int used; }
        readonly Dictionary<string, Used> state = new Dictionary<string, Used>(); int serial;

        public void Count(string name) { Counts.TryGetValue(name, out var n); Counts[name] = n + 1; }
        static bool Locked(SceneThing t) { return t.card != null && t.card.@lock != null && !string.IsNullOrEmpty(t.card.@lock.key); }
        static double R(SceneThing t) { return t.r > 0 ? t.r : t.half; }
        static bool Meets(double x, double y, double z, SceneThing t) { double dx = x - t.x, dz = z - t.z; return Math.Sqrt(dx * dx + dz * dz) <= R(t) + Shot && Math.Abs(y - t.y) <= t.half + Shot; }
        SceneThing Find(string id) { return Scene().Find(id); }
        static SceneThing First(SceneNow s, double x, double y, double z, string own) { foreach (var t in s.things) if (t.id != own && t.held != "player" && Meets(x, y, z, t)) return t; return null; }

        // 1 it may work now, 0 not yet, -1 it is used up
        int Ready(string id, int k, Power p, double now)
        {
            string key = id + "#" + k; if (!state.TryGetValue(key, out var s)) s = state[key] = new Used(); if (now < s.next) return 0; if (p.uses > 0 && s.used >= p.uses) return -1;
            s.next = now + p.cooldown; s.used++; return 1;
        }
        public void Forget(string id) { foreach (var k in new List<string>(state.Keys)) if (k.StartsWith(id + "#")) state.Remove(k); }
        int Each(SceneThing t, string when, double now, Action<Power> run)
        {
            bool did = false, empty = false; if (t.card == null) return 0; for (int k = 0; k < t.card.powers.Count; k++) { var p = t.card.powers[k]; if (p.when != when) continue; int r = Ready(t.id, k, p, now); if (r == 1) { run(p); did = true; } else if (r == -1) empty = true; }
            return did ? 1 : empty ? -1 : 0;
        }

        /// The player uses what is in the hand. from is the tip of the prop, dir where it is aimed. Returns whether anything happened.
        public bool Use(string id, double now, Spot from, Spot dir)
        {
            var t = Find(id); if (t == null || t.card == null) return false; int r = Each(t, "use", now, p => Go(p, t, from, dir, now)); if (r == -1) Fx?.Invoke("empty", id, from, null, "", 0); if (r != 1) return false;
            Count("used:" + t.card.id); Raise?.Invoke("use_prop", t.card.id); return true;
        }
        /// It was thrown and came down. A prop that is simply put down does not land.
        public bool Land(string id, double now)
        {
            var t = Find(id); if (t == null || t.card == null) return false; var at = new Spot(t.x, t.y, t.z); if (Each(t, "land", now, p => Go(p, t, at, new Spot(0, -1, 0), now)) != 1) return false;
            Count("used:" + t.card.id); Raise?.Invoke("use_prop", t.card.id); return true;
        }
        public bool Touch(string id, string other, double now)
        {
            var t = Find(id); var o = Find(other); if (t == null || o == null || id == other) return false; bool did = false;
            if (Locked(o) && t.card != null && o.card.@lock.key == t.card.id) did = Work(new List<PowerWhat> { new PowerWhat { op = "unlock" } }, o, t, null, null) || did;
            if (t.card != null && Each(t, "touch", now, p => { did = Work(p.what, o, t, p, null) || did; }) == 1) Count("used:" + t.card.id); return did;
        }
        public bool Give(string id, string who) { var t = Find(id); var o = Find(who); if (t == null || o == null || o.kind != "character") return false; if (t.card != null) Count("given:" + t.card.id); Raise?.Invoke("give_prop", t.card != null ? t.card.id : ""); return true; }
        public void Took(string id) { var t = Find(id); if (t != null && t.card != null) Count("had:" + t.card.id); }

        /// Call every frame. held: the ids of props in a hand of the player.
        public void Tick(double now, double dt, IEnumerable<string> held)
        {
            foreach (var id in held) { var t = Find(id); if (t != null && t.card != null) Each(t, "held", now, p => Go(p, t, new Spot(t.x, t.y, t.z), null, now)); }
            if (Shots.Count == 0) return; var s = Scene();
            foreach (var q in Shots.ToArray())
            {
                double left = q.p.speed * dt;
                while (left > 0 && !q.done)
                {
                    double step = Math.Min(Step, left); left -= step; q.gone += step; q.x += q.dx * step; q.y += q.dy * step; q.z += q.dz * step; var t = First(s, q.x, q.y, q.z, q.from.id); var at = new Spot(q.x, q.y, q.z);
                    if (t != null) { q.done = true; Fx?.Invoke("end", q.n.ToString(), at, null, "", 0); Arrive(q.p, t, q.from, at); }
                    else if (q.gone >= q.p.range || q.y <= 0 || q.x < s.x0 - 0.3 || q.x > s.x1 + 0.3 || q.z < s.z0 - 0.3 || q.z > s.z1 + 0.3) { q.done = true; Fx?.Invoke("end", q.n.ToString(), at, null, "", 0); if (q.p.radius > 0) Arrive(q.p, null, q.from, at); else Fx?.Invoke("fizzle", q.n.ToString(), at, null, q.p.color, 0); }
                }
            }
            Shots.RemoveAll(q => q.done);
        }

        void Go(Power p, SceneThing t, Spot from, Spot dir, double now)
        {
            if (p.how == "light") { Fx?.Invoke("light", t.id, from, null, p.color, p.when == "held" ? p.range : -p.seconds); return; }
            if (p.how == "me") { foreach (var w in p.what) if (w.op == "effect" || w.op == "say" || w.op == "spawn") Apply(w, "player", t.card, p, from); return; }
            if (p.how == "burst") { Around(p, t, from); return; }
            if (dir == null) return; double n = Math.Sqrt(dir.x * dir.x + dir.y * dir.y + dir.z * dir.z); if (n == 0) n = 1; double dx = dir.x / n, dy = dir.y / n, dz = dir.z / n;
            if (p.how == "shoot") { var q = new PowerShot { n = ++serial, p = p, from = t, x = from.x, y = from.y, z = from.z, dx = dx, dy = dy, dz = dz }; Shots.Add(q); Fx?.Invoke("shot", q.n.ToString(), from, new Spot(dx, dy, dz), p.color, p.speed); return; }
            if (p.how == "beam")
            {
                var s = Scene(); double x = from.x, y = from.y, z = from.z, gone = 0; SceneThing hit = null; while (gone < p.range && hit == null) { gone += Step; x += dx * Step; y += dy * Step; z += dz * Step; if (y <= 0) break; hit = First(s, x, y, z, t.id); }
                Fx?.Invoke("beam", t.id, from, new Spot(x, y, z), p.color, 0); if (hit != null) Arrive(p, hit, t, new Spot(x, y, z));
            }
        }
        void Arrive(Power p, SceneThing hit, SceneThing from, Spot at) { if (p.radius > 0) Around(p, from, at); else if (hit != null) { Fx?.Invoke("hit", hit.id, at, null, p.color, 0); Work(p.what, hit, from, p, at); } }
        void Around(Power p, SceneThing from, Spot at)
        {
            Fx?.Invoke("burst", from.id, at, null, p.color, p.when == "held" ? -p.radius : p.radius); var each = p.what.FindAll(w => w.op != "spawn" && w.op != "say");
            foreach (var t in Scene().things.ToArray()) { double x = t.x - at.x, y = t.y - at.y, z = t.z - at.z; if (t.id != from.id && t.held != "player" && Math.Sqrt(x * x + y * y + z * z) <= p.radius + R(t)) Work(each, t, from, p, at); }
            foreach (var w in p.what) if (w.op == "spawn" || w.op == "say") Apply(w, "", from.card, p, at);
        }
        bool Work(List<PowerWhat> what, SceneThing t, SceneThing from, Power p, Spot at)
        {
            bool did = false, loose = t.held == ""; if (at == null) at = new Spot(from.x, from.y, from.z);
            foreach (var w in what)
            {
                bool ok; switch (w.op)
                {
                    case "effect": ok = t.kind != "prop"; break; case "turn": case "tint": case "scale": case "remove": ok = t.kind == "prop" && loose; break; case "push": case "pull": case "lift": ok = t.kind != "character" && loose; break;
                    case "unlock": ok = Locked(t) && t.card.@lock.key == from.card.id && !t.open; break; default: ok = w.op == "spawn" || w.op == "say"; break;
                }
                if (t.kind == "foe") ok = w.op != "spawn" && w.op != "say" && w.op != "unlock";          // a thief of LinchangQuest.cs: anything drives it off
                if (!ok) continue; did = true; Apply(w, t.id, from.card, p, at); if (w.op == "unlock") { Count("opened:" + t.card.id); Raise?.Invoke("open_prop", t.card.id); }
            }
            if (t.kind == "character" && (did || what.Count == 0)) { Count("hit:" + from.card.id); Count("hit:any"); Raise?.Invoke("hit_character", from.card.id); }
            return did;
        }
    }
}
