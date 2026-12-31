// Puts what props can do and made worlds into a Unity scene: asks the service for cards and worlds, carries powers out on real objects, draws shots, rays and
// bursts, dresses the room and the character, and runs the story. Add it with sdk.EnableWorlds(). What happens is decided in LinchangPowers.cs, LinchangQuest.cs and LinchangStory.cs.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Text;
using UnityEngine;
using UnityEngine.Networking;

namespace Linchang
{
    [Serializable] class WorldState { public string id = "", state = "", say = "", error = ""; public MadeWorld world; }
    [Serializable] class CardAsk { public string name, text; public Manifest manifest; }
    [Serializable] class WorldAsk { public string ask; public Manifest manifest; }
    [Serializable] class Nothing { }
    [Serializable] class WorldJob { public string id = "", state = "", model = "", error = ""; public bool image; }

    /// On a prop of a made world: the story needs it, so nothing may delete it or turn it into something else.
    public class LinchangKept : MonoBehaviour { public string role = ""; }

    public class LinchangWorld : MonoBehaviour
    {
        [Tooltip("The object that plays the character of a made story. It must be registered with RegisterTarget. Leave empty to use an object the SDK makes.")] public GameObject character; public string characterId = "dummy_1";
        [Tooltip("Where the picture outside the window hangs. Leave empty to use the largest wall the headset found.")] public Transform window;
        [Tooltip("Paint a new floor over the real one while a world is on.")] public bool paintFloor = true;
        /// Progress and small remarks: 我想想这个故事. Shown by the companion when there is one.
        public event Action<string> Says; public event Action<MadeWorld> Entered; public event Action Left;
        /// A prop has its function. tells says how to use it: 扣食指发射，打中的会冻住.
        public event Action<GameObject, PropCard> CardReady;
        /// Shots, rays, bursts and hits, for your own pictures and sounds: (kind, where, to or direction, colour, size). Turn drawEffects off to draw them yourself.
        public event Action<string, Vector3, Vector3, Color, float> Effect; public bool drawEffects = true;
        /// What the player has to do now, for a small sign: 还要守 21 秒，被拿走 0 次，最多 1 次. Empty when there is nothing to show.
        public event Action<string> TaskChanged; public string TaskText { get; private set; } = "";
        /// A clue was read. All that have been read are in Clues.
        public event Action<string> ClueRead; public readonly List<string> Clues = new List<string>();
        public MadeWorld World { get; private set; } public Powers Powers { get; private set; } public Quest Quest { get; private set; }
        LinchangSDK sdk; Story before; Dictionary<string, int> countedFrom = new Dictionary<string, int>(); readonly Dictionary<string, PropCard> cards = new Dictionary<string, PropCard>(), known = new Dictionary<string, PropCard>(); readonly HashSet<string> open = new HashSet<string>(); readonly SceneNow scene = new SceneNow();
        readonly Dictionary<string, Transform> shots = new Dictionary<string, Transform>(); readonly Dictionary<string, float> touched = new Dictionary<string, float>(); int visit; bool making; GameObject dressing, madeCharacter, pane, floor; ParticleSystem air; Color ambient; bool hadAmbient; Material glow;
        class Flying { public QuestFoe f; public GameObject go; public float t; } readonly Dictionary<string, Flying> flock = new Dictionary<string, Flying>(); string thiefModel = ""; Texture2D thiefPicture;

        internal void Begin(LinchangSDK owner)
        {
            sdk = owner; Powers = new Powers { Scene = Look, Apply = Do, Fx = Draw, Raise = (e, card) => sdk.RaiseEvent(e) };
            Quest = new Quest { Scene = Look, Where = WhereIs, Count = Powers.Count, Fx = Happens, Move = (x, z) => { var who = sdk.TargetNow(characterId); if (who) who.transform.position = new Vector3((float)x, who.transform.position.y, (float)z); } };
            sdk.RegisterEvent("use_prop", "用了道具", "The player uses the thing in the hand, for example fires a gun or blows a horn.", "开火", "开枪", "发射", "用道具", "使用道具"); sdk.RegisterEvent("hit_character", "打中角色", "What the player used reaches the character.", "打中角色", "打中他", "打中它");
            sdk.PropSpawned += (go, c) => { var p = go.GetComponent<LinchangProp>(); if (p && !go.GetComponent<LinchangKept>()) StartCoroutine(AskCard(p, c)); };
            sdk.PropGone += id => { cards.Remove(id); open.Remove(id); zones.Remove(id); Powers.Forget(id); };
        }

        // ---------- what the engine sees ----------
        SceneNow Look()
        {
            scene.things.Clear(); LinchangCompanionBody.Room(sdk, scene); float y0 = sdk.FloorNow; var me = sdk.PlayerNow; scene.player = new Spot(me.x, me.y - y0, me.z);
            foreach (var one in sdk.ThingsNow())
            {
                var m = LinchangCompanionBody.Middle(sdk, one.go, out var half); cards.TryGetValue(one.id, out var card); float r = half; if (one.kind == "character") { var c = one.go.GetComponentInChildren<Collider>(); if (c) r = Mathf.Max(c.bounds.extents.x, c.bounds.extents.z); }
                scene.things.Add(new SceneThing { id = one.id, name = one.name, kind = one.go.GetComponent<LinchangKept>() ? "object" : one.kind, x = m.x, y = m.y - y0, z = m.z, half = half, r = r, held = sdk.PlayerHolds(one.id) ? "player" : sdk.CompanionHolds(one.id) ? "me" : "", card = card, open = open.Contains(one.id) });
            }
            foreach (var w in flock.Values) if (w.f.state == "come") scene.things.Add(new SceneThing { id = w.f.id, name = World.thief.zh, kind = "foe", x = w.f.x, y = w.f.y, z = w.f.z, half = .15, r = .17 });
            return scene;
        }
        Spot S(Vector3 v) { return new Spot(v.x, v.y - sdk.FloorNow, v.z); } Vector3 V(Spot s) { return new Vector3((float)s.x, (float)s.y + sdk.FloorNow, (float)s.z); }
        static Color Hex(string s, Color other) { return ColorUtility.TryParseHtmlString(s, out var c) ? c : other; }

        // ---------- in the player's hand ----------
        /// Use a thing the player holds: from is its tip, dir where it is aimed. Bare hands do this by pulling the index finger; call it from a trigger button too.
        public bool Use(string id, Vector3 from, Vector3 dir) { return Powers.Use(id, Time.timeAsDouble, S(from), new Spot(dir.x, dir.y, dir.z)); }
        internal bool UsedByHand(string id, Vector3 dir) { var go = sdk.ThingNow(id); if (!go) return false; if (Aims(id)) StartCoroutine(AfterShot(id, Reached())); return Use(id, LinchangCompanionBody.Middle(sdk, go, out _), Helped(id, LinchangCompanionBody.Middle(sdk, go, out _), dir)); }
        // Whether a shot met anything is seen a moment later, and said the first times.
        int hitWords, missWords; int Reached() { Powers.Counts.TryGetValue("hit:any", out var a); Powers.Counts.TryGetValue("task:stopped", out var b); return a + b; }
        IEnumerator AfterShot(string id, int before) { string tells = cards.TryGetValue(id, out var c) ? c.tells : ""; yield return new WaitForSeconds(1.3f); if (Reached() > before) { if (World == null && hitWords++ < 2) sdk.Answer(Guide.Hit(tells)); } else if (missWords++ < 3) sdk.Answer(Guide.Missed(false)); }
        // While something that is aimed is in the hand, a red dot shows what it would hit; green when that is the character or a thief.
        GameObject dot; Material dotPaint;
        void Dot()
        {
            string id = "", side = ""; foreach (var s in new[] { "right", "left" }) { var h = sdk.HeldIn(s); if (h != "" && sdk.Palm(s) != null && Aims(h)) { id = h; side = s; } } var go = id != "" ? sdk.ThingNow(id) : null; if (!go) { if (dot) dot.SetActive(false); return; }
            if (!dot) { dot = GameObject.CreatePrimitive(PrimitiveType.Sphere); Destroy(dot.GetComponent<Collider>()); dot.name = "linchang_dot"; dotPaint = dot.GetComponent<Renderer>().material; dotPaint.shader = Shader.Find("Sprites/Default"); dotPaint.renderQueue = 4000; }
            var from = LinchangCompanionBody.Middle(sdk, go, out _); var dir = Helped(id, from, sdk.HandForward(side)); float far = Mathf.Max(dir.magnitude, 3f); dir.Normalize(); var at = from + dir * far; bool on = false;
            foreach (var m in Marks()) if (Vector3.Angle(m - from, dir) < 2.3f) { at = m; on = true; break; }
            if (!on) { float near = 8f; foreach (var hit in Physics.RaycastAll(from + dir * 0.2f, dir, 8f)) if (hit.distance < near && !hit.transform.IsChildOf(go.transform)) { near = hit.distance; at = hit.point; } }
            dot.SetActive(true); dot.transform.position = at; dot.transform.localScale = Vector3.one * 0.024f * Mathf.Max(1f, Vector3.Distance(at, sdk.PlayerNow)) * (on ? 1.7f : 1f); dotPaint.color = on ? new Color(0.19f, 0.82f, 0.35f) : new Color(1f, 0.23f, 0.19f);
        }
        // The points of the character and of the thieves that a shot is meant for.
        List<Vector3> Marks() { var marks = new List<Vector3>(); var who = sdk.TargetNow(characterId); if (who) { var m = LinchangCompanionBody.Middle(sdk, who, out var half); marks.Add(m); marks.Add(m + Vector3.up * half * 0.6f); marks.Add(m - Vector3.up * half * 0.5f); } foreach (var w in flock.Values) if (w.f.state == "come" && w.go) marks.Add(w.go.transform.position); return marks; }

        // ---------- what is true right now ----------
        string SideOf(Vector3 at) { var to = at - sdk.PlayerNow; to.y = 0; return Guide.Side(-Vector3.SignedAngle(sdk.FacingNow, to, Vector3.up)); }
        static readonly Dictionary<string, string> OnTop = new Dictionary<string, string> { ["table"] = "的桌子上", ["sofa"] = "的沙发上", ["bed"] = "的床上", ["chair"] = "的椅子上", ["cabinet"] = "的柜子上", ["floor"] = "的地上" };
        string StandsOn(Vector3 m, float half)
        {
            foreach (var s in sdk.RoomNow) { if (!OnTop.TryGetValue(s.label ?? "", out var words) || s.normal.y < 0.7f || Mathf.Abs(m.y - half - s.center.y) > 0.12f) continue; var d = m - s.center; var across = Vector3.Cross(s.normal, s.along); if (Mathf.Abs(Vector3.Dot(d, s.along.normalized)) <= s.width / 2 && Mathf.Abs(Vector3.Dot(d, across.normalized)) <= s.depth / 2) return words; } return "";
        }
        /// In plain words, for questions such as 我拿到的是枪吗 or 蜜贼从哪边来: the service answers from this and from nothing else. The twin of facts() in sim/sim.js.
        internal List<string> Facts()
        {
            var o = new List<string>(); string How(string id) { return cards.TryGetValue(id, out var c) && !string.IsNullOrEmpty(c.tells) ? "，用法是" + Guide.Use(c.tells, sdk.HandsActive, "拿着它扣扳机").TrimEnd('。') : ""; } var mine = new List<string>(); foreach (var id in sdk.HeldNow()) mine.Add(sdk.NameOf(id) + How(id));
            o.Add(mine.Count > 0 ? "玩家手里拿着" + string.Join("和", mine) : "玩家手里没有东西"); if (mine.Count > 0) o.Add(Guide.Aim(false)); var beat = sdk.StoryBeat;
            if (World != null && beat != null)
            {
                string who = World.speaker.name; o.Add("正在玩故事「" + World.title + "」，" + World.premise); o.Add("玩家不是" + who + "，是来帮忙的人"); var g = sdk.TargetNow(characterId); if (g) o.Add(who + "在" + SideOf(g.transform.position)); o.Add(beat.end ? "故事已经讲完了，说再来一次可以重玩" : "现在要做的是：" + beat.goal);
                if (World.thief.zh != "") { var from = new List<string>(); foreach (var w in flock.Values) if (w.f.state == "come") { var s = SideOf(V(new Spot(w.f.x, w.f.y, w.f.z))); if (!from.Contains(s)) from.Add(s); } o.Add(flock.Count > 0 ? World.thief.zh + "正从" + (from.Count > 0 ? string.Join("和", from) : "远处") + "飞来" : World.thief.zh + "现在还没有来"); o.Add("赶走" + World.thief.zh + "，用道具对准它，或者用手拍它"); }
                if (Clues.Count > 0) o.Add("读到的线索：" + string.Join("", Clues));
            }
            else o.Add("现在没有在玩故事"); if (making) o.Add("新故事正在编，还没好");
            var near = new List<KeyValuePair<float, string>>(); foreach (var one in sdk.ThingsNow()) { if (one.kind == "character" || sdk.PlayerHolds(one.id)) continue; var m = LinchangCompanionBody.Middle(sdk, one.go, out var half); near.Add(new KeyValuePair<float, string>(Vector3.Distance(m, sdk.PlayerNow), sdk.NameOf(one.id) + "在" + SideOf(m) + StandsOn(m, half) + How(one.id))); }
            near.Sort((a, b) => a.Key.CompareTo(b.Key)); for (int i = 0; i < near.Count && i < 9; i++) o.Add(near[i].Value); var rules = new List<string>(); foreach (var r in sdk.RulesNow) rules.Add(r.text); if (rules.Count > 0) o.Add("现在的规则：" + string.Join("；", rules));
            for (int i = 0; i < o.Count; i++) if (o[i].Length > 80) o[i] = o[i].Substring(0, 80); return o;
        }
        /// Names that may be said now, so that speech recognition writes them as they are.
        internal List<string> SpokenWords()
        {
            var o = new List<string>(); void Put(string w) { if (!string.IsNullOrEmpty(w) && !o.Contains(w) && System.Text.RegularExpressions.Regex.IsMatch(w, "^[\u4e00-\u9fff]{2,8}$")) o.Add(w); }
            if (World != null) { Put(World.speaker.name); Put(World.thief.zh); foreach (var t in World.things) Put(t.card.zh); } foreach (var one in sdk.ThingsNow()) if (one.kind != "character") Put(sdk.NameOf(one.id)); Put("机器人"); if (sdk.CompanionName != "") Put(sdk.CompanionName); return o;
        }
        // Nobody holds a hand as steady as a gun rest: a character or a thief less than 12 degrees off is what was meant.
        Vector3 Helped(string id, Vector3 from, Vector3 dir)
        {
            if (!Aims(id)) return dir; float best = 12f; var to = dir;
            foreach (var m in Marks()) { var v = m - from; float a = Vector3.Angle(v, dir); if (v.magnitude < 7f && a < best) { best = a; to = v; } } return to;
        }
        // Something was done with the thing in the hand. It works when that is how such a thing starts: a gun by its trigger, a bell by shaking, a horn at the mouth.
        float wrongWay = -99f; class Zone { public string z = ""; public float at; public bool done = true; } readonly Dictionary<string, Zone> zones = new Dictionary<string, Zone>();
        internal void Started(string how, string id, Vector3 dir)
        {
            if (!cards.TryGetValue(id, out var c)) return; bool any = false, mine = false; foreach (var p in c.powers) if (p.when == "use") { any = true; if ((string.IsNullOrEmpty(p.start) ? "trigger" : p.start) == how) mine = true; }
            if (how == "eat" && c.edible && Role(id) == "" && !c.powers.Exists(p => p.start == "eat")) { StartCoroutine(Eaten(id, c.zh)); return; }       // a hamburger has no power, but it can be eaten
            if (mine) { if (UsedByHand(id, dir) && how == "eat" && Role(id) == "") StartCoroutine(Eaten(id, c.zh)); }
            else if (how == "trigger" && any && Time.time - wrongWay > 12f) { wrongWay = Time.time; sdk.Answer(Guide.Use(c.tells, true)); }
        }
        IEnumerator Eaten(string id, string name) { yield return new WaitForSeconds(0.5f); var go = sdk.ThingNow(id); if (!go) yield break; sdk.LetGoOf(id); Destroy(go); sdk.Answer(name + "用完了。"); }
        // Where a thing has been lifted to, seen from the head.
        void Zones()
        {
            foreach (var side in new[] { "left", "right" })
            {
                var id = sdk.HeldIn(side); var go = id != "" ? sdk.ThingNow(id) : null; if (!go || !cards.TryGetValue(id, out var c)) continue; var d = LinchangCompanionBody.Middle(sdk, go, out var r) - sdk.PlayerNow; float flat = new Vector2(d.x, d.z).magnitude;
                string z = flat > 0.24f + r ? "" : d.y > 0.06f ? "head" : d.y > -0.26f ? "mouth" : d.y > -0.75f && flat < 0.2f + r ? "body" : ""; if (!zones.TryGetValue(id, out var s)) s = zones[id] = new Zone { at = Time.time };
                if (z != s.z) { s.z = z; s.at = Time.time; s.done = z == ""; } if (s.done || Time.time - s.at < (z == "body" ? 0.7f : 0.22f)) continue; s.done = true;
                foreach (var how in z == "mouth" ? new[] { "blow", "eat" } : new[] { z }) if (c.powers.Exists(p => p.start == how) || how == "eat" && c.edible) Started(how, id, sdk.FacingNow);
            }
        }
        /// Thrown away means not wanted any more. What the story needs, a ball, and what works by being thrown are something else.
        internal bool Unwanted(string id) { return Role(id) == "" && !(cards.TryGetValue(id, out var c) && (c.powers.Exists(p => p.when == "land") || c.zh.Contains("球"))); }
        internal void Took(string id) { Powers.Took(id); if (Role(id) == "note") Read(id); }
        internal void Landed(string id) { if (!Feed(id)) Powers.Land(id, Time.timeAsDouble); }
        string Role(string id) { var go = sdk.ThingNow(id); var k = go ? go.GetComponent<LinchangKept>() : null; return k ? k.role : ""; }
        /// Aimed with the hand, so it has to point where the hand points: guns, wands.
        internal bool Aims(string id) { return cards.TryGetValue(id, out var c) && c.powers.Exists(p => p.when == "use" && (p.how == "shoot" || p.how == "beam") && (string.IsNullOrEmpty(p.start) || p.start == "trigger" || p.start == "swing")); }
        internal bool IsNote(string id) { return Role(id) == "note"; } internal bool Stays(string id) { var r = Role(id); return r == "box" || r == "goal" || r == "place"; }
        // The prop of the story that has this card, or "".
        string PropOf(string card) { foreach (var c in cards) if (c.Value.id == card && Role(c.Key) != "") return c.Key; return ""; }
        /// A chest, a gate or a flowerpot of the story stays where it is when a hand closes on it. A flowerpot is opened instead.
        internal bool StandsFast(string id) { if (!Stays(id)) return false; if (IsPlace(id)) OpenPlace(id); else if (cards.TryGetValue(id, out var c)) sdk.Answer(open.Contains(id) ? c.zh + "已经打开了。" : c.zh + c.tells + "。"); return true; }
        bool IsPlace(string id) { return Role(id) == "place"; }
        /// Look into one of the places where something may be hidden. Bare hands do this by grasping it; call it from a trigger button too.
        public void OpenPlace(string id) { if (World != null && cards.TryGetValue(id, out var card)) Quest.Open(card.id, Time.timeAsDouble); }
        void Read(string id) { var text = Quest.Look(cards[id].id, Time.timeAsDouble); if (text == "") return; if (!Clues.Contains(text)) Clues.Add(text); ClueRead?.Invoke(text); Tell(cards[id].zh + "上写着：" + text); }
        /// Hit a thief: with the bare hand this happens by itself; call it when the player points at one and pulls the trigger. id: PointingInfo.id or QuestFoe.id.
        public bool Slap(string foe) { return Quest.Hit(foe, Time.timeAsDouble); }
        // What the thieves really want, thrown among them or held out to one.
        bool Feed(string id) { if (Role(id) != "bait" || !Quest.Feed(Time.timeAsDouble)) return false; sdk.LetGoOf(id); var go = sdk.ThingNow(id); if (go) Destroy(go); return true; }
        /// The player lets a thing go. Close to the character it is given to it. Returns whether that happened.
        internal bool LetGo(string id, GameObject go) { if (go) foreach (var w in flock.Values) if (w.f.state == "come" && w.go && Vector3.Distance(w.go.transform.position, go.transform.position) < 0.5f && Feed(id)) return true; var who = sdk.TargetNow(characterId); if (!who || !go) return false; var a = LinchangCompanionBody.Middle(sdk, go, out _); var b = LinchangCompanionBody.Middle(sdk, who, out _);
            // What this moment asks for is also taken when it is held out toward the character from some steps away. The twin of letGo() in sim/sim.js.
            if (cards.TryGetValue(id, out var card) && Wanted(card.id) && Vector3.Distance(b, sdk.PlayerNow) < 2.6f && Vector3.Angle(a - sdk.PlayerNow, b - sdk.PlayerNow) < 14f) return Give(id);
            a.y = b.y = 0; return Vector3.Distance(a, b) < 0.42f && Give(id); }
        /// Hand a prop to the character of the story.
        public bool Give(string id)
        {
            var go = sdk.ThingNow(id); if (!go || !go.GetComponent<LinchangProp>()) return false; var kept = go.GetComponent<LinchangKept>();
            if (World != null && kept && !Wanted(cards[id].id)) { sdk.CharacterSays(cards[id].zh + "？这个你先自己留着吧。"); sdk.Offer(id, 0, 1); return true; }      // what the player still needs is not taken away
            if (!Powers.Give(id, characterId)) return false; if (World != null || kept) Destroy(go); return World != null || kept;
        }
        // Only what this moment of the story asks for is taken.
        bool Wanted(string card) { var b = sdk.StoryBeat; if (b != null) foreach (var n in b.next) foreach (var c in n.conditions) if (c.left == "given:" + card) return true; return false; }
        void Update()
        {
            if (sdk == null) return; Zones(); Dot(); if (World != null) Quests(Time.timeAsDouble, Mathf.Min(Time.deltaTime, 0.1f)); var held = new List<string>(sdk.HeldNow()); Powers.Tick(Time.timeAsDouble, Mathf.Min(Time.deltaTime, 0.1f), held);
            foreach (var q in Powers.Shots) if (shots.TryGetValue(q.n.ToString(), out var t) && t) t.position = V(new Spot(q.x, q.y, q.z));
            // A thing in the hand that comes against another thing works on it: a key on a box, a brush on an apple.
            foreach (var id in held)
            {
                if (!cards.ContainsKey(id) || (touched.TryGetValue(id, out var next) && Time.time < next)) continue; touched[id] = Time.time + 0.12f; var s = Look(); var a = s.Find(id); if (a == null) continue;
                foreach (var t in s.things.ToArray()) if (t.id != id && t.held == "" && CompanionRoute.Dist(t.x, t.z, a.x, a.z) < (t.r > 0 ? t.r : t.half) + a.half + 0.05 && Math.Abs(t.y - a.y) < t.half + a.half + 0.05) Powers.Touch(id, t.id, Time.timeAsDouble);
            }
            if (dressing) { var to = sdk.PlayerNow - dressing.transform.position; to.y = 0; if (to.sqrMagnitude > 0.01f) dressing.transform.rotation = Quaternion.LookRotation(to); }
        }

        // ---------- what a power does ----------
        void Do(PowerWhat w, string id, PropCard card, Power p, Spot from)
        {
            if (id.StartsWith("foe_")) { Slap(id); return; }
            var at = V(from); if (w.op == "effect") { if (id == "player") sdk.Execute(new Command { op = "effect", effect = w.effect, amount = w.amount, seconds = w.seconds }); else sdk.Execute(new Command { op = "effect", effect = w.effect, target = id, amount = w.amount, seconds = w.seconds }); return; }
            if (w.op == "say") { Tell(w.text); return; } if (w.op == "spawn") { for (int i = 0; i < Mathf.Clamp(w.count, 1, 5); i++) { var a = i * 6.28f / Mathf.Max(1, w.count); sdk.SpawnAt(w.model, at + new Vector3(Mathf.Cos(a), 0.2f, Mathf.Sin(a)) * 0.3f); } return; }
            if (w.op == "unlock") { Open(id); return; } var go = sdk.ThingNow(id); if (!go) return; var prop = go.GetComponent<LinchangProp>();
            if (w.op == "push" || w.op == "pull") { var v = go.transform.position - at; if (w.op == "pull") v = (p != null && p.when == "land" ? at : sdk.PlayerNow) - go.transform.position; v.y = 0; if (v.sqrMagnitude < 0.01f) v = UnityEngine.Random.insideUnitSphere; v = v.normalized * (w.op == "push" ? 0.9f + w.amount * 0.7f : 0.6f + w.amount * 0.35f) + Vector3.up * (w.op == "push" ? 1.4f : 0.9f); sdk.Fling(id, v); return; }
            if (w.op == "lift") { StartCoroutine(Lift(id, go, 0.35f * w.amount)); return; }
            if (!prop || go.GetComponent<LinchangKept>()) return;
            if (w.op == "remove") Destroy(go); else if (w.op == "tint") sdk.Execute(new Command { op = "modify", target = id, color = w.color, scale = 1 }); else if (w.op == "scale") sdk.Execute(new Command { op = "modify", target = id, color = "", scale = w.amount });
            else if (w.op == "turn") { cards.Remove(id); Powers.Forget(id); sdk.Execute(new Command { op = "modify", target = id, model = w.model, color = "", scale = 1 }); StartCoroutine(AskCard(prop, new Command { model = w.model })); }
        }
        IEnumerator Lift(string id, GameObject go, float height)
        {
            var body = go.GetComponent<Rigidbody>(); bool was = body && body.isKinematic; if (body) body.isKinematic = true; float y = go.transform.position.y, t = 0;
            while (go && t < 4f && !sdk.PlayerHolds(id)) { t += Time.deltaTime; var q = go.transform.position; q.y = Mathf.Lerp(q.y, y + height + Mathf.Sin(t * 2.2f) * 0.03f, Time.deltaTime * 2.5f); go.transform.position = q; go.transform.Rotate(0, 60 * Time.deltaTime, 0); yield return null; }
            if (!go || sdk.PlayerHolds(id)) yield break; if (body) body.isKinematic = was; if (!body || was) sdk.Fling(id, Vector3.zero);
        }
        void Open(string id)
        {
            if (!open.Add(id) || !cards.TryGetValue(id, out var card)) return; var go = sdk.ThingNow(id); if (!go) return; var m = LinchangCompanionBody.Middle(sdk, go, out var half); Draw("burst", id, S(m), null, "#ffd166", 0.7);
            var t = World != null ? World.things.Find(x => x.card.id == card.@lock.inside.card) : null; if (t != null) { var p = Place(t, m + Vector3.up * (half + 0.15f)); if (p) StartCoroutine(Lift(p.id, p.gameObject, 0.25f)); } else if (card.@lock.inside.model != "") sdk.SpawnAt(card.@lock.inside.model, m + Vector3.up * (half + 0.2f));
        }

        // ---------- thieves, a companion on the way, and things to find: what LinchangQuest.cs decides, shown ----------
        Spot WhereIs(string id)
        {
            if (id == "character") { var who = sdk.TargetNow(characterId); return who ? new Spot(who.transform.position.x, .55, who.transform.position.z) : null; }
            var go = sdk.ThingNow(PropOf(id)); return go ? S(LinchangCompanionBody.Middle(sdk, go, out _)) : null;
        }
        void Happens(string kind, QuestFoe f, string text)
        {
            var at = f != null ? new Spot(f.x, f.y, f.z) : null;
            if (kind == "foe")
            {
                var g = new GameObject("linchang_" + f.id); g.transform.position = V(at); flock[f.id] = new Flying { f = f, go = g }; int n = visit; Action<GameObject> wear = b => { if (!g) { Destroy(b); return; } b.transform.SetParent(g.transform, false); b.transform.localPosition += Vector3.down * 0.14f; };
                if (Time.time - calledAt > 7f) { calledAt = Time.time; Tell(SideOf(g.transform.position) + "来了一个" + World.thief.zh + "！"); }
                if (thiefModel != "") StartCoroutine(sdk.Dressed(thiefModel, 0.3f, b => { if (b) wear(b); })); else if (thiefPicture) wear(Card(thiefPicture, 0.3f)); else { var b = LinchangShapes.Build(World.thief.shape, Hex("#6a5b8f", Color.magenta), sdk.Paint) ?? GameObject.CreatePrimitive(PrimitiveType.Sphere); LinchangShapes.Fit(b, 0.3f); wear(b); }
            }
            else if (kind == "gone") { if (flock.TryGetValue(f.id, out var w)) { flock.Remove(f.id); if (w.go) Destroy(w.go); } }
            else if (kind == "stopped") Draw("hit", f.id, at, null, "#ffffff", 0); else if (kind == "took") Draw("burst", f.id, at, null, "#ff7b54", 0.4);
            else if (kind == "fed") { foreach (var w in flock.Values) Draw("hit", w.f.id, new Spot(w.f.x, w.f.y, w.f.z), null, "#ff9fd0", 0); }
            else if (kind == "wait") sdk.CharacterSays("等等我，别走那么快！"); else if (kind == "scared") sdk.CharacterSays("哇，" + World.thief.zh + "！别过来！");
            else if (kind == "right") Open(PropOf(text)); else if (kind == "wrong") { var id = PropOf(text); var go = sdk.ThingNow(id); open.Add(id); if (go) { Draw("fizzle", id, S(LinchangCompanionBody.Middle(sdk, go, out _)), null, "#9aa0ad", 0); go.transform.Rotate(0, 0, 28); } Tell("这里面是空的。"); }
        }
        double waitFrom; float calledAt = -99f;
        void Quests(double now, float dt)
        {
            // Nothing begins while the character still explains or the player asks, but not for longer than 14 seconds. The twin of questTick() in sim/sim.js.
            bool talking = sdk.Talking, explaining = talking && now - waitFrom < 14; if (!talking) waitFrom = now; if (Quest.Busy && explaining && (sdk.PlayerTalks || flock.Count == 0)) Quest.Wait(dt); else Quest.Tick(now, dt); if (World == null) return;
            foreach (var w in flock.Values) { if (!w.go) continue; w.t += dt; w.go.transform.position = V(new Spot(w.f.x, w.f.y + Math.Sin(w.t * 5) * .05, w.f.z)); var way = new Vector3((float)-w.f.ax, 0, (float)-w.f.az); if (way.sqrMagnitude > 0.01f) w.go.transform.rotation = Quaternion.LookRotation(way) * Quaternion.Euler(0, 0, Mathf.Sin(w.t * 11) * 8); }
            foreach (var side in new[] { "left", "right" }) { var palm = sdk.Palm(side); if (palm == null) continue; foreach (var w in new List<Flying>(flock.Values)) if (w.f.state == "come" && w.go && Vector3.Distance(palm.Value, w.go.transform.position) < 0.2f && !Feed(sdk.HeldIn(side))) Slap(w.f.id); }
            var t = Quest.Task; string text = !Quest.Busy || t.kind == "find" ? "" : t.kind == "rest" ? "歇一下，还有 " + Math.Ceiling(Quest.Left(now)) + " 秒" : t.kind == "guard" ? "还要守 " + Math.Ceiling(Quest.Left(now)) + " 秒，被拿走 " + Quest.Lost + " 次，最多 " + t.most + " 次" : "带它到" + World.things.Find(x => x.role == "goal").card.zh + "，被吓到 " + Quest.Lost + " 次，最多 " + t.most + " 次";
            if (text != TaskText) { TaskText = text; TaskChanged?.Invoke(text); }
        }

        // ---------- cards ----------
        IEnumerator AskCard(LinchangProp prop, Command c)
        {
            string name = !string.IsNullOrEmpty(c.model) ? c.model : c.name, text = c.said ?? "", key = name + "|" + text;
            if (!known.TryGetValue(key, out var card)) { yield return sdk.Post("/v1/card", JsonUtility.ToJson(new CardAsk { name = name, text = text, manifest = sdk.ManifestNow }), 60, r => { try { card = JsonUtility.FromJson<PropCard>(r); } catch (Exception) { } }); if (card == null || card.id == "") yield break; known[key] = card; }
            if (!prop) yield break; cards[prop.id] = card; CardReady?.Invoke(prop.gameObject, card); sdk.CardKnown(prop.id, card, c); if (!string.IsNullOrEmpty(card.missing)) Tell("这个游戏里做不到" + card.missing + "，先当摆设。");
        }
        /// The card of a prop, or null while the service is still thinking.
        public PropCard CardOf(string id) { return cards.TryGetValue(id, out var c) ? c : null; }

        // ---------- a made world ----------
        void Tell(string text) { if (string.IsNullOrEmpty(text)) return; Says?.Invoke(text); sdk.CompanionSays(text); }
        /// Make a world from one sentence: 讲一个海盗的故事. The SDK calls this itself when the player asks for a story.
        public void Make(string ask) { if (making) Tell("上一个故事还在做，等我一下。"); else StartCoroutine(Making(ask)); }
        IEnumerator Making(string ask)
        {
            making = true; for (int turn = 0; turn < 2; turn++) {
            WorldState w = null; string told = ""; Action<string> read = r => { try { w = JsonUtility.FromJson<WorldState>(r); } catch (Exception) { w = null; } }; yield return sdk.Post("/v1/world", JsonUtility.ToJson(new WorldAsk { ask = ask, manifest = sdk.ManifestNow }), 20, read);
            while (w != null && w.error == "" && w.state != "done" && w.state != "refused") { if (w.say != told) Tell(told = w.say); yield return new WaitForSecondsRealtime(0.7f); yield return sdk.Get("/v1/world/" + w.id, read); }
            if (w == null || w.error != "" || w.state == "refused") { making = false; Tell(w == null ? "故事没有做出来，再说一次试试。" : w.error != "" ? w.error : w.say); yield break; }
            // Every way through it is played in simulated time first; a story that cannot be finished is made once more.
            var tried = WorldPlay.Try(w.world); if (!tried.ok) { Debug.LogWarning("[Linchang] a made world could not be played to the end: " + tried.why); continue; }
            making = false; w.world.id = w.id; Enter(w.world); yield return sdk.Post("/v1/worlds/" + w.id, JsonUtility.ToJson(new Nothing()), 10, r => { }); yield break; }
            making = false; Tell("这个故事我没写通，换个说法再试一次。");
        }
        /// Play a finished story again, with the models that have been made since. Empty: the one that is on now. The SDK calls this for 再玩一次上次的故事.
        public void Again(string id = "") { if (string.IsNullOrEmpty(id) && World != null) id = World.id; if (!string.IsNullOrEmpty(id)) StartCoroutine(Returning(id)); else if (World != null) Enter(World); }
        IEnumerator Returning(string id) { WorldState w = null; yield return sdk.Get("/v1/worlds/" + id, r => { try { w = JsonUtility.FromJson<WorldState>(r); } catch (Exception) { } }); if (w == null || w.error != "" || w.world == null || w.world.story.beats.Count == 0) { Tell("这个故事找不到了。"); yield break; } w.world.id = id; Enter(w.world); }
        LinchangProp Place(WorldThing t, Vector3 at)
        {
            var p = sdk.SpawnKept(t, at); if (p) cards[p.id] = t.card; return p;
        }
        /// Start a world the service has made, or one you have kept as JSON.
        public void Enter(MadeWorld w)
        {
            Leave(false); World = w; int n = ++visit; Clues.Clear(); thiefModel = w.thief.model; thiefPicture = null; sdk.ClearForWorld(); Powers.Counts.Clear(); open.Clear(); Dress(w.look); var who = sdk.TargetNow(characterId);
            if (!who) { var a = sdk.PlayerNow; var f = sdk.FacingNow; who = character ? character : madeCharacter = GameObject.CreatePrimitive(PrimitiveType.Capsule); who.name = "linchang_character"; if (madeCharacter) { who.transform.localScale = new Vector3(0.32f, 0.41f, 0.32f); who.transform.position = new Vector3(a.x, sdk.FloorNow + 0.41f, a.z) + f * 1.7f + Vector3.Cross(Vector3.up, f) * 0.5f; } }
            sdk.RegisterTarget(who, characterId, w.speaker.name, "他", "她", "它");
            var nth = new Dictionary<string, int>(); foreach (var t in w.things) if (!t.hidden) { nth.TryGetValue(t.role, out var k); nth[t.role] = k + 1; Place(t, sdk.PlaceFor(t.role, k)); }
            // Until its picture is there, the character is a figure that one can tell: a bear has ears, a penguin a beak.
            var figure = LinchangShapes.Build(w.speaker.shape, Color.Lerp(Hex(w.look.light, Color.white), new Color(1f, 0.54f, 0.48f), 0.45f), sdk.Paint); if (figure) { LinchangShapes.Fit(figure, 0.95f); var stand = new GameObject("figure"); figure.transform.SetParent(stand.transform, false); Dressing(who, stand); }
            if (w.speaker.model != "") StartCoroutine(sdk.Dressed(w.speaker.model, 0.95f, g => { if (n == visit && g) Dressing(who, g); else if (g) Destroy(g); })); if (w.thief.zh != "" && thiefModel == "") StartCoroutine(Follow(w.thief.job, n, t => thiefPicture = t, model => thiefModel = model));
            StartCoroutine(Follow(w.look.job, n, SetWindow, null)); if (w.speaker.model == "") StartCoroutine(Follow(w.speaker.job, n, t => Picture(who, t), model => StartCoroutine(sdk.Dressed(model, 0.95f, g => { if (n == visit && g) Dressing(who, g); else if (g) Destroy(g); }))));
            sdk.SetStory(w.story); Entered?.Invoke(w);
        }
        /// Back to the room as it was.
        public void Leave(bool tell = true)
        {
            if (World == null) return; Quest.Stop(); foreach (var w in flock.Values) if (w.go) Destroy(w.go); flock.Clear(); if (TaskText != "") { TaskText = ""; TaskChanged?.Invoke(""); } World = null; visit++; foreach (var k in FindObjectsByType<LinchangKept>(FindObjectsSortMode.None)) Destroy(k.gameObject); Dress(null); if (dressing) Destroy(dressing); if (madeCharacter) Destroy(madeCharacter); var who = sdk.TargetNow(characterId); if (who) foreach (var r in who.GetComponents<Renderer>()) r.enabled = true; sdk.EndStory(); if (tell) Left?.Invoke();
        }
        // What the player has done counts from the beginning of each beat, so 用一次 means once more now.
        internal void BeatBegins(StoryBeat b)
        {
            countedFrom = new Dictionary<string, int>(Powers.Counts); if (World == null || b.task == null || b.task.kind == "") { Quest.Stop(); return; } var task = b.task;
            if (task.kind == "escort") { var gate = WhereIs(task.target); var mid = Look(); if (gate != null) { double x = (mid.x0 + mid.x1) / 2 - gate.x, z = (mid.z0 + mid.z1) / 2 - gate.z, d = Math.Max(0.01, Math.Sqrt(x * x + z * z)); task = task.To(new QuestGoal { x = gate.x + x / d * .5, z = gate.z + z / d * .5 }); } }       // in front of the gate, not in it
            Quest.Start(task, Time.timeAsDouble);
        }
        internal bool Counted(string left, out double value)
        {
            value = 0; if (Powers == null) return false; Powers.Counts.TryGetValue(left, out var n); if (left.StartsWith("opened:") || left.StartsWith("had:")) { value = n; return true; }
            if (!left.StartsWith("used:") && !left.StartsWith("hit:") && !left.StartsWith("given:") && !left.StartsWith("task:") && !left.StartsWith("fed:")) return false; countedFrom.TryGetValue(left, out var was); value = n - (World != null ? was : 0); return true;
        }
        IEnumerator Follow(string job, int n, Action<Texture2D> picture, Action<string> model)
        {
            bool shown = false; while (!string.IsNullOrEmpty(job) && n == visit)
            {
                WorldJob j = null; yield return sdk.Get("/v1/job/" + job, r => { try { j = JsonUtility.FromJson<WorldJob>(r); } catch (Exception) { } }); if (j == null || j.error != "" || n != visit) yield break;
                if (j.image && !shown) { shown = true; yield return sdk.Picture("/v1/job/" + job + "/image", t => { if (t && n == visit) picture(t); }); }
                if (j.state == "done") { if (j.model != "" && model != null) model(j.model); yield break; } if (j.state == "failed" || j.state == "refused") yield break; yield return new WaitForSecondsRealtime(2.5f);
            }
        }
        void Picture(GameObject who, Texture2D t)
        {
            Dressing(who, Card(t, 0.95f));
        }
        static GameObject Card(Texture2D t, float h)
        {
            var g = GameObject.CreatePrimitive(PrimitiveType.Quad); Destroy(g.GetComponent<Collider>()); g.transform.localScale = new Vector3(-h * t.width / t.height, h, 1); var m = g.GetComponent<Renderer>().material; m.shader = Shader.Find("Sprites/Default"); m.mainTexture = t; var holder = new GameObject("picture"); g.transform.SetParent(holder.transform, false); g.transform.localPosition = Vector3.up * h / 2; return holder;
        }
        void Dressing(GameObject who, GameObject g) { if (dressing) Destroy(dressing); dressing = g; var b = LinchangCompanionBody.Middle(sdk, who, out var half); g.transform.position = b - Vector3.up * half; g.transform.SetParent(who.transform, true); foreach (var r in who.GetComponents<Renderer>()) r.enabled = false; }

        // ---------- the look ----------
        static readonly Dictionary<string, float[]> Air = new Dictionary<string, float[]> {       // speed down, size, how many, drift, r, g, b
            ["snow"] = new[] { .35f, .035f, 90, .15f, 1, 1, 1 }, ["rain"] = new[] { 4.5f, .02f, 220, 0, .66f, .79f, 1 }, ["embers"] = new[] { -.35f, .03f, 40, .2f, 1, .6f, .29f }, ["fireflies"] = new[] { 0, .04f, 16, .25f, .91f, 1, .54f }, ["bubbles"] = new[] { -.3f, .05f, 26, .1f, .75f, .91f, 1 }, ["stars"] = new[] { -.05f, .035f, 40, .05f, 1, .95f, .69f }, ["leaves"] = new[] { .4f, .05f, 26, .45f, .85f, .6f, .29f }, ["dust"] = new[] { .02f, .015f, 50, .08f, 1, .95f, .85f } };
        static readonly Dictionary<string, string> Ground = new Dictionary<string, string> { ["grass"] = "#5f9a4a", ["sand"] = "#e2c58d", ["water"] = "#3f8fc4", ["stone"] = "#8d8f96", ["snow"] = "#eef4fb", ["wood"] = "#9a6b43", ["lava"] = "#c4421a" };
        void Dress(WorldLook l)
        {
            if (pane) Destroy(pane); if (floor) Destroy(floor); if (air) Destroy(air.gameObject); if (l == null) { if (hadAmbient) RenderSettings.ambientLight = ambient; hadAmbient = false; return; } if (!hadAmbient) { ambient = RenderSettings.ambientLight; hadAmbient = true; } RenderSettings.ambientLight = Color.Lerp(Hex(l.light, Color.white), Color.white, 0.35f); Weather(l.particles);
            if (paintFloor && Ground.TryGetValue(l.floor, out var c) && sdk.FloorSurface is RoomSurface s) { floor = GameObject.CreatePrimitive(PrimitiveType.Quad); Destroy(floor.GetComponent<Collider>()); floor.name = "linchang_floor"; floor.transform.SetPositionAndRotation(s.center + Vector3.up * 0.004f, Quaternion.LookRotation(Vector3.down, Vector3.Cross(s.along, Vector3.up))); floor.transform.localScale = new Vector3(s.width, s.depth, 1); floor.GetComponent<Renderer>().material.color = Hex(c, Color.gray); }
            var t = new Texture2D(1, 32); for (int y = 0; y < 32; y++) t.SetPixel(0, y, Color.Lerp(Hex(l.light, Color.white), Hex(l.sky, Color.blue), y / 31f)); t.Apply(); SetWindow(t);
        }
        void SetWindow(Texture2D t)
        {
            if (!pane)
            {
                pane = GameObject.CreatePrimitive(PrimitiveType.Quad); Destroy(pane.GetComponent<Collider>()); pane.name = "linchang_window"; pane.GetComponent<Renderer>().material.shader = Shader.Find("Unlit/Texture"); var s = sdk.WallSurface;
                if (window) pane.transform.SetPositionAndRotation(window.position, window.rotation); else if (s != null) pane.transform.SetPositionAndRotation(s.center + s.normal.normalized * 0.02f, Quaternion.LookRotation(-s.normal.normalized)); else pane.transform.SetPositionAndRotation(sdk.PlayerNow + sdk.FacingNow * 3f, Quaternion.LookRotation(sdk.FacingNow)); pane.transform.localScale = new Vector3(2.3f, 1.3f, 1);
            }
            var m = pane.GetComponent<Renderer>().material; m.mainTexture = t; float k = t.width < 8 ? 1f : (float)t.width / t.height / (2.3f / 1.3f); m.mainTextureScale = new Vector2(k > 1 ? 1 / k : 1, k > 1 ? 1 : k); m.mainTextureOffset = (Vector2.one - m.mainTextureScale) / 2f;
        }
        void Weather(string kind)
        {
            if (air) Destroy(air.gameObject); if (!Air.TryGetValue(kind ?? "", out var a)) return; var go = new GameObject("linchang_air"); go.transform.position = new Vector3(sdk.PlayerNow.x, sdk.FloorNow + 1.3f, sdk.PlayerNow.z); air = go.AddComponent<ParticleSystem>(); var main = air.main; main.startSpeed = 0; main.startSize = a[1]; main.startLifetime = 5; main.startColor = new Color(a[4], a[5], a[6]); main.maxParticles = 600; main.simulationSpace = ParticleSystemSimulationSpace.World;
            var e = air.emission; e.rateOverTime = a[2]; var shape = air.shape; shape.shapeType = ParticleSystemShapeType.Box; shape.scale = new Vector3(5, 2.6f, 5); var v = air.velocityOverLifetime; v.enabled = true; v.space = ParticleSystemSimulationSpace.World; v.x = new ParticleSystem.MinMaxCurve(-a[3], a[3]); v.y = new ParticleSystem.MinMaxCurve(-a[0], -a[0] * 0.6f); v.z = new ParticleSystem.MinMaxCurve(-a[3], a[3]); go.GetComponent<ParticleSystemRenderer>().material = Glow();
        }
        /// A beat of the story changes the light, and for a moment the air.
        internal void Mood(string color, string particles) { RenderSettings.ambientLight = Hex(color, RenderSettings.ambientLight); if (!string.IsNullOrEmpty(particles) && World != null) { Weather(particles); StartCoroutine(Back(visit)); } }
        IEnumerator Back(int n) { yield return new WaitForSeconds(9); if (n == visit && World != null) Weather(World.look.particles); }
        Material Glow()
        {
            if (glow) return glow; var t = new Texture2D(32, 32); for (int x = 0; x < 32; x++) for (int y = 0; y < 32; y++) t.SetPixel(x, y, new Color(1, 1, 1, Mathf.Clamp01(1 - Vector2.Distance(new Vector2(x, y), Vector2.one * 15.5f) / 16f))); t.Apply(); return glow = new Material(Shader.Find("Sprites/Default")) { mainTexture = t };
        }

        // ---------- shots, rays and bursts ----------
        void Draw(string kind, string id, Spot from, Spot to, string color, double size)
        {
            var c = Hex(color, Color.white); var at = V(from ?? new Spot()); if (kind == "end") { if (shots.TryGetValue(id, out var s)) { shots.Remove(id); if (s) Destroy(s.gameObject); } return; }
            Effect?.Invoke(kind, at, to != null ? kind == "beam" ? V(to) : new Vector3((float)to.x, (float)to.y, (float)to.z) : Vector3.zero, c, (float)size); if (!drawEffects) return;
            if (kind == "shot") { var g = new GameObject("shot"); g.transform.position = at; var tr = g.AddComponent<TrailRenderer>(); tr.material = Glow(); tr.time = 0.2f; tr.startWidth = 0.09f; tr.endWidth = 0; tr.startColor = c; tr.endColor = new Color(c.r, c.g, c.b, 0); shots[id] = g.transform; }
            else if (kind == "beam") { var g = new GameObject("beam"); var l = g.AddComponent<LineRenderer>(); l.material = Glow(); l.widthMultiplier = 0.04f; l.startColor = l.endColor = c; l.positionCount = 2; l.SetPosition(0, at); l.SetPosition(1, V(to)); Destroy(g, 0.25f); }
            else if (kind == "burst" || kind == "hit" || kind == "fizzle") { var g = new GameObject(kind); g.transform.position = at; var ps = g.AddComponent<ParticleSystem>(); ps.Stop(); var m = ps.main; m.duration = 0.2f; m.loop = false; m.startLifetime = 0.5f; m.startSpeed = kind == "burst" ? Mathf.Abs((float)size) * 2f : 1.4f; m.startSize = 0.07f; m.startColor = c; var e = ps.emission; e.rateOverTime = 0; e.SetBursts(new[] { new ParticleSystem.Burst(0, (short)(kind == "burst" ? size < 0 ? 6 : 40 : 14)) }); var sh = ps.shape; sh.shapeType = ParticleSystemShapeType.Sphere; sh.radius = 0.03f; g.GetComponent<ParticleSystemRenderer>().material = Glow(); ps.Play(); Destroy(g, 1.2f); }
            else if (kind == "light") { var go = sdk.ThingNow(id); if (!go) return; var l = go.GetComponentInChildren<Light>(); if (!l) { var g = new GameObject("glow"); g.transform.SetParent(go.transform, false); l = g.AddComponent<Light>(); l.type = LightType.Point; } l.color = c; l.range = Mathf.Max(2f, Mathf.Abs((float)size)); l.intensity = 2f; StopCoroutine("Fade"); StartCoroutine(Out(l, size < 0 ? (float)-size : 1.6f)); }
        }
        readonly Dictionary<Light, float> until = new Dictionary<Light, float>();
        IEnumerator Out(Light l, float seconds) { bool running = until.ContainsKey(l); until[l] = Time.time + seconds; if (running) yield break; while (l && Time.time < until[l]) yield return null; until.Remove(l); if (l) Destroy(l.gameObject); }
    }
}
