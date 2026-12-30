// The companion: a character in the player's room that hears what the player wants, carries things and talks back.
// The C# twin of sim/companion.js, where it is explained. This file does not use UnityEngine, so mr_plugin/companion_test/run.py can test it outside Unity.
// Memory, Latency, the hand-over between plans and Guard are ported from Lumine 2 (github.com/LumineResearch/Lumine2, Apache-2.0) and changed; see THIRD_PARTY.md.
using System;
using System.Collections.Generic;

namespace Linchang
{
    /// What carry, collect, touch, hold, go, follow and wait need. at: "player", "surface:<id>", "on:<thing id>" or "here".
    [Serializable] public class CompanionStep { [NonSerialized] public string result = "", from = "", named = ""; public string @do = "", thing = "", at = ""; public float seconds; [NonSerialized] public double offered = -1; [NonSerialized] public Spot spot; }
    [Serializable] public class CompanionAnswer { public string kind = "", thought = "", say = ""; public List<CompanionStep> steps = new List<CompanionStep>(); public bool more; public int ms, tries; public string error = ""; }
    public class Spot { public double x, y, z; public Spot() { } public Spot(double x, double y, double z) { this.x = x; this.y = y; this.z = z; } }
    /// held: "", "player" or "me". on: "surface:<id>", "on:<thing id>", "player" or "". kind: prop, object or character. reached: a hand of the player is at it now.
    public class SceneThing { public string id = "", name = "", kind = "object", held = "", on = ""; public double x, y, z, half, r; public bool frozen, reached, open; public PropCard card; }
    public class SceneSolid { public double x, z, w, d; }
    public class SceneNow { public Spot player = new Spot(); public List<SceneThing> things = new List<SceneThing>(); public List<SceneSolid> solids = new List<SceneSolid>(); public double x0, x1, z0, z1; public SceneThing Find(string id) { foreach (var t in things) if (t.id == id) return t; return null; } }
    public class CompanionRequest { public List<string> did; public int serial; public string why = "", note = "", order = "", pointed = "", holding = ""; public List<CompanionStep> left; public CompanionMemory memory; public double now; }

    /// Two memories in one: thought rounds that are kept, and what happened since the last thought.
    public class CompanionMemory
    {
        public class Round { public double t; public string order = "", thought = "", result = ""; public List<CompanionStep> steps = new List<CompanionStep>(); }
        public class Note { public double t; public string what = ""; }
        public readonly List<Round> Rounds = new List<Round>(); public List<Note> Recent = new List<Note>(); readonly int max, window;
        public CompanionMemory(int rounds = 15, int recent = 120) { max = rounds; window = recent; }
        public void Event(double now, string what) { Recent.Add(new Note { t = now, what = what }); if (Recent.Count > window) Recent.RemoveRange(0, Recent.Count - window); }
        public void Thought(double now, string order, string thought, List<CompanionStep> steps) { Rounds.Add(new Round { t = now, order = order, thought = thought, steps = steps }); if (Rounds.Count > max) Rounds.RemoveRange(0, Rounds.Count - max); Recent = new List<Note>(); }
        public void Result(string text) { if (Rounds.Count > 0) Rounds[Rounds.Count - 1].result = text; }
        public void ClearRecent() { Recent = new List<Note>(); }
    }

    /// A smoothed duration with a tail that decays.
    public class CompanionLatency
    {
        double mean, tail;
        public void Observe(double s) { if (!(s > 0 && s <= 60)) return; mean = mean > 0 ? mean * 0.75 + s * 0.25 : s; tail = Math.Max(s, tail * 0.9); }
        public double Seconds => mean + 0.5 * (tail - mean);
    }

    /// Reaching for a thing, or holding it, keeps the companion's hands off until a moment after the last touch.
    public class CompanionGuard
    {
        readonly double seconds; readonly Dictionary<string, double> until = new Dictionary<string, double>(); public CompanionGuard(double seconds) { this.seconds = seconds; }
        public void Trigger(string id, double now) { until[id] = now + seconds; }
        public bool Paused(string id, double now) { return until.TryGetValue(id, out var t) && t > now; }
    }

    /// Finds a way around the furniture on a 10 cm grid.
    public static class CompanionRoute
    {
        const double Cell = 0.1, Body = 0.18;
        public struct Person { public double x, z, r; }
        class Heap
        {
            public readonly List<KeyValuePair<double, int>> a = new List<KeyValuePair<double, int>>();
            bool Less(int i, int j) { var p = a[i]; var q = a[j]; return p.Key < q.Key || (p.Key == q.Key && p.Value < q.Value); }
            void Swap(int i, int j) { var t = a[i]; a[i] = a[j]; a[j] = t; }
            public void Push(double c, int v) { a.Add(new KeyValuePair<double, int>(c, v)); int i = a.Count - 1; while (i > 0) { int p = (i - 1) >> 1; if (!Less(i, p)) break; Swap(i, p); i = p; } }
            public KeyValuePair<double, int> Pop()
            {
                var top = a[0]; var end = a[a.Count - 1]; a.RemoveAt(a.Count - 1);
                if (a.Count > 0) { a[0] = end; int i = 0; for (; ; ) { int m = i, l = 2 * i + 1, r = l + 1; if (l < a.Count && Less(l, m)) m = l; if (r < a.Count && Less(r, m)) m = r; if (m == i) break; Swap(i, m); i = m; } }
                return top;
            }
        }
        public static double Dist(double ax, double az, double bx, double bz) { return Math.Sqrt((ax - bx) * (ax - bx) + (az - bz) * (az - bz)); }
        static bool Solid(double x, double z, SceneNow w) { if (x < w.x0 || x > w.x1 || z < w.z0 || z > w.z1) return true; foreach (var s in w.solids) if (Math.Abs(x - s.x) < s.w / 2 + Body && Math.Abs(z - s.z) < s.d / 2 + Body) return true; return false; }
        static bool InPerson(double x, double z, Person p) { return Dist(x, z, p.x, p.z) < p.r; }

        /// Points to walk along until `to` is within `reach`, or null when there is no way.
        public static List<Spot> Find(double fx, double fz, double tx, double tz, double reach, SceneNow w, Person who)
        {
            int nx = (int)Math.Floor((w.x1 - w.x0) / Cell) + 1, nz = (int)Math.Floor((w.z1 - w.z0) / Cell) + 1; double X(int i) => w.x0 + (i % nx) * Cell; double Z(int i) => w.z0 + (i / nx) * Cell;
            int At(double v, double lo, int n) => Math.Max(0, Math.Min(n - 1, (int)Math.Floor((v - lo) / Cell + 0.5))); int start = At(fz, w.z0, nz) * nx + At(fx, w.x0, nx);
            if (Dist(fx, fz, tx, tz) <= reach && !InPerson(fx, fz, who)) return new List<Spot>();
            var cost = new double[nx * nz]; var back = new int[nx * nz]; for (int i = 0; i < cost.Length; i++) { cost[i] = double.PositiveInfinity; back[i] = -1; }
            var heap = new Heap(); cost[start] = 0; heap.Push(0, start); int end = -1; bool inside = Solid(X(start), Z(start), w);
            while (heap.a.Count > 0)
            {
                var top = heap.Pop(); double c = top.Key; int i = top.Value; if (c > cost[i]) continue;
                if (Dist(X(i), Z(i), tx, tz) <= reach && !InPerson(X(i), Z(i), who) && !Solid(X(i), Z(i), w)) { end = i; break; }
                int cx = i % nx, cz = i / nx;
                for (int dz = -1; dz <= 1; dz++) for (int dx = -1; dx <= 1; dx++)
                {
                    int x = cx + dx, z = cz + dz; if ((dx == 0 && dz == 0) || x < 0 || z < 0 || x >= nx || z >= nz) continue; int j = z * nx + x;
                    if (Solid(X(j), Z(j), w) && !(inside && c < 0.6)) continue;
                    double k = c + Cell * (dx != 0 && dz != 0 ? 1.4142135623730951 : 1) * (InPerson(X(j), Z(j), who) ? 6 : 1); if (k < cost[j] - 1e-9) { cost[j] = k; back[j] = i; heap.Push(k, j); }
                }
            }
            if (end < 0) return null; var cells = new List<Spot>(); for (int i = end; i != start && i >= 0; i = back[i]) cells.Add(new Spot(X(i), 0, Z(i))); cells.Reverse();
            bool Clear(double ax, double az, Spot b) { int n = Math.Max(1, (int)Math.Ceiling(Dist(ax, az, b.x, b.z) / 0.04)); for (int k = 0; k <= n; k++) { double x = ax + (b.x - ax) * k / n, z = az + (b.z - az) * k / n; if (Solid(x, z, w) || InPerson(x, z, who)) return false; } return true; }
            var o = new List<Spot>(); double px = fx, pz = fz;
            for (int i = 0; i < cells.Count;) { int j = cells.Count - 1; while (j > i && !Clear(px, pz, cells[j])) j--; o.Add(cells[j]); px = cells[j].x; pz = cells[j].z; i = j + 1; }
            return o;
        }
    }

    public class Companion
    {
        // What the game gives it. Think answers later with Reply(serial, answer, now).
        public Func<SceneNow> Scene; public Func<string, string, Spot> SpotFor; public Func<string, bool> Take; public Action<string, double, double, double> Carry; public Action<string, double, double, double, string> Put;
        public Action<string> Collect, Touch, Say, Log; public Action<CompanionRequest> Think;
        public double Speed = 1.0, Reach = 0.6, Pulse = 0.35, Stuck = 12, Lost = 25, Near = 0.9; public int InvalidLimit = 3, Looks = 6, Retries = 2;
        public double X, Y = 0.9, Z, Yaw; public Spot Hand; public string Holding = ""; public string Order = ""; public double AskedAt = double.NegativeInfinity;
        public readonly CompanionMemory Memory = new CompanionMemory(); public readonly CompanionLatency Latency = new CompanionLatency(); public readonly CompanionGuard Guard;
        class Thinking { public int serial; public string why; public double at; }
        class Path { public List<Spot> points; public double x, z, again; }
        List<CompanionStep> steps = new List<CompanionStep>(); int at, serial, looks, retries, invalid; bool more, yielded, walked, asksRoom; string before = "", pointed = "", phase = "walk"; double pulse, since; double? last; Path path; Thinking thinking;

        public Companion(double x, double z, double yieldFor = 0.75) { X = x; Z = z; Guard = new CompanionGuard(yieldFor); Reset(); }
        /// It is holding a thing out to the player, who may take it.
        public bool Offering => phase == "offer";
        public CompanionStep Step => at < steps.Count ? steps[at] : null;
        public bool IsThinking => thinking != null; public bool Busy => Step != null || thinking != null;
        /// What the player says next may well be about what it just did.
        public bool Recent(double now) { return Busy || now - endedAt < 40; }
        double endedAt = double.NegativeInfinity; readonly List<string> moves = new List<string>(), did = new List<string>(); string Moves() { var o = ""; foreach (var m in moves) o += "，" + m; return o; }
        public int Serial => serial;
        void Reset() { Order = ""; Drop(); more = false; looks = retries = invalid = 0; thinking = null; Fresh(); }
        void Drop() { steps = new List<CompanionStep>(); at = 0; }
        void Fresh() { phase = "walk"; pulse = 0; path = null; since = last ?? 0; yielded = false; asksRoom = false; }
        static double Dist(double ax, double az, double bx, double bz) { return CompanionRoute.Dist(ax, az, bx, bz); }

        // ---------- what the player says ----------
        public void Hear(string text, double now, List<CompanionStep> ready = null, string pointedAt = "")
        {
            Memory.Event(now, "玩家说：" + text); if (Step != null) before = Order; Order = text; pointed = pointedAt ?? ""; looks = retries = invalid = 0;
            if (ready != null && ready.Count > 0) { thinking = null; moves.Clear(); did.Clear(); Memory.Thought(now, text, "", ready); Begin(ready, false, now); Log?.Invoke("fast"); return; }
            if (Step == null) { moves.Clear(); did.Clear(); }
            Ask("order", now);
        }
        public void Stop(double now) { Memory.Event(now, "玩家让我停下"); Memory.Result("玩家让我停下"); Reset(); Say?.Invoke("好，停了。"); Log?.Invoke("stopped"); }
        void Ask(string why, double now, string note = "", List<CompanionStep> left = null)
        {
            thinking = new Thinking { serial = ++serial, why = why, at = now }; Log?.Invoke("think " + why);
            if (why == "order" && Latency.Seconds > 1.5 && Step == null) Say?.Invoke("我想想。");
            Think?.Invoke(new CompanionRequest { did = new List<string>(did), serial = serial, why = why, note = note, order = Order, pointed = pointed, holding = Holding, left = left ?? steps.GetRange(at, steps.Count - at), memory = Memory, now = now });
        }

        // ---------- the model's answer ----------
        public void Reply(int number, CompanionAnswer answer, double now)
        {
            if (thinking == null || number != thinking.serial) { Log?.Invoke("late answer dropped"); return; }
            string why = thinking.why; Latency.Observe(now - thinking.at); thinking = null; if (answer != null && answer.steps == null) answer.steps = new List<CompanionStep>();
            string bad = answer == null ? "没有回答" : answer.kind == "do" ? Wrong(answer.steps) : "";
            if (bad != "")
            {
                invalid++; Log?.Invoke("plan refused"); Memory.Event(now, "想好的做法不成立：" + bad);
                if (invalid < InvalidLimit) { Ask(why, now, bad); return; }
                Memory.ClearRecent(); Give("我没弄明白，你换个说法。", now); return;
            }
            invalid = 0; var plan = answer.kind == "do" ? answer.steps : new List<CompanionStep>();
            Memory.Thought(now, Order, answer.thought ?? "", plan);
            if (!string.IsNullOrEmpty(answer.say) && !(why == "look_again" && plan.Count == 0)) Say?.Invoke(answer.say);
            if (answer.kind == "chat" && Step != null) { Order = before != "" ? before : Order; Memory.Result("聊了一句，接着做"); Log?.Invoke("chat, work goes on"); return; }
            if (answer.kind != "do") { if (answer.kind == "ask") AskedAt = now; Memory.Result(answer.kind == "ask" ? "我问了玩家" : "没有动手"); Drop(); more = false; Log?.Invoke(answer.kind); return; }
            if (plan.Count == 0) { Drop(); more = false; Finish(now, !string.IsNullOrEmpty(answer.say) && why != "look_again"); return; }
            if (why == "order") { moves.Clear(); did.Clear(); }
            Begin(plan, answer.more, now);
        }
        string Wrong(List<CompanionStep> plan)
        {
            var s = Scene();
            foreach (var p in plan)
            {
                bool thing = p.@do == "carry" || p.@do == "collect" || p.@do == "touch" || p.@do == "hold"; if (!thing && p.@do != "go" && p.@do != "follow" && p.@do != "wait") return "不会做：" + p.@do;
                var t = string.IsNullOrEmpty(p.thing) ? null : s.Find(p.thing); if (thing && t == null) return "房间里没有这个东西";
                if (p.@do == "collect" && t.kind != "prop") return t.name + "不是能捡走的道具"; if ((p.@do == "carry" || p.@do == "hold") && t.kind == "character") return t.name + "搬不动";
                if (p.@do == "carry" && string.IsNullOrEmpty(p.at)) return "没有说放到哪里"; if (!string.IsNullOrEmpty(p.at) && p.at.StartsWith("to:") && s.Find(p.at.Substring(3))?.kind != "character") return "没有这个人"; if (!string.IsNullOrEmpty(p.at) && p.at.StartsWith("on:") && (s.Find(p.at.Substring(3)) == null || p.at.Substring(3) == p.thing)) return "那个东西上放不了";
            }
            return "";
        }
        static bool Same(CompanionStep a, CompanionStep b) { return a != null && b != null && a.@do == b.@do && (a.thing ?? "") == (b.thing ?? "") && (a.at ?? "") == (b.at ?? ""); }
        void Begin(List<CompanionStep> plan, bool again, double now)
        {
            bool keep = Same(Step, plan[0]); steps = new List<CompanionStep>(); foreach (var p in plan) steps.Add(new CompanionStep { @do = p.@do, thing = p.thing ?? "", at = p.at ?? "", seconds = p.seconds }); at = 0; more = again;
            if (keep) Log?.Invoke("goes on with the same step"); else Fresh(); since = now;
        }

        // ---------- every frame ----------
        /// Returns whether it walked.
        public bool Update(double now)
        {
            double dt = last == null ? 0 : Math.Min(0.1, Math.Max(0, now - last.Value)); last = now; var s = Scene(); walked = false;
            foreach (var t in s.things) if (t.reached || t.held == "player") Guard.Trigger(t.id, now);
            if (thinking != null && now - thinking.at > Lost) Reply(thinking.serial, null, now);
            var p = Step; bool wait = thinking != null && thinking.why == "order" && phase != "reach" && phase != "place";
            if (p != null && !wait) { var o = Run(p, s, now, dt); if (o != "") Ended(o, now); }
            else { Hand = null; if (!Busy && Dist(X, Z, s.player.x, s.player.z) < 0.6) Walk(s.player, 0.9, s, dt, now, true); Face(s.player.x, s.player.z, dt); }
            if (Holding != "") { var h = Hand ?? Rest(); Carry(Holding, h.x, h.y, h.z); }
            return walked;
        }
        /// Where it holds a thing while it walks.
        public Spot Rest() { return new Spot(X - Math.Sin(Yaw) * 0.25, Y - 0.02, Z - Math.Cos(Yaw) * 0.25); }
        void Face(double x, double z, double dt) { double d = Math.Atan2(-(x - X), -(z - Z)) - Yaw; while (d > Math.PI) d -= 2 * Math.PI; while (d < -Math.PI) d += 2 * Math.PI; Yaw += Math.Max(-5 * dt, Math.Min(5 * dt, d)); }
        string Walk(Spot to, double reach, SceneNow s, double dt, double now, bool away = false)
        {
            var who = new CompanionRoute.Person { x = s.player.x, z = s.player.z, r = away ? 0.8 : 0.45 };
            if (path == null || now >= path.again || Dist(to.x, to.z, path.x, path.z) > 0.1) { var found = CompanionRoute.Find(X, Z, to.x, to.z, reach, s, who);
                if (found == null)
                {
                    // Is it the furniture, or only the player standing there? A person is asked for room and waited for.
                    path = null; if (CompanionRoute.Find(X, Z, to.x, to.z, reach, s, new CompanionRoute.Person { r = -1 }) == null) return "no_way"; if (!away && !asksRoom) { asksRoom = true; Say?.Invoke("借过一下。"); Log?.Invoke("waits for room"); } Face(to.x, to.z, dt); return "going";
                }
                path = new Path { points = found, x = to.x, z = to.z, again = now + 0.5 }; }
            double left = Speed * dt; var pts = path.points;
            while (pts.Count > 0 && left > 0) { var q = pts[0]; double d = Dist(X, Z, q.x, q.z); if (d > 1e-6) Face(q.x, q.z, dt); if (d <= left) { X = q.x; Z = q.z; left -= d; pts.RemoveAt(0); } else { X += (q.x - X) * left / d; Z += (q.z - Z) * left / d; left = 0; } walked = true; }
            return pts.Count > 0 ? "going" : "there";
        }
        bool Stretch(double x, double y, double z, double dt) { pulse = Math.Min(1, pulse + dt / Pulse); var r = Rest(); Hand = new Spot(r.x + (x - r.x) * pulse, r.y + (y - r.y) * pulse, r.z + (z - r.z) * pulse); return pulse >= 1; }

        string Run(CompanionStep p, SceneNow s, double now, double dt)
        {
            var t = p.thing != "" ? s.Find(p.thing) : null; Hand = null; string g; if (t != null) p.named = t.name;
            if (p.@do != "follow" && p.@do != "wait" && now - since > Stuck + (p.@do == "carry" ? Stuck : 0)) return "stuck";
            if (p.@do == "wait") return now - since >= p.seconds ? "done" : "";
            if (p.@do == "follow") { double d = Dist(X, Z, s.player.x, s.player.z); if (d > 1.3 || path != null) { if (Walk(s.player, Near, s, dt, now) != "going") path = null; } else Face(s.player.x, s.player.z, dt); return ""; }
            if (p.@do == "go") { var to = p.at == "player" ? s.player : SpotFor(p.at, ""); if (to == null) return "no_spot"; g = Walk(to, p.at == "player" ? Near : Reach, s, dt, now); if (g == "there") { Face(s.player.x, s.player.z, dt); return "done"; } return g == "no_way" ? g : ""; }
            if (t == null) return "gone";
            if (Holding != t.id)
            {
                if (Holding != "" && p.@do != "touch") return SetDown();
                if (t.held == "player") return "player_has";
                if (Guard.Paused(t.id, now)) { if (!yielded) { yielded = true; Say?.Invoke("你来。"); Log?.Invoke("yields " + t.id); } phase = "walk"; pulse = 0; since += dt; Face(t.x, t.z, dt); return ""; }
                yielded = false; if (t.frozen) { Face(t.x, t.z, dt); return now - since > 6 ? "frozen" : ""; }
                if (phase != "reach") { g = Walk(new Spot(t.x, t.y, t.z), Reach, s, dt, now); if (g == "no_way") return g; if (g == "going") return ""; phase = "reach"; pulse = 0; }
                if (Dist(X, Z, t.x, t.z) > Reach + 0.15) { phase = "walk"; path = null; return ""; }
                Face(t.x, t.z, dt); if (!Stretch(t.x, t.y, t.z, dt)) return "";
                if (p.@do == "touch") { Touch(t.id); return "done"; }
                if (p.@do == "collect") { Collect(t.id); return "done"; }
                p.from = t.on; if (!Take(t.id)) return "gone"; Holding = t.id; phase = "bring"; pulse = 0; path = null; Log?.Invoke("took " + t.id); return p.@do == "hold" ? "done" : "";
            }
            if (p.@do == "hold") return "done"; if (p.@do == "collect") { Collect(t.id); Holding = ""; return "done"; } if (p.@do == "touch") { Touch(t.id); return "done"; }
            if (phase == "reach") { phase = "bring"; pulse = 0; }
            if (p.at == "player")
            {
                g = Walk(s.player, Near, s, dt, now); if (g == "no_way") return g; if (g == "going") return ""; Face(s.player.x, s.player.z, dt); phase = "offer"; double d = Math.Max(0.01, Dist(X, Z, s.player.x, s.player.z)), k = Math.Min(0.45, d / 2) / d;
                Stretch(X + (s.player.x - X) * k, 1.05, Z + (s.player.z - Z) * k, dt); if (pulse >= 1 && p.offered < 0) { p.offered = now; since = now; Say?.Invoke("给你。"); Log?.Invoke("offers " + t.id); }
                if (p.offered >= 0 && now - p.offered > 10) { SetDown(); return "done"; } return "";
            }
            if (p.spot == null) { p.spot = SpotFor(p.at, t.id); if (p.spot == null) return "no_spot"; }
            if (phase != "place") { g = Walk(p.spot, Reach, s, dt, now); if (g == "no_way") return g; if (g == "going") return ""; phase = "place"; pulse = 0; }
            Face(p.spot.x, p.spot.z, dt); if (!Stretch(p.spot.x, p.spot.y, p.spot.z, dt)) return "";
            var q = p.spot; Put(t.id, q.x, q.y, q.z, p.at); Holding = ""; Log?.Invoke("put " + t.id + " " + p.at); return "done";
        }
        string SetDown()
        {
            var q = SpotFor("floor", Holding) ?? new Spot(X, 0, Z); Put(Holding, q.x, q.y, q.z, "floor"); Log?.Invoke("sets down " + Holding); Holding = ""; phase = "walk"; pulse = 0; path = null; return "";
        }
        /// The player took what it was carrying, out of its hand.
        public void Taken(string id, double now)
        {
            if (Holding != id) return; Holding = ""; Memory.Event(now, "玩家从我手里拿走了" + Name(id)); Log?.Invoke("player took " + id); var p = Step;
            if (p != null && p.thing == id) Ended(p.at == "player" ? "done" : "player_has", now);
        }
        string Name(string id) { var t = Scene().Find(id); return t != null ? t.name : id; }
        static string Why(string o) { switch (o) { case "gone": return "东西不在了"; case "player_has": return "玩家自己拿着"; case "no_way": return "走不过去"; case "no_spot": return "那里放不下了"; case "stuck": return "一直没做成"; case "frozen": return "它被冻住了"; } return o; }
        static string Done(string what) { switch (what) { case "carry": return "放好了。"; case "collect": return "捡到了。"; case "touch": return "碰到了。"; case "hold": return "拿着呢。"; case "go": return "到了。"; case "wait": return "等好了。"; } return "好了。"; }

        void Ended(string o, double now)
        {
            var p = Step; p.result = o; string what = Tell(p); if (o == "done") { moves.Add(what); did.Add(p.@do + " " + p.named + (p.at != "" ? " " + p.at : "")); } Memory.Event(now, o == "done" ? "做完：" + what : "没做成：" + what + "，" + Why(o)); Log?.Invoke((o == "done" ? "done " : o + " ") + p.@do + (p.thing != "" ? " " + p.thing : "") + (p.at != "" ? " " + p.at : ""));
            if (o == "done" || o == "player_has") { at++; Fresh(); if (at < steps.Count) return; Over(now); return; }
            Fresh(); if (Holding != "" && p.thing != Holding) SetDown();
            if (retries++ < Retries) { Memory.Result("做到一半：" + what + "，" + Why(o)); var left = steps.GetRange(at, steps.Count - at); Drop(); Ask("step_failed", now, what + "：" + Why(o), left); return; }
            Give("没做成，" + Why(o) + "。", now);
        }
        string Tell(CompanionStep p)
        {
            string Bare(string v) => v.StartsWith("surface:") ? v.Substring(8) : v.StartsWith("on:") ? v.Substring(3) : v;
            string a = p.at == "" ? "" : p.at == "player" ? "给玩家" : p.at == "here" ? "到玩家指的地方" : "到" + Bare(p.at);
            switch (p.@do) { case "carry": return "把" + Name(p.thing) + (p.from != "" ? "从" + Bare(p.from) : "") + "拿" + a; case "collect": return "捡起" + (p.named != "" ? p.named : p.thing); case "touch": return "碰" + (p.named != "" ? p.named : p.thing); case "hold": return "拿起" + Name(p.thing); case "go": return "走" + a; case "wait": return "等着"; } return "跟着玩家";
        }
        void Over(double now)
        {
            var s = Scene(); var order = new List<string>(); var final = new Dictionary<string, CompanionStep>(); foreach (var p in steps) if (p.@do == "carry") { if (!final.ContainsKey(p.thing)) order.Add(p.thing); final[p.thing] = p; }
            foreach (var id in order) { var p = final[id]; var t = s.Find(id); if (p.result == "done" && p.at != "player" && p.at != "here" && t != null && t.held == "" && !Guard.Paused(id, now) && t.on != p.at && retries++ < Retries) { Drop(); Ask("not_there", now, Name(id) + "不在该在的地方"); return; } }
            if (more && looks++ < Looks) { Memory.Result("这几步做完了" + Moves()); Drop(); Ask("look_again", now); return; }
            Finish(now);
        }
        void Finish(double now, bool quiet = false) { var p = steps.Count > 0 ? steps[steps.Count - 1] : null; endedAt = now; Memory.Result("做完了" + Moves()); Drop(); more = false; Log?.Invoke("finished"); if (!quiet) Say?.Invoke(p == null ? "都好了。" : p.result == "player_has" ? "好，这个你来。" : p.at == "player" && p.@do == "carry" ? "拿好。" : Done(p.@do)); }
        void Give(string text, double now) { endedAt = now; Memory.Result("没做成"); Drop(); more = false; Log?.Invoke("gives up"); Say?.Invoke(text); }
    }
}
