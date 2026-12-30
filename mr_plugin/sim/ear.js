// Hears when somebody starts and stops speaking, so that nobody has to pinch or press anything to talk. Input: the loudness of short pieces of sound. The C# twin
// is Runtime/LinchangEar.cs; ear_test/run.py runs one set of sounds through both. Only loudness is looked at here; what is said is found out by the service.
export const EAR = { least: 0.012, over: 3.5, back: 0.55, echo: 3, start: 0.1, startOver: 0.22, stop: 0.7, short: 0.35, long: 12 };
export class Ear {
  constructor() { this.noise = 0.004; this.loud = 0; this.quiet = 0; this.length = 0; this.speaking = false; }
  // level: root mean square, 0 to 1. seconds: how long the piece is. echo: the game itself is talking, so more is needed. Returns start, stop, drop (too short to be speech) or ''.
  hear(level, seconds, echo = false) {
    const on = Math.max(EAR.least, this.noise * EAR.over) * (echo ? EAR.echo : 1);
    if (!this.speaking) {
      this.noise += (level - this.noise) * Math.min(1, seconds * (level < this.noise ? 6 : 0.25)); this.loud = level > on ? this.loud + seconds : Math.max(0, this.loud - seconds * 0.5);
      if (this.loud < (echo ? EAR.startOver : EAR.start)) return ''; this.speaking = true; this.length = this.loud; this.quiet = 0; this.level = on; this.loud = 0; return 'start';
    }
    this.length += seconds; this.quiet = level < Math.min(on, this.level) * EAR.back ? this.quiet + seconds : 0; if (this.quiet < EAR.stop && this.length < EAR.long) return '';
    this.speaking = false; const said = this.length - this.quiet; return said < EAR.short ? 'drop' : 'stop';
  }
}
