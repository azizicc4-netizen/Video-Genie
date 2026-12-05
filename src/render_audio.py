import json, os, subprocess
import config
import numpy as np
import tinysoundfont
from scipy.io import wavfile
from compose import PROGRAMS, FILES

SR = 44100
D = json.load(open(config.work('events.json')))
END = D['END']
GAIN = {'sky': 1.0, 'water': 0.8, 'rail': 0.9, 'face': 1.1, 'drums': 0.9}
PAN = {'sky': 0.0, 'water': 0.15, 'rail': -0.25, 'face': 0.0, 'drums': 0.0}


def render(part):
    ch, prog = PROGRAMS[part]
    s = tinysoundfont.Synth(samplerate=SR)
    sf = s.sfload(config.SOUNDFONT)
    s.program_select(ch, sf, 128 if ch == 9 else 0, 0 if ch == 9 else prog, is_drums=(ch == 9))
    ev = []
    for e in D['events'][part]:
        ev.append((e['t'], 1, e['note'], e['vel']))
        ev.append((e['t'] + e['dur'], 0, e['note'], 0))
    ev.sort(key=lambda x: (x[0], x[1]))
    total = int(END * SR)
    out = np.zeros((total, 2), np.float32)
    pos = 0
    for t, kind, note, vel in ev + [(END, -1, 0, 0)]:
        tgt = min(int(t * SR), total)
        if tgt > pos:
            buf = np.frombuffer(s.generate(tgt - pos), np.float32).reshape(-1, 2)
            out[pos:tgt] = buf
            pos = tgt
        if kind == 1:
            s.noteon(ch, note, vel)
        elif kind == 0:
            s.noteoff(ch, note)
    p = PAN[part]
    out[:, 0] *= np.sqrt((1 - p) / 2) * np.sqrt(2)
    out[:, 1] *= np.sqrt((1 + p) / 2) * np.sqrt(2)
    return out * GAIN[part]


if __name__ == '__main__':
    import os
    os.makedirs(os.path.join(config.OUT, 'stems'), exist_ok=True)
    mix = np.zeros((int(END * SR), 2), np.float32)
    for p in D['events']:
        a = render(p)
        mix += a
        peak = np.abs(a).max()
        wavfile.write(os.path.join(config.OUT, 'stems', f'{FILES[p]}.wav'), SR, (a / max(peak, 1e-6) * 0.9).astype(np.float32))
        print(p, 'peak', round(float(peak), 3))
    mix /= np.abs(mix).max() / 0.9
    # quiet ending: fade the last 2.5 s
    n = int(2.5 * SR)
    mix[-n:] *= np.linspace(1, 0, n)[:, None] ** 1.5
    wavfile.write(config.work('dry_mix.wav'), SR, mix)
    # light reverb + YouTube loudness (-14 LUFS, true peak -1.5 dB)
    subprocess.run([config.FFMPEG, '-loglevel', 'error', '-y', '-i', config.work('dry_mix.wav'), '-af',
                    'aecho=0.8:0.85:120|260|430|700:0.32|0.24|0.17|0.11,highpass=f=35,'
                    'loudnorm=I=-14:TP=-1.5:LRA=11', '-ar', '44100', '-c:a', 'pcm_s16le',
                    config.work('mix.wav')], check=True)
