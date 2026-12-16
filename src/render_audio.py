"""MIDI events -> one WAV stem per track + the preview mix (light reverb, -14 LUFS, TP -1.5 dB)."""
import os
import subprocess

import numpy as np
from scipy.io import wavfile

import config
from instruments import ROLES

SR = 44100


def render_track(tr, end):
    try:
        import tinysoundfont
    except ImportError:
        raise RuntimeError('The sound player is missing. Open a command window in the app folder and run: '
                           '.venv\\Scripts\\python -m pip install --no-deps tinysoundfont')
    ch = tr['channel']
    s = tinysoundfont.Synth(samplerate=SR)
    sf = s.sfload(tr.get('sf') or config.SOUNDFONT)
    s.program_select(ch, sf, 128 if ch == 9 else 0, 0 if ch == 9 else tr['program'], is_drums=(ch == 9))
    ev = []
    for e in tr['events']:
        ev.append((e['t'], 1, e['note'], e['vel']))
        ev.append((e['t'] + e['dur'], 0, e['note'], 0))
    for t, ctl, val in tr.get('cc', []):          # e.g. CC11 swells ('whole painting' mode)
        ev.append((t, 2, ctl, val))
    ev.sort(key=lambda x: (x[0], x[1]))
    total = int(end * SR)
    out = np.zeros((total, 2), np.float32)
    pos = 0
    for t, kind, note, vel in ev + [(end, -1, 0, 0)]:
        tgt = min(int(t * SR), total)
        if tgt > pos:
            buf = np.frombuffer(s.generate(tgt - pos), np.float32).reshape(-1, 2)
            out[pos:tgt] = buf
            pos = tgt
        if kind == 1:
            s.noteon(ch, note, vel)
        elif kind == 0:
            s.noteoff(ch, note)
        elif kind == 2:
            s.control_change(ch, note, vel)
    role = ROLES.get(tr['role'], {})
    p = tr.get('pan', role.get('pan', 0.0))
    out[:, 0] *= np.sqrt((1 - p) / 2) * np.sqrt(2)
    out[:, 1] *= np.sqrt((1 + p) / 2) * np.sqrt(2)
    return out * tr.get('gain', role.get('gain', 1.0)) * tr.get('volume', 100) / 100


def sample(instrument, notes, role='chords', volume=100, sf=None, program=None, drum=None, rolled=False):
    """A few seconds of one instrument, to hear it: the part's notes one by one, then together."""
    from instruments import PROGRAM, drum_keys
    program = PROGRAM.get(instrument) if program is None else program
    drums = drum is not None or program is None or ROLES.get(role, {}).get('rhythm', False)
    if drum is not None:                         # one drum key, a few soft hits
        ev = [(0.1 + i, 0.4, drum, 70) for i in range(3)]
        end = 3.4
    elif rolled:                                 # white = every note: a gentle rolled chord, twice
        notes = [int(n) for n in notes if 0 < int(n) < 128][:12] or [72, 76, 79]
        ev = [(0.1 + r * 2.0 + 0.07 * i, 1.9, n, 60) for r in range(2) for i, n in enumerate(notes)]
        end = 4.6
    elif drums:
        a, b = drum_keys(instrument, role)
        if role == 'hits':
            ev = [(0.1, 0.6, a, 100), (0.6, 0.6, b, 80), (1.6, 0.6, a, 100), (2.1, 0.6, b, 80)]
        else:
            ev = [(0.1 + i, 0.2, a, 105) for i in range(3)] + [(0.38 + i, 0.2, b, 75) for i in range(3)]
        end = 3.2
    else:
        notes = [int(n) for n in notes if 0 < int(n) < 128][:3] or [60, 64, 67]
        ev = [(0.1 + 0.55 * i, 0.5, n, 90) for i, n in enumerate(notes)]
        t = 0.1 + 0.55 * len(notes) + 0.15
        ev += [(t, 1.8, n, 85) for n in notes]
        end = t + 2.6
    tr = dict(channel=9 if drums else 0, program=program or 0, role=role, volume=100, sf=sf,
              events=[dict(t=a, dur=d, note=n, vel=v) for a, d, n, v in ev])
    a = render_track(tr, end)
    a = a / max(np.abs(a).max(), 1e-6) * 0.6 * volume / 100     # same loudness, then the slider
    n = int(0.4 * SR)
    a[-n:] *= np.linspace(1, 0, n)[:, None]
    import io
    buf = io.BytesIO()
    wavfile.write(buf, SR, (np.clip(a, -1, 1) * 32767).astype(np.int16))
    return buf.getvalue()


def run(proj, score, log=print):
    end = score['END']
    sdir = os.path.join(proj.out, 'stems')
    os.makedirs(sdir, exist_ok=True)
    for f in os.listdir(sdir):
        if f.endswith('.wav'):
            os.remove(os.path.join(sdir, f))
    mix = np.zeros((int(end * SR), 2), np.float32)
    levels = {}
    for tr in score['tracks']:
        a = render_track(dict(tr, volume=100), end)     # the stem itself: volume 100
        mix += a * tr.get('volume', 100) / 100
        peak = np.abs(a).max()
        levels[tr['file']] = float(peak)
        wavfile.write(os.path.join(sdir, tr['file'] + '.wav'), SR,
                      (a / max(peak, 1e-6) * 0.9).astype(np.float32))
        log(f"stem {tr['file']}.wav")
    if score.get('intro'):                               # the opening's piano notes (0-8 s)
        import intro
        a = render_track(intro.track(score), end)
        g = intro_gain(mix, a)
        peak = float(np.abs(a).max())
        levels['0_intro_piano'] = peak * g
        wavfile.write(os.path.join(sdir, '0_intro_piano.wav'), SR, (a / max(peak, 1e-6) * 0.9).astype(np.float32))
        mix += a * g
        log('stem 0_intro_piano.wav')
    import json
    with open(proj.work('levels.json'), 'w') as f:      # for the live mixer on the page
        json.dump(levels, f)
    return finish_mix(proj, mix)


def intro_gain(mix, a):
    """The opening's piano about as loud as the music after it (RMS of 10-50 s), a little under it."""
    m = mix[int(10 * SR):int(50 * SR)]
    rm = float(np.sqrt((m ** 2).mean())) if m.size else 0.0
    on = a[np.abs(a).max(1) > 1e-4]
    ra = float(np.sqrt((on ** 2).mean())) if on.size else 0.0
    if rm <= 0 or ra <= 0:
        return 1.0
    return 0.8 * rm / ra


def fade_end(proj):
    """'Whole painting' mode is silent from 59.5 s; the scan modes fade over the last 2.5 s."""
    return 59.5 if proj.data.get('mode') == 'whole' else None


def finish_mix(proj, mix):
    """Normalise, fade out, light reverb, YouTube loudness -> preview_mix.wav."""
    mix = mix / (max(np.abs(mix).max(), 1e-6) / 0.9)
    fe = fade_end(proj)
    if fe:                                       # fade 57.5-59.5 s, then silence
        a, b = int((fe - 2.0) * SR), int(fe * SR)
        mix[a:b] *= np.linspace(1, 0, b - a)[:, None] ** 1.5
        mix[b:] = 0
    else:                                        # quiet ending: fade the last 2.5 s
        n = int(2.5 * SR)
        mix[-n:] *= np.linspace(1, 0, n)[:, None] ** 1.5
    wavfile.write(proj.work('dry_mix.wav'), SR, mix)
    # light reverb + YouTube loudness (-14 LUFS, true peak -1.5 dB)
    out = os.path.join(proj.out, 'preview_mix.wav')
    subprocess.run([config.FFMPEG, '-loglevel', 'error', '-y', '-i', proj.work('dry_mix.wav'), '-af',
                    'aecho=0.8:0.85:120|260|430|700:0.32|0.24|0.17|0.11,highpass=f=35,'
                    'loudnorm=I=-14:TP=-1.5:LRA=11', '-ar', '44100', '-c:a', 'pcm_s16le', out],
                   check=True, **no_window())
    return out


def stems_for(proj, tracks):
    """The stems made by the last preview that still match the parts: {file: level}. None if out of date."""
    import json
    try:
        with open(proj.work('levels.json')) as f:
            levels = json.load(f)
    except (OSError, ValueError):
        return None
    sdir = os.path.join(proj.out, 'stems')
    if not tracks or any(t['file'] not in levels or not os.path.exists(os.path.join(sdir, t['file'] + '.wav'))
                         for t in tracks):
        return None
    return levels


def remix(proj, tracks):
    """Only the volumes changed: mix the saved stems again (a few seconds, no new notes)."""
    levels = stems_for(proj, tracks)
    if levels is None:
        raise FileNotFoundError('Make the preview again first (the parts changed).')
    mix = None
    for t in tracks:
        _, a = wavfile.read(os.path.join(proj.out, 'stems', t['file'] + '.wav'))
        a = a.astype(np.float32) / 0.9 * levels[t['file']] * t.get('volume', 100) / 100
        mix = a if mix is None else mix + a
    ip = os.path.join(proj.out, 'stems', '0_intro_piano.wav')
    if proj.data.get('intro') and '0_intro_piano' in levels and os.path.exists(ip):
        _, a = wavfile.read(ip)                         # the opening: not on the mixer, same level as before
        mix = mix + a.astype(np.float32) / 0.9 * levels['0_intro_piano']
    return finish_mix(proj, mix)


def no_window():
    """Keep Windows from flashing a console window for each ffmpeg call."""
    if os.name == 'nt':
        return dict(creationflags=0x08000000)       # CREATE_NO_WINDOW
    return {}
