// Hears when somebody starts and stops speaking, so that nobody has to pinch or press anything to talk. The C# twin of sim/ear.js, where it is explained.
// This file does not use UnityEngine, so mr_plugin/ear_test/run.py can test it outside Unity.
using System;

namespace Linchang
{
    public class Ear
    {
        const double Least = 0.012, Over = 3.5, Back = 0.55, Echo = 3, StartAfter = 0.1, StartOver = 0.22, StopAfter = 0.7, Short = 0.35, Long = 12;
        double noise = 0.004, loud, quiet, length, level; public bool Speaking { get; private set; }
        /// value: root mean square, 0 to 1. seconds: how long the piece is. echo: the game itself is talking. Returns start, stop, drop or "".
        public string Hear(double value, double seconds, bool echo)
        {
            double on = Math.Max(Least, noise * Over) * (echo ? Echo : 1);
            if (!Speaking)
            {
                noise += (value - noise) * Math.Min(1, seconds * (value < noise ? 6 : 0.25)); loud = value > on ? loud + seconds : Math.Max(0, loud - seconds * 0.5);
                if (loud < (echo ? StartOver : StartAfter)) return ""; Speaking = true; length = loud; quiet = 0; level = on; loud = 0; return "start";
            }
            length += seconds; quiet = value < Math.Min(on, level) * Back ? quiet + seconds : 0; if (quiet < StopAfter && length < Long) return "";
            Speaking = false; return length - quiet < Short ? "drop" : "stop";
        }
    }
}
