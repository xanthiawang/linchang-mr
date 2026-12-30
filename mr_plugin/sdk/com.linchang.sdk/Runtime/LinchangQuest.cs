// What the player has to do on a beat of a made story besides using and giving things: hold out against thieves, lead the character somewhere, or find out
// where something is hidden. The C# twin of sim/quest.js, where it is explained. This file does not use UnityEngine, so quest_test/run.py can test it.
using System;
using System.Collections.Generic;

namespace Linchang
{
    public class QuestFoe { public string id = "", state = "come"; public double x, y, z, ax, az, until; }

    public class Quest
    {
        const double Hover = 1.0, Near = 0.38, Leash = 2.3, Close = 0.85, Stunned = 2.5; static readonly double[] Sides = { 0.35, -0.6, 0.9, -0.2, -1.1, 0.6, 1.25, -0.85 };
        public Func<SceneNow> Scene; /// Where the character ("character") or a thing is, or null.
        public Func<string, Spot> Where; public Action<double, double> Move; public Action<string> Count;
        /// (foe, stopped, took, gone, fed, wait, scared, clue, right or wrong; the thief or null; the id or the text)
        public Action<string, QuestFoe, string> Fx;
        public QuestTask Task { get; private set; } public readonly List<QuestFoe> Foes = new List<QuestFoe>(); public int Lost { get; private set; }
        class Way { public List<Spot> pts; public double again; }
        double from, next, scared = -1; bool done, waits; int serial; Way path; /// What has been read and what has been opened, by id.
        public readonly HashSet<string> Seen = new HashSet<string>(), Tried = new HashSet<string>();
        static double Far(double ax, double az, double bx, double bz) { return CompanionRoute.Dist(ax, az, bx, bz); }

        public void Stop() { Task = null; foreach (var f in Foes) Fx?.Invoke("gone", f, f.id); Foes.Clear(); Lost = 0; path = null; scared = -1; done = false; waits = false; Seen.Clear(); Tried.Clear(); }
        /// Looking for something goes on from beat to beat: what has been read and opened stays so.
        public void Start(QuestTask task, double now) { if (task.kind == "find" && Task != null && Task.kind == "find") { done = false; return; } Stop(); Task = task; from = now; next = now + task.first; }
        public bool Busy => Task != null && !done;
        public double Left(double now) { return Busy && Task.seconds > 0 ? Math.Max(0, Task.seconds - (now - from)) : 0; }
        void End(string name, double now) { done = true; foreach (var f in Foes) if (f.state == "come") { f.state = "flee"; f.until = now + 1.2; } Count("task:" + name); }

        /// Something of the player's reached a thief: a shot, a burst, a push, a slap.
        public bool Hit(string id, double now) { var f = Foes.Find(x => x.id == id); if (f == null || f.state != "come") return false; f.state = "flee"; f.until = now + 1.2; Count("task:stopped"); Fx?.Invoke("stopped", f, f.id); return true; }
        /// What they really want was given to one of them, or thrown among them.
        public bool Feed(double now) { if (!Busy) return false; foreach (var f in Foes) if (f.state == "come") { f.state = "fed"; f.until = now + 3; } done = true; Fx?.Invoke("fed", null, ""); Count("fed:foe"); return true; }
        /// The player has taken a clue in the hand. Returns what it says.
        public string Look(string id, double now) { if (Task == null || Task.kind != "find") return ""; var c = Task.clues.Find(x => x.id == id); if (c == null) return ""; if (Seen.Add(id)) Count("task:clue"); Fx?.Invoke("clue", null, c.text); return c.text; }
        /// The player opens one of the places. Returns "right", "wrong" or "".
        public string Open(string id, double now) { if (Task == null || Task.kind != "find" || done || !Task.places.Contains(id) || !Tried.Add(id)) return ""; if (id == Task.right) { done = true; Count("task:right"); Fx?.Invoke("right", null, id); return "right"; } Count("task:wrong"); Fx?.Invoke("wrong", null, id); return "wrong"; }

        /// Nothing happens for this long: somebody is explaining, or the player is asking.
        public void Wait(double dt) { from += dt; next += dt; if (scared > 0) scared += dt; foreach (var f in Foes) f.until += dt; }

        public void Tick(double now, double dt)
        {
            foreach (var f in Foes.ToArray()) if (f.state != "come") { if (f.state == "flee") { f.x += f.ax * 1.6 * dt; f.z += f.az * 1.6 * dt; f.y += 0.5 * dt; } if (now >= f.until) { Foes.Remove(f); Fx?.Invoke("gone", f, f.id); } }
            var t = Task; if (t == null || done) return; if (t.kind == "rest") { if (now - from >= t.seconds) End("rest", now); return; } if (t.kind == "find") return;
            var s = Scene(); if (t.kind == "escort" && Lead(t, s, now, dt)) return; if (t.kind == "guard" && now - from >= t.seconds) { End("held", now); return; }
            if (now >= next && !(t.kind == "guard" && t.seconds - (now - from) < 3)) { next = now + t.every; Come(s); }
            var to = Where(t.kind == "escort" ? "character" : t.target); if (to == null) return;
            foreach (var f in Foes.ToArray())
            {
                if (f.state != "come") continue; double d = Far(f.x, f.z, to.x, to.z); if (d > 1e-6) { f.ax = -(to.x - f.x) / d; f.az = -(to.z - f.z) / d; } double step = Math.Min(t.speed * dt, d); f.x -= f.ax * step; f.z -= f.az * step; f.y += (Math.Max(to.y, 0.5) - f.y) * Math.Min(1, dt * (d < 1.2 ? 1.5 : 0.2));
                if (d - step <= Near)
                {
                    f.state = "took"; f.until = now + 0.8; Lost++; Fx?.Invoke("took", f, f.id); if (t.kind == "escort") { scared = now + Stunned; Fx?.Invoke("scared", f, f.id); } if (Lost > t.most) { End("fell", now); return; }
                }
            }
        }
        void Come(SceneNow s)
        {
            // From behind the thing they want, as the player sees it, a little more to the left or right each time. On the way with the character they come from ahead.
            int n = ++serial; var to = Where(Task.kind == "escort" ? "character" : Task.target) ?? new Spot(); var p = s.player; double ahead = Task.kind == "escort" ? Math.Atan2(Task.goal.z - to.z, Task.goal.x - to.x) : Math.Atan2(to.z - p.z, to.x - p.x), x = to.x, z = to.z, best = -1;
            for (int k = 0; k < Sides.Length && best < 1.5; k++) { double a = ahead + Sides[(n - 1 + k) % Sides.Length], u = Math.Max(s.x0 - 0.3, Math.Min(s.x1 + 0.3, to.x + Math.Cos(a) * 2.1)), v = Math.Max(s.z0 - 0.3, Math.Min(s.z1 + 0.3, to.z + Math.Sin(a) * 2.1)), d = Far(u, v, to.x, to.z); if (d > best) { best = d; x = u; z = v; } }
            var f = new QuestFoe { id = "foe_" + n, x = x, y = Hover + 0.35, z = z }; Foes.Add(f); Fx?.Invoke("foe", f, f.id);
        }
        bool Lead(QuestTask t, SceneNow s, double now, double dt)
        {
            var c = Where("character"); if (c == null) return false; if (Far(c.x, c.z, t.goal.x, t.goal.z) <= 0.55) { End("held", now); return true; } if (now < scared) return false;
            var p = s.player; double d = Far(c.x, c.z, p.x, p.z); bool w = d > Leash; if (w != waits) { waits = w; if (w) Fx?.Invoke("wait", null, ""); } if (w) { path = null; return false; }
            bool home = Far(p.x, p.z, t.goal.x, t.goal.z) < 1.2; double tx = home ? t.goal.x : p.x, tz = home ? t.goal.z : p.z, stop = home ? 0.3 : Close; if (!home && d <= stop) { path = null; return false; }
            if (path == null || now >= path.again) path = new Way { pts = CompanionRoute.Find(c.x, c.z, tx, tz, stop, s, new CompanionRoute.Person { x = p.x, z = p.z, r = home ? -1 : 0.45 }) ?? new List<Spot>(), again = now + 0.5 };
            double left = t.pace * dt, x = c.x, z = c.z; var pts = path.pts; while (pts.Count > 0 && left > 0) { var q = pts[0]; double k = Far(x, z, q.x, q.z); if (k <= left) { x = q.x; z = q.z; left -= k; pts.RemoveAt(0); } else { x += (q.x - x) * left / k; z += (q.z - z) * left / k; left = 0; } }
            Move(x, z); return false;
        }
    }
}
