// Reads hands without a controller. The C# twin of sim/hands.js, where the gestures and thresholds are explained.
// This file does not use UnityEngine, so it is tested outside Unity: mr_plugin/hands_test/run.py runs one set of
// hand motions through this reader and through the JavaScript one and compares what each reports.
using System;
using System.Collections.Generic;

namespace Linchang
{
    public struct P3
    {
        public float x, y, z; public P3(float x, float y, float z) { this.x = x; this.y = y; this.z = z; }
        public static float Dist(P3 a, P3 b) { float dx = a.x - b.x, dy = a.y - b.y, dz = a.z - b.z; return (float)Math.Sqrt(dx * dx + dy * dy + dz * dz); }
        public static P3 Mid(P3 a, P3 b) { return new P3((a.x + b.x) / 2f, (a.y + b.y) / 2f, (a.z + b.z) / 2f); }
    }

    /// The 15 joints the reader uses, in this order.
    public enum Joint { Wrist, ThumbBase, ThumbTip, IndexBase, IndexMid, IndexTip, MiddleBase, MiddleMid, MiddleTip, RingBase, RingMid, RingTip, LittleBase, LittleMid, LittleTip, Count }

    /// What the player did. type: talk_start, talk_end, talk_cancel, tap, grab, carry, use, shake, swing, squeeze, drop (name: thrown, put, left or lost), pick, pass (the other hand takes the thing over), pose. side: left, right or both.
    public struct HandEvent { public string type, side, id, name; public P3 point; }

    public class HandReader
    {
        public const float PinchOn = 0.28f, PinchOff = 0.45f, PinchReach = 0.5f, Hold = 0.25f, PoseHold = 0.25f, Lost = 0.4f, AfterPinch = 0.3f, ClapTime = 0.25f, Settle = 0.06f, GripOn = 0.92f, GripClose = 0.2f, GripOpen = 0.22f, Opened = 0.98f, ArmOut = 0.35f, Loose = 0.8f, Patience = 0.3f, Still = 4f, Throwing = 8f, Follow = 0.3f, Swinging = 9f, KeepLost = 5f, Pull = 0.25f, Rearm = 0.2f, Zig = 0.35f, ShakeTime = 1.1f, WideOpen = 0.95f, Closing = 0.1f, KeepClosing = 0.6f, KeepReach = 0.2f;
        class Side { public string how = "", reach = ""; public double reachAt = -99, graspFirst = -1; public float wide, tight = 9f; public string name; public bool on, armed; public double since, ended = -99, poseSince, seen = -99, first = -1; public string mode = "", id = "", pose = "", told = ""; public P3 at; public float low, high, speed, top, unit; public double fastAt = -99, openAt = -1, talkFirst = -1, talkAt; public bool talk; public readonly List<KeyValuePair<double, P3>> trail = new List<KeyValuePair<double, P3>>(); public readonly float[] far = new float[3], gone = new float[3]; public readonly int[] way = new int[3]; public readonly List<KeyValuePair<double, int>> turns = new List<KeyValuePair<double, int>>(); }
        /// May a thing that has lain on the open, still hand for so many seconds be put down here? (id, seconds)
        public Func<string, double, bool> Places = (id, seconds) => true;
        /// A pinch means talking. Off when the player is heard without it.
        public bool Talks = true;
        readonly Side left = new Side { name = "left" }, right = new Side { name = "right" };
        double apartAt = -99, gapAt = -99; bool clapped, closing; float gap = 99f;
        readonly List<HandEvent> events = new List<HandEvent>();

        /// "left" or "right" while that hand is held in a pinch to talk, else "".
        public string Talking => left.mode == "talk" || left.talk ? "left" : right.mode == "talk" || right.talk ? "right" : "";

        Side Of(string side) { return side == "left" ? left : right; }
        /// The thing this hand holds, or "".
        public string Holds(string side) { var h = Of(side); return h.mode == "grab" ? h.id : ""; }
        /// True while this hand holds something with all its fingers, false for a two-finger pinch.
        public bool Grasping(string side) { return Of(side).how == "grasp"; }
        /// The thing this hand would take if it closed now, or "". Use it to highlight the thing.
        public string Reach(string side) { return Of(side).reach; }

        /// How open the hand is: the four fingertips' mean distance from the palm. About 1.4 flat, 1.0 relaxed, 0.8 around a cup, 0.4 a fist.
        public static float Grip(P3[] j) { var p = Palm(j); return (P3.Dist(j[5], p) + P3.Dist(j[8], p) + P3.Dist(j[11], p) + P3.Dist(j[14], p)) / 4f / Math.Max(Size(j), 1e-6f); }
        /// The same without the index finger, which may pull a trigger while the other three hold on.
        public static float Hold3(P3[] j) { var p = Palm(j); return (P3.Dist(j[8], p) + P3.Dist(j[11], p) + P3.Dist(j[14], p)) / 3f / Math.Max(Size(j), 1e-6f); }
        /// The middle of the space the hand closes around: halfway between the palm and the fingertips.
        public static P3 GripPoint(P3[] j)
        {
            var p = Palm(j); return new P3((p.x + (j[5].x + j[8].x + j[11].x + j[14].x) / 4f) / 2f, (p.y + (j[5].y + j[8].y + j[11].y + j[14].y) / 4f) / 2f, (p.z + (j[5].z + j[8].z + j[11].z + j[14].z) / 4f) / 2f);
        }

        static float Size(P3[] j) { return Math.Max(P3.Dist(j[0], j[6]), 1.45f * P3.Dist(j[3], j[12])); }
        public static P3 PinchPoint(P3[] j) { return P3.Mid(j[2], j[5]); }
        static P3 Palm(P3[] j) { return P3.Mid(j[0], j[6]); }
        static float Stretch(P3[] j, int b) { return P3.Dist(j[b + 2], j[0]) / Math.Max(P3.Dist(j[b + 1], j[0]), 1e-6f); }

        public static string Pose(P3[] j)
        {
            float s = Size(j); if (!(s > 1e-5f)) return "";
            var o = new bool[4]; var c = new bool[4];
            for (int i = 0; i < 4; i++) { float v = Stretch(j, 3 + 3 * i); o[i] = v > 1.1f; c[i] = v < 1.0f; }
            float away = P3.Dist(j[2], j[3]) / s, length = P3.Dist(j[2], j[1]), up = length > 1e-6f ? (j[2].y - j[1].y) / length : 0f;
            if (c[0] && c[1] && c[2] && c[3]) return away > 0.55f && up > 0.7f ? "thumbs_up" : away > 0.55f && up < -0.7f ? "thumbs_down" : Grip(j) < 0.72f && (away < 0.75f || Math.Abs(up) < 0.4f) ? "fist" : "";
            if (o[0] && o[1] && c[2] && c[3]) return P3.Dist(j[5], j[8]) / s > 0.3f ? "victory" : "";
            if (o[0] && o[1] && o[2] && o[3]) return away > 0.55f ? "palm" : "";
            if (o[0] && c[1] && c[2] && c[3]) return "point";
            return "";
        }

        public static bool Pinching(P3[] j, bool was)
        {
            float s = Size(j); if (!(s > 1e-5f)) return false;
            // In a fist the two tips are also close, but the index tip is then folded back to its own knuckle.
            return P3.Dist(j[2], j[5]) / s < (was ? PinchOff : PinchOn) && P3.Dist(j[5], j[3]) / s > (was ? PinchReach * 0.7f : PinchReach) && Stretch(j, 3) > (was ? 0.7f : 0.8f);
        }

        void Add(string type, string side, string id = "", string name = "", P3 point = default) { events.Add(new HandEvent { type = type, side = side, id = id, name = name, point = point }); }

        /// Call every frame with the joints of each tracked hand, or null. near returns the id of a prop within reach of a point, or "".
        /// The returned list is reused by the next call.
        public List<HandEvent> Update(double now, P3[] leftJoints, P3[] rightJoints, Func<P3, bool, string> near)
        {
            events.Clear();
            for (int k = 0; k < 2; k++)
            {
                var h = k == 0 ? left : right; var j = k == 0 ? leftJoints : rightJoints;
                if (j == null)
                {
                    if (h.talk && now - h.seen > Lost) { h.talk = false; Add("talk_end", h.name, "", "", h.at); }
                    if (h.on && now - h.seen > (h.mode == "grab" ? KeepLost : Lost)) Release(h, now, true);
                    if (now - h.seen > Lost) { h.pose = ""; h.told = ""; }
                    continue;
                }
                h.seen = now;
                // Taking hold with the whole hand. The hand has to be open when it reaches the thing and then close, so a fist
                // that passes through a thing, or a hand that rests beside it, takes nothing.
                float g = Grip(j); var at = GripPoint(j);
                if (h.on && h.how == "grasp")
                {
                    // The index finger may stretch and pull back like a trigger while the other three hold on.
                    float three = Hold3(j), index = P3.Dist(j[5], Palm(j)) / Math.Max(Size(j), 1e-6f) - three; h.tight = Math.Min(h.tight, three); h.at = at;
                    // With the index finger stretched out for the trigger the other fingers loosen as well. That is no opening hand yet.
                    // Who takes a thing with a tight fist soon holds it more loosely. That is no opening hand: it has to be open, not only wider than before.
                    bool wide = three > Math.Max(h.tight + GripOpen, Opened);
                    if (h.mode == "grab") Holding(h, j, now, !(wide && !(index > ArmOut && three < Loose)), three, index);
                    else if (wide) Release(h, now, false);
                }
                else if (!h.on)
                {
                    // A closing hand sinks a little, and what it covers from afar would change under it. What it was at when it began to close is what it takes.
                    bool closing = h.reach != "" && h.wide - g > Closing; string id = (near != null ? near(at, true) : "") ?? ""; if (closing && id != h.reach) id = "";
                    if (id != "") { if (id != h.reach) { h.reach = id; h.wide = g; } h.reachAt = now; h.wide = Math.Max(h.wide, g); } else if (now - h.reachAt > (closing ? KeepClosing : KeepReach)) h.reach = "";
                    if (h.reach != "" && g < GripOn && h.wide - g > GripClose) { if (h.graspFirst < 0) h.graspFirst = now; } else h.graspFirst = -1;
                    if (h.graspFirst >= 0 && now - h.graspFirst >= Settle - 1e-9) { h.at = at; h.tight = Hold3(j); Take(h, h.reach, "grasp", now); }
                }
                bool pinch = !(h.how == "grasp" && h.on) && Pinching(j, h.on);
                // A closing fist looks like a pinch for an instant, so a pinch counts only after it has lasted two frames or so.
                if (!pinch) h.first = -1; else if (h.first < 0) h.first = now;
                if (pinch && !h.on && now - h.first < Settle - 1e-9) pinch = false;
                if (pinch) h.at = PinchPoint(j);
                if (pinch && !h.on)
                {
                    string id = (near != null ? near(h.at, false) : "") ?? "";
                    if (id != "") Take(h, id, "pinch", h.first);
                    else { h.on = true; h.how = "pinch"; h.since = h.first; h.id = ""; if (Talks && Talking == "") { h.mode = "talk"; Add("talk_start", h.name, "", "", h.at); } else h.mode = ""; }
                }
                else if (h.on && h.how == "pinch" && h.mode == "grab" && now - h.since >= Hold) Holding(h, j, now, pinch, 0, 0);
                else if (!pinch && h.on && h.how == "pinch") Release(h, now, false);
                string p = h.on || now - h.ended < AfterPinch ? "" : Pose(j);
                if (p != h.pose) { h.pose = p; h.poseSince = now; }
                if (now - h.poseSince >= PoseHold - 1e-9 && h.told != h.pose) { h.told = h.pose; if (h.pose != "" && h.pose != "point") Add("pose", h.name, "", h.pose); }
            }
            Clap(now, leftJoints, rightJoints);
            return events;
        }

        // A thing is in the hand. closed: the hand holds on to it. three and index as in Update, 0 for a pinch.
        void Holding(Side h, P3[] j, double now, bool closed, float three, float index)
        {
            float big = Math.Max(Size(j), 1e-6f); h.unit = h.unit > 0 ? h.unit + (big - h.unit) * 0.1f : big; float s = h.unit; var p = Palm(j); var point = h.at;
            if (h.trail.Count > 0) { var q = h.trail[h.trail.Count - 1].Value; h.gone[0] += (p.x - q.x) / s; h.gone[1] += (p.y - q.y) / s; h.gone[2] += (p.z - q.z) / s; }
            h.trail.Add(new KeyValuePair<double, P3>(now, p)); while (h.trail.Count > 2 && now - h.trail[0].Key > 0.11) h.trail.RemoveAt(0);
            double dt = now - h.trail[0].Key; if (dt > 0.02) h.speed = (float)(P3.Dist(p, h.trail[0].Value) / dt / s);
            if (h.how == "grasp")
            {
                bool pin = Talks && three > WideOpen && Pinching(j, h.talk); if (!pin) h.talkFirst = -1; else if (h.talkFirst < 0) h.talkFirst = now;
                if (pin && !h.talk && Talking == "" && now - h.talkFirst >= Settle * 2 - 1e-9) { h.talk = true; Add("talk_start", h.name, "", "", PinchPoint(j)); h.talkAt = h.talkFirst; }
                else if (!pin && h.talk) { h.talk = false; Add(now - h.talkAt >= Hold ? "talk_end" : "talk_cancel", h.name, "", "", PinchPoint(j)); }
                if (pin) { h.openAt = -1; Add("carry", h.name, h.id, "", point); return; }
            }
            // A throw is quick while the hand is still closed, and the fingers open in the middle of it. Somebody who opens the hand first and then takes it away has let go.
            if (closed && h.openAt < 0 && h.speed > Throwing) h.fastAt = now;
            if (closed) { if (h.openAt >= 0 && now - h.openAt >= Settle - 1e-9) Add("squeeze", h.name, h.id, "", point); h.openAt = -1; }
            else
            {
                if (h.openAt < 0) h.openAt = now;
                if (now - h.fastAt < Follow) { Release(h, now, false, "thrown"); return; }
                if (now - h.openAt >= Settle && h.speed > Throwing) { Release(h, now, false, "left"); return; }
                if (now - h.openAt >= Patience - 1e-9 && h.speed < Still && Places(h.id, now - h.openAt)) { Release(h, now, false, "put"); return; }
            }
            Add("carry", h.name, h.id, "", point);
            // The trigger: the index finger comes out, then goes back by a quarter of a hand. It has to come out again before the next time.
            if (now - h.since < 0.3) { h.low = h.high = index; h.armed = index > ArmOut; }
            else if (h.armed) { h.high = Math.Max(h.high, index); if (h.high - index > Pull) { h.armed = false; h.low = index; if (closed) Add("use", h.name, h.id, "", point); } }
            else { h.low = Math.Min(h.low, index); if (index - h.low > Rearm) { h.armed = true; h.high = index; } }
            if (!closed) { h.top = 0; return; }
            // Shaken: three turns to and fro along one direction within a second. Swung: a quick movement that comes to an end.
            for (int a = 0; a < 3; a++)
            {
                float v = h.gone[a]; if (h.way[a] == 0) { h.way[a] = 1; h.far[a] = v; } if ((v - h.far[a]) * h.way[a] > 0) h.far[a] = v;
                else if ((h.far[a] - v) * h.way[a] > Zig) { h.way[a] = -h.way[a]; h.far[a] = v; h.turns.Add(new KeyValuePair<double, int>(now, a)); h.turns.RemoveAll(t => now - t.Key >= ShakeTime); int same = 0; foreach (var t in h.turns) if (t.Value == a) same++; if (same >= 3) { h.turns.Clear(); Add("shake", h.name, h.id, "", point); } }
            }
            if (h.speed > Swinging) h.top = Math.Max(h.top, h.speed); else if (h.top > 0 && h.speed < h.top * 0.45f) { h.top = 0; Add("swing", h.name, h.id, "", point); }
        }

        void Take(Side h, string id, string how, double since)
        {
            var other = h == left ? right : left; bool passed = other.mode == "grab" && other.id == id;
            if (passed) other.mode = "";                            // the thing changes hands; the first hand opens without dropping it
            h.on = true; h.how = how; h.since = since; h.id = id; h.mode = "grab"; h.graspFirst = -1; h.armed = h.talk = false; h.low = h.high = h.speed = h.top = h.unit = 0; h.openAt = h.talkFirst = -1; h.fastAt = -99; h.trail.Clear(); h.turns.Clear(); for (int a = 0; a < 3; a++) { h.way[a] = 0; h.gone[a] = h.far[a] = 0; } Add(passed ? "pass" : "grab", h.name, id, "", h.at);
        }

        // how: thrown, put, left when the open hand is drawn away from it, or lost when the hand has not been seen for long.
        void Release(Side h, double now, bool lost, string how = "put")
        {
            bool held = now - h.since >= Hold || h.how == "grasp";   // only a quick pinch picks a prop up
            if (h.mode == "talk") Add(held || lost ? "talk_end" : "talk_cancel", h.name, "", "", h.at);
            if (h.mode == "talk" && !held && !lost) Add("tap", h.name, "", "", h.at);
            if (h.mode == "grab") Add(held || lost ? "drop" : "pick", h.name, h.id, !held && !lost ? "" : lost ? "lost" : how, h.at);
            h.on = false; h.mode = ""; h.how = ""; h.id = ""; h.ended = now; h.reach = ""; h.graspFirst = -1; h.talk = false; h.openAt = -1;
        }

        // A clap: the palms come together quickly. Headsets often lose one hand at that moment, so losing a hand while the
        // palms are closing in counts as well.
        void Clap(double now, P3[] l, P3[] r)
        {
            if (left.mode == "grab" || right.mode == "grab") { apartAt = -99; gap = 99f; return; }      // one hand reaching for what the other holds is no clap
            if (l != null && r != null)
            {
                float g = P3.Dist(Palm(l), Palm(r)) / Math.Max((Size(l) + Size(r)) / 2f, 1e-6f); closing = g < gap;
                if (g > 2.2f) apartAt = now; if (g > 1.6f) clapped = false;
                if (g < 1.15f && now - apartAt < ClapTime && !clapped) { clapped = true; Add("pose", "both", "", "clap"); }
                gap = g; gapAt = now;
            }
            else if (!clapped && closing && gap < 1.8f && now - gapAt < 0.12 && now - apartAt < ClapTime) { clapped = true; Add("pose", "both", "", "clap"); }
        }
    }
}
