type MoodType = "dramatic" | "suspenseful" | "epic" | "mysterious" | "dark";

interface MusicConfig {
  baseFreq: number;
  chordFreqs: number[];
  lfoRate: number;
  filterFreq: number;
  filterQ: number;
  gainLevel: number;
  padType: OscillatorType;
  subType: OscillatorType;
  tempo: number;
}

const MOOD_CONFIGS: Record<MoodType, MusicConfig> = {
  dramatic: {
    baseFreq: 65,
    chordFreqs: [130.81, 164.81, 196, 261.63],
    lfoRate: 0.15,
    filterFreq: 800,
    filterQ: 2,
    gainLevel: 0.12,
    padType: "sawtooth",
    subType: "sine",
    tempo: 0.5,
  },
  suspenseful: {
    baseFreq: 55,
    chordFreqs: [110, 138.59, 164.81, 220],
    lfoRate: 0.08,
    filterFreq: 600,
    filterQ: 4,
    gainLevel: 0.1,
    padType: "triangle",
    subType: "sine",
    tempo: 0.3,
  },
  epic: {
    baseFreq: 82.41,
    chordFreqs: [164.81, 207.65, 246.94, 329.63],
    lfoRate: 0.2,
    filterFreq: 1200,
    filterQ: 1.5,
    gainLevel: 0.14,
    padType: "sawtooth",
    subType: "triangle",
    tempo: 0.7,
  },
  mysterious: {
    baseFreq: 73.42,
    chordFreqs: [146.83, 174.61, 220, 293.66],
    lfoRate: 0.05,
    filterFreq: 500,
    filterQ: 6,
    gainLevel: 0.08,
    padType: "sine",
    subType: "triangle",
    tempo: 0.2,
  },
  dark: {
    baseFreq: 41.2,
    chordFreqs: [82.41, 103.83, 123.47, 164.81],
    lfoRate: 0.1,
    filterFreq: 400,
    filterQ: 3,
    gainLevel: 0.11,
    padType: "sawtooth",
    subType: "sine",
    tempo: 0.4,
  },
};

export class AmbientMusicPlayer {
  private audioCtx: AudioContext | null = null;
  private masterGain: GainNode | null = null;
  private nodes: (OscillatorNode | GainNode | BiquadFilterNode)[] = [];
  private isPlaying = false;
  private currentMood: string | null = null;

  start(mood: string, volume = 0.15) {
    if (!(mood in MOOD_CONFIGS)) return;
    if (this.isPlaying && this.currentMood === mood) return;
    this.stop();

    this.audioCtx = new AudioContext();
    const ctx = this.audioCtx;
    this.currentMood = mood;
    const config = MOOD_CONFIGS[mood as MoodType];

    this.masterGain = ctx.createGain();
    this.masterGain.gain.setValueAtTime(0, ctx.currentTime);
    this.masterGain.gain.linearRampToValueAtTime(volume * config.gainLevel, ctx.currentTime + 2);
    this.masterGain.connect(ctx.destination);

    const filter = ctx.createBiquadFilter();
    filter.type = "lowpass";
    filter.frequency.setValueAtTime(config.filterFreq, ctx.currentTime);
    filter.Q.setValueAtTime(config.filterQ, ctx.currentTime);
    filter.connect(this.masterGain);
    this.nodes.push(filter);

    const lfo = ctx.createOscillator();
    lfo.type = "sine";
    lfo.frequency.setValueAtTime(config.lfoRate, ctx.currentTime);
    const lfoGain = ctx.createGain();
    lfoGain.gain.setValueAtTime(config.filterFreq * 0.3, ctx.currentTime);
    lfo.connect(lfoGain);
    lfoGain.connect(filter.frequency);
    lfo.start();
    this.nodes.push(lfo, lfoGain);

    const sub = ctx.createOscillator();
    sub.type = config.subType;
    sub.frequency.setValueAtTime(config.baseFreq, ctx.currentTime);
    const subGain = ctx.createGain();
    subGain.gain.setValueAtTime(0.6, ctx.currentTime);
    sub.connect(subGain);
    subGain.connect(filter);
    sub.start();
    this.nodes.push(sub, subGain);

    config.chordFreqs.forEach((freq, i) => {
      const osc = ctx.createOscillator();
      osc.type = config.padType;
      osc.frequency.setValueAtTime(freq, ctx.currentTime);

      const detune = ctx.createOscillator();
      detune.type = "sine";
      detune.frequency.setValueAtTime(0.1 + i * 0.05, ctx.currentTime);
      const detuneGain = ctx.createGain();
      detuneGain.gain.setValueAtTime(3, ctx.currentTime);
      detune.connect(detuneGain);
      detuneGain.connect(osc.detune);
      detune.start();

      const oscGain = ctx.createGain();
      oscGain.gain.setValueAtTime(0.15 / config.chordFreqs.length, ctx.currentTime);
      osc.connect(oscGain);
      oscGain.connect(filter);
      osc.start();

      this.nodes.push(osc, oscGain, detune, detuneGain);
    });

    this.isPlaying = true;
  }

  stop() {
    if (this.masterGain && this.audioCtx) {
      this.masterGain.gain.linearRampToValueAtTime(0, this.audioCtx.currentTime + 0.5);
    }

    setTimeout(() => {
      this.nodes.forEach(node => {
        try {
          if (node instanceof OscillatorNode) node.stop();
          node.disconnect();
        } catch {}
      });
      this.nodes = [];

      if (this.audioCtx) {
        this.audioCtx.close().catch(() => {});
        this.audioCtx = null;
      }
      this.masterGain = null;
      this.isPlaying = false;
      this.currentMood = null;
    }, 600);
  }

  setVolume(volume: number) {
    if (this.masterGain && this.audioCtx && this.currentMood) {
      const config = MOOD_CONFIGS[this.currentMood as MoodType];
      if (config) {
        this.masterGain.gain.linearRampToValueAtTime(
          volume * config.gainLevel,
          this.audioCtx.currentTime + 0.1
        );
      }
    }
  }

  getIsPlaying() {
    return this.isPlaying;
  }

  getDestination(): MediaStreamAudioDestinationNode | null {
    if (!this.audioCtx) return null;
    const dest = this.audioCtx.createMediaStreamDestination();
    if (this.masterGain) {
      this.masterGain.connect(dest);
    }
    return dest;
  }
}

export const ambientPlayer = new AmbientMusicPlayer();
