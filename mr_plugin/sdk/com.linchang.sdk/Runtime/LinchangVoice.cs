// Lets the character and the companion be heard in the headset. The service speaks each line (service/voice.py) and this plays it from where the speaker stands.
// The C# side of sim/voice.js: a new line of the character takes the place of its last one, the companion waits its turn, nobody talks while the player does.
using System;
using System.Collections;
using System.Collections.Generic;
using UnityEngine;

namespace Linchang
{
    public class LinchangVoice : MonoBehaviour
    {
        [Serializable] class Ask { public string text = "", name = "", look = "", temper = ""; }
        class Line { public bool character; public float at; public AudioClip clip; public bool ready; }
        [Tooltip("Turn off to keep the lines as text only.")] public bool on = true; [Range(0, 1)] public float volume = 1f;
        LinchangSDK sdk; AudioSource source; readonly List<Line> queue = new List<Line>(); Line now;

        internal void Begin(LinchangSDK owner)
        {
            sdk = owner; var g = new GameObject("linchang_voice"); g.transform.SetParent(transform, false); source = g.AddComponent<AudioSource>(); source.spatialBlend = 1f; source.minDistance = 1.2f; source.maxDistance = 12f; source.playOnAwake = false;
            sdk.StorySaid += (who, line, beat) => Say(line, who, sdk.SpeakerLook, true, sdk.SpeakerTemper);
        }
        /// Read a line aloud. name and look pick the voice of a character; an empty name is the companion.
        public void Say(string text, string name = "", string look = "", bool character = false, string temper = "")
        {
            if (!on || sdk == null || sdk.IsListening || string.IsNullOrEmpty(text)) return;
            if (character) { queue.RemoveAll(q => q.character); if (now != null && now.character) { source.Stop(); now = null; } }
            var l = new Line { character = character, at = Time.unscaledTime }; queue.Add(l); while (queue.Count > 3) queue.RemoveAt(0); StartCoroutine(Load(l, new Ask { text = text, name = name ?? "", look = look ?? "", temper = temper ?? "" }));
        }
        public bool Speaking => now != null || source && source.isPlaying;
        public void Hush() { queue.Clear(); now = null; if (source) source.Stop(); }
        IEnumerator Load(Line l, Ask a) { yield return sdk.Bytes("/v1/voice", JsonUtility.ToJson(a), 15, b => l.clip = Clip(b)); l.ready = true; }
        void Update()
        {
            if (sdk == null || !source) return; if (!on || sdk.IsListening) { if (now != null || queue.Count > 0) Hush(); return; } source.volume = volume;
            if (now != null && !source.isPlaying) { if (now.clip) Destroy(now.clip); now = null; }
            if (now == null && queue.Count > 0 && queue[0].ready) { var l = queue[0]; queue.RemoveAt(0); if (l.clip && Time.unscaledTime - l.at < 12f) { now = l; source.clip = l.clip; Place(); source.Play(); } }      // a line that comes too late no longer fits
            if (now != null) Place();
        }
        void Place() { source.transform.position = now.character ? sdk.CharacterMouth : sdk.CompanionMouth; }

        // A WAV file with 16 bit samples. macOS puts a filler chunk before the samples, so the chunks are walked through.
        static AudioClip Clip(byte[] b)
        {
            if (b == null || b.Length < 44 || b[0] != 'R' || b[8] != 'W') return null; int rate = 22050, channels = 1, at = 12;
            while (at + 8 <= b.Length)
            {
                string id = System.Text.Encoding.ASCII.GetString(b, at, 4); int size = BitConverter.ToInt32(b, at + 4); at += 8; if (size < 0 || at + size > b.Length) size = b.Length - at;
                if (id == "fmt ") { channels = Mathf.Max(1, (int)BitConverter.ToInt16(b, at + 2)); rate = BitConverter.ToInt32(b, at + 4); }
                else if (id == "data") { int n = size / 2; if (n < channels) return null; var f = new float[n]; for (int i = 0; i < n; i++) f[i] = BitConverter.ToInt16(b, at + 2 * i) / 32768f; var c = AudioClip.Create("line", n / channels, channels, rate, false); c.SetData(f, 0); return c; }
                at += size + (size & 1);
            }
            return null;
        }
    }
}
