// The same room as world.mjs, for the C# companion. Compiled only by run.py.
using System; using System.Collections.Generic; using System.Globalization; using Linchang;
class World {
    class Surf { public string id, label; public double x, y, z, w, d; }
    static readonly Surf[] Surfaces = { new Surf { id = "floor_1", label = "floor", x = 0, y = 0, z = 0.6, w = 2.4, d = 1.2 }, new Surf { id = "wall_1", label = "wall", x = 0, y = 1.55, z = -2, w = 3, d = 0 }, new Surf { id = "table_1", label = "table", x = 0.6, y = 0.75, z = -0.9, w = 1.0, d = 0.4 }, new Surf { id = "sofa_1", label = "sofa", x = -1.1, y = 0.4, z = -1.45, w = 1.3, d = 0.4 } };
    public static readonly List<SceneSolid> Solids = new List<SceneSolid> { new SceneSolid { x = 0.6, z = -0.9, w = 1.2, d = 0.6 }, new SceneSolid { x = -1.1, z = -1.55, w = 1.6, d = 0.85 } };
    public SceneNow Now = new SceneNow { player = new Spot(0, 0, 2.2), solids = Solids, x0 = -1.8, x1 = 1.8, z0 = -1.8, z1 = 2.8 }; public Companion C; public List<string> Log = new List<string>();
    static double Far(double ax, double az, double bx, double bz) => Math.Sqrt((ax - bx) * (ax - bx) + (az - bz) * (az - bz));
    public World() {
        Add("cube_1", "红色方块", "object", 0.45, 0.82, -0.8, "surface:table_1"); Add("cube_2", "蓝色方块", "object", 0.85, 0.82, -0.95, "surface:table_1"); Add("cube_3", "黄色方块", "object", -0.35, 0.07, 0.2, "surface:floor_1");
        C = new Companion(0, 1) { Scene = () => Now, SpotFor = Free, Take = id => { var t = Now.Find(id); if (t == null || t.held != "") return false; t.held = "me"; t.on = ""; return true; }, Carry = (id, x, y, z) => { var t = Now.Find(id); if (t != null) { t.x = x; t.y = y; t.z = z; } },
            Put = (id, x, y, z, a) => { var t = Now.Find(id); t.held = ""; t.x = x; t.y = y; t.z = z; t.on = a == "floor" || a == "here" ? "surface:floor_1" : a; }, Collect = id => Now.things.Remove(Now.Find(id)), Touch = id => { }, Say = t => Log.Add("says " + t), Log = t => Log.Add(t), Think = q => { } };
    }
    public void Add(string id, string name, string kind, double x, double y, double z, string on, double half = 0.07) { Now.things.Add(new SceneThing { id = id, name = name, kind = kind, x = x, y = y, z = z, on = on, half = half }); }
    Spot Free(string at, string id) {
        var t = id != "" ? Now.Find(id) : null; double half = t != null ? t.half : 0; if (at.StartsWith("on:")) { var u = Now.Find(at.Substring(3)); return u != null ? new Spot(u.x, u.y + u.half + half, u.z) : null; } if (at == "here") return null;
        bool Ok(double x, double z, double y) { foreach (var o in Now.things) if (o.id != id && o.held == "" && Math.Abs(o.y - y) < 0.3 && Far(o.x, o.z, x, z) < 0.2) return false; return true; }
        if (at == "floor") {
            for (int k = 0; k < 8; k++) { double x = C.X + 0.35 * Math.Cos(k * Math.PI / 4), z = C.Z + 0.35 * Math.Sin(k * Math.PI / 4); bool hit = false; foreach (var q in Solids) if (Math.Abs(x - q.x) < q.w / 2 + 0.05 && Math.Abs(z - q.z) < q.d / 2 + 0.05) hit = true; if (Math.Abs(x) < 1.8 && z > -1.8 && z < 2.8 && !hit && Ok(x, z, half)) return new Spot(x, half, z); }
            return new Spot(C.X, half, C.Z);
        }
        Surf s = null; foreach (var q in Surfaces) if (q.id == at.Substring(8)) s = q; if (s == null || s.label == "wall") return null; if (id == "") return new Spot(s.x, s.y, s.z); Spot best = null; double cost = double.PositiveInfinity;
        for (int a = -5; a <= 5; a++) for (int b = -2; b <= 2; b++) { double x = s.x + a * 0.21, z = s.z + b * 0.2; if (Math.Abs(x - s.x) > s.w / 2 || Math.Abs(z - s.z) > s.d / 2 + 1e-6 || !Ok(x, z, s.y + half)) continue; double k = Math.Abs(a) + Math.Abs(b) * 1.5; if (k < cost) { cost = k; best = new Spot(x, s.y + half, z); } }
        return best;
    }
    public static string F(double v) => (Math.Floor(v * 100 + 0.5) / 100 + 0.0).ToString("F2", CultureInfo.InvariantCulture).Replace("-0.00", "0.00");
    public static void Run(string name, double seconds, KeyValuePair<double, Action<World, double>>[] steps) {
        var w = new World(); var c = w.C; int seen = 0, k = 0; bool inside = false; void Print(double t) { while (seen < w.Log.Count) Console.WriteLine(name + "\t" + F(t) + "|" + w.Log[seen++]); }
        for (int n = 0; n * 0.05 <= seconds + 1e-9; n++) {
            double now = n * 0.05; for (; k < steps.Length && steps[k].Key <= now + 1e-9; k++) { steps[k].Value(w, now); Print(now); }
            c.Update(now); foreach (var s in Solids) if (Math.Abs(c.X - s.x) < s.w / 2 + 0.1 && Math.Abs(c.Z - s.z) < s.d / 2 + 0.1) inside = true; Print(now);
        }
        var parts = new List<string>(); foreach (var t in w.Now.things) parts.Add(t.id + " " + (t.held != "" ? t.held : t.on != "" ? t.on : "-") + " " + F(t.x) + " " + F(t.y) + " " + F(t.z));
        Console.WriteLine(name + "\tend|me " + F(c.X) + " " + F(c.Z) + " holding " + (c.Holding != "" ? c.Holding : "-") + " rounds " + c.Memory.Rounds.Count + " recent " + c.Memory.Recent.Count + (inside ? " INSIDE FURNITURE" : "") + "; " + string.Join("; ", parts));
    }
}
