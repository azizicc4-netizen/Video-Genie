import json
from collections import Counter
import numpy as np
import mido
import config
from regions import IMG, H, W, MASKS, yy, xx, SAT
from colornote import midi, name

T0, T1, END = 4.0, 56.0, 60.0          # scan start, scan end, video end (s)
BPM = 60                               # 1 beat = 1 second

NOTE = midi(IMG.reshape(-1, 3)).reshape(H, W)


def t_of_x(x):
    return T0 + x / W * (T1 - T0)


def x_of_t(t):
    return (t - T0) / (T1 - T0) * W


def window(mask, t, dt):
    x0, x1 = int(x_of_t(t)), int(x_of_t(t + dt))
    sub = mask[:, x0:x1]
    return sub, x0, x1


events = {k: [] for k in ['sky', 'water', 'rail', 'face', 'drums']}


def add(part, t, dur, note, vel, x=None):
    events[part].append(dict(t=round(t, 3), dur=round(dur, 3), note=int(note),
                             vel=int(np.clip(vel, 1, 127)), x=x))


# 1. Sky -> strings: every 2 s, the three most common sky notes form the chord.
skyish = MASKS['sky'] | MASKS['border']
t = T0
while t < T1 - 1e-6:
    sub, x0, x1 = window(skyish, t, 2.0)
    notes = NOTE[:, x0:x1][sub]
    if notes.size:
        cnt = Counter(notes.tolist())
        tot = notes.size
        chord = [n for n, c in cnt.most_common(6) if c / tot >= 0.04][:3]
        sat = SAT[:, x0:x1][sub].mean()
        last = t + 2.0 >= T1 - 1e-6
        dur = (END - 0.5 - t) if last else 2.0
        for n in sorted(chord):
            add('sky', t, dur, n, 45 + sat * 55, (x0 + x1) / 2)
    t += 2.0

# 2. Water -> choir: every 2 s, the two most common blue notes, if water is there.
t = T0
while t < T1 - 1e-6:
    sub, x0, x1 = window(MASKS['water'], t, 2.0)
    notes = NOTE[:, x0:x1][sub]
    if notes.size > 1500:
        cnt = Counter(notes.tolist())
        for n, c in cnt.most_common(2):
            if c / notes.size >= 0.15:
                add('water', t, 2.0, n, 40 + min(notes.size / 12000, 1) * 50,
                    (x0 + x1) / 2)
    t += 2.0

# 3. Railing and bridge strokes -> pizzicato: every half beat.
t = T0
while t < T1 - 1e-6:
    sub, x0, x1 = window(MASKS['rail'], t, 0.5)
    notes = NOTE[:, x0:x1][sub]
    if notes.size > 250:
        n = Counter(notes.tolist()).most_common(1)[0][0]
        ys = yy[:, x0:x1][sub].mean()
        if ys < 1500:                      # higher in the painting = octave up
            n += 12
        add('rail', t, 0.45, n, 55 + min(notes.size / 3000, 1) * 50, (x0 + x1) / 2)
    t += 0.5

# 4. The face -> voices: the face colour, held while the line crosses it.
fx = np.where(MASKS['face'].any(axis=0))[0]
f_on, f_off = t_of_x(fx.min()), t_of_x(fx.max())
fnote = Counter(NOTE[MASKS['face']].tolist()).most_common(1)[0][0]
add('face', f_on, f_off - f_on + 2.0, fnote, 70, float(fx.mean()))
mouth_t = t_of_x(890)                  # the open mouth: same note, an octave up
add('face', mouth_t, 3.0, fnote + 12, 100, 890.0)

# 5. Black has no colour, so no note: the dark figures become drums.
bx = np.where(MASKS['body'].any(axis=0))[0]
b_on, b_off = t_of_x(bx.min()), t_of_x(bx.max())
bt = np.ceil(b_on * 2) / 2
while bt < b_off:                      # heartbeat: lub-dub once per beat
    add('drums', bt, 0.2, 36, 105, None)
    add('drums', bt + 0.28, 0.2, 35, 75, None)
    bt += 1.0
for (a, b) in [(5, 78), (85, 175)]:    # the two people at the far left
    tc = t_of_x((a + b) / 2)
    add('drums', tc, 0.6, 41, 100, (a + b) / 2)
    add('drums', tc + 0.5, 0.6, 43, 80, (a + b) / 2)

PROGRAMS = {'sky': (0, 48), 'water': (1, 52), 'rail': (2, 45), 'face': (3, 53),
            'drums': (9, 0)}
FILES = {'sky': '1_sky_strings', 'water': '2_water_choir', 'rail': '3_railing_pizzicato',
         'face': '4_face_voices', 'drums': '5_figures_heartbeat_drums'}


def write_midi(part, path):
    ch, prog = PROGRAMS[part]
    mf = mido.MidiFile(ticks_per_beat=480)
    tr = mido.MidiTrack(); mf.tracks.append(tr)
    tr.append(mido.MetaMessage('set_tempo', tempo=mido.bpm2tempo(BPM), time=0))
    tr.append(mido.MetaMessage('track_name', name=FILES[part], time=0))
    if ch != 9:
        tr.append(mido.Message('program_change', channel=ch, program=prog, time=0))
    msgs = []
    for e in events[part]:
        on = int(round(e['t'] * 480)); off = int(round((e['t'] + e['dur']) * 480))
        msgs.append((on, 1, mido.Message('note_on', channel=ch, note=e['note'], velocity=e['vel'])))
        msgs.append((off, 0, mido.Message('note_off', channel=ch, note=e['note'], velocity=0)))
    msgs.sort(key=lambda m: (m[0], m[1]))
    now = 0
    for tick, _, m in msgs:
        m.time = tick - now; now = tick; tr.append(m)
    tr.append(mido.MetaMessage('end_of_track', time=int(END * 480) - now if int(END * 480) > now else 0))
    mf.save(path)


if __name__ == '__main__':
    import os
    os.makedirs(os.path.join(config.OUT, 'midi'), exist_ok=True)
    for p in events:
        write_midi(p, os.path.join(config.OUT, 'midi', f'{FILES[p]}.mid'))
    json.dump(dict(events=events, T0=T0, T1=T1, END=END, W=W, H=H,
                   face_on=f_on, face_off=f_off, body_on=b_on, body_off=b_off),
              open(config.work('events.json'), 'w'))
    for p, ev in events.items():
        used = Counter(name(e['note']) for e in ev)
        print(p, len(ev), 'notes:', dict(used.most_common(8)))
    print('face', round(f_on, 1), round(f_off, 1), name(fnote), '| body', round(b_on, 1), round(b_off, 1))
