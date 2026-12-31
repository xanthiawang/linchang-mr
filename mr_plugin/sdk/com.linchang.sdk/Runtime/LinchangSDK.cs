// Linchang SDK. Add the LinchangSDK component to one object in your scene, set the service address
// and token, and register the effects your game is willing to open. Everything the player can cause
// goes through the effects and limits you declare here; the AI service cannot do anything else.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Text;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.XR;

namespace Linchang
{
    [Serializable] public class EffectInfo { public string id; public string name; public string description; public bool instant;
        /// How players say it, for example 冻住, 定住. "变大=2" means that word stands for amount 2. Common sentences that use only known words are answered at once, without the language model.
        public List<string> words = new List<string>();
        /// What this effect means for the story, for example "guard_weak"; story_low is the meaning when amount is below 1. See Linchang.StoryEngine.
        public string story = "", story_low = ""; }
    [Serializable] public class StateInfo { public string id; public string name; public string description; public string changes_on = ""; public List<string> words = new List<string>(); public string unit = ""; }
    [Serializable] public class TargetInfo { public string id; public string name; public List<string> words = new List<string>(); }
    [Serializable] public class RuleRef { public string id; public string name; }
    [Serializable] public class Limits { public int max_props_per_command = 10; public int max_commands = 4; public float max_effect_seconds = 60f; public int max_rules = 8; public int max_props_alive = 30; public float min_timer_seconds = 2f; }
    [Serializable] public class Manifest { public string game; public bool allow_spawn = true; public List<EffectInfo> effects = new List<EffectInfo>(); public List<EffectInfo> target_effects = new List<EffectInfo>();
        /// What standing rules may use: game objects an action can name, events that can trigger a rule, numbers a condition can read.
        public List<TargetInfo> targets = new List<TargetInfo>(); public List<EffectInfo> events = new List<EffectInfo>(); public List<StateInfo> states = new List<StateInfo>();
        public Limits limits = new Limits(); }
    [Serializable] public class GameState { public float x, y, z; public int props_alive; public string note = ""; }
    [Serializable] public class EffectCall { public string effect = ""; public float amount = 1f; public float seconds = 0f; }
    [Serializable] public class Command
    {
        public string op = ""; public string name = "prop"; public string model = ""; public string primitive = "sphere"; public string color = "#ffcc33";
        public int count = 1; public float distance = 3f; public float scale = 1f; public bool collectible = true; public EffectCall on_collect = new EffectCall();
        public string effect = ""; public float amount = 1f; public float seconds = 0f;
        /// Where a spawned prop goes: "front", "pointer", or "surface:<id>".
        public string at = "front";
        /// For "modify" and for an effect on a game object: the id the player pointed at.
        public string target = ""; public bool remove = false;
        /// For "spawn": set when the library has no model for the thing and the service is making one. The prop shows a picture, then the model.
        public string job = "";
        /// For "spawn" without a model: the simple shape of LinchangShapes that stands in for the thing.
        public string shape = "";
        /// For "spawn": what the thing is called in Chinese. For "help": what the player is stuck with, use, take, where or goal.
        public string zh = "", about = "";
        /// Only for op "companion": what the player wants of it, whether it should stop, and the steps when no thinking is needed.
        public string goal = ""; public bool stop = false;
        /// The sentence a prop was asked for with. What it can do depends on it. Filled in by the SDK.
        [NonSerialized] public string said = ""; public List<CompanionStep> steps = new List<CompanionStep>();
        /// For "rule_add" and "rule_offer": the standing rule, already checked by the service.
        public Rule rule = new Rule();
    }
    /// What the player's ray rested on. kind is "prop", "target", "surface" or "none".
    [Serializable] public class PointingInfo { public string kind = "none"; public string id = ""; public string name = ""; }
    [Serializable] public class SurfaceInfo { public string id; public string label; public float width; public float depth; }
    /// A real surface of the room, as the headset reports it. normal points away from the surface; along is the direction of its width.
    public class RoomSurface { public string id; public string label; public Vector3 center; public Vector3 normal = Vector3.up; public Vector3 along = Vector3.right; public float width = 1f; public float depth = 1f; }
    public struct Pointing { public PointingInfo info; public Vector3 point; public Vector3 normal; public bool hasPoint; }
    [Serializable] public class Timing { public float asr_ms; public float llm_ms; public float total_ms; public bool fast; }
    [Serializable] public class Reply { public string text = ""; public bool unheard, silent; public string say = ""; public string error = ""; public List<Command> commands = new List<Command>(); public Timing timing = new Timing(); }
    [Serializable] class JobInfo { public string id = "", zh = "", state = "", model = "", why = "", error = ""; public bool image; public float seconds; }
    [Serializable] class StoryAsk { public StoryHead story; public StoryMood beat; public StoryChange change; public List<string> said; }
    [Serializable] class StoryHead { public string premise, speaker_name; }
    [Serializable] class StoryMood { public string title, text, goal; }
    [Serializable] class StoryChange { public string kind, about, name; }
    [Serializable] class StoryLine { public string line = ""; }
    [Serializable] class Utterance { public string game; public Manifest manifest; public GameState state; public PointingInfo pointing; public PointingInfo place; public List<SurfaceInfo> surfaces; public List<RuleRef> rules; public bool rule_offered; public CompanionInfo companion; public bool in_world; public string holding = ""; public List<string> facts = new List<string>(), words = new List<string>(); public string text = ""; public string audio_b64 = ""; }

    public class LinchangSDK : MonoBehaviour
    {
        [Header("AI service")]
        public string serviceUrl = "http://127.0.0.1:8795";
        public string token = "";
        public string gameName = "My Game";

        [Header("Where props appear")]
        [Tooltip("Props appear in front of this transform. Leave empty to use the object tagged Player, then the main camera.")]
        public Transform anchor;
        public string playerTag = "Player";
        public float propHeight = 0.6f;
        [Tooltip("Largest side of a prop in metres at scale 1. About 1 for a game world, about 0.3 for a real room.")]
        public float propSize = 1f;

        [Header("Pointing")]
        [Tooltip("The XR rig's tracking origin, so controller poses can be placed in the world. Leave empty when the rig sits at the world origin.")]
        public Transform trackingOrigin;
        public float pointingRange = 12f;
        /// Supply your own ray, for example a hand-tracking ray. Return null when the player is not pointing.
        public Func<Ray?> PointerRay;

        [Header("Limits the service must respect")]
        public Limits limits = new Limits();

        public static LinchangSDK Instance { get; private set; }
        /// Called for every prop after it is created. Add your own components here so the prop joins your game's rules.
        public event Action<GameObject, Command> PropSpawned;
        /// Called when the player picks a prop up.
        public event Action<GameObject, Command> PropCollected;
        /// Called with the recognised text and the short reply, for your own UI.
        public event Action<Reply> Replied;
        /// Standing rules: a rule was added, a rule fired, a rule asked to show a line of text, a rule was switched off ("error" or "too_fast").
        public event Action<Rule> RuleAdded; public event Action<Rule> RuleFired; public event Action<string> RuleSaid; public event Action<Rule, string> RuleStopped;
        [Header("Standing rules")]
        [Tooltip("Let the player state rules such as 每次捡到星星就… Rules use only the events, states, effects and targets this game registered.")]
        public bool allowRules = true;
        readonly RuleEngine engine = new RuleEngine();
        readonly Dictionary<string, Func<float>> stateReaders = new Dictionary<string, Func<float>>();
        /// The rules now active, oldest first.
        public IReadOnlyList<Rule> Rules => engine.Rules;

        readonly Dictionary<string, Action<float, float>> handlers = new Dictionary<string, Action<float, float>>();
        readonly Manifest manifest = new Manifest();
        readonly Dictionary<string, Action<GameObject, float, float>> targetHandlers = new Dictionary<string, Action<GameObject, float, float>>();
        readonly Dictionary<string, LinchangProp> props = new Dictionary<string, LinchangProp>();
        readonly Dictionary<string, GameObject> targets = new Dictionary<string, GameObject>();
        readonly Dictionary<string, RoomSurface> surfaces = new Dictionary<string, RoomSurface>();
        struct Sample { public Pointing p; public float dt; }
        readonly List<Sample> samples = new List<Sample>();
        GameObject surfaceRoot; int propSerial;
        readonly Dictionary<string, Mesh> meshes = new Dictionary<string, Mesh>();
        readonly Dictionary<string, Texture2D> textures = new Dictionary<string, Texture2D>();
        readonly HashSet<string> loading = new HashSet<string>();
        AudioClip clip; string micDevice; bool busy;
        AudioClip open; int openFrom = -1;               // the microphone kept open while hands are on, and where the sentence starts in it
        public int PropsAlive { get; private set; }
        public bool IsListening => clip != null || openFrom >= 0;
        /// With bare hands, keep the microphone open so the first word is not lost while it opens. Nothing is sent until the player pinches,
        /// and only from 0.3 s before the pinch. Turn it off to open the microphone only while the player talks.
        [Header("Microphone")] public bool keepMicrophoneOpen = true;
        [Tooltip("With bare hands the player simply speaks: the start and the end of speech are heard. Off: hold a pinch to talk.")] public bool handsFree = true;
        readonly Ear ear = new Ear(); int heardTo = -1; float[] piece; bool saidHello;
        // The microphone loops over 30 s. What came in since the last frame goes to the ear in pieces of 20 ms.
        void Listen()
        {
            handReader.Talks = !(handsFree && open != null); if (!handsFree || open == null || !HandsActive) { heardTo = -1; return; }
            int n = open.frequency / 50, now = Microphone.GetPosition(micDevice); if (heardTo < 0) { heardTo = now; return; } if (piece == null || piece.Length != n * open.channels) piece = new float[n * open.channels];
            for (int left = (now - heardTo + open.samples) % open.samples; left >= n; left -= n)
            {
                open.GetData(piece, heardTo); heardTo = (heardTo + n) % open.samples; double sum = 0; foreach (var v in piece) sum += v * v; var what = ear.Hear(Math.Sqrt(sum / piece.Length), 0.02, voices != null && voices.Speaking);
                if (what == "start" && !IsListening && !busy) { if (voices != null) voices.Hush(); talkOver = ""; samples.Clear(); openFrom = (heardTo - open.frequency / 2 + open.samples) % open.samples; } else if (what == "stop") StopListening(); else if (what == "drop") CancelListening();
            }
        }

        void Awake()
        {
            Instance = this;
            engine.Act = RunRuleAction;
            engine.Alive = kind => { int n = 0; foreach (var p in props.Values) if (p != null && (kind == "" || p.command.model == kind)) n++; return n; };
            engine.State = id => stateReaders.TryGetValue(id, out var read) ? read() : 0f;
            engine.Note = (rule, why) => { Debug.LogWarning("[Linchang] rule switched off (" + why + "): " + rule.name); RuleStopped?.Invoke(rule, why); };
            if (!allowRules) return;
            // The three events the SDK raises itself. The game adds its own with RegisterEvent.
            manifest.events.Add(new EffectInfo { id = "collect", name = "捡到道具", description = "The player picks up a prop." });
            manifest.events.Add(new EffectInfo { id = "spawn", name = "出现道具", description = "A prop appears because the player asked for it." });
            manifest.events.Add(new EffectInfo { id = "timer", name = "时间到", description = "Time passes." });
        }

        // ---------- what the game opens ----------
        /// Open one effect. description is read by the AI, so say what amount means, in plain words.
        /// Set instant for an effect that has no duration, such as a single jump or opening a door.
        /// words: how players say it (see EffectInfo.words). Optional, but it makes common rules start at once.
        public void RegisterEffect(string id, string chineseName, string description, Action<float, float> apply, bool instant = false, params string[] words)
        {
            handlers[id] = apply;
            manifest.effects.RemoveAll(e => e.id == id);
            manifest.effects.Add(new EffectInfo { id = id, name = chineseName, description = description, instant = instant, words = new List<string>(words) });
        }

        // ---------- what standing rules may use ----------
        /// Open an event of your game as a trigger for rules. Call RaiseEvent(id) whenever it happens. description is read by the AI.
        public void RegisterEvent(string id, string chineseName, string description, params string[] words)
        {
            manifest.events.RemoveAll(e => e.id == id);
            manifest.events.Add(new EffectInfo { id = id, name = chineseName, description = description, words = new List<string>(words) });
        }

        /// Tell the rules that a registered event happened.
        public void RaiseEvent(string id) { if (allowRules) engine.Raise(id, "", Time.time); }

        /// Open a number of your game (score, health, level) for rule conditions. changesOn is the id of the event on which it
        /// changes, so that a rule such as 分数到五分就… knows when to look. unit is the word after the number (分).
        public void RegisterState(string id, string chineseName, string description, Func<float> read, string changesOn = "", string unit = "", params string[] words)
        {
            stateReaders[id] = read;
            manifest.states.RemoveAll(e => e.id == id);
            manifest.states.Add(new StateInfo { id = id, name = chineseName, description = description, changes_on = changesOn, unit = unit, words = new List<string>(words) });
        }

        readonly List<Rule> firedForStory = new List<Rule>();
        // One action of a rule that fired, or of a story beat (rule is null then). Each goes through the same code as a spoken command.
        void RunRuleAction(RuleAction a, Rule rule)
        {
            if (rule != null)
            {
                RuleFired?.Invoke(rule);
                if (tale != null && rule.actions.Count > 0 && ReferenceEquals(rule.actions[0], a)) firedForStory.Add(rule);
            }
            if (a.op == "effect" && a.target != "") ApplyToTarget(new Command { effect = a.effect, target = a.target, amount = a.amount, seconds = a.seconds });
            else if (a.op == "effect") Apply(a.effect, a.amount, a.seconds);
            else if (a.op == "spawn" && manifest.allow_spawn) Spawn(new Command { op = "spawn", name = a.model, model = a.model, count = a.count, at = a.at }, None());
            else if (a.op == "look") { if (worlds != null) worlds.Mood(a.color, a.text); }
            else if (a.op == "remove") { foreach (var p in new List<LinchangProp>(props.Values)) if (p != null && !p.GetComponent<LinchangKept>() && (a.kind == "" || p.command.model == a.kind)) Destroy(p.gameObject); }
            else if (a.op == "say") { Debug.Log("[Linchang] " + a.text); RuleSaid?.Invoke(a.text); }
        }

        // ---------- the story: it reacts when the player changes the rules ----------
        bool quiet;                                       // what a story beat does triggers no rules
        StoryEngine tale; readonly List<string> said = new List<string>();
        /// The beat the story is in now, or null when the game has set no story.
        public StoryBeat StoryBeat => tale?.Beat;
        /// A character says a line: (who, line, beat). Show it above the character or read it out.
        public event Action<string, string, StoryBeat> StorySaid;

        /// Give the SDK a story, as JSON in the form of sim/story_gate.json. Call it after registering effects, states and targets.
        /// Changing a rule can then move the story: which way is decided on the headset from what the rule does, and the
        /// character's comment on that rule follows about a second later from the service.
        public void SetStory(string json) { SetStory(JsonUtility.FromJson<Story>(json)); }
        public void SetStory(Story story)
        {
            said.Clear();
            if (worlds == null || worlds.World == null) gameStory = story;
            tale = new StoryEngine(story) { Value = left => worlds != null && worlds.Counted(left, out var n) ? n : engine.Read(left), Meaning = Meaning,
                Act = (a, b) => { quiet = true; try { RunRuleAction(a, null); } finally { quiet = false; } }, OnBeat = (b, from, why) => { if (worlds != null) worlds.BeatBegins(b); Tell(b.text); if (worlds != null && worlds.World != null && b.goal != "" && b.goal != lastGoal) Answer(b.goal + "。"); lastGoal = b.goal; } };
            tale.Start(Time.time);
        }
        /// Say what an effect means for the story: the tag that conditions such as active:guard_weak use. low is the tag for amounts below 1.
        public void SetStoryMeaning(string effectId, string tag, string low = "")
        {
            foreach (var list in new[] { manifest.effects, manifest.target_effects }) foreach (var e in list) if (e.id == effectId) { e.story = tag; e.story_low = low; }
        }
        string Meaning(string effect, bool target, float amount)
        {
            foreach (var e in target ? manifest.target_effects : manifest.effects) if (e.id == effect) return amount < 1f && e.story_low != "" ? e.story_low : e.story;
            return "";
        }
        void Tell(string line) { said.Add(line); if (said.Count > 8) said.RemoveAt(0); StorySaid?.Invoke(tale.Story.speaker_name, line, tale.Beat); }
        // ---------- playing the changed game through before the player does ----------
        [Tooltip("After a rule is added, play the game through in simulated time and report when it can no longer be finished, is over at once, or a rule does nothing. Takes a few milliseconds.")]
        public bool tryRules = true;
        /// The result of trying the rules out, after each new rule.
        public event Action<PlaytestResult> RulesTried;
        /// Model names a simulated player asks for. Use things that suit your game.
        public List<string> playtestModels = new List<string> { "apple", "star", "coin" };
        public PlaytestResult TryRules()
        {
            var g = new PlaytestGame { story = tale != null && tale.Beat != null && !tale.Beat.end && (worlds == null || worlds.World == null) ? tale.Story : null, beat = tale != null && tale.Beat != null ? tale.Beat.id : "", meaning = Meaning, maxAlive = limits.max_props_alive, maxPerCommand = limits.max_props_per_command, maxRules = Mathf.Max(limits.max_rules, engine.Rules.Count), models = playtestModels };
            foreach (var r in engine.Rules) g.rules.Add(r); foreach (var c in engine.Counts) g.counts[c.Key] = c.Value; foreach (var p in props.Values) if (p != null && !string.IsNullOrEmpty(p.command.model)) g.props.Add(p.command.model);
            foreach (var s in manifest.states) { if (stateReaders.TryGetValue(s.id, out var read)) g.states[s.id] = read(); if (!string.IsNullOrEmpty(s.changes_on)) g.changesOn[s.id] = s.changes_on; } foreach (var e in manifest.events) g.events.Add(e.id);
            return Playtest.Run(g);
        }

        // ---------- the companion ----------
        LinchangCompanionBody companion;
        /// Put a companion into the room: it hears orders such as 沐沐，把红色方块放到沙发上 and carries them out. It can carry props and everything passed to
        /// RegisterGrabbable. Call it after SetSurfaces, so that it knows the floor and the furniture.
        public LinchangCompanionBody AddCompanion(Vector3 at)
        {
            if (companion == null) { var go = new GameObject("linchang_companion"); companion = go.AddComponent<LinchangCompanionBody>(); }
            companion.Begin(this, at); return companion;
        }
        static readonly List<string> NoWords = new List<string>();
        internal struct ThingNowInfo { public string id, name, kind; public GameObject go; public List<string> words; }
        internal Dictionary<string, RoomSurface> SurfacesNow => surfaces; internal Vector3 PlayerNow { get { var a = Anchor(); return a ? a.position : Vector3.zero; } }
        internal bool PlayerHolds(string id) { return held.ContainsKey(id); }
        internal bool PlayerAt(string id) { return HandsActive && (handReader.Reach("left") == id || handReader.Reach("right") == id || handReader.Holds("left") == id || handReader.Holds("right") == id); }
        internal GameObject ThingNow(string id) { return Thing(id); } internal GameObject TargetNow(string id) { return targets.TryGetValue(id, out var g) ? g : null; }
        internal IEnumerable<ThingNowInfo> ThingsNow()
        {
            foreach (var p in props.Values) if (p != null) yield return new ThingNowInfo { id = p.id, go = p.gameObject, kind = p.GetComponent<LinchangKept>() ? "object" : "prop", name = p.shown != "" ? p.shown : p.command == null ? "道具" : !string.IsNullOrEmpty(p.command.model) ? p.command.model : p.command.name, words = NoWords };      // the service knows the Chinese names of its models
            foreach (var t in manifest.targets) if (targets.TryGetValue(t.id, out var go) && go != null && go.activeInHierarchy) yield return new ThingNowInfo { id = t.id, go = go, kind = grabbables.ContainsKey(t.id) ? "object" : "character", name = t.name, words = t.words };
        }

        void RulesChanged(string kind, Rule rule)
        {
            if (kind == "rule_added" && tryRules) { var got = TryRules(); RulesTried?.Invoke(got); if (companion != null && !got.fine) companion.Speak(got.text + (got.ok ? "" : "说「撤销」就能去掉这条规则。")); }
            if (tale == null || tale.Beat == null || tale.Beat.end) return;
            tale.RulesChanged(engine.Rules, Time.time);
            if (rule != null && !tale.Beat.end) StartCoroutine(Comment(kind, rule, tale.Beat));
        }
        IEnumerator Comment(string kind, Rule rule, StoryBeat beat)
        {
            var ask = new StoryAsk { story = new StoryHead { premise = tale.Story.premise, speaker_name = tale.Story.speaker_name }, beat = new StoryMood { title = beat.title, text = beat.text, goal = beat.goal },
                change = new StoryChange { kind = kind, about = string.IsNullOrEmpty(rule.about) ? rule.text : rule.about, name = rule.name }, said = new List<string>(said) };
            using (var req = new UnityWebRequest(serviceUrl.TrimEnd('/') + "/v1/story", "POST"))
            {
                req.uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(JsonUtility.ToJson(ask))); req.downloadHandler = new DownloadHandlerBuffer();
                req.SetRequestHeader("Content-Type", "application/json"); req.SetRequestHeader("X-Linchang-Token", token); req.timeout = 15;
                yield return req.SendWebRequest();
                if (req.result != UnityWebRequest.Result.Success || tale == null || tale.Beat != beat) yield break;       // the written line of the beat stays
                StoryLine got = null; try { got = JsonUtility.FromJson<StoryLine>(req.downloadHandler.text); } catch (Exception) { }
                if (got != null && !string.IsNullOrEmpty(got.line)) Tell(got.line);
            }
        }

        public void AllowSpawning(bool allowed) { manifest.allow_spawn = allowed; }

        /// Open one effect that acts on the game object the player points at. Only objects passed to RegisterTarget can receive it.
        public void RegisterTargetEffect(string id, string chineseName, string description, Action<GameObject, float, float> apply, params string[] words)
        {
            targetHandlers[id] = apply;
            manifest.target_effects.RemoveAll(e => e.id == id);
            manifest.target_effects.Add(new EffectInfo { id = id, name = chineseName, description = description, words = new List<string>(words) });
        }

        /// Let the player point at this game object. It needs a collider. name is what the AI is told it is.
        public void RegisterTarget(GameObject go, string id, string name, params string[] words)
        {
            targets[id] = go;
            manifest.targets.RemoveAll(t => t.id == id); manifest.targets.Add(new TargetInfo { id = id, name = name, words = new List<string>(words) });
            var t = go.GetComponent<LinchangTarget>() ?? go.AddComponent<LinchangTarget>(); t.id = id; t.displayName = name;
        }

        /// Tell the SDK which real surfaces the headset found. Each one gets an invisible collider, so the ray can rest on it and props can stand on it.
        public void SetSurfaces(IEnumerable<RoomSurface> found)
        {
            if (surfaceRoot) Destroy(surfaceRoot);
            surfaceRoot = new GameObject("linchang_surfaces"); surfaces.Clear();
            foreach (var s in found)
            {
                if (s == null || string.IsNullOrEmpty(s.id)) continue;
                surfaces[s.id] = s;
                var go = new GameObject("surface_" + s.id); go.transform.SetParent(surfaceRoot.transform, false);
                var n = s.normal.normalized; var a = Vector3.ProjectOnPlane(s.along, n).normalized; if (a.sqrMagnitude < 0.01f) a = Vector3.Cross(n, Vector3.forward).normalized;
                go.transform.SetPositionAndRotation(s.center - n * 0.02f, Quaternion.LookRotation(Vector3.Cross(a, n), n));
                var box = go.AddComponent<BoxCollider>(); box.size = new Vector3(s.width, 0.04f, s.depth);
                go.AddComponent<LinchangSurface>().id = s.id;
            }
        }

        // ---------- hands without a controller ----------
        /// The gestures a rule can use as a trigger: id, name, description for the AI, and how players say it.
        static readonly string[][] Gestures = {
            new[] { "gesture_clap", "拍手", "The player claps both hands once.", "拍手", "拍一下手", "拍拍手", "鼓掌" },
            new[] { "gesture_thumbs_up", "竖起大拇指", "The player shows a thumbs up.", "竖起大拇指", "竖大拇指", "比大拇指", "点赞" },
            new[] { "gesture_thumbs_down", "大拇指朝下", "The player shows a thumbs down.", "大拇指朝下", "拇指朝下" },
            new[] { "gesture_fist", "握拳", "The player closes a hand into a fist.", "握拳", "握紧拳头", "握拳头" },
            new[] { "gesture_palm", "张开手掌", "The player shows an open hand with all fingers spread.", "张开手掌", "张开手", "伸出手掌" },
            new[] { "gesture_victory", "比剪刀手", "The player makes a V sign with two fingers.", "比剪刀手", "剪刀手", "比耶", "比个耶" } };
        readonly HandReader handReader = new HandReader();
        bool handsOn; float handsAt = -99f; Ray? leftRay, rightRay;
        /// What the player's hands did, after the SDK has handled it. For your own sounds and visuals.
        public event Action<HandEvent> HandDid;
        /// True while a hand has been seen in the last half second.
        public bool HandsActive => handsOn && Time.unscaledTime - handsAt < 0.5f;

        /// Let the player use bare hands. Adds the gestures above to what rules may use. Call once, before the player speaks.
        public void EnableHands()
        {
            if (handsOn) return; handsOn = true;
            foreach (var g in Gestures) { var words = new string[g.Length - 3]; Array.Copy(g, 3, words, 0, words.Length); RegisterEvent(g[0], g[1], g[2], words); }
        }

        /// Give the SDK this frame's hands, in world space: the 15 joints in the order of Linchang.Joint, or null for a hand that is not
        /// tracked, and the ray the headset computes for each hand, or null when it is not aiming. Samples~/Pico/PicoHands.cs does this for PICO.
        public void UpdateHands(P3[] left, P3[] right, Ray? leftAim, Ray? rightAim)
        {
            if (!handsOn) EnableHands();
            if (left != null || right != null) handsAt = Time.unscaledTime;
            Listen(); if (HandsActive && !saidHello && companion != null) { saidHello = true; Answer(Guide.Hello(companion.companionName)); }
            if (keepMicrophoneOpen && HandsActive && open == null && clip == null && Microphone.devices.Length > 0) { micDevice = Microphone.devices[0]; open = Microphone.Start(micDevice, true, 30, 16000); }
            else if (open != null && !IsListening && Time.unscaledTime - handsAt > 10f) { Microphone.End(micDevice); open = null; }         // no hands for ten seconds
            leftRay = left != null ? leftAim : null; rightRay = right != null ? rightAim : null; leftJoints = left ?? leftJoints; rightJoints = right ?? rightJoints;
            foreach (var e in handReader.Update(Time.unscaledTimeAsDouble, left, right, InReach)) { OnHand(e); HandDid?.Invoke(e); }
            if (realHandsInFront) { if (mask == null) mask = gameObject.AddComponent<LinchangHandMask>(); mask.Show(left, right); }
            Highlight("left", handReader.Reach("left")); Highlight("right", handReader.Reach("right"));
        }

        static Vector3 V(P3 p) { return new Vector3(p.x, p.y, p.z); }

        // ---------- taking things in the hand ----------
        class Held { public bool far; public string id, side; public GameObject go; public LinchangProp prop; public Vector3 offset, seat; public float since; public Quaternion turn; public Rigidbody body; public bool kinematic; public readonly List<KeyValuePair<float, Vector3>> path = new List<KeyValuePair<float, Vector3>>(); }
        readonly Dictionary<string, GameObject> grabbables = new Dictionary<string, GameObject>(); readonly Dictionary<string, Held> held = new Dictionary<string, Held>();
        P3[] leftJoints, rightJoints; readonly Dictionary<string, string> lit = new Dictionary<string, string>();
        [Header("Taking things")]
        [Tooltip("How far from the hand a thing may be and still be taken, in metres.")]
        public float grabReach = 0.05f;
        [Tooltip("Brighten a thing while a hand could take it.")]
        public bool highlightReachable = true;
        [Tooltip("Mixed reality only: the player's real hands stay visible in front of virtual things. Needs passthrough behind a camera background with alpha 0.")]
        public bool realHandsInFront = true; LinchangHandMask mask;
        /// The player took a thing in the hand, or let it go with this velocity in metres per second.
        public event Action<GameObject> Taken; public event Action<GameObject, Vector3> LetGo;

        /// Let the player pick this object of your game up with a bare hand: walk to it, close the hand around it, carry and turn it, pass it
        /// to the other hand, put it down or throw it. It needs a collider. With a Rigidbody it falls and bounces by your physics; without
        /// one the SDK lets it fall to the nearest surface below. Also registers it for pointing, and adds the rule trigger 拿起<name>.
        public void RegisterGrabbable(GameObject go, string id, string name, params string[] words)
        {
            RegisterTarget(go, id, name, words); grabbables[id] = go;
            var say = new List<string>(); foreach (var n in new List<string>(words) { name }) foreach (var v in new[] { "拿起", "抓起", "拿到", "抓住", "拿起来" }) say.Add(v + n);
            RegisterEvent("take_" + id, "拿起" + name, "The player takes " + id + " in the hand.", say.ToArray());
        }

        // What a hand closing at this point takes hold of: the nearest prop or grabbable object whose surface is within reach.
        // What the hand covers as the player sees it, though it lies farther off than the arm reaches: the angle at the head between the hand and the thing.
        // Closing the whole hand over it takes it; a pinch there still means talking.
        string Covered(Vector3 at, float most = 4f)
        {
            var eye = PlayerNow; string id = ""; float best = float.MaxValue; foreach (var t in ThingsNow())
            {
                if (t.kind == "character" || held.ContainsKey(t.id) || (companion != null && companion.Guards(t.id))) continue; var v = LinchangCompanionBody.Middle(this, t.go, out var half) - eye; float far = v.magnitude; if (far > most || far < 0.01f) continue;
                float d = Vector3.Angle(at - eye, v), r = Mathf.Atan2(half, far) * Mathf.Rad2Deg; if (d < r + 5f && d - 0.4f * r < best) { best = d - 0.4f * r; id = t.id; }
            }
            return id;
        }
        string InReach(P3 at, bool grasp) { var id = Touching(at); return id == "" && grasp && takeFromAfar ? Covered(V(at)) : id; }
        string Touching(P3 at)
        {
            string id = ""; float best = grabReach; var p = V(at);
            foreach (var q in props.Values)
            {
                if (q == null || (companion != null && companion.Guards(q.id))) continue;          // what the companion carries is taken from it only when it offers it
                float half = 0.5f * propSize * q.size, d = Vector3.Distance(p, q.transform.position + q.transform.up * half) - half;
                if (d < best) { best = d; id = q.id; }
            }
            foreach (var g in grabbables)
            {
                if (g.Value == null || !g.Value.activeInHierarchy || (companion != null && companion.Guards(g.Key))) continue;
                foreach (var c in g.Value.GetComponentsInChildren<Collider>())
                {
                    bool exact = c is BoxCollider || c is SphereCollider || c is CapsuleCollider || (c is MeshCollider m && m.convex);
                    float d = Vector3.Distance(p, exact ? c.ClosestPoint(p) : c.bounds.ClosestPoint(p));
                    if (d < best || (d <= 0f && id == "")) { best = d; id = g.Key; }
                }
            }
            return id;
        }

        GameObject Thing(string id) { return props.TryGetValue(id ?? "", out var p) && p != null ? p.gameObject : grabbables.TryGetValue(id ?? "", out var g) ? g : null; }

        // The hand as a frame: fingers forward, back of the hand up. A thing in the hand keeps its place in this frame, so it turns with the hand.
        Quaternion HandTurn(string side)
        {
            var j = side == "left" ? leftJoints : rightJoints; if (j == null) return Quaternion.identity;
            var forward = V(j[(int)Joint.MiddleBase]) - V(j[(int)Joint.Wrist]); var across = V(j[(int)Joint.IndexBase]) - V(j[(int)Joint.LittleBase]);
            var up = Vector3.Cross(forward, across) * (side == "left" ? 1f : -1f);      // the two hands are mirror images, and Unity's axes are left-handed
            return up.sqrMagnitude < 1e-8f ? Quaternion.identity : Quaternion.LookRotation(forward, up);
        }

        void Take(HandEvent e)
        {
            var go = Thing(e.id); if (go == null || (worlds != null && worlds.StandsFast(e.id))) return; if (companion != null) companion.Taken(e.id);
            if (!held.TryGetValue(e.id, out var h))
            {
                var falling = go.GetComponent<LinchangFall>(); if (falling) Destroy(falling); var offer = go.GetComponent<LinchangOffer>(); if (offer) Destroy(offer);
                h = held[e.id] = new Held { id = e.id, go = go, prop = go.GetComponent<LinchangProp>(), body = go.GetComponent<Rigidbody>() };
                if (h.body) { h.kinematic = h.body.isKinematic; h.body.isKinematic = true; }
                if (h.prop) h.prop.spin = false;
            }
            var back = Quaternion.Inverse(HandTurn(e.side)); h.side = e.side; h.path.Clear();
            h.offset = back * (go.transform.position - V(e.point)); h.turn = back * go.transform.rotation;
            // Nothing stops a hand from closing inside a virtual thing. Taken with the whole hand, the thing moves out until its surface lies against the palm.
            h.seat = Vector3.zero; h.since = Time.unscaledTime; var j = e.side == "left" ? leftJoints : rightJoints;
            if (handReader.Grasping(e.side) && j != null)
            {
                Bounds? whole = null; foreach (var c in go.GetComponentsInChildren<Collider>()) if (whole == null) whole = c.bounds; else { var x = whole.Value; x.Encapsulate(c.bounds); whole = x; }
                if (whole != null)
                {
                    var into = HandTurn(e.side) * Vector3.down; var size = whole.Value.extents; if (h.prop) size = Vector3.one * 0.5f * propSize * h.prop.size;
                    float half = Mathf.Abs(into.x) * size.x + Mathf.Abs(into.y) * size.y + Mathf.Abs(into.z) * size.z; if (h.prop) half = size.x;
                    var rel = back * (whole.Value.center - (V(j[(int)Joint.Wrist]) + V(j[(int)Joint.MiddleBase])) * 0.5f);
                    h.far = rel.magnitude - half > 0.14f; float k = h.far ? 1f : 0.6f; h.seat = new Vector3(-rel.x * k, -(half + 0.012f) - rel.y, -rel.z * k);      // taken from afar it flies into the hand
                }
            }
            if (e.type == "grab") { FirstTaken(e.id); if (worlds != null) worlds.Took(e.id); Taken?.Invoke(go); if (grabbables.ContainsKey(e.id)) RaiseEvent("take_" + e.id); }
        }

        // A gun lies in the hand as it should: it points where the knuckles point, its grip is in the palm.
        bool AimInHand(Held h)
        {
            var j = h.side == "left" ? leftJoints : rightJoints; if (j == null || !LinchangFront.Of(h.go, out var front)) return false; Vector3 palm = (V(j[(int)Joint.Wrist]) + V(j[(int)Joint.MiddleBase])) * 0.5f, f = (V(j[(int)Joint.MiddleBase]) - V(j[(int)Joint.Wrist])).normalized, up = V(j[(int)Joint.IndexBase]) - V(j[(int)Joint.LittleBase]);
            up = (up - f * Vector3.Dot(up, f)).normalized; if (up.sqrMagnitude < 0.5f) return false; float half = 0.5f * propSize * h.prop.size, k = Mathf.Clamp01((Time.unscaledTime - h.since) / 0.28f);
            var to = Quaternion.LookRotation(f, up) * Quaternion.Inverse(Quaternion.LookRotation(front, Vector3.up)); var t = h.go.transform; t.rotation = Quaternion.Slerp(t.rotation, to, 0.6f); t.position = Vector3.Lerp(t.position, palm + f * half * 0.45f + up * half * 0.35f - t.up * half, k); return true;
        }

        void Follow(HandEvent e)
        {
            if (!held.TryGetValue(e.id, out var h) || h.go == null || h.side != e.side) return;
            if (h.prop && worlds != null && worlds.Aims(e.id) && AimInHand(h)) { var w = e.side == "left" ? leftJoints : rightJoints; h.path.Add(new KeyValuePair<float, Vector3>(Time.unscaledTime, V(w[(int)Joint.Wrist]))); while (h.path.Count > 2 && h.path[0].Key < Time.unscaledTime - 0.12f) h.path.RemoveAt(0); return; }
            var turn = HandTurn(e.side); h.go.transform.SetPositionAndRotation(V(e.point) + turn * (h.offset + h.seat * Mathf.Clamp01((Time.unscaledTime - h.since) / (h.far ? 0.28f : 0.15f))), turn * h.turn);
            var j = e.side == "left" ? leftJoints : rightJoints; h.path.Add(new KeyValuePair<float, Vector3>(Time.unscaledTime, V(j[(int)Joint.Wrist])));      // the wrist, because opening the fingers does not move it
            while (h.path.Count > 2 && h.path[0].Key < Time.unscaledTime - 0.12f) h.path.RemoveAt(0);
        }

        void Release(string id, bool thrown = false)
        {
            if (!held.TryGetValue(id, out var h)) return; held.Remove(id); if (h.go == null || (!thrown && worlds != null && worlds.LetGo(id, h.go))) return;
            var speed = Vector3.zero;                                    // over the last 0.12 s, so one bad frame does not throw the thing
            if (h.path.Count > 1) { float dt = h.path[h.path.Count - 1].Key - h.path[0].Key; if (dt > 0.02f) speed = Vector3.ClampMagnitude((h.path[h.path.Count - 1].Value - h.path[0].Value) / dt, 8f); }
            if (!thrown && speed.magnitude < 0.35f) speed = Vector3.zero;           // the hand always moves a little when it opens
            if (thrown && h.prop && worlds != null && worlds.Unwanted(id)) StartCoroutine(Discard(id));
            if (h.body && !h.kinematic)
            {
                h.body.isKinematic = false;
#if UNITY_6000_0_OR_NEWER
                h.body.linearVelocity = speed;
#else
                h.body.velocity = speed;
#endif
            }
            else if (h.prop && speed == Vector3.zero && NearWall(h.go.transform.position)) PutDown(h.prop, h.go.transform.position);      // hang it there
            else { var prop = h.prop; h.go.AddComponent<LinchangFall>().Begin(speed, at => { if (prop) PutDown(prop, at); if (worlds != null && speed != Vector3.zero) worlds.Landed(id); }); }
            LetGo?.Invoke(h.go, speed);
        }

        // Thrown away: not wanted any more.
        IEnumerator Discard(string id) { Answer(NameOf(id) + "扔掉了。"); yield return new WaitForSeconds(3.5f); var go = Thing(id); if (go != null && !held.ContainsKey(id) && !go.GetComponent<LinchangOffer>() && !CompanionHolds(id)) Destroy(go); }
        // 放下 and 不要了, said with a thing in the hand.
        void PutAway(string id, bool away) { if (!held.ContainsKey(id)) id = FirstHeldProp(); if (id == "" || !held.TryGetValue(id, out var h)) return; h.path.Clear(); string name = NameOf(id); Release(id); if (away && props.ContainsKey(id) && (worlds == null || worlds.Unwanted(id))) StartCoroutine(Discard(id)); else Answer(name + "放下了。"); }

        bool NearWall(Vector3 at)
        {
            foreach (var s in surfaces.Values)
            {
                var n = s.normal.normalized; if (Mathf.Abs(n.y) > 0.5f) continue; var along = s.along.normalized; var deep = Vector3.Cross(n, along).normalized; var rel = at - s.center;
                if (Mathf.Abs(Vector3.Dot(rel, n)) < 0.15f && Mathf.Abs(Vector3.Dot(rel, along)) < s.width / 2f && Mathf.Abs(Vector3.Dot(rel, deep)) < s.depth / 2f) return true;
            }
            return false;
        }

        // Brightens what each hand could take now.
        void Highlight(string side, string id)
        {
            lit.TryGetValue(side, out var before); if (before == id || (string.IsNullOrEmpty(before) && string.IsNullOrEmpty(id))) return;
            lit[side] = id; if (!highlightReachable) return;
            foreach (var one in new[] { before, id })
            {
                var go = Thing(one); if (go == null) continue;
                foreach (var r in go.GetComponentsInChildren<Renderer>())
                {
                    if (one != id || r.sharedMaterial == null) { r.SetPropertyBlock(null); continue; }
                    var name = r.sharedMaterial.HasProperty("_BaseColor") ? "_BaseColor" : "_Color"; if (!r.sharedMaterial.HasProperty(name)) continue;
                    var block = new MaterialPropertyBlock(); block.SetColor(name, Color.Lerp(r.sharedMaterial.GetColor(name), Color.white, 0.35f) * 1.15f); r.SetPropertyBlock(block);
                }
            }
        }

        void OnHand(HandEvent e)
        {
            switch (e.type)
            {
                case "talk_start": talkOver = handReader.Reach(e.side); if (talkOver == "") talkOver = Covered(V(e.point)); StartListening(); break;
                case "talk_end": StopListening(); break;
                case "talk_cancel": CancelListening(); break;
                case "grab": case "pass": Take(e); break;
                case "carry": Follow(e); break;
                case "use": if (worlds != null) worlds.Started("trigger", e.id, HandForward(e.side)); break;
                case "shake": case "swing": case "squeeze": if (worlds != null) worlds.Started(e.type, e.id, HandForward(e.side)); break;
                case "pick": held.Remove(e.id); if (props.TryGetValue(e.id, out var prop) && prop != null && prop.command.collectible) prop.Collect(); else Release(e.id); break;
                // The headset has lost the hand: the thing waits in front of the player instead of falling.
                case "drop": if (e.name == "lost") { held.Remove(e.id); Offer(e.id, 0, 1); } else Release(e.id, e.name == "thrown"); break;
                case "pose":
                    // A waiting rule takes the thumb as its answer. Otherwise the gesture is an event that rules may listen to.
                    if (engine.Pending != null && e.name == "thumbs_up") Added(engine.Confirm(Time.time));
                    else if (engine.Pending != null && e.name == "thumbs_down") engine.Decline();
                    else RaiseEvent("gesture_" + e.name);
                    break;
            }
        }

        // A carried prop is put on the real surface nearest to where it was let go: on a wall within 15 cm, else on what is below it.
        void PutDown(LinchangProp prop, Vector3 at)
        {
            RoomSurface on = null; float best = float.MaxValue; var spot = at;
            foreach (var s in surfaces.Values)
            {
                var n = s.normal.normalized; var along = s.along.normalized; var deep = Vector3.Cross(n, along).normalized; var rel = at - s.center;
                float height = Vector3.Dot(rel, n); bool level = Mathf.Abs(n.y) > 0.5f;
                if (Mathf.Abs(Vector3.Dot(rel, along)) > s.width / 2f || Mathf.Abs(Vector3.Dot(rel, deep)) > s.depth / 2f) continue;
                if (level ? height < -0.1f : Mathf.Abs(height) > 0.15f) continue;
                float cost = level ? Mathf.Max(0f, height) : Mathf.Abs(height) * 0.5f;
                if (cost < best) { best = cost; on = s; spot = at - n * height; }
            }
            prop.normal = on != null ? on.normal.normalized : Vector3.up; prop.onReal = on != null || surfaces.Count > 0; prop.spin = !prop.onReal;
            prop.spot = on != null ? spot : Ground(at); Settle(prop);
        }

        /// Stop recording and forget what was recorded.
        public void CancelListening() { openFrom = -1; if (clip != null) { Microphone.End(micDevice); clip = null; } samples.Clear(); }

        // ---------- what the player points at ----------
        Ray? CurrentRay()
        {
            if (PointerRay != null) return PointerRay();
            if (HandsActive)
            {
                // The hand that is not held in a pinch to talk does the pointing. With one hand up, that hand does both.
                var talking = handReader.Talking; var first = talking == "right" ? leftRay : rightRay; var second = talking == "right" ? rightRay : leftRay;
                return first ?? second;
            }
            var hand = InputDevices.GetDeviceAtXRNode(XRNode.RightHand);
            if (hand.isValid && hand.TryGetFeatureValue(CommonUsages.devicePosition, out var p) && hand.TryGetFeatureValue(CommonUsages.deviceRotation, out var q))
            {
                if (trackingOrigin) { p = trackingOrigin.TransformPoint(p); q = trackingOrigin.rotation * q; }
                return new Ray(p, q * Vector3.forward);
            }
            return Camera.main ? new Ray(Camera.main.transform.position, Camera.main.transform.forward) : (Ray?)null;
        }

        /// What the ray rests on right now: a prop this SDK made, a registered game object, a room surface, or nothing.
        public Pointing CurrentPointing()
        {
            var none = new Pointing { info = new PointingInfo() };
            var ray = CurrentRay(); if (ray == null) return none;
            var hits = Physics.RaycastAll(ray.Value, pointingRange, ~0, QueryTriggerInteraction.Collide);
            Array.Sort(hits, (x, y) => x.distance.CompareTo(y.distance));
            foreach (var h in hits)
            {
                var hit = new Pointing { point = h.point, normal = h.normal, hasPoint = true };
                var prop = h.collider.GetComponentInParent<LinchangProp>();
                if (prop) { hit.info = new PointingInfo { kind = "prop", id = prop.id, name = prop.command.model != "" ? prop.command.model : prop.command.name }; return hit; }
                var target = h.collider.GetComponentInParent<LinchangTarget>();
                if (target) { hit.info = new PointingInfo { kind = "target", id = target.id, name = target.displayName }; return hit; }
                var surface = h.collider.GetComponent<LinchangSurface>();
                if (surface && surfaces.TryGetValue(surface.id, out var s)) { hit.normal = s.normal.normalized; hit.info = new PointingInfo { kind = "surface", id = s.id, name = s.label }; return hit; }
                if (!h.collider.isTrigger) return none;        // something of the game's own blocks the ray
            }
            return none;
        }

        void Update()
        {
            if (allowRules) engine.Tick(Time.time);          // timer rules
            if (tale != null) { foreach (var r in firedForStory) tale.RuleFired(r, Time.time); firedForStory.Clear(); tale.Tick(Time.time); }
            // While the player speaks, record what the ray rests on in each frame.
            if (!IsListening) return;
            var p = CurrentPointing();
            if (p.info.kind != "none") samples.Add(new Sample { p = p, dt = Time.unscaledDeltaTime });
        }

        static Pointing None() { return new Pointing { info = new PointingInfo() }; }

        // The longest-rested entry among the samples that pass the filter, from index `from` on. minimum is in seconds.
        bool Longest(int from, bool surfacesOnly, bool thingsOnly, float minimum, out Pointing best)
        {
            var time = new Dictionary<string, float>(); var last = new Dictionary<string, Pointing>();
            for (int i = from; i < samples.Count; i++)
            {
                var k = samples[i].p.info; bool surface = k.kind == "surface";
                if ((surfacesOnly && !surface) || (thingsOnly && surface)) continue;
                string key = k.kind + ":" + k.id;
                time.TryGetValue(key, out var t); time[key] = t + samples[i].dt; last[key] = samples[i].p;
            }
            best = None(); float most = 0f;
            foreach (var kv in time) if (kv.Value >= minimum && kv.Value > most) { most = kv.Value; best = last[kv.Key]; }
            return most > 0f;
        }

        /// What the player pointed at while speaking. The thing is the prop or game object the ray rested on longest;
        /// with none, it is the surface it rested on longest. The place is the surface the ray rested on longest
        /// after it first reached the thing, which is where "put this there" should go.
        void Resolve(out Pointing thing, out Pointing place)
        {
            place = None();
            if (!Longest(0, false, true, 0.15f, out thing)) { Longest(0, true, false, 0f, out thing); return; }
            int start = 0;
            for (int i = 0; i < samples.Count; i++) if (samples[i].p.info.kind == thing.info.kind && samples[i].p.info.id == thing.info.id) { start = i; break; }
            Longest(start, true, false, 0.15f, out place);
        }

        // ---------- what the player says ----------
        /// Send typed or already recognised text.
        public void Say(string text) { Say(text, CurrentPointing(), None()); }

        /// Send text with what the player points at, and the place for a move when there is one.
        public void Say(string text, Pointing thing, Pointing place) { if (!busy && !string.IsNullOrWhiteSpace(text)) StartCoroutine(Send(text, null, thing, place)); }

        /// Start recording from the headset microphone. Call StopListening when the player finishes.
        public bool StartListening()
        {
            if (IsListening || busy || Microphone.devices.Length == 0) return false;
            samples.Clear();
            if (open != null && Microphone.IsRecording(micDevice)) { openFrom = (Microphone.GetPosition(micDevice) - 4800 + open.samples) % open.samples; return true; }
            micDevice = Microphone.devices[0];
            clip = Microphone.Start(micDevice, false, 30, 16000);
            return clip != null;
        }

        public void StopListening()
        {
            if (!IsListening) return;
            int n, from = 0; AudioClip c;
            if (openFrom >= 0) { c = open; from = openFrom; openFrom = -1; n = (Microphone.GetPosition(micDevice) - from + c.samples) % c.samples; }      // the open clip is a loop of 30 s
            else { n = Microphone.GetPosition(micDevice); Microphone.End(micDevice); c = clip; clip = null; }
            if (n <= 1600) return;                       // under 0.1 s, nothing was said
            var f = new float[n * c.channels]; c.GetData(f, from);       // GetData continues at the start of the clip when it reaches the end
            var pcm = new byte[n * 2];
            for (int i = 0; i < n; i++) { short v = (short)(Mathf.Clamp(f[i * c.channels], -1f, 1f) * 32767f); pcm[2 * i] = (byte)(v & 255); pcm[2 * i + 1] = (byte)((v >> 8) & 255); }
            Resolve(out var thing, out var place);
            StartCoroutine(Send(null, pcm, thing, place));
        }

        IEnumerator Send(string text, byte[] pcm, Pointing pointing, Pointing place)
        {
            busy = true;
            var a = Anchor();
            manifest.game = gameName; manifest.limits = limits;
            var seen = new List<SurfaceInfo>(); foreach (var s in surfaces.Values) seen.Add(new SurfaceInfo { id = s.id, label = s.label, width = s.width, depth = s.depth });
            var active = new List<RuleRef>(); foreach (var rule in engine.Rules) active.Add(new RuleRef { id = rule.id, name = rule.name });
            var u = new Utterance { game = gameName, manifest = manifest, pointing = pointing.info, place = place.info, surfaces = seen, rules = active, rule_offered = engine.Pending != null, companion = companion != null ? companion.Info() : new CompanionInfo(), in_world = worlds != null && worlds.World != null, holding = FirstHeldProp(), facts = worlds != null ? worlds.Facts() : new List<string>(), words = worlds != null ? worlds.SpokenWords() : new List<string>(), text = text ?? "", audio_b64 = pcm != null ? Convert.ToBase64String(pcm) : "",
                state = new GameState { x = a ? a.position.x : 0, y = a ? a.position.y : 0, z = a ? a.position.z : 0, props_alive = PropsAlive } };
            using (var req = new UnityWebRequest(serviceUrl.TrimEnd('/') + "/v1/utterance", "POST"))
            {
                req.uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(JsonUtility.ToJson(u)));
                req.downloadHandler = new DownloadHandlerBuffer();
                req.SetRequestHeader("Content-Type", "application/json"); req.SetRequestHeader("X-Linchang-Token", token); req.timeout = 60;
                yield return req.SendWebRequest();
                Reply reply;
                if (req.result != UnityWebRequest.Result.Success && string.IsNullOrEmpty(req.downloadHandler.text)) reply = new Reply { error = req.error };
                else { try { reply = JsonUtility.FromJson<Reply>(req.downloadHandler.text) ?? new Reply { error = "empty reply" }; } catch (Exception e) { reply = new Reply { error = e.Message }; } }
                busy = false;
                if (string.IsNullOrEmpty(reply.error))
                {
                    greeted = false; foreach (var c in reply.commands) { c.said = reply.text; Execute(c, pointing, place); }
                    // A pinch over a thing without a word was meant to take it.
                    if (reply.unheard && Thing(talkOver) != null && Time.time - hinted > 20f) { hinted = Time.time; Answer("想拿" + NameOf(talkOver) + "的话，" + Guide.Take(true)); }
                    else if (reply.silent || (reply.unheard && handsFree && HandsActive)) { }                         // nobody spoke, or not to the game
                    else if (!greeted && !reply.commands.Exists(c => c.op == "companion" || c.op == "help" || c.op == "put" || c.op == "use")) Answer(reply.say);
                }
                else { Debug.LogWarning("[Linchang] " + reply.error); Answer("我这边断线了，等一下再试。"); }
                Replied?.Invoke(reply);
            }
        }

        // ---------- carrying out commands ----------
        public void Execute(Command c) { Execute(c, CurrentPointing(), None()); }

        public void Execute(Command c, Pointing pointing, Pointing place)
        {
            if (c.op == "effect" && !string.IsNullOrEmpty(c.target)) ApplyToTarget(c);
            else if (c.op == "effect") Apply(c.effect, c.amount, c.seconds);
            else if (c.op == "spawn" && manifest.allow_spawn) Spawn(c, place.hasPoint ? place : pointing);     // "here" is the place when the player pointed at one after the thing
            else if (c.op == "modify") Modify(c);
            else if (c.op == "move") Move(c, place);
            else if (c.op == "world") { if (worlds != null) worlds.Make(c.goal); }
            else if (c.op == "help") Help(c);
            else if (c.op == "put") PutAway(c.target, c.about == "away");
            else if (c.op == "world_again") { if (worlds != null) worlds.Again(c.target); }
            else if (c.op == "world_end") { if (worlds != null) worlds.Leave(); }
            else if (c.op == "use") { if (worlds != null && held.TryGetValue(c.target, out var h)) worlds.UsedByHand(c.target, HandForward(h.side)); }
            else if (c.op == "companion") { if (companion != null) companion.Order(c, pointing, place); }
            else if (!allowRules) return;
            // Standing rules. The rule was checked by the service; here it is only stored and interpreted, never compiled.
            else if (c.op == "rule_add") { if (engine.Add(c.rule, Time.time)) Added(c.rule); }
            else if (c.op == "rule_offer") engine.Offer(c.rule);
            else if (c.op == "rule_confirm") Added(engine.Confirm(Time.time));
            else if (c.op == "rule_decline") engine.Decline();
            else if (c.op == "rule_undo") RulesChanged("rule_removed", engine.Undo());
            else if (c.op == "rule_clear") { var first = engine.Rules.Count > 0 ? engine.Rules[0] : null; engine.Clear(); RulesChanged("rule_removed", first); }
        }
        void Added(Rule rule) { if (rule == null) return; RuleAdded?.Invoke(rule); RulesChanged("rule_added", rule); }

        void Apply(string id, float amount, float seconds)
        {
            if (string.IsNullOrEmpty(id)) return;
            // Only effects the game registered can run, whatever the service sends.
            if (handlers.TryGetValue(id, out var h)) { try { h(amount, Mathf.Min(seconds, limits.max_effect_seconds)); } catch (Exception e) { Debug.LogException(e); } }
            else Debug.LogWarning("[Linchang] effect not opened by this game: " + id);
        }

        void ApplyToTarget(Command c)
        {
            // Only a game object the game registered, and only an effect the game opened for targets.
            if (!targets.TryGetValue(c.target, out var go) || go == null || !targetHandlers.TryGetValue(c.effect, out var h)) { Debug.LogWarning("[Linchang] target or target effect not opened: " + c.target + " " + c.effect); return; }
            try { h(go, c.amount, Mathf.Min(c.seconds, limits.max_effect_seconds)); } catch (Exception e) { Debug.LogException(e); }
        }

        void Modify(Command c)
        {
            // Only a prop this SDK created. The game's own objects are never changed this way.
            if (!props.TryGetValue(c.target, out var prop) || prop == null) return;
            if (prop.GetComponent<LinchangKept>()) return;                         // the story needs it as it is
            if (c.remove) { Destroy(prop.gameObject); return; }
            if (c.scale > 0f && !Mathf.Approximately(c.scale, 1f)) { prop.size *= Mathf.Clamp(c.scale, 0.2f, 4f); prop.transform.localScale = Vector3.one * prop.size; Settle(prop); }
            if (!string.IsNullOrEmpty(c.model))
            {
                // A new model replaces the body. A colour given with it tints the new model.
                prop.command.model = c.model; prop.command.shape = ""; prop.tint = c.color ?? "";
                for (int i = prop.transform.childCount - 1; i >= 0; i--) Destroy(prop.transform.GetChild(i).gameObject);
                var shape = MakePrimitive(prop.command); shape.transform.SetParent(prop.transform, false);
                StartCoroutine(AttachModel(prop.gameObject, shape, prop.command));
            }
            else if (!string.IsNullOrEmpty(c.color))
            {
                prop.tint = c.color; prop.command.color = c.color;
                foreach (Transform child in prop.transform) Tint(child.gameObject, c.color);
            }
        }

        static void Tint(GameObject go, string html)
        {
            if (!ColorUtility.TryParseHtmlString(html, out var color)) return;
            foreach (var r in go.GetComponentsInChildren<Renderer>()) { var m = r.material; if (m.HasProperty("_BaseColor")) m.SetColor("_BaseColor", color); else m.color = color; }
        }

        Transform Anchor()
        {
            if (anchor) return anchor;
            var p = string.IsNullOrEmpty(playerTag) ? null : GameObject.FindWithTag(playerTag);
            if (p) return p.transform;
            return Camera.main ? Camera.main.transform : transform;
        }

        // Where a row of props goes: a named room surface, the spot the player points at, or in front of the player.
        struct Row { public Vector3 center, along, normal; public float halfWidth, halfDepth; public bool onReal; }

        bool FindRow(string at, Pointing where, float distance, out Row row)
        {
            row = new Row { normal = Vector3.up, halfWidth = 1.5f };
            var a = Anchor();
            var fwd = Vector3.ProjectOnPlane(a.forward, Vector3.up).normalized; if (fwd.sqrMagnitude < 0.01f) fwd = Vector3.forward;
            var right = Vector3.Cross(Vector3.up, fwd);
            RoomSurface s = null;
            if (at != null && at.StartsWith("surface:")) surfaces.TryGetValue(at.Substring(8), out s);
            if (s != null) { row.center = s.center; row.normal = s.normal.normalized; row.along = s.along.normalized; row.halfWidth = s.width / 2f; row.halfDepth = s.depth / 2f; row.onReal = true; }
            else if (at == "pointer")
            {
                if (!where.hasPoint) return false;
                row.center = where.point; row.normal = where.normal.normalized; row.onReal = true;
                row.along = Mathf.Abs(row.normal.y) > 0.5f ? right : Vector3.Cross(Vector3.up, row.normal).normalized;
            }
            else { row.center = a.position + fwd * distance; row.along = right; row.onReal = surfaces.Count > 0; if (row.onReal) row.center = Ground(row.center); }
            return true;
        }

        // The free spot nearest to `wanted`, so a new or moved prop does not land inside another one.
        Vector3 FreeSpot(Vector3 wanted, Row row, float gap, LinchangProp self, List<Vector3> alsoTaken)
        {
            var deep = Vector3.Cross(row.normal, row.along).normalized;
            float side = gap * 0.75f, depth = Mathf.Min(gap * 0.75f, row.halfDepth);
            int rows = depth > 0f ? 2 : 0; float best = float.MaxValue; var spot = wanted;
            for (int i = -8; i <= 8; i++) for (int j = -rows; j <= rows; j++)
            {
                var p = wanted + row.along * (i * side) + deep * (j * depth); var rel = p - row.center;
                if (Mathf.Abs(Vector3.Dot(rel, row.along)) > row.halfWidth + 1e-4f || Mathf.Abs(Vector3.Dot(rel, deep)) > row.halfDepth + 1e-4f) continue;
                bool taken = false;
                foreach (var q in props.Values) if (q != null && q != self && (q.spot - p).sqrMagnitude < gap * gap * 0.36f) { taken = true; break; }
                if (!taken && alsoTaken != null) foreach (var t in alsoTaken) if ((t - p).sqrMagnitude < gap * gap * 0.36f) { taken = true; break; }
                float cost = Mathf.Abs(i) + Mathf.Abs(j) * 1.5f;
                if (!taken && cost < best) { best = cost; spot = p; }
            }
            return spot;
        }

        // Puts a prop on its spot. The holder's origin is the prop's base. On a level real surface it stands on the spot,
        // on a wall it is centred on the spot, and in a game world its centre floats at propHeight above the ground.
        void Settle(LinchangProp p)
        {
            float half = 0.5f * propSize * p.size; var pos = p.spot;
            if (!p.onReal) pos = Ground(pos) + Vector3.up * (propHeight - half);
            else if (Mathf.Abs(p.normal.y) < 0.5f) pos += p.normal * 0.02f - Vector3.up * half;
            p.transform.position = pos;
        }

        void Spawn(Command c, Pointing where)
        {
            int n = Mathf.Clamp(c.count, 1, limits.max_props_per_command); bool asked = c.said != "", near = asked && HandsActive && c.at == "front" && n <= 3;
            if (near && PropsAlive + n <= limits.max_props_alive)
            {
                // The player asked for it with bare hands: it comes within the reach of an arm and waits there.
                var made = new List<LinchangProp>(); for (int i = 0; i < n; i++) { var p = MakeProp(c, NearHand(i, n), Vector3.up, true, "", c.zh); made.Add(p); Offer(p.id, i, n); }
                greeted = true; Answer(Guide.Arrived(NameOf(made[0].id), n > 1, true, lessons++ < 3)); if (allowRules && !quiet) engine.Raise("spawn", c.model, Time.time); return;
            }
            if (!FindRow(c.at, where, c.distance, out var row)) return;
            if (PropsAlive + n > limits.max_props_alive) { Debug.LogWarning("[Linchang] prop limit reached, nothing was created"); if (asked) { greeted = true; Answer("房间里已经有 " + limits.max_props_alive + " 个道具，放不下了。说「把道具都删掉」可以清空。"); } return; }
            float gap = 1.2f * propSize * Mathf.Max(1f, c.scale);
            float step = n > 1 ? Mathf.Min(gap, row.halfWidth * 2f / (n - 1)) : 0f;
            var placed = new List<Vector3>();
            for (int i = 0; i < n; i++)
            {
                var spot = FreeSpot(row.center + row.along * (i - (n - 1) / 2f) * step, row, gap, null, placed); placed.Add(spot);
                MakeProp(c, spot, row.normal, row.onReal, "", c.zh ?? "");
            }
            if (allowRules && !quiet) engine.Raise("spawn", c.model, Time.time);     // ignored while a rule is acting, so a rule's own props trigger nothing
        }

        LinchangProp MakeProp(Command c, Vector3 spot, Vector3 normal, bool onReal, string keptAs, string shown)
        {
            var holder = new GameObject("linchang_" + c.name); holder.transform.localScale = Vector3.one * c.scale;
            // A simple shape appears at once. If a detailed model was asked for, it replaces the shape when it has loaded.
            var body = MakePrimitive(c); body.transform.SetParent(holder.transform, false);
            var col = holder.AddComponent<SphereCollider>(); col.isTrigger = true; col.radius = 0.6f * propSize; col.center = Vector3.up * 0.5f * propSize;
            if (keptAs != "") holder.AddComponent<LinchangKept>().role = keptAs;
            var prop = holder.AddComponent<LinchangProp>(); prop.Init(this, c, "p" + (++propSerial)); prop.shown = shown;
            prop.size = c.scale; prop.spot = spot; prop.normal = normal; prop.onReal = onReal; prop.spin = !onReal;
            Settle(prop);
            props[prop.id] = prop; PropsAlive++;
            if (!string.IsNullOrEmpty(c.model)) StartCoroutine(AttachModel(holder, body, c));
            else if (!string.IsNullOrEmpty(c.job)) StartCoroutine(WatchJob(holder, body, prop));
            PropSpawned?.Invoke(holder, c); return prop;
        }

        // ---------- things that work, and made worlds: LinchangWorld.cs ----------
        LinchangWorld worlds; Story gameStory; internal event Action<string> PropGone;
        /// Props get functions (来一把冰冻枪 really freezes), and 讲一个海盗的故事 makes a character, a story, things and a look. Call it after registering effects
        /// and after SetSurfaces. What props can do is limited to what the game opened with RegisterEffect and RegisterTargetEffect, plus moving, colouring and
        /// turning props into others.
        public LinchangWorld EnableWorlds() { if (worlds == null) { worlds = gameObject.AddComponent<LinchangWorld>(); worlds.Begin(this); } return worlds; }
        internal Manifest ManifestNow { get { manifest.game = gameName; manifest.limits = limits; return manifest; } }
        internal RoomSurface FloorSurface { get { RoomSurface f = null; foreach (var s in surfaces.Values) if (s.label == "floor" && (f == null || s.width * s.depth > f.width * f.depth)) f = s; return f; } }
        internal RoomSurface WallSurface { get { RoomSurface w = null; foreach (var s in surfaces.Values) if (s.label == "wall" && (w == null || s.width * s.depth > w.width * w.depth)) w = s; return w; } }
        internal float FloorNow { get { var f = FloorSurface; return f != null ? f.center.y : 0f; } }
        internal Vector3 FacingNow { get { var f = Vector3.ProjectOnPlane(Anchor().forward, Vector3.up).normalized; return f.sqrMagnitude < 0.01f ? Vector3.forward : f; } }
        internal IEnumerable<string> HeldNow() { return held.Keys; }
        internal bool CompanionHolds(string id) { return companion != null && companion.Mind != null && companion.Mind.Holding == id; }
        internal string CompanionName => companion != null ? companion.companionName : "";
        internal void CompanionSays(string text) { if (companion != null) companion.Speak(text); else VoiceSays(text); }
        internal void CharacterSays(string text) { if (tale != null) Tell(text); }
        // ---------- telling the player ----------
        [Tooltip("Closing the whole hand over a thing that it covers takes it from a distance.")] public bool takeFromAfar = true;
        /// Everything that is said to the player: answers, how a thing is taken and used, what there is to do. Spoken when EnableVoices was called.
        public event Action<string> Answered;
        readonly Dictionary<string, float> explained = new Dictionary<string, float>(); int lessons; bool greeted; string talkOver = "", lastGoal = ""; float hinted = -99f;
        internal void Answer(string text) { if (string.IsNullOrEmpty(text)) return; Answered?.Invoke(text); if (companion != null) companion.Speak(text); else VoiceSays(text); }
        internal string NameOf(string id) { var card = worlds != null ? worlds.CardOf(id) : null; if (card != null && !string.IsNullOrEmpty(card.zh)) return card.zh; foreach (var t in ThingsNow()) if (t.id == id) return t.name; return "它"; }
        /// Within the reach of an arm, a little below the eyes.
        internal Vector3 NearHand(int i, int n) { var f = FacingNow; return PlayerNow + f * 0.55f + Vector3.Cross(Vector3.up, f) * (0.1f + (i - (n - 1) / 2f) * 0.34f) + Vector3.down * 0.45f; }
        internal void Offer(string id, int i, int n) { var go = Thing(id); if (go == null) return; var falling = go.GetComponent<LinchangFall>(); if (falling) Destroy(falling); var offer = go.GetComponent<LinchangOffer>(); if (!offer) offer = go.AddComponent<LinchangOffer>(); offer.Begin(this, id, i, n); }
        // What a thing does is known some seconds after the thing itself.
        internal void CardKnown(string id, PropCard card, Command c)
        {
            if (string.IsNullOrEmpty(c.said) || !string.IsNullOrEmpty(card.missing)) return; if (card.powers.Count > 0) { explained[id] = Time.time; Answer(Guide.Usage(NameOf(id), card.tells, HandsActive, "拿着它扣扳机")); } else if (string.IsNullOrEmpty(c.model)) Answer(Guide.Plain(NameOf(id)));
            if (!string.IsNullOrEmpty(c.job)) Answer(Guide.Making);
        }
        // The first time a thing is in the hand the player hears what it does, unless that was said a moment ago.
        void FirstTaken(string id)
        {
            var card = worlds != null ? worlds.CardOf(id) : null; if (card == null || string.IsNullOrEmpty(card.tells) || worlds.IsNote(id)) return; bool told = explained.TryGetValue(id, out var at); if (told && at < 0) return; explained[id] = -1;
            Answer(told && Time.time - at < 25f ? "拿到了。" : NameOf(id) + "拿到了。" + Guide.Use(card.tells, HandsActive, "拿着它扣扳机"));
        }
        // The player is stuck: service/helping.py says about what.
        void Help(Command c)
        {
            if (c.about == "robot") { Answer(Guide.Robot(companion != null ? companion.companionName : "你的帮手")); return; }
            if (c.about == "goal") { var b = StoryBeat; Answer(worlds != null && worlds.World != null ? b != null && b.goal != "" ? b.goal + "。" : "这个故事讲完了。想再来一个，就说，讲一个故事。" : "想要什么就告诉我，比如，来一把冰冻枪。也可以说，讲一个海盗的故事。"); return; }
            string id = Thing(c.target) != null ? c.target : FirstHeldProp(); if (id == "") foreach (var p in props.Values) if (p != null && (worlds == null || !worlds.Stays(p.id))) id = p.id;          // the newest
            if (id == "") { Answer("你面前还没有道具。想要什么就告诉我，比如，来一把冰冻枪。"); return; }
            var card = worlds != null ? worlds.CardOf(id) : null; string name = NameOf(id), how = card != null && !string.IsNullOrEmpty(card.tells) ? Guide.Use(card.tells, HandsActive, "拿着它扣扳机") : props.ContainsKey(id) ? Guide.Plain(name) : name + "可以拿起来，也可以扔。"; explained[id] = Time.time;
            if (held.ContainsKey(id)) { Answer(name + "就在你手里。" + how); return; } if (worlds != null && worlds.Stays(id)) { Answer(name + "不用拿起来。" + (card != null ? card.tells + "。" : "")); return; }
            if (CompanionHolds(id)) { Answer(name + "在我手里，伸手来拿就行。"); return; }
            Offer(id, 0, 1); string take = HandsActive ? Guide.Take(true) : ""; Answer(c.about == "use" ? how + "我把" + name + "拿到你面前了，" + take : name + "我拿到你面前了。" + take);
        }
        // ---------- voices: LinchangVoice.cs ----------
        LinchangVoice voices;
        /// Have the lines of the character and the companion read aloud, each from where it stands. The service speaks them; it needs a Mac.
        public LinchangVoice EnableVoices() { if (voices == null) { voices = gameObject.AddComponent<LinchangVoice>(); voices.Begin(this); } return voices; }
        /// Somebody speaks: the player into the microphone, or a line that is being read aloud.
        internal bool Talking => IsListening || voices != null && voices.Speaking; internal bool PlayerTalks => IsListening; internal IEnumerable<Rule> RulesNow => engine.Rules; internal Dictionary<string, RoomSurface>.ValueCollection RoomNow => surfaces.Values;
        internal void VoiceSays(string text) { if (voices != null) voices.Say(text); }
        internal string SpeakerTemper => worlds != null && worlds.World != null ? worlds.World.speaker.temper : "";
        internal string SpeakerLook => worlds != null && worlds.World != null ? worlds.World.speaker.look : "";
        internal Vector3 CharacterMouth { get { var g = worlds != null && worlds.World != null ? TargetNow(worlds.characterId) : tale != null ? TargetNow(tale.Story.speaker) : null; return g ? LinchangCompanionBody.Middle(this, g, out var half) + Vector3.up * half * 0.5f : PlayerNow + FacingNow; } }
        internal Vector3 CompanionMouth => companion != null ? companion.transform.position + Vector3.up * 0.2f : PlayerNow + FacingNow;
        internal IEnumerator Bytes(string path, string json, int seconds, Action<byte[]> done)
        {
            using (var req = new UnityWebRequest(serviceUrl.TrimEnd('/') + path, "POST")) { req.uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(json)); req.downloadHandler = new DownloadHandlerBuffer(); req.SetRequestHeader("Content-Type", "application/json"); req.SetRequestHeader("X-Linchang-Token", token); req.timeout = seconds; yield return req.SendWebRequest(); if (req.result == UnityWebRequest.Result.Success) done(req.downloadHandler.data); }
        }
        /// The middle of the palm of a hand that is seen now, or null.
        internal Vector3? Palm(string side) { var ray = side == "left" ? leftRay : rightRay; var j = side == "left" ? leftJoints : rightJoints; return !HandsActive || ray == null || j == null ? (Vector3?)null : (V(j[(int)Joint.Wrist]) + V(j[(int)Joint.MiddleBase])) * 0.5f; }
        internal string HeldIn(string side) { foreach (var h in held.Values) if (h.side == side) return h.id; return ""; }
        internal void LetGoOf(string id) { held.Remove(id); }
        internal bool GiveNow(string id) { return worlds != null && worlds.Give(id); }
        string FirstHeldProp() { foreach (var id in held.Keys) if (props.ContainsKey(id)) return id; return ""; }
        internal Vector3 HandForward(string side) { var j = side == "left" ? leftJoints : rightJoints; return j == null ? FacingNow : (V(j[(int)Joint.MiddleBase]) - V(j[(int)Joint.Wrist])).normalized; }
        /// Lets a thing fall, or throws it with this velocity.
        internal void Fling(string id, Vector3 speed)
        {
            var go = Thing(id); if (go == null || held.ContainsKey(id)) return; var body = go.GetComponent<Rigidbody>();
            if (body && !body.isKinematic)
            {
#if UNITY_6000_0_OR_NEWER
                body.linearVelocity = speed;
#else
                body.velocity = speed;
#endif
                return;
            }
            var old = go.GetComponent<LinchangFall>(); if (old) Destroy(old); var prop = go.GetComponent<LinchangProp>(); go.AddComponent<LinchangFall>().Begin(speed, at => { if (prop) PutDown(prop, at); });
        }
        internal void SpawnAt(string model, Vector3 at) { if (PropsAlive >= limits.max_props_alive) return; var p = MakeProp(new Command { op = "spawn", name = model, model = model, scale = 1, collectible = true }, at, Vector3.up, surfaces.Count > 0, "", ""); p.transform.position = at; Fling(p.id, new Vector3(UnityEngine.Random.Range(-0.5f, 0.5f), 1.4f, UnityEngine.Random.Range(-0.5f, 0.5f))); }
        static readonly Dictionary<string, float> BigOf = new Dictionary<string, float> { ["box"] = 1.2f, ["key"] = 0.6f, ["tool"] = 0.85f, ["goal"] = 3.4f, ["place"] = 1.1f, ["note"] = 0.6f, ["bait"] = 0.75f, ["treat"] = 0.7f };
        internal LinchangProp SpawnKept(WorldThing t, Vector3 at)
        {
            var c = new Command { op = "spawn", name = t.card.id, model = t.card.model, job = t.card.model == "" ? t.job : "", shape = t.shape, collectible = false, color = t.color != "" ? t.color : "#ffcc33", scale = BigOf.TryGetValue(t.role, out var big) ? big : 0.8f };
            var p = MakeProp(c, at, Vector3.up, true, t.role, t.card.zh); if (t.role == "place") p.tint = t.color; return p;               // three places of one kind are told apart by their colour
        }
        /// Where a thing of a made story starts: what is used on a table, the key and the treat on a sofa or a bed, the rest on the floor. Without such furniture
        /// in front of the player. n counts the things of one role: there are two notes and three places.
        internal Vector3 PlaceFor(string role, int n)
        {
            string[] table = { "table", "cabinet" }, sofa = { "sofa", "bed", "chair", "cabinet", "table" }; var on = role == "tool" || role == "trick" || role == "bait" ? table : role == "key" || role == "treat" ? sofa : role == "note" ? n == 0 ? sofa : table : new string[0];
            foreach (var label in on) foreach (var s in surfaces.Values) if (s.label == label && FindRow("surface:" + s.id, None(), 1f, out var row)) return FreeSpot(row.center, row, 1.2f * propSize, null, null);
            FindRow("front", None(), 1.4f, out var front); var side = role == "box" ? -0.9f : role == "goal" ? -1.5f : role == "place" ? -0.65f + 0.65f * n : role == "key" || role == "treat" ? 0.6f : role == "tool" ? -0.35f : role == "wish" ? 0f : 0.2f; return FreeSpot(front.center + front.along * side, front, 1.2f * propSize, null, null);
        }
        internal void ClearForWorld() { foreach (var p in new List<LinchangProp>(props.Values)) if (p != null && !p.GetComponent<LinchangKept>()) Destroy(p.gameObject); engine.Clear(); }
        internal void EndStory() { tale = null; if (gameStory != null) SetStory(gameStory); }
        internal IEnumerator Post(string path, string json, int seconds, Action<string> done)
        {
            using (var req = new UnityWebRequest(serviceUrl.TrimEnd('/') + path, "POST")) { req.uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(json)); req.downloadHandler = new DownloadHandlerBuffer(); req.SetRequestHeader("Content-Type", "application/json"); req.SetRequestHeader("X-Linchang-Token", token); req.timeout = seconds; yield return req.SendWebRequest(); if (!string.IsNullOrEmpty(req.downloadHandler.text)) done(req.downloadHandler.text); }
        }
        internal IEnumerator Get(string path, Action<string> done) { using (var req = UnityWebRequest.Get(serviceUrl.TrimEnd('/') + path)) { req.SetRequestHeader("X-Linchang-Token", token); req.timeout = 10; yield return req.SendWebRequest(); if (req.result == UnityWebRequest.Result.Success) done(req.downloadHandler.text); } }
        internal IEnumerator Picture(string path, Action<Texture2D> done) { using (var req = UnityWebRequestTexture.GetTexture(serviceUrl.TrimEnd('/') + path)) { req.SetRequestHeader("X-Linchang-Token", token); yield return req.SendWebRequest(); if (req.result == UnityWebRequest.Result.Success) done(DownloadHandlerTexture.GetContent(req)); } }
        /// A model from the library as an object of this height, standing on its origin.
        internal IEnumerator Dressed(string model, float height, Action<GameObject> done)
        {
            var holder = new GameObject("linchang_dress"); yield return AttachModel(holder, null, new Command { model = model }); var m = holder.GetComponentInChildren<MeshFilter>(); if (m == null) { Destroy(holder); done(null); yield break; }
            float tall = m.sharedMesh.bounds.size.y * m.transform.localScale.y; m.transform.localScale *= height / Mathf.Max(0.01f, tall); m.transform.localPosition *= height / Mathf.Max(0.01f, tall); done(holder);
        }

        void Move(Command c, Pointing place)
        {
            // Only a prop this SDK created. "pointer" needs the place the player pointed at after the prop.
            if (!props.TryGetValue(c.target, out var prop) || prop == null) return;
            if (!FindRow(c.at, place, 3f, out var row)) return;
            prop.spot = FreeSpot(row.center, row, 1.2f * propSize * Mathf.Max(1f, prop.size), prop, null);
            prop.normal = row.normal; prop.onReal = row.onReal; prop.spin = !row.onReal;
            Settle(prop);
        }

        static Vector3 Ground(Vector3 v)
        {
            return Physics.Raycast(v + Vector3.up * 20f, Vector3.down, out var hit, 60f, ~0, QueryTriggerInteraction.Ignore) ? hit.point : v;
        }

        GameObject MakePrimitive(Command c)
        {
            if (!ColorUtility.TryParseHtmlString(c.color, out var wanted)) wanted = new Color(1f, 0.8f, 0.2f);
            var made = string.IsNullOrEmpty(c.shape) ? null : LinchangShapes.Build(c.shape, wanted, x => MakeMaterial(x, null)); if (made != null) { LinchangShapes.Fit(made, propSize); return made; }
            var type = c.primitive == "cube" ? PrimitiveType.Cube : c.primitive == "capsule" ? PrimitiveType.Capsule : c.primitive == "cylinder" ? PrimitiveType.Cylinder : PrimitiveType.Sphere;
            var go = GameObject.CreatePrimitive(type);
            var own = go.GetComponent<Collider>(); if (own) Destroy(own);
            go.GetComponent<Renderer>().sharedMaterial = MakeMaterial(wanted, null);
            // The holder's origin is the prop's base, so the shape sits on it. A capsule or cylinder is twice as tall as a sphere or cube.
            bool tall = type == PrimitiveType.Capsule || type == PrimitiveType.Cylinder;
            go.transform.localScale = Vector3.one * 0.5f * propSize;
            go.transform.localPosition = Vector3.up * (tall ? 0.5f : 0.25f) * propSize;
            return go;
        }

        internal Material Paint(Color c) { return MakeMaterial(c, null); }
        static Shader litShader;
        static Material MakeMaterial(Color color, Texture2D tex)
        {
            if (litShader == null) litShader = Shader.Find("Universal Render Pipeline/Lit") ?? Shader.Find("Standard") ?? Shader.Find("Sprites/Default");
            var m = new Material(litShader);
            if (m.HasProperty("_BaseColor")) m.SetColor("_BaseColor", color); else m.color = color;
            if (tex != null) { if (m.HasProperty("_BaseMap")) m.SetTexture("_BaseMap", tex); else m.mainTexture = tex; }
            return m;
        }

        IEnumerator AttachModel(GameObject holder, GameObject placeholder, Command c)
        {
            if (!meshes.ContainsKey(c.model))
            {
                if (loading.Contains(c.model)) { while (loading.Contains(c.model)) yield return null; }
                else
                {
                    loading.Add(c.model);
                    using (var req = UnityWebRequest.Get(serviceUrl.TrimEnd('/') + "/v1/asset/" + c.model))
                    {
                        req.SetRequestHeader("X-Linchang-Token", token); req.timeout = 60;
                        yield return req.SendWebRequest();
                        if (req.result == UnityWebRequest.Result.Success)
                        {
                            try { meshes[c.model] = LinchangMesh.Load(req.downloadHandler.data, out var tex); textures[c.model] = tex; }
                            catch (Exception e) { Debug.LogWarning("[Linchang] model " + c.model + ": " + e.Message); }
                        }
                    }
                    loading.Remove(c.model);
                }
            }
            if (holder == null || !meshes.TryGetValue(c.model, out var mesh)) yield break;
            var go = new GameObject("model"); go.transform.SetParent(holder.transform, false);
            go.AddComponent<MeshFilter>().sharedMesh = mesh;
            go.AddComponent<MeshRenderer>().sharedMaterial = MakeMaterial(Color.white, textures[c.model]);
            var b = mesh.bounds; float k = propSize / Mathf.Max(0.001f, Mathf.Max(b.size.x, b.size.y, b.size.z));
            go.transform.localScale = Vector3.one * k; go.transform.localPosition = new Vector3(-b.center.x, -b.min.y, -b.center.z) * k;     // base at the holder's origin
            if (placeholder) Destroy(placeholder);
            var owner = holder.GetComponent<LinchangProp>(); if (owner != null && !string.IsNullOrEmpty(owner.tint)) Tint(go, owner.tint);
        }

        /// A thing the library did not have: it was asked for, its model is ready, or it could not be made (model is empty then).
        public event Action<string, string> ModelMade;

        // The service is making this model. Show its picture when there is one, then the finished model in the same place.
        IEnumerator WatchJob(GameObject holder, GameObject body, LinchangProp prop)
        {
            string job = prop.command.job, url = serviceUrl.TrimEnd('/') + "/v1/job/" + job; bool pictured = false; var wait = new WaitForSeconds(2f);
            for (float until = Time.time + 1800f; Time.time < until && holder != null; )
            {
                JobInfo j = null;
                using (var req = UnityWebRequest.Get(url)) { req.SetRequestHeader("X-Linchang-Token", token); req.timeout = 10; yield return req.SendWebRequest(); if (req.result == UnityWebRequest.Result.Success) try { j = JsonUtility.FromJson<JobInfo>(req.downloadHandler.text); } catch (Exception) { } }
                if (holder == null) yield break;
                if (j != null && j.image && !pictured)
                {
                    pictured = true;
                    using (var req = UnityWebRequestTexture.GetTexture(url + "/image"))
                    {
                        req.SetRequestHeader("X-Linchang-Token", token); yield return req.SendWebRequest();
                        if (holder != null && req.result == UnityWebRequest.Result.Success) { var card = MakeCard(DownloadHandlerTexture.GetContent(req)); card.transform.SetParent(holder.transform, false); if (body) Destroy(body); body = card; }
                    }
                }
                if (j != null && j.state == "done") { prop.command.model = j.model; prop.command.name = j.model; StartCoroutine(AttachModel(holder, body, prop.command)); ModelMade?.Invoke(j.zh, j.model); yield break; }
                if (j != null && (j.state == "failed" || j.state == "refused")) { Debug.LogWarning("[Linchang] no model was made: " + j.why); ModelMade?.Invoke(j.zh, ""); yield break; }
                yield return wait;
            }
        }

        GameObject MakeCard(Texture2D picture)
        {
            var go = GameObject.CreatePrimitive(PrimitiveType.Quad); Destroy(go.GetComponent<Collider>()); go.name = "picture";
            float k = (float)picture.width / Mathf.Max(1, picture.height), h = k > 1f ? propSize / k : propSize;
            go.transform.localScale = new Vector3(h * k, h, 1f); go.transform.localPosition = Vector3.up * h / 2f;
            var shader = Shader.Find("Unlit/Transparent") ?? Shader.Find("Sprites/Default"); go.GetComponent<Renderer>().material = new Material(shader) { mainTexture = picture };
            go.AddComponent<LinchangCard>(); return go;
        }

        internal void Collected(GameObject go, Command c)
        {
            Apply(c.on_collect.effect, c.on_collect.amount, c.on_collect.seconds);
            PropCollected?.Invoke(go, c);
            if (allowRules) engine.Raise("collect", c.model, Time.time);
        }

        internal void Gone(string id) { PropGone?.Invoke(id); props.Remove(id); PropsAlive = Mathf.Max(0, PropsAlive - 1); }
    }

    /// Sits on every spawned prop. Detects the player touching it.
    public class LinchangProp : MonoBehaviour
    {
        LinchangSDK sdk; public Command command; public string id; public string tint = "", shown = ""; bool done;       // shown: what the player calls it, when that is not the model's name
        /// Where the prop stands, the normal of what it stands on, whether that is a real surface, and its size as a multiple of propSize.
        public Vector3 spot; public Vector3 normal = Vector3.up; public bool onReal; public float size = 1f; public bool spin;
        public void Init(LinchangSDK s, Command c, string propId) { sdk = s; command = c; id = propId; }
        void Update() { if (spin) transform.Rotate(Vector3.up, 60f * Time.deltaTime, Space.World); }
        void OnTriggerEnter(Collider other)
        {
            if (done || command == null || !command.collectible || GetComponent<LinchangOffer>()) return;          // what is offered waits for the hand
            if (!string.IsNullOrEmpty(sdk.playerTag) && !other.CompareTag(sdk.playerTag)) return;
            Collect();
        }
        /// Picks the prop up, as if the player had touched it.
        public void Collect()
        {
            if (done || command == null || !command.collectible) return;
            done = true; sdk.Collected(gameObject, command); sdk.Gone(id); Destroy(gameObject);
        }
        void OnDestroy() { if (!done && sdk != null) sdk.Gone(id); }
    }

    /// Cuts the shape of the player's hands out of the virtual picture, so that passthrough shows the real hands in front of what they hold.
    public class LinchangHandMask : MonoBehaviour
    {
        // Pairs of joints with the thickness of the hand between them, in metres.
        static readonly float[][] Parts = { new[] { 0, 1, .03f }, new[] { 1, 2, .024f }, new[] { 0, 3, .034f }, new[] { 3, 4, .021f }, new[] { 4, 5, .019f }, new[] { 0, 6, .034f }, new[] { 6, 7, .021f }, new[] { 7, 8, .019f },
            new[] { 0, 9, .034f }, new[] { 9, 10, .02f }, new[] { 10, 11, .018f }, new[] { 0, 12, .032f }, new[] { 12, 13, .018f }, new[] { 13, 14, .016f }, new[] { 3, 12, .026f } };
        readonly Transform[][] hands = new Transform[2][]; Material material; bool failed;
        public void Show(P3[] left, P3[] right) { Draw(0, left); Draw(1, right); }
        void Draw(int k, P3[] j)
        {
            if (failed) return;
            if (hands[k] == null)
            {
                if (material == null) { var shader = Resources.Load<Shader>("LinchangHandMask"); if (shader == null || !shader.isSupported) { failed = true; return; } material = new Material(shader); }
                hands[k] = new Transform[Parts.Length];
                for (int i = 0; i < Parts.Length; i++) { var go = GameObject.CreatePrimitive(PrimitiveType.Capsule); go.name = "linchang_hand_mask"; Destroy(go.GetComponent<Collider>()); go.GetComponent<Renderer>().sharedMaterial = material; hands[k][i] = go.transform; }
            }
            for (int i = 0; i < Parts.Length; i++)
            {
                var t = hands[k][i]; t.gameObject.SetActive(j != null); if (j == null) continue;
                var p = j[(int)Parts[i][0]]; var q = j[(int)Parts[i][1]]; var a = new Vector3(p.x, p.y, p.z); var b = new Vector3(q.x, q.y, q.z); float wide = Parts[i][2], length = Vector3.Distance(a, b);
                t.position = (a + b) / 2f; if (length > 1e-4f) t.rotation = Quaternion.FromToRotation(Vector3.up, b - a); t.localScale = new Vector3(wide, (length + wide) / 2f, wide);
            }
        }
        void OnDestroy() { foreach (var h in hands) if (h != null) foreach (var t in h) if (t) Destroy(t.gameObject); }
    }

    /// Which way a thing points, in its own space and seen from above: along its longer side, away from the end where its lower part, the grip, is. Models come in any
    /// direction. The C# twin of frontOf in sim/sim.js.
    public static class LinchangFront
    {
        static readonly Dictionary<Mesh, Vector3> known = new Dictionary<Mesh, Vector3>();
        public static bool Of(GameObject go, out Vector3 front)
        {
            front = Vector3.forward; var parts = go.GetComponentsInChildren<MeshFilter>(); if (parts.Length == 0 || go.GetComponentInChildren<LinchangCard>()) return false; var key = parts[0].sharedMesh; if (!key) return false; if (known.TryGetValue(key, out front)) return true;
            var points = new List<Vector3>(); foreach (var p in parts) { if (!p.sharedMesh || !p.sharedMesh.isReadable) continue; var v = p.sharedMesh.vertices; int step = Mathf.Max(1, v.Length / 1500); var m = go.transform.worldToLocalMatrix * p.transform.localToWorldMatrix; for (int i = 0; i < v.Length; i += step) points.Add(m.MultiplyPoint3x4(v[i])); } if (points.Count < 20) return false;
            var b = new Bounds(points[0], Vector3.zero); foreach (var q in points) b.Encapsulate(q); float xx = 0, zz = 0, xz = 0; foreach (var q in points) { float x = q.x - b.center.x, z = q.z - b.center.z; xx += x * x; zz += z * z; xz += x * z; }
            float t = 0.5f * Mathf.Atan2(2 * xz, xx - zz), ax = Mathf.Cos(t), az = Mathf.Sin(t), at = 0; foreach (var q in points) if (q.y < b.min.y + b.size.y * 0.35f) at += (q.x - b.center.x) * ax + (q.z - b.center.z) * az; float sign = at > 0 ? -1 : 1; front = known[key] = new Vector3(ax * sign, 0, az * sign); return true;
        }
    }

    /// A thing the player asked for waits in front of the player until it is taken, and comes along when the player walks or turns. After a minute it comes down.
    public class LinchangOffer : MonoBehaviour
    {
        LinchangSDK sdk; string id = ""; int i, n; float at; bool go, asked;
        internal void Begin(LinchangSDK owner, string thing, int index, int count) { sdk = owner; id = thing; i = index; n = count; at = Time.time; go = true; asked = false; }
        void Update()
        {
            if (sdk == null) return; if (sdk.PlayerHolds(id) || sdk.CompanionHolds(id)) { Destroy(this); return; }
            var to = sdk.NearHand(i, n); float far = Vector3.Distance(transform.position, to); if (far > 0.5f) go = true; else if (far < 0.03f) go = false;
            if (go) transform.position = Vector3.Lerp(transform.position, to, Mathf.Min(1, Time.deltaTime * 4f)); float wait = Time.time - at;
            if (!asked && wait > 14f && !sdk.IsListening) { asked = true; if (i == 0) sdk.Answer(sdk.NameOf(id) + "还在你面前。" + (sdk.HandsActive ? Guide.Take(true) : "")); }
        }
    }

    /// Lets a thing without a Rigidbody fall from the hand to the surface below it, or fly when it was thrown.
    public class LinchangFall : MonoBehaviour
    {
        Vector3 speed; Action<Vector3> landed; float since;
        public void Begin(Vector3 velocity, Action<Vector3> onLanded) { speed = velocity; landed = onLanded; since = Time.time; }
        Bounds Body() { Bounds? b = null; foreach (var c in GetComponentsInChildren<Collider>()) if (b == null) b = c.bounds; else { var x = b.Value; x.Encapsulate(c.bounds); b = x; } return b ?? new Bounds(transform.position, Vector3.one * 0.1f); }
        void Update()
        {
            float dt = Mathf.Min(Time.deltaTime, 0.05f); speed += Physics.gravity * dt; var step = speed * dt; var body = Body(); float below = body.extents.y;
            foreach (var h in Physics.RaycastAll(body.center, step.normalized, step.magnitude + below, ~0, QueryTriggerInteraction.Ignore))
            {
                if (h.collider.transform.IsChildOf(transform)) continue;
                if (h.normal.y < 0.5f) { speed = new Vector3(-speed.x, speed.y, -speed.z) * 0.2f; step = Vector3.zero; continue; }      // a wall: fall down along it
                Land(new Vector3(body.center.x, h.point.y, body.center.z), transform.position.y - body.min.y); return;
            }
            transform.position += step; if (Time.time - since > 6f) Land(transform.position, 0f);
        }
        void Land(Vector3 at, float foot)
        {
            // Stand it on the side that is nearest to being down.
            var up = Vector3.up; float best = -1f; foreach (var a in new[] { transform.right, transform.up, transform.forward }) foreach (var s in new[] { a, -a }) if (s.y > best) { best = s.y; up = s; }
            transform.rotation = Quaternion.FromToRotation(up, Vector3.up) * transform.rotation; Physics.SyncTransforms();
            var body = Body(); transform.position += Vector3.up * (at.y - body.min.y); landed?.Invoke(at); Destroy(this);
        }
    }

    /// Turns a picture card toward the player.
    public class LinchangCard : MonoBehaviour { void LateUpdate() { var c = Camera.main; if (!c) return; var d = Vector3.ProjectOnPlane(transform.position - c.transform.position, Vector3.up); if (d.sqrMagnitude > 1e-4f) transform.rotation = Quaternion.LookRotation(d); } }

    /// Marks a game object the game lets the player point at.
    public class LinchangTarget : MonoBehaviour { public string id; public string displayName; }

    /// Marks the invisible collider of a real room surface.
    public class LinchangSurface : MonoBehaviour { public string id; }

    /// Reads the mesh format the service sends: "LCM1", vertex count, index count, positions, normals, uvs, indices, PNG length, PNG.
    public static class LinchangMesh
    {
        public static Mesh Load(byte[] data, out Texture2D texture)
        {
            texture = null;
            using (var r = new System.IO.BinaryReader(new System.IO.MemoryStream(data)))
            {
                if (Encoding.ASCII.GetString(r.ReadBytes(4)) != "LCM1") throw new Exception("not an LCM1 mesh");
                int nv = r.ReadInt32(), ni = r.ReadInt32();
                if (nv <= 0 || nv > 400000 || ni <= 0 || ni > 2400000) throw new Exception("mesh too large");
                var pos = new Vector3[nv]; var nor = new Vector3[nv]; var uv = new Vector2[nv]; var idx = new int[ni];
                for (int i = 0; i < nv; i++) pos[i] = new Vector3(r.ReadSingle(), r.ReadSingle(), r.ReadSingle());
                for (int i = 0; i < nv; i++) nor[i] = new Vector3(r.ReadSingle(), r.ReadSingle(), r.ReadSingle());
                for (int i = 0; i < nv; i++) uv[i] = new Vector2(r.ReadSingle(), r.ReadSingle());
                for (int i = 0; i < ni; i++) idx[i] = r.ReadInt32();
                var mesh = new Mesh { indexFormat = nv > 65000 ? UnityEngine.Rendering.IndexFormat.UInt32 : UnityEngine.Rendering.IndexFormat.UInt16 };
                mesh.vertices = pos; mesh.normals = nor; mesh.uv = uv; mesh.triangles = idx; mesh.RecalculateBounds();
                int png = r.ReadInt32();
                if (png > 0) { texture = new Texture2D(2, 2); texture.LoadImage(r.ReadBytes(png)); }
                return mesh;
            }
        }
    }
}
