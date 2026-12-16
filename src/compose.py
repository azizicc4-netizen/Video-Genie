"""Parts -> notes -> MIDI stems. Writes work/events.json used by the audio and the video.

The rules (decided with the owner; see CLAUDE.md):
- 60 BPM, 1 beat = 1 s. Silence 0-4 s, scan line left -> right 4-56 s, last chord rings to 60 s.
  The owner may choose another tempo (40-120 BPM): the line still takes 4-56 s, only the beat gets
  shorter or longer (chords every 2 beats, strokes every half beat, heartbeat every beat).
- chords:    every 2 beats, the 3 most common notes of the strip (each >= 4%).
- pad2:      every 2 beats, up to 2 notes (each >= 15%), only if the area is really there.
- strokes:   every half beat, the most common note in the strip; octave up if high in the painting.
- focal:     its most common note, held while the line crosses it, + an accent an octave up.
- heartbeat: dark figure (no colour, so no note) -> lub-dub every beat.
- hits:      dark figures -> two tom hits per figure.
Notes are never moved into a key; only the octave rule above changes them.
"""
import json
import os
from collections import Counter

import mido
import numpy as np
from scipy import ndimage

from colornote import name
from instruments import drum_keys
import intro

T0, T1, END = 4.0, 56.0, 60.0          # scan start, scan end, video end (s)
BPM = 60                               # default: 1 beat = 1 second
BPM_MIN, BPM_MAX = 40, 120


def bpm_of(proj):
    try:
        return int(min(max(round(float(proj.data.get('bpm') or BPM)), BPM_MIN), BPM_MAX))
    except (TypeError, ValueError):
        return BPM
HIGH = 1500 / 2176                     # strokes above this height (fraction from top) go an octave up
SCANS = ('line', 'radar')              # left -> right (approved), or 360° clockwise from 12 o'clock


def scan_of(proj):
    s = proj.data.get('scan')
    return s if s in SCANS else 'line'


def angle_map(H, W):
    """0..1 per pixel: the radar line's turn from 12 o'clock, clockwise, around the picture's centre."""
    yy, xx = np.mgrid[0:H, 0:W]
    a = np.arctan2(xx - (W - 1) / 2, -(yy - (H - 1) / 2))       # 0 = up, clockwise positive
    return ((a / (2 * np.pi)) % 1.0).astype(np.float32)


def compose(proj):
    global T0
    T0 = intro.music_start(proj, 4.0)    # 4 s, or 8 s after the opening that explains the idea
    H, W = proj.shape
    NOTE, SAT = proj.NOTE, proj.SAT
    k = proj.area_scale
    yy = np.arange(H)[:, None]
    bpm = bpm_of(proj)
    b = 60.0 / bpm                         # one beat in seconds (1.0 at 60 BPM)

    def x_of_t(t):
        return (t - T0) / (T1 - T0) * W

    def t_of_x(x):
        return T0 + x / W * (T1 - T0)

    radar = scan_of(proj) == 'radar'
    if radar:
        POS = angle_map(H, W) * W          # where the radar line is, on the same 0..W scale as x

        def window(mask, t, dt):           # the slice of the circle the line sweeps between t and t+dt
            x0, x1 = x_of_t(t), x_of_t(t + dt)
            return mask & (POS >= x0) & (POS < x1), 0, W

        def positions(m):
            return POS[m]

        def profile(m):
            return np.bincount(POS[m].astype(np.int64), minlength=W)[:W]
    else:
        def window(mask, t, dt):
            x0, x1 = int(x_of_t(t)), int(x_of_t(t + dt))
            return mask[:, x0:x1], x0, x1

        def positions(m):
            return np.where(m.any(axis=0))[0]

        def profile(m):
            return m.sum(0)

    tracks = proj.tracks()
    part_info = {}
    for tr in tracks:
        tr['events'] = []

    def add(tr, part, t, dur, note, vel, x=None):
        tr['events'].append(dict(t=round(float(t), 3), dur=round(float(dur), 3), note=int(note),
                                 vel=int(np.clip(vel, 1, 127)), x=None if x is None else float(x), p=part))

    for tr in tracks:
        for i in tr['parts']:
            m = proj.mask(i)
            role = proj.parts[i]['role']
            info = part_info[i] = dict(role=role, track=tr['file'])
            cols = positions(m)
            if cols.size:
                info['on'], info['off'] = float(t_of_x(cols.min())), float(t_of_x(cols.max()))
            if role == 'chords':
                t = T0
                while t < T1 - 1e-6:
                    sub, x0, x1 = window(m, t, 2 * b)
                    notes = NOTE[:, x0:x1][sub]
                    if notes.size:
                        cnt = Counter(notes.tolist())
                        tot = notes.size
                        chord = [n for n, c in cnt.most_common(6) if c / tot >= 0.04][:3]
                        sat = SAT[:, x0:x1][sub].mean()
                        last = t + 2 * b >= T1 - 1e-6
                        dur = (END - 0.5 - t) if last else 2 * b
                        for n in sorted(chord):
                            add(tr, i, t, dur, n, 45 + sat * 55, (x0 + x1) / 2)
                    t += 2 * b
            elif role == 'pad2':
                t = T0
                while t < T1 - 1e-6:
                    sub, x0, x1 = window(m, t, 2 * b)
                    notes = NOTE[:, x0:x1][sub]
                    if notes.size > 1500 * k * b:
                        cnt = Counter(notes.tolist())
                        for n, c in cnt.most_common(2):
                            if c / notes.size >= 0.15:
                                add(tr, i, t, 2 * b, n, 40 + min(notes.size / (12000 * k * b), 1) * 50,
                                    (x0 + x1) / 2)
                    t += 2 * b
            elif role == 'strokes':
                t = T0
                while t < T1 - 1e-6:
                    sub, x0, x1 = window(m, t, 0.5 * b)
                    notes = NOTE[:, x0:x1][sub]
                    if notes.size > 250 * k * b:
                        n = Counter(notes.tolist()).most_common(1)[0][0]
                        ys = np.broadcast_to(yy, sub.shape)[sub].mean()
                        if ys < HIGH * H:          # higher in the painting = octave up
                            n += 12
                        add(tr, i, t, 0.45 * b, n, 55 + min(notes.size / (3000 * k * b), 1) * 50,
                            (x0 + x1) / 2)
                    t += 0.5 * b
            elif role == 'focal':
                if not cols.size:
                    continue
                f_on, f_off = info['on'], info['off']
                fnote = Counter(NOTE[m].tolist()).most_common(1)[0][0]
                add(tr, i, f_on, f_off - f_on + 2.0, fnote, 70, float(cols.mean()))
                acc = proj.parts[i].get('accent')
                if radar:
                    ax = float(POS[min(max(int(acc[1]), 0), H - 1), min(max(int(acc[0]), 0), W - 1)]
                               if acc else cols.mean())
                else:
                    ax = float(acc[0]) if acc else float(np.where(m)[1].mean())
                add(tr, i, t_of_x(ax), 3.0, fnote + 12, 100, ax)   # same note, an octave up
                info['note'] = int(fnote)
            elif role == 'heartbeat':
                if not cols.size:
                    continue
                b_on, b_off = info['on'], info['off']
                bt = np.ceil(b_on / (b / 2)) * (b / 2)
                info['beat0'] = float(bt)
                lub, dub = drum_keys(tr['instrument'], role)
                while bt < b_off:                  # lub-dub once per beat
                    add(tr, i, bt, 0.2, lub, 105, None)
                    add(tr, i, bt + 0.28 * b, 0.2, dub, 75, None)
                    bt += b
            elif role == 'white':                  # white/grey: no colour, so a soft hit, louder with more white
                key, _ = drum_keys(tr['instrument'], role)
                t = T0
                while t < T1 - 1e-6:
                    sub, x0, x1 = window(m, t, 0.5 * b)
                    n = int(sub.sum())
                    if n > 250 * k * b:
                        add(tr, i, t, 0.2, key, 30 + min(n / (40000 * k * b), 1) * 70, (x0 + x1) / 2)
                    t += 0.5 * b
            elif role == 'hits':
                beat = b
                h1, h2 = drum_keys(tr['instrument'], role)
                for a, b in figures(profile(m), k):
                    tc = t_of_x((a + b) / 2)
                    add(tr, i, tc, 0.6, h1, 100, (a + b) / 2)
                    add(tr, i, tc + 0.5 * beat, 0.6, h2, 80, (a + b) / 2)

    ch = 0
    for tr in tracks:
        if tr['rhythm']:
            tr['channel'] = 9
        else:
            tr['channel'] = ch
            ch += 1
            if ch == 9:
                ch = 10
    return dict(tracks=tracks, parts={str(i): v for i, v in part_info.items()},
                T0=T0, T1=T1, END=END, W=W, H=H, bpm=bpm, scan='radar' if radar else 'line',
                intro=intro.plan(proj) if intro.enabled(proj) else None)


def figures(cols, k):
    """Ranges of separate dark figures along the scan (small gaps joined, tiny specks ignored).
    cols = how many pixels of the part are at each position of the line."""
    on = ndimage.binary_closing(cols > 0, structure=np.ones(5))
    lab, n = ndimage.label(on)
    out = []
    for j in range(1, n + 1):
        xs = np.where(lab == j)[0]
        if cols[xs].sum() >= 800 * k:
            out.append((int(xs.min()), int(xs.max())))
    return out


def write_midi(tr, path, bpm=BPM, end=None):
    ch = tr['channel']
    msgs_cc = []
    tps = bpm / 60 * 480                   # ticks per second
    mf = mido.MidiFile(ticks_per_beat=480)
    trk = mido.MidiTrack(); mf.tracks.append(trk)
    trk.append(mido.MetaMessage('set_tempo', tempo=mido.bpm2tempo(bpm), time=0))
    trk.append(mido.MetaMessage('track_name', name=tr['file'], time=0))
    if ch != 9:
        trk.append(mido.Message('program_change', channel=ch, program=tr['program'], time=0))
    for tt, ctl, val in tr.get('cc', []):          # CC11 swells ('whole painting' mode)
        msgs_cc.append((int(round(tt * tps)), mido.Message('control_change', channel=ch, control=ctl, value=val)))
    vol = tr.get('volume', 100)
    if vol != 100:                         # the part's volume slider (MIDI volume, 100 = normal)
        trk.append(mido.Message('control_change', channel=ch, control=7,
                                value=int(min(max(round(vol), 0), 127)), time=0))
    msgs = []
    for e in tr['events']:
        on = int(round(e['t'] * tps)); off = int(round((e['t'] + e['dur']) * tps))
        msgs.append((on, 1, mido.Message('note_on', channel=ch, note=e['note'], velocity=e['vel'])))
        msgs.append((off, 0, mido.Message('note_off', channel=ch, note=e['note'], velocity=0)))
    msgs += [(tick, -1, m) for tick, m in msgs_cc]
    msgs.sort(key=lambda m: (m[0], m[1]))
    now = 0
    for tick, _, m in msgs:
        m.time = tick - now; now = tick; trk.append(m)
    trk.append(mido.MetaMessage('end_of_track', time=max(0, int((end or END) * tps) - now)))
    mf.save(path)


def run(proj, log=print):
    score = compose(proj)
    mdir = os.path.join(proj.out, 'midi')
    os.makedirs(mdir, exist_ok=True)
    for f in os.listdir(mdir):                     # remove stems of parts that no longer exist
        if f.endswith('.mid'):
            os.remove(os.path.join(mdir, f))
    for tr in score['tracks']:
        write_midi(tr, os.path.join(mdir, tr['file'] + '.mid'), score['bpm'])
    if score.get('intro'):
        write_midi(intro.track(score), os.path.join(mdir, '0_intro_piano.mid'), score['bpm'])
    with open(proj.work('events.json'), 'w') as f:
        json.dump(score, f, default=float)
    for tr in score['tracks']:
        used = Counter(name(e['note']) for e in tr['events']) if not tr['rhythm'] else {}
        log(f"{tr['name']} ({tr['instrument']}): {len(tr['events'])} notes "
            f"{dict(used.most_common(8)) if used else ''}")
    return score
