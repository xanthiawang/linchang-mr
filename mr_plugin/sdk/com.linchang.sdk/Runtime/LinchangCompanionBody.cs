// Puts the companion into a Unity scene: gives Linchang.Companion the room to look at, moves things for it, asks the service when it wants to think,
// and draws a small robot unless the game brings its own model. Add it with sdk.AddCompanion(). The decisions are in LinchangCompanion.cs.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Text;
using UnityEngine;
using UnityEngine.Networking;

namespace Linchang
{
    // What /v1/utterance and /v1/companion receive.
    [Serializable] public class CompanionInfo { public string name = ""; public List<string> words = new List<string>(); public bool asked, recent; public List<CompanionThing> things = new List<CompanionThing>(); }
    [Serializable] public class CompanionThing { public string id = "", name = "", kind = "", on = "", held = ""; public List<float> at = new List<float>(); public List<string> words = new List<string>(); }
    [Serializable] class CompanionRound { public int ago; public string order = "", thought = "", result = ""; public List<CompanionStep> steps; }
    [Serializable] class CompanionNote { public int ago; public string what = ""; }
    [Serializable] class CompanionPast { public List<CompanionRound> rounds = new List<CompanionRound>(); public List<CompanionNote> recent = new List<CompanionNote>(); }
    [Serializable] class CompanionRoom { public List<CompanionThing> things; public List<SurfaceInfo> surfaces = new List<SurfaceInfo>(); public List<float> player, me; public List<string> facts = new List<string>(); }
    [Serializable] class CompanionAsk { public string name, order, why, note, pointed; public List<CompanionStep> left; public List<string> did; public CompanionPast memory = new CompanionPast(); public CompanionRoom scene; }

    public class LinchangCompanionBody : MonoBehaviour
    {
        [Tooltip("What the player calls it.")] public string companionName = "沐沐";
        [Tooltip("Other ways speech recognition may write the name.")] public string[] alsoCalled = { "木木", "木暮", "暮暮", "慕慕", "目目", "穆穆", "牧牧", "睦睦", "姆姆", "步步", "MuMu", "mumu", "Mumu", "MUMU" };
        [Tooltip("Your own model. Its forward is +Z and its origin is at the chest. Leave empty for the small robot.")] public GameObject body;
        [Tooltip("Show what it says above its head.")] public bool showSpeech = true;
        [Tooltip("A prop it picks up counts for the player: the collect event is raised as if the player had taken it.")] public bool collectsForPlayer = true;
        /// Facts of your game it may use when it answers, for example 玩家的分数是 3.
        public Func<List<string>> Facts;
        /// It says something. Show it, or read it aloud with your own voice.
        public event Action<string> Said;
        /// It touched a registered object of the game, because the player asked for it.
        public event Action<string, GameObject> Touched;
        public Companion Mind { get; private set; }
        LinchangSDK sdk; Vector3? here; float bob, height = 0.9f, until; Transform[] palms; TextMesh bubble; Renderer lamp; readonly SceneNow scene = new SceneNow(); readonly Dictionary<string, SceneThing> pool = new Dictionary<string, SceneThing>();
        Vector3 carryOffset; Rigidbody carried; bool wasKinematic; int builtAt = -1; float floorY;

        internal void Begin(LinchangSDK owner, Vector3 at)
        {
            sdk = owner; Room(); Mind = new Companion(at.x, at.z) { Scene = Look, SpotFor = Spot, Take = TakeThing, Carry = Carry, Put = PutThing, Collect = Pick, Touch = TouchThing, Say = Speak, Log = t => Debug.Log("[Linchang] " + companionName + ": " + t), Think = q => StartCoroutine(Ask(q)) };
            if (body) body.transform.SetParent(transform, false); else Build();
        }

        // ---------- what it sees ----------
        // The room is walked on the floor the headset found. Every level surface above the floor is furniture to walk around.
        void Room() { floorY = Room(sdk, scene); }
        internal static float Room(LinchangSDK sdk, SceneNow scene)
        {
            scene.solids.Clear(); RoomSurface floor = null; foreach (var s in sdk.SurfacesNow.Values) if (s.label == "floor" && (floor == null || s.width * s.depth > floor.width * floor.depth)) floor = s;
            float floorY = floor != null ? floor.center.y : 0f;
            if (floor != null) { Box(floor, out var w, out var d); scene.x0 = floor.center.x - w / 2; scene.x1 = floor.center.x + w / 2; scene.z0 = floor.center.z - d / 2; scene.z1 = floor.center.z + d / 2; }
            else { var p = sdk.PlayerNow; scene.x0 = p.x - 4; scene.x1 = p.x + 4; scene.z0 = p.z - 4; scene.z1 = p.z + 4; }
            foreach (var s in sdk.SurfacesNow.Values) if (Mathf.Abs(s.normal.normalized.y) > 0.5f && s.center.y > floorY + 0.15f) { Box(s, out var w, out var d); scene.solids.Add(new SceneSolid { x = s.center.x, z = s.center.z, w = w, d = d }); }
            return floorY;
        }
        static void Box(RoomSurface s, out float w, out float d)
        {
            var a = s.along.normalized; var b = Vector3.Cross(s.normal.normalized, a).normalized; w = Mathf.Abs(a.x) * s.width + Mathf.Abs(b.x) * s.depth; d = Mathf.Abs(a.z) * s.width + Mathf.Abs(b.z) * s.depth;
        }
        // The middle of a thing and half of its height.
        internal static Vector3 Middle(LinchangSDK sdk, GameObject go, out float half)
        {
            var p = go.GetComponent<LinchangProp>(); if (p) { half = 0.5f * sdk.propSize * p.size; return go.transform.position + Vector3.up * half; }
            Bounds? b = null; foreach (var c in go.GetComponentsInChildren<Collider>()) if (b == null) b = c.bounds; else { var x = b.Value; x.Encapsulate(c.bounds); b = x; }
            var all = b ?? new Bounds(go.transform.position, Vector3.one * 0.1f); half = all.extents.y; return all.center;
        }
        SceneNow Look()
        {
            var p = sdk.PlayerNow; scene.player.x = p.x; scene.player.y = p.y - floorY; scene.player.z = p.z;
            if (builtAt == Time.frameCount) { foreach (var t in scene.things) t.held = sdk.PlayerHolds(t.id) ? "player" : Mind != null && Mind.Holding == t.id ? "me" : ""; return scene; }
            builtAt = Time.frameCount; scene.things.Clear();
            foreach (var one in sdk.ThingsNow())
            {
                if (!pool.TryGetValue(one.id, out var t)) t = pool[one.id] = new SceneThing { id = one.id }; var m = Middle(sdk, one.go, out var half);
                t.name = one.name; t.kind = one.kind; t.x = m.x; t.y = m.y - floorY; t.z = m.z; t.half = half; t.held = sdk.PlayerHolds(one.id) ? "player" : Mind != null && Mind.Holding == one.id ? "me" : ""; t.reached = sdk.PlayerAt(one.id); scene.things.Add(t);
            }
            foreach (var t in scene.things) t.on = t.held == "player" ? "player" : t.held == "me" ? "" : Under(t);
            return scene;
        }
        // What a thing stands on: another thing whose top is at its foot, else the surface below it.
        string Under(SceneThing t)
        {
            double foot = t.y - t.half; foreach (var o in scene.things) if (o.id != t.id && o.kind != "character" && o.held == "" && Math.Abs(o.y + o.half - foot) < 0.03 && Math.Abs(o.x - t.x) < o.half + t.half * 0.5 && Math.Abs(o.z - t.z) < o.half + t.half * 0.5) return "on:" + o.id;
            string on = ""; float best = 0.08f; var at = new Vector3((float)t.x, (float)foot + floorY, (float)t.z);
            foreach (var s in sdk.SurfacesNow.Values)
            {
                var n = s.normal.normalized; if (n.y < 0.5f) continue; var a = s.along.normalized; var deep = Vector3.Cross(n, a).normalized; var rel = at - s.center; float up = Mathf.Abs(Vector3.Dot(rel, n));
                if (up < best && Mathf.Abs(Vector3.Dot(rel, a)) <= s.width / 2 + 0.05f && Mathf.Abs(Vector3.Dot(rel, deep)) <= s.depth / 2 + 0.05f) { best = up; on = "surface:" + s.id; }
            }
            return on;
        }

        // ---------- where things can go ----------
        Spot Spot(string at, string id)
        {
            Look(); var t = id != "" ? scene.Find(id) : null; double half = t != null ? t.half : 0;
            if (at.StartsWith("on:")) { var u = scene.Find(at.Substring(3)); return u != null ? new Spot(u.x, u.y + u.half + half, u.z) : null; }
            if (at.StartsWith("to:")) { var c = scene.Find(at.Substring(3)); return c != null ? new Spot(c.x, Math.Min(c.y + 0.1, 0.8), c.z) : null; }
            if (at == "here") return here is Vector3 h ? new Spot(h.x, h.y - floorY + half, h.z) : null;
            bool Free(double x, double z, double y) { foreach (var o in scene.things) if (o.id != id && o.held == "" && o.kind != "character" && Math.Abs(o.y - y) < 0.3 && CompanionRoute.Dist(o.x, o.z, x, z) < (o.half + half) * 1.35) return false; return true; }
            if (at == "floor")
            {
                for (int k = 0; k < 8; k++)
                {
                    double x = Mind.X + 0.4 * Math.Cos(k * Math.PI / 4), z = Mind.Z + 0.4 * Math.Sin(k * Math.PI / 4); bool blocked = x < scene.x0 || x > scene.x1 || z < scene.z0 || z > scene.z1;
                    foreach (var q in scene.solids) blocked |= Math.Abs(x - q.x) < q.w / 2 + half && Math.Abs(z - q.z) < q.d / 2 + half; if (!blocked && Free(x, z, half)) return new Spot(x, half, z);
                }
                return new Spot(Mind.X, half, Mind.Z);
            }
            if (!at.StartsWith("surface:") || !sdk.SurfacesNow.TryGetValue(at.Substring(8), out var s) || s.normal.normalized.y < 0.5f) return null; double top = s.center.y - floorY; if (id == "") return new Spot(s.center.x, top, s.center.z);
            var a = s.along.normalized; var deep = Vector3.Cross(s.normal.normalized, a).normalized; float step = Mathf.Max(0.16f, (float)half * 2.2f), cost = float.MaxValue; Spot best = null;
            for (int i = -8; i <= 8; i++) for (int j = -3; j <= 3; j++)
            {
                if (Mathf.Abs(i * step) > s.width / 2 || Mathf.Abs(j * step) > s.depth / 2) continue; var p = s.center + a * (i * step) + deep * (j * step); if (!Free(p.x, p.z, top + half)) continue;
                float k = Mathf.Abs(i) + Mathf.Abs(j) * 1.5f; if (k < cost) { cost = k; best = new Spot(p.x, top + half, p.z); }
            }
            return best;
        }

        // ---------- its hands ----------
        bool TakeThing(string id)
        {
            var go = sdk.ThingNow(id); if (go == null || sdk.PlayerHolds(id)) return false; var kept = go.GetComponent<LinchangKept>(); if (kept && (kept.role == "box" || kept.role == "goal" || kept.role == "place")) return false; var falling = go.GetComponent<LinchangFall>(); if (falling) Destroy(falling);
            carried = go.GetComponent<Rigidbody>(); if (carried) { wasKinematic = carried.isKinematic; carried.isKinematic = true; } var prop = go.GetComponent<LinchangProp>(); if (prop) { prop.spin = false; go.transform.rotation = Quaternion.identity; }
            carryOffset = go.transform.position - Middle(sdk, go, out _); return true;
        }
        void Carry(string id, double x, double y, double z) { var go = sdk.ThingNow(id); if (go) go.transform.position = new Vector3((float)x, (float)y + floorY, (float)z) + carryOffset; }
        void PutThing(string id, double x, double y, double z, string at)
        {
            Carry(id, x, y, z); var go = sdk.ThingNow(id); if (carried) carried.isKinematic = wasKinematic; carried = null; if (!go) return; if (at.StartsWith("to:")) { if (!sdk.GiveNow(id)) sdk.Fling(id, Vector3.up * 0.5f); return; } Physics.SyncTransforms(); builtAt = -1;
            var prop = go.GetComponent<LinchangProp>(); if (prop) { prop.spot = go.transform.position; prop.normal = Vector3.up; prop.onReal = true; }
        }
        void Pick(string id) { var go = sdk.ThingNow(id); var prop = go ? go.GetComponent<LinchangProp>() : null; if (!prop) return; builtAt = -1; if (collectsForPlayer) prop.Collect(); else Destroy(go); }
        void TouchThing(string id) { Touched?.Invoke(id, sdk.TargetNow(id)); sdk.RaiseEvent("touch_" + id); }
        /// The player took the thing out of its hands.
        internal void Taken(string id) { if (Mind == null || Mind.Holding != id) return; carried = null; Mind.Taken(id, Time.timeAsDouble); }
        internal bool Guards(string id) { return Mind != null && Mind.Holding == id && !Mind.Offering; }

        // ---------- talking ----------
        internal CompanionInfo Info()
        {
            var i = new CompanionInfo { name = companionName, words = new List<string>(alsoCalled), asked = Time.timeAsDouble - Mind.AskedAt < 15, recent = Mind.Recent(Time.timeAsDouble), things = Things() };
            i.things.Sort((a, b) => Far(a).CompareTo(Far(b))); return i;
        }
        double Far(CompanionThing t) { return CompanionRoute.Dist(t.at[0], t.at[2], Mind.X, Mind.Z); }
        List<CompanionThing> Things()
        {
            Look(); var names = new Dictionary<string, List<string>>(); foreach (var one in sdk.ThingsNow()) names[one.id] = one.words; var o = new List<CompanionThing>();
            foreach (var t in scene.things) o.Add(new CompanionThing { id = t.id, name = t.name, kind = t.kind, on = t.on, held = t.held, at = new List<float> { (float)t.x, (float)t.y, (float)t.z }, words = names.TryGetValue(t.id, out var w) ? w : new List<string>() }); return o;
        }
        internal void Order(Command c, Pointing pointing, Pointing place)
        {
            Room(); here = place.hasPoint ? place.point : pointing.hasPoint ? pointing.point : (Vector3?)null; bool thing = pointing.info != null && (pointing.info.kind == "prop" || pointing.info.kind == "target");
            if (c.stop) Mind.Stop(Time.timeAsDouble); else Mind.Hear(c.goal, Time.timeAsDouble, c.steps, thing ? pointing.info.id : here != null ? "here" : "");
        }
        IEnumerator Ask(CompanionRequest q)
        {
            int Ago(double t) => (int)Math.Round(q.now - t); var ask = new CompanionAsk { name = companionName, order = q.order, why = q.why, note = q.note, pointed = q.pointed, left = q.left, did = q.did, scene = new CompanionRoom { things = Things(), player = new List<float> { (float)scene.player.x, 0, (float)scene.player.z }, me = new List<float> { (float)Mind.X, 0, (float)Mind.Z }, facts = Facts != null ? Facts() : new List<string>() } };
            foreach (var s in sdk.SurfacesNow.Values) ask.scene.surfaces.Add(new SurfaceInfo { id = s.id, label = s.label, width = s.width, depth = s.depth });
            foreach (var r in q.memory.Rounds) ask.memory.rounds.Add(new CompanionRound { ago = Ago(r.t), order = r.order, thought = r.thought, result = r.result, steps = r.steps });
            for (int i = Math.Max(0, q.memory.Recent.Count - 20); i < q.memory.Recent.Count; i++) ask.memory.recent.Add(new CompanionNote { ago = Ago(q.memory.Recent[i].t), what = q.memory.Recent[i].what });
            CompanionAnswer answer = null;
            using (var req = new UnityWebRequest(sdk.serviceUrl.TrimEnd('/') + "/v1/companion", "POST"))
            {
                req.uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(JsonUtility.ToJson(ask))); req.downloadHandler = new DownloadHandlerBuffer(); req.SetRequestHeader("Content-Type", "application/json"); req.SetRequestHeader("X-Linchang-Token", sdk.token); req.timeout = 24;
                yield return req.SendWebRequest();
                if (req.result == UnityWebRequest.Result.Success) { try { answer = JsonUtility.FromJson<CompanionAnswer>(req.downloadHandler.text); } catch (Exception e) { Debug.LogWarning("[Linchang] " + e.Message); } }
            }
            if (answer != null && (answer.kind == "refused" || !string.IsNullOrEmpty(answer.error))) answer = null; Mind.Reply(q.serial, answer, Time.timeAsDouble);
        }
        internal void Speak(string text) { Said?.Invoke(text); if (sdk != null) sdk.VoiceSays(text); if (bubble) { bubble.text = text; until = Time.time + 1.8f + text.Length * 0.16f; } }

        // ---------- its body ----------
        void Build()
        {
            Transform Part(PrimitiveType shape, Vector3 at, Vector3 size, Color color) { var g = GameObject.CreatePrimitive(shape); Destroy(g.GetComponent<Collider>()); g.transform.SetParent(transform, false); g.transform.localPosition = at; g.transform.localScale = size; var m = g.GetComponent<Renderer>().material; if (m.HasProperty("_BaseColor")) m.SetColor("_BaseColor", color); else m.color = color; return g.transform; }
            var white = new Color(0.96f, 0.95f, 0.93f); var black = new Color(0.09f, 0.09f, 0.11f); var blue = new Color(0.49f, 0.78f, 0.91f);
            Part(PrimitiveType.Capsule, Vector3.zero, new Vector3(0.24f, 0.185f, 0.24f), white); Part(PrimitiveType.Sphere, new Vector3(0, 0.24f, 0), new Vector3(0.28f, 0.23f, 0.245f), white); Part(PrimitiveType.Sphere, new Vector3(0, 0.24f, 0.035f), new Vector3(0.21f, 0.14f, 0.2f), black);
            Part(PrimitiveType.Sphere, new Vector3(-0.042f, 0.25f, 0.133f), new Vector3(0.03f, 0.045f, 0.015f), blue); Part(PrimitiveType.Sphere, new Vector3(0.042f, 0.25f, 0.133f), new Vector3(0.03f, 0.045f, 0.015f), blue); lamp = Part(PrimitiveType.Sphere, new Vector3(0, 0.385f, 0), Vector3.one * 0.032f, blue).GetComponent<Renderer>();
            palms = new[] { Part(PrimitiveType.Sphere, Vector3.zero, Vector3.one * 0.072f, white), Part(PrimitiveType.Sphere, Vector3.zero, Vector3.one * 0.072f, white) }; foreach (var p in palms) p.SetParent(null, true);
            if (showSpeech) { var g = new GameObject("speech"); g.transform.SetParent(transform, false); g.transform.localPosition = new Vector3(0, 0.52f, 0); bubble = g.AddComponent<TextMesh>(); bubble.anchor = TextAnchor.LowerCenter; bubble.alignment = TextAlignment.Center; bubble.characterSize = 0.012f; bubble.fontSize = 64; }
        }
        void Update()
        {
            if (Mind == null) return; bool moving = Mind.Update(Time.timeAsDouble); bob += Time.deltaTime * (moving ? 7f : 2.4f);
            height = Mathf.Lerp(height, Mind.Hand != null ? Mathf.Clamp((float)Mind.Hand.y + 0.18f, 0.42f, 1.05f) : 0.9f, Mathf.Min(1f, Time.deltaTime * 5f)); Mind.Y = height;
            // The companion's angle has its forward at (-sin, -cos); Unity's forward is (sin, cos), half a turn away.
            transform.SetPositionAndRotation(new Vector3((float)Mind.X, floorY + height + Mathf.Sin(bob) * 0.012f, (float)Mind.Z), Quaternion.Euler(moving ? 7f : 0f, (float)Mind.Yaw * Mathf.Rad2Deg + 180f, 0f));
            if (palms != null)
            {
                var h = Mind.Hand ?? (Mind.Holding != "" ? Mind.Rest() : null); var held = Mind.Holding != "" ? scene.Find(Mind.Holding) : null; float half = held != null ? (float)held.half : 0.05f;
                for (int i = 0; i < 2; i++) { float side = i == 0 ? -1 : 1; var to = h != null ? new Vector3((float)h.x, (float)h.y + floorY, (float)h.z) + transform.right * side * (half + 0.025f) : transform.position + transform.right * side * 0.19f + transform.forward * 0.03f - Vector3.up * 0.06f; palms[i].position = Vector3.Lerp(palms[i].position, to, Mathf.Min(1f, Time.deltaTime * 18f)); }
            }
            if (lamp) { var c = Mind.IsThinking ? new Color(1f, 0.82f, 0.4f) : new Color(0.49f, 0.78f, 0.91f); var m = lamp.material; if (m.HasProperty("_BaseColor")) m.SetColor("_BaseColor", c); else m.color = c; }
            if (bubble) { if (Time.time > until) bubble.text = Mind.IsThinking ? "……" : ""; var cam = Camera.main; if (cam) bubble.transform.rotation = Quaternion.LookRotation(bubble.transform.position - cam.transform.position); }
        }
        void OnDestroy() { if (palms != null) foreach (var p in palms) if (p) Destroy(p.gameObject); }
    }
}
