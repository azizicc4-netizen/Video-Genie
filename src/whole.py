"""'Whole painting' mode: the whole painting plays at once (no scan line).

The owner's rules (Dec 2026), in short:
- Coloured pixels (S > 0.2, V > 0.18; lower S for soft, faded paintings) are split by hue into 4-5 groups;
  every colourless pixel is one more group (white if its mean brightness >= 0.5, else black).
- Each group's notes = its 3 most common formula notes (colornote.py, never changed).
- Instrument from warm/cool, vivid/muted, light/dark (TABLE); volume from saturation and brightness;
  rhythm from brushstroke texture (busiest = 8th notes ... calmest = whole notes).
- Harmony filter: the colours choose a major key; main notes snap to its main chord (at most a whole tone),
  the darkest colour is the bass (root or 5th). Every moved note is listed in the report.
- White = every note (all the colour groups' two main notes, rolled, every 4 s); black = no light
  (silence in piano mode, a soft low drum in ensemble mode).
- 60 BPM, music 2-58 s, fade to silence by 59.5 s; quiet start, peak at about 40 s; swells on a 16 s cycle
  (CC11) so close notes take turns.
"""
import os
import random
from collections import Counter

import numpy as np
from PIL import Image
from scipy import ndimage

from colornote import NAMES, midi as formula_midi, name
from project import hsv, slug

T0, T1, END, FADE_END = 2.0, 58.0, 60.0, 59.5
BPM = 60
MAJOR = (0, 2, 4, 5, 7, 9, 11)
SOFT = {0: 0.2, 1: 0.15, 2: 0.12}          # saturation threshold: normal / soft / very soft painting
V_MIN = 0.18

TABLE = {   # (warm, vivid, light) -> 1st, 2nd, 3rd choice
    (True, True, True): ('piano', 'harp', 'celesta'),
    (True, True, False): ('cello', 'horn', 'bassoon'),
    (True, False, True): ('strings', 'horn', 'flute'),
    (True, False, False): ('horn', 'cello', 'double bass'),
    (False, True, True): ('celesta', 'glockenspiel', 'harp'),
    (False, True, False): ('harp', 'piano', 'vibraphone'),
    (False, False, True): ('choir', 'flute', 'strings'),
    (False, False, False): ('viola', 'clarinet', 'horn'),
}
GM = {'piano': 0, 'celesta': 8, 'glockenspiel': 9, 'vibraphone': 11, 'viola': 41, 'cello': 42,
      'double bass': 43, 'harp': 46, 'strings': 48, 'choir': 52, 'horn': 60, 'bassoon': 70,
      'clarinet': 71, 'flute': 73}
WHITE_INSTRUMENT = 'harp'                  # ensemble mode: the rolled "every note" chord
DRUM_KEY = 35                              # ensemble mode: black = a soft low drum
HUE_NAMES = [(15, 'Reds'), (40, 'Oranges'), (70, 'Yellows'), (165, 'Greens'), (195, 'Teals'),
             (255, 'Blues'), (290, 'Purples'), (345, 'Pinks'), (361, 'Reds')]


def settings(proj):
    w = proj.data.get('whole') or {}
    return dict(style='piano' if w.get('style') == 'piano' else 'ensemble',
                groups=w.get('groups') if w.get('groups') in (3, 4, 5, 6) else 'auto',
                soft=w.get('soft') if w.get('soft') in (0, 1, 2) else 0,
                names=w.get('names') or {}, volume=w.get('volume') or {}, instr=w.get('instr') or {},
                together=bool(w.get('together')))


def is_whole(proj):
    return proj.data.get('mode') == 'whole'


# ---------------------------------------------------------------- analysis
def _small(proj, side=1000):
    img = proj.img
    H, W = img.shape[:2]
    k = side / max(H, W)
    if k < 1:
        img = np.asarray(Image.fromarray(img).resize((round(W * k), round(H * k)), Image.LANCZOS))
    return img


def _cdist(a, b):
    d = np.abs(np.asarray(a, float) - b) % 360
    return np.minimum(d, 360 - d)


def _circ_mean(h, w=None):
    r = np.deg2rad(h)
    return float(np.rad2deg(np.arctan2(np.average(np.sin(r), weights=w), np.average(np.cos(r), weights=w))) % 360)


def hue_centres(hue, k):
    """Circular k-means on the hue histogram: k hue centres (degrees), sorted."""
    hist = np.bincount(np.clip(hue.astype(int), 0, 359), minlength=360).astype(float)
    sm = ndimage.gaussian_filter1d(hist, 6, mode='wrap')
    bins = np.arange(360) + 0.5
    c, s = [], sm.copy()
    for _ in range(k):                         # start at the k biggest peaks, at least 25° apart
        j = int(np.argmax(s))
        c.append(float(j))
        s[_cdist(bins, j) < 25] = 0
        if s.max() <= 0:
            break
    c = np.array(c)
    for _ in range(40):
        lab = np.argmin(np.stack([_cdist(bins, x) for x in c]), 0)
        new = np.array([_circ_mean(bins[lab == i], hist[lab == i]) if hist[lab == i].sum() > 0 else c[i]
                        for i in range(len(c))])
        if np.allclose(new, c, atol=0.05):
            break
        c = new
    return np.sort(c)


def assign(hue, coloured, centres):
    """Group of each pixel: index of the nearest hue centre; colourless pixels -> len(centres)."""
    lab = np.argmin(np.stack([_cdist(hue, x) for x in centres]), 0)
    return np.where(coloured, lab, len(centres)).astype(np.int16)


def _hue_name(h):
    for lim, n in HUE_NAMES:
        if h < lim:
            return n
    return 'Colours'


def analyse(proj):
    """Colour groups with their measures, notes, instrument, rhythm, after the harmony filter."""
    st = settings(proj)
    img = _small(proj)
    H, W = img.shape[:2]
    h, s, v = hsv(img)
    coloured = (s > SOFT[st['soft']]) & (v > V_MIN)
    hues = h[coloured]
    k = st['groups']
    if k == 'auto':                            # 5 groups, or 4 if the 5th would be tiny
        c = hue_centres(hues, 5)
        lab = assign(hues, np.ones_like(hues, bool), c)
        if len(c) < 5 or np.bincount(lab, minlength=len(c)).min() < 0.04 * max(hues.size, 1):
            c = hue_centres(hues, 4)
    else:
        c = hue_centres(hues, k) if hues.size else np.array([])
    if hues.size == 0:
        c = np.array([])
    labels = assign(h, coloured, c)
    notes = formula_midi(img.reshape(-1, 3)).reshape(H, W)
    lum = ndimage.gaussian_filter(img.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32), 1.0)
    tex = np.hypot(ndimage.sobel(lum, 0), ndimage.sobel(lum, 1)) / 255.0
    groups = []
    for i in range(len(c) + 1):
        m = labels == i
        n = int(m.sum())
        if n == 0:
            continue
        g = dict(id=i, colourless=i == len(c), area=n / (H * W),
                 S=float(s[m].mean()), V=float(v[m].mean()), T=float(tex[m].mean()),
                 rgb=[float(x) for x in img[m].reshape(-1, 3).mean(0)])
        if g['colourless']:
            g['kind'] = 'white' if g['V'] >= 0.5 else 'black'
            g['hue'] = None
            g['auto_name'] = 'Light & white' if g['kind'] == 'white' else 'Dark'
            g['formula'] = []
        else:
            g['kind'] = 'colour'
            g['hue'] = _circ_mean(h[m])
            g['auto_name'] = _hue_name(g['hue'])
            common = [int(x) for x, _ in Counter(notes[m].ravel().tolist()).most_common(8)]
            g['formula'] = common[:3]
            g['more'] = common[3:]           # spares, if the filter makes two of the 3 notes the same
        groups.append(g)
    # two groups with the same hue name: tell them apart by light/dark
    cnt = Counter(g['auto_name'] for g in groups)
    for g in groups:
        if cnt[g['auto_name']] > 1 and g['kind'] == 'colour':
            g['auto_name'] = ('Light ' if g['V'] >= 0.5 else 'Dark ') + g['auto_name'].lower()
    seen = Counter()
    for g in groups:                           # still the same name: number them
        seen[g['auto_name']] += 1
        if seen[g['auto_name']] > 1:
            g['auto_name'] += f" {seen[g['auto_name']]}"
    for g in groups:
        g['name'] = (st['names'].get(str(g['id'])) or g['auto_name']).strip()[:40]
    _instruments(groups, st['style'], st['instr'])
    _rhythm(groups, together=st['together'])
    key = _harmony(groups)
    _octaves(groups, formula=bool(proj.data.get('intro')))
    return dict(groups=groups, key=key, centres=[float(x) for x in c], style=st['style'],
                soft=st['soft'], shape=(H, W))


def _instruments(groups, style, own=None):
    taken = Counter()
    for g in sorted([g for g in groups if g['kind'] == 'colour'], key=lambda g: -g['area']):
        warm = g['hue'] < 65 or g['hue'] > 300
        cell = (warm, g['S'] >= 0.45, g['V'] >= 0.5)
        g['cell'] = ('warm' if cell[0] else 'cool', 'vivid' if cell[1] else 'muted', 'light' if cell[2] else 'dark')
        g['instrument'] = TABLE[cell][min(taken[cell], 2)]
        taken[cell] += 1
    for g in groups:
        if g['kind'] == 'white':
            g['instrument'] = WHITE_INSTRUMENT
        elif g['kind'] == 'black':
            g['instrument'] = 'drum'
        g['velocity'] = 30 + 97 * g['S'] * (0.5 + 0.5 * g['V'])
        if g['kind'] == 'white':
            g['velocity'] = 40
        elif g['kind'] == 'black':
            g['velocity'] = 45
        g['formula_instrument'] = g['instrument']
        if style == 'piano':
            g['instrument'] = 'piano'
        elif (own or {}).get(str(g['id'])) and g['kind'] != 'black':      # his own choice
            ins = own[str(g['id'])]
            if program_of(ins) is not None:
                g['instrument'] = ins
        elif g['kind'] == 'black' and (own or {}).get(str(g['id'])) in drum_names():
            g['instrument'] = own[str(g['id'])]


def program_of(ins):
    from instruments import PROGRAM
    return GM.get(ins, PROGRAM.get(ins))


def drum_names():
    from instruments import DRUMS
    return [n for n, k in DRUMS if k]


def drum_key(g):
    from instruments import DRUM_KEYS
    k = DRUM_KEYS.get(g['instrument'])
    return k[0] if k else DRUM_KEY


def _rhythm(groups, together=False):
    """Relative to the painting: busiest brushwork = 8th notes, next two = quarters, calmest = whole notes.
    together (owner, Dec 2026, "play all instruments at the same time"): every group plays on the same beat,
    a new note every 2 s, each note held until the next, so all instruments always sound together."""
    if together:
        for g in groups:
            g['step'] = 4.0 if g['kind'] == 'white' else 2.0
            g['held'] = True
            g['legato'] = g['kind'] == 'colour'
        return
    order = sorted(groups, key=lambda g: -g['T'])
    n = len(order)
    for r, g in enumerate(order):
        if r == 0:
            g['step'] = 0.5
        elif r == n - 1 and n >= 3:
            g['step'] = 4.0
        elif r <= 2:
            g['step'] = 1.0
        else:
            g['step'] = 2.0
    for g in groups:
        if g['kind'] == 'white':
            g['step'] = 4.0                    # the rolled "every note" chord, every 4 s
        g['held'] = g['step'] >= 2.0


def _harmony(groups):
    cols = [g for g in groups if g['kind'] == 'colour' and g['formula']]
    if not cols:
        return None
    hist = np.zeros(12)
    for g in cols:                             # pitch classes weighted by the area of their colour
        for j, nt in enumerate(g['formula']):
            hist[nt % 12] += g['area'] * (0.6, 0.25, 0.15)[j]
    score = np.array([sum(hist[(k + d) % 12] for d in MAJOR) for k in range(12)])
    big = max(cols, key=lambda g: g['area'])['formula'][0] % 12
    cand = [k for k in range(12) if score[k] >= 0.95 * score.max()]
    pref = [k for k in cand if (big - k) % 12 in (0, 4, 7)]
    key = max(pref or cand, key=lambda k: score[k])
    triad = [key, (key + 4) % 12, (key + 7) % 12]
    scale = [(key + d) % 12 for d in MAJOR]
    used = Counter()

    def snap(pc, pool, tie_used=True):
        best = None
        for q in pool:
            d = min((pc - q) % 12, (q - pc) % 12)
            k = (d, used[q] if tie_used else 0, pool.index(q))
            if best is None or k < best[0]:
                best = (k, q)
        return best[1]

    darkest = min(cols, key=lambda g: g['V'])
    for g in sorted(cols, key=lambda g: -g['area']):
        pcs = [nt % 12 for nt in g['formula']]
        if g is darkest:                        # the bass plays the root (or the 5th, if nearer)
            main = min((key, (key + 7) % 12), key=lambda q: min((pcs[0] - q) % 12, (q - pcs[0]) % 12))
        else:
            main = snap(pcs[0], triad)
        used[main] += 1
        out, moved = [main], [(NAMES[pcs[0]], NAMES[main])] if main != pcs[0] else []
        want = 2 if g['held'] else 3
        for pc in pcs[1:] + [nt % 12 for nt in g.get('more', [])]:
            if len(out) >= want:
                break
            q = snap(pc, triad, False) if g['held'] else snap(pc, scale, False)
            if q not in out:                    # two colours on the same note: use the next colour
                out.append(q)
                if q != pc:
                    moved.append((NAMES[pc], NAMES[q]))
        g['pcs'] = out
        g['moved'] = moved
        g['bass'] = g is darkest
    return dict(root=key, name=NAMES[key] + ' major', triad=[NAMES[x] for x in triad])


def _octaves(groups, formula=False):
    """Darkest colour lowest (octave 2), brightest highest (octave 5).
    With the opening that explains the idea (formula=True): each note stays in its formula note's own octave
    (the nearest one to it after the harmony filter's small move), so warm colours really sound low and
    blues high, as the opening says. Never below C2."""
    cols = sorted([g for g in groups if g['kind'] == 'colour' and g.get('pcs')], key=lambda g: g['V'])
    n = len(cols)
    for r, g in enumerate(cols):
        if formula and g.get('formula'):
            notes = []
            for i, pc in enumerate(g['pcs']):
                tgt = g['formula'][i] if i < len(g['formula']) else g['formula'][0]
                nt = pc + 12 * round((tgt - pc) / 12)
                while nt < 36:
                    nt += 12
                notes.append(nt)
            g['notes'] = notes
            g['octave'] = notes[0] // 12 - 1
            continue
        g['octave'] = int(round(2 + 3 * r / (n - 1))) if n > 1 else 4
        g['notes'] = [12 * (g['octave'] + 1) + pc for pc in g['pcs']]
    allpcs = []
    for g in cols:
        allpcs += g['pcs'][:2]
    for g in groups:
        if g['kind'] == 'white':
            g['octave'] = 5
            g['notes'] = sorted({12 * 6 + pc for pc in allpcs})
            g['pcs'] = [n % 12 for n in g['notes']]
        elif g['kind'] == 'black':
            g['octave'] = None
            g['notes'] = []


def piano_label(g):
    if g['kind'] == 'white':
        return 'every note'
    if g['kind'] == 'black':
        return 'silence'
    o = g['octave']
    return 'bass' if o <= 2 else 'left hand' if o == 3 else 'right hand' if o == 4 else 'high notes'


def label(g, style):
    """What the legend says after the arrow."""
    if g['kind'] == 'white':
        return 'every note'
    if g['kind'] == 'black':
        return 'silence' if style == 'piano' else ('soft drum' if g['instrument'] == 'drum' else g['instrument'])
    return piano_label(g) if style == 'piano' else g['instrument']


def dot_colour(g):
    if g['kind'] == 'black':
        return (200, 200, 200)
    c = np.array(g['rgb'])
    mx = c.max()
    if mx < 200:
        c = c * (200 / max(mx, 1))
    return tuple(int(round(x)) for x in np.clip(c, 0, 255))


# ---------------------------------------------------------------- music
def dyn(t):
    """Live feel: quiet start, build to a peak around 40 s, then release."""
    if t <= 40:
        return 0.6 + 0.4 * np.sin(np.pi / 2 * (t - T0) / (40 - T0)) ** 2
    return 1.0 - 0.3 * np.sin(np.pi / 2 * min(1, (t - 40) / (T1 - 40))) ** 2


def compose(proj):
    global T0
    import intro
    T0 = intro.music_start(proj, 2.0)    # 2 s, or 8 s after the opening that explains the idea
    a = analyse(proj)
    st = settings(proj)
    style = a['style']
    groups = a['groups']
    rng = random.Random(7)
    sounding = [g for g in groups if not (g['kind'] == 'black' and style == 'piano')]
    # swells take turns: neighbours in pitch peak half a cycle apart
    by_pitch = sorted(sounding, key=lambda g: (g['notes'][0] if g['notes'] else 0))
    n = max(len(by_pitch), 1)
    for i, g in enumerate(by_pitch):
        g['phase'] = (i / (2 * n)) + (0.5 if i % 2 else 0.0)
        g['pan'] = round(-0.35 + 0.7 * i / max(n - 1, 1), 3)
    amax = max(np.sqrt(g['area']) for g in sounding) if sounding else 1
    tracks = []
    for num, g in enumerate(sounding, 1):
        drums = g['kind'] == 'black'
        ins = g['instrument']
        prog = 0 if style == 'piano' else (program_of(ins) or 0)
        step = g['step']
        ev = []
        t = T0
        j = 0
        while t < T1 - 1e-6:
            d = dyn(t)
            if g['kind'] == 'white':
                vel = 40 * (0.8 + 0.2 * d)
                for q, nt in enumerate(g['notes']):
                    ev.append(dict(t=round(t + 0.07 * q, 3), dur=3.8, note=nt,
                                   vel=int(np.clip(round(vel + rng.uniform(-4, 4)), 1, 127)), x=None, p=g['id']))
            else:
                if drums:
                    nt = drum_key(g)
                elif g['held']:
                    nt = g['notes'][j % min(2, len(g['notes']))]
                else:
                    nt = g['notes'][j % len(g['notes'])]
                dur = max(step * 1.3, 0.6) if style == 'piano' else (0.4 if drums else step * 0.97)
                if g.get('legato'):                  # all together: held to the next note, no gap
                    dur = step + 0.05
                ev.append(dict(t=round(t, 3), dur=round(dur, 3), note=int(nt),
                               vel=int(np.clip(round(g['velocity'] * d + rng.uniform(-4, 4)), 1, 127)),
                               x=None, p=g['id']))
            t += step
            j += 1
        cc = []
        if not drums:
            for q in range(int((T1 + 4) / 0.25) + 1):
                tt = q * 0.25
                val = 127 * (0.55 + 0.45 * (0.5 + 0.5 * np.cos(2 * np.pi * (tt / 16 - g['phase']))))
                cc.append((tt, 11, int(round(val))))
        gain = np.sqrt(g['area']) / amax * (0.45 if drums else 1.0)
        vol = st['volume'].get(str(g['id']), 100)
        lbl = label(g, style)
        tracks.append(dict(
            file=f"{num}_{slug(g['name'])}_{slug(lbl if style == 'piano' else ins)}",
            name=g['name'], instrument=lbl, gm=ins, program=prog, channel=9 if drums else 0,
            role='whole', rhythm=drums or g['kind'] == 'white', events=ev, cc=cc,
            gain=float(gain), pan=g['pan'], color=list(dot_colour(g)), group=g['id'],
            kind=g['kind'], step=step, volume=vol, parts=[g['id']],
            notes=[name(x) for x in g['notes']]))
    return dict(mode='whole', style=style, key=a['key'], groups=groups, tracks=tracks,
                T0=T0, T1=T1, END=END, FADE_END=FADE_END, bpm=BPM, scan='none',
                centres=a['centres'], soft=a['soft'], parts={},
                intro=intro_moves(intro.plan(proj), groups, a['key']) if intro.enabled(proj) else None)


def intro_moves(plan, groups, key):
    """The opening shows each colour's formula note. If the harmony filter moved that note in its colour group,
    say so on screen ('moved to C#3 to fit A major'), so what the viewer is told matches what the music plays."""
    cols = [g for g in groups if g['kind'] == 'colour' and g.get('notes')]
    for k in ('warm', 'cool'):
        s = plan.get(k)
        if not s or not cols or not key:
            continue
        g = min(cols, key=lambda g: min(abs(g['hue'] - s['hue']), 360 - abs(g['hue'] - s['hue'])))
        to = dict(g.get('moved') or []).get(NAMES[s['note'] % 12])
        if to is None:
            continue
        pc = NAMES.index(to)
        cand = [n for n in g['notes'] if n % 12 == pc]
        n = min(cand, key=lambda n: abs(n - s['note'])) if cand else \
            min((s['note'] + d for d in (-2, -1, 1, 2) if (s['note'] + d) % 12 == pc), key=lambda n: abs(n - s['note']))
        s.update(plays=name(n), plays_note=int(n), key_name=key['name'], group=g['name'])
    return plan


# ---------------------------------------------------------------- pixel groups at any size
def label_image(rgb, score):
    """Group of each pixel of an image (e.g. the painting at video size), as in analyse()."""
    h, s, v = hsv(rgb)
    coloured = (s > SOFT[score.get('soft', 0)]) & (v > V_MIN)
    c = np.array(score['centres'])
    return assign(h, coloured, c) if c.size else np.full(h.shape, 0, np.int16)


# ---------------------------------------------------------------- files
def run(proj, log=print):
    """Notes and MIDI files for 'whole painting' mode; writes work/events.json like compose.run."""
    import json
    import config
    from compose import write_midi
    score = compose(proj)
    for tr in score['tracks']:
        tr['sf'] = config.SOUNDFONT_GS if os.path.exists(config.SOUNDFONT_GS) else config.SOUNDFONT
    mdir = os.path.join(proj.out, 'midi')
    os.makedirs(mdir, exist_ok=True)
    for f in os.listdir(mdir):
        if f.endswith('.mid'):
            os.remove(os.path.join(mdir, f))
    for tr in score['tracks']:
        write_midi(tr, os.path.join(mdir, tr['file'] + '.mid'), BPM, END)
    if score.get('intro'):
        import intro
        write_midi(intro.track(score), os.path.join(mdir, '0_intro_piano.mid'), BPM, END)
    with open(proj.work('events.json'), 'w') as f:
        json.dump(score, f, default=float)
    k = score['key']
    log(f"Key: {k['name'] if k else '-'}  ({score['style']})")
    for tr in score['tracks']:
        log(f"{tr['name']} → {tr['instrument']}: {' '.join(tr['notes']) or 'no note'}, "
            f"every {tr['step']:g} s, {len(tr['events'])} notes")
    return score


def envelopes(proj, score, fps=30):
    """Loudness of each group's real audio, per video frame: level 0..1 and attack (for the glow and the bars)."""
    import json
    from scipy.io import wavfile
    try:
        with open(proj.work('levels.json')) as f:
            peaks = json.load(f)
    except (OSError, ValueError):
        peaks = {}
    n = int(score['END'] * fps)
    out = {}
    for tr in score['tracks']:
        p = os.path.join(proj.out, 'stems', tr['file'] + '.wav')
        if not os.path.exists(p):
            continue
        sr, a = wavfile.read(p)
        a = np.abs(a.astype(np.float32)).mean(1) if a.ndim > 1 else np.abs(a.astype(np.float32))
        hop = sr // fps
        a = a[:n * hop]
        a = np.pad(a, (0, n * hop - a.size))
        rms = np.sqrt((a.reshape(n, hop) ** 2).mean(1) + 1e-12)
        env = ndimage.uniform_filter1d(rms, 3)
        level = env / max(env.max(), 1e-9)
        avg = np.convolve(level, np.ones(int(0.6 * fps)) / int(0.6 * fps), 'full')[:n]   # the last 0.6 s
        attack = np.clip(level - avg, 0, 1)
        mix = level * peaks.get(tr['file'], 1.0) * tr.get('volume', 100) / 100
        out[tr['file']] = dict(level=level, attack=attack, mix=mix)
    top = max([v['mix'].max() for v in out.values()] or [1.0])
    for v in out.values():
        v['bar'] = np.sqrt(np.clip(v['mix'] / max(top, 1e-9), 0, 1))
    return out


# ---------------------------------------------------------------- report, title, description
def yt_title(proj):
    own = ' '.join(str(proj.data.get('yt_title') or '').split())
    if own:
        return own[:100]
    emoji = proj.data.get('emoji') or '🎨'
    if proj.data.get('intro'):
        import intro
        return intro.title(proj, ' #Shorts')
    a = proj.artist
    t = f"{a + chr(39) + 's ' if a else ''}{proj.title}, Turned Into Music {emoji} #Shorts"
    return t[:100]


def honest_lines(score):
    """Plain facts about what the formula and the filter did in this painting."""
    gs = score['groups']
    cols = [g for g in gs if g['kind'] == 'colour']
    out = []
    k = score.get('key')
    moved = [(g['name'], a, b) for g in cols for a, b in g.get('moved', [])]
    if k:
        out.append(f"The colours chose {k['name']}; {len(moved)} of the formula's notes were moved by a semitone "
                   f"or a whole tone into it." if moved else f"The colours chose {k['name']}; no note had to move.")
    if cols:
        warm = sorted(cols, key=lambda g: g['formula'][0] if g['formula'] else 0)
        lo, hi = warm[0], warm[-1]
        if lo is not hi and lo['formula'] and hi['formula'] and lo['formula'][0] != hi['formula'][0]:
            out.append(f"{lo['name']} gives the lowest formula note ({name(lo['formula'][0])}) and {hi['name']} "
                       f"the highest ({name(hi['formula'][0])}): warm light has the lowest frequency.")
    for g in gs:
        if g['kind'] == 'white':
            r, gg, b = g['rgb']
            tint = 'warm (sunlit)' if r > b + 8 else 'cool (sky-blue)' if b > r + 8 else 'almost neutral'
            out.append(f"{g['name']} is not really white: its average colour RGB({r:.0f}, {gg:.0f}, {b:.0f}) is "
                       f"{tint}. White holds every colour, so it plays every note.")
        elif g['kind'] == 'black':
            out.append(f"{g['name']} ({g['area'] * 100:.0f}% of the painting) has no colour, so no note: "
                       + ('silence.' if score['style'] == 'piano' else 'a soft low drum.'))
    return out


def write_report(proj, score, warnings=()):
    title, artist, year = proj.title, proj.artist, proj.year
    museum = proj.data.get('museum', '').strip()
    credit = ', '.join(x for x in [artist, f"{title} ({year})" if year else title] if x)
    tags = ' '.join(t for t in [_hashtag(artist) if artist else '', '#ArtToMusic', '#Sonification', '#Zamelody',
                                '#Shorts'] if len(t) > 1)
    import intro
    head = (intro.KEY_LINE + ' Here, the whole painting plays at once.' if proj.data.get('intro')
            else 'Every colour has a frequency. Here, the whole painting plays at once.')
    desc = (head + "\n\n"
            f"{credit}{', ' + museum if museum else ''}.\n"
            "Music by Zamelody, composed from the painting's own colours.\n\n"
            f"{tags}\n")
    with open(os.path.join(proj.out, 'description.txt'), 'w', encoding='utf-8') as f:
        f.write(desc)
    with open(os.path.join(proj.out, 'title.txt'), 'w', encoding='utf-8') as f:
        f.write(yt_title(proj) + '\n')
    pin = os.path.join(proj.out, 'pinned_comment.txt')
    if score.get('intro'):                      # with the opening: a pinned comment that explains the idea
        import intro
        with open(pin, 'w', encoding='utf-8') as f:
            f.write(intro.pinned(score))
    elif os.path.exists(pin):
        os.remove(pin)
    st = score['style']
    k = score.get('key')
    W = 20
    rep = [f"ZAMELODY REPORT (whole painting, {st}): {title}" + (f" by {artist}" if artist else '')
           + (f" ({year})" if year else ''), '=' * 78, '',
           'Formula: colour -> dominant wavelength -> THz -> f = 27.5 x 2^((THz - 384.35) / 55.8) -> nearest note.',
           f"Harmony filter: key {k['name'] if k else '-'}, main chord {' '.join(k['triad']) if k else '-'}. "
           'Main notes move to the chord (at most a whole tone); the darkest colour is the bass.', '',
           f"{'Group':<{W}}{'Instrument':<14}{'Notes':<16}{'Formula':<15}{'Rhythm':<12}Area  S    V    texture",
           '-' * 106]
    steps = {0.5: '8th notes', 1.0: 'quarters', 2.0: 'halves', 4.0: 'whole'}
    trk = {t['group']: t for t in score['tracks']}
    for g in score['groups']:
        lab = label(g, st)
        notes = ' '.join(name(x) for x in g['notes']) if g['notes'] else 'no note'
        form = ' '.join(name(x) for x in g['formula']) if g['formula'] else '-'
        rhythm = steps.get(g['step'], f"{g['step']:g} s") if g['kind'] != 'black' or g['id'] in trk else 'silence'
        rep.append(f"{g['name'][:W - 1]:<{W}}{lab[:13]:<14}{notes[:15]:<16}{form[:14]:<15}{rhythm:<12}"
                   f"{g['area'] * 100:4.0f}% {g['S']:.2f} {g['V']:.2f} {g['T']:.3f}"
                   + (f"   ({' '.join(g['cell'])})" if g.get('cell') else ''))
    rep += ['', 'NOTES THE FILTER MOVED', '-' * 22]
    mv = [f"- {g['name']}: {a} -> {b}" for g in score['groups'] for a, b in g.get('moved', [])]
    rep += mv or ['- none']
    rep += ['', 'WHAT THE FORMULA DID', '-' * 20] + [f"- {x}" for x in honest_lines(score)]
    if warnings:
        rep += ['', 'WARNINGS', '-' * 8] + [f"- {w}" for w in warnings]
    rep += ['', 'FILES', '-' * 5,
            'midi/  + midi.zip     one MIDI file per group (tempo 60, all start at bar 1, swells as CC11)',
            'stems/ + audio.zip    one WAV per group (GeneralUser GS) + preview_mix.wav',
            'preview_mix.wav       light reverb, -14 LUFS, true peak -1.5 dB',
            'short_4k.mp4          the 2160x3840 Short (if exported)',
            ('Timeline: the opening 0-8 s (0_intro_piano), music 8-58 s, silent by 59.5 s, 60 s in all.'
             if score.get('intro') else 'Timeline: silence 0-2 s, music 2-58 s, silent by 59.5 s, 60 s in all.')]
    if score.get('intro'):
        from report import intro_lines
        rep += intro_lines(score) + ['- With the opening, every colour keeps its formula octave in the music (warm low, '
                                     'blue high, as the opening says); only the harmony filter\'s small moves remain '
                                     '(listed above).']
    with open(os.path.join(proj.out, 'report.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(rep) + '\n')
    return desc, honest_lines(score)


def _hashtag(s):
    import re
    return '#' + re.sub(r'[^0-9A-Za-z]', '', ''.join(w[:1].upper() + w[1:] for w in str(s).split()))


def zips(proj):
    """midi.zip and audio.zip (stems + preview mix), as the owner gets them."""
    import zipfile
    out = proj.out
    with zipfile.ZipFile(os.path.join(out, 'midi.zip'), 'w', zipfile.ZIP_DEFLATED) as z:
        for f in sorted(os.listdir(os.path.join(out, 'midi'))):
            z.write(os.path.join(out, 'midi', f), f)
    with zipfile.ZipFile(os.path.join(out, 'audio.zip'), 'w', zipfile.ZIP_DEFLATED) as z:
        for f in sorted(os.listdir(os.path.join(out, 'stems'))):
            z.write(os.path.join(out, 'stems', f), 'stems/' + f)
        if os.path.exists(os.path.join(out, 'preview_mix.wav')):
            z.write(os.path.join(out, 'preview_mix.wav'), 'preview_mix.wav')
