"""description.txt (YouTube) and report.txt (what the formula did, honestly)."""
import os
import re
from collections import Counter

import numpy as np

from colornote import dominant_wavelength, name, thz
from instruments import ROLES

def emoji_for(rgb):
    """A coloured-circle emoji for a dot colour, by hue (brown for dull oranges)."""
    r, g, b = rgb
    mx, mn = max(rgb), min(rgb)
    hn = hue_name(rgb)
    if hn == 'grey':
        return '⚪' if mx > 128 else '⚫'
    if hn in ('orange', 'red', 'yellow') and (mx < 140 or (mx - mn) / max(mx, 1) < 0.25):
        return '🟤'
    return {'red': '🔴', 'orange': '🟠', 'yellow': '🟡', 'green': '🟢', 'blue': '🔵',
            'purple': '🟣'}[hn]


def hue_name(rgb):
    r, g, b = [v / 255 for v in rgb]
    mx, mn = max(r, g, b), min(r, g, b)
    if mx - mn < 0.08:
        return 'grey'
    if mx == r:
        h = ((g - b) / (mx - mn)) % 6
    elif mx == g:
        h = (b - r) / (mx - mn) + 2
    else:
        h = (r - g) / (mx - mn) + 4
    h *= 60
    for lim, nm in [(15, 'red'), (40, 'orange'), (70, 'yellow'), (165, 'green'), (255, 'blue'),
                    (320, 'purple'), (360, 'red')]:
        if h < lim:
            return nm
    return 'red'


def hashtag(s):
    return '#' + re.sub(r'[^0-9A-Za-z]', '', ''.join(w[:1].upper() + w[1:] for w in str(s).split()))


def analyse(proj, score):
    """Facts about each track, plus honest notes in plain words."""
    rows, notes = [], []
    tonal = []
    for tr in score['tracks']:
        ev = tr['events']
        row = dict(track=tr, events=len(ev))
        if tr['rhythm']:
            row['notes'] = 'no note (white has no colour)' if tr['role'] == 'white' else 'no note (black has no colour)'
            rows.append(row)
            continue
        m = np.zeros(proj.shape, bool)
        for i in tr['parts']:
            m |= proj.mask(i)
        px = proj.img[m]
        avg = px.mean(0) if px.size else np.array([0, 0, 0])
        wl = float(dominant_wavelength(avg)) if px.size else float('nan')
        used = Counter(e['note'] for e in ev)
        row.update(avg=tuple(int(v) for v in avg), wl=wl, used=used, pixels=int(m.sum()),
                   colour=hue_name(avg))
        if px.size:
            wls = dominant_wavelength(px[:: max(1, len(px) // 50000)])
            row['purple'] = float((wls >= 699.999).mean())
        if used:
            lo, hi = min(used), max(used)
            row['notes'] = ' '.join(name(n) for n, _ in sorted(used.items()))
            row['range'] = (lo, hi)
            row['hz'] = (27.5 * 2 ** ((lo - 21) / 12), 27.5 * 2 ** ((hi - 21) / 12))
            tonal.append(row)
        else:
            row['notes'] = 'no notes (too few coloured pixels where the line passed)'
            notes.append(f"{tr['name']} gave no notes: almost none of its pixels have a colour, "
                         f"or the area is too small.")
        rows.append(row)

    best = None
    for row in tonal:
        tr = row['track']
        if tr['role'] in ('chords', 'pad2'):
            by_t = {}
            for e in tr['events']:
                by_t.setdefault(e['t'], []).append(e['note'])
            chords = [sorted(v) for v in by_t.values() if len(v) > 1]
            clash = sum(1 for c in chords if any(b - a == 1 for a, b in zip(c, c[1:])))
            if chords and clash / len(chords) >= 0.3:
                s = (f"The {row['colour']} colours of the {tr['name'].lower()} are so close that their notes "
                     f"sit a semitone apart and clash ({clash} of {len(chords)} chords).")
                notes.append(s)
                best = best or s
        if len(row['used']) <= 2 and len(tr['events']) >= 4:
            s = (f"The {tr['name'].lower()} part is nearly a single colour, so it only plays "
                 f"{' and '.join(name(n) for n in sorted(row['used']))} the whole time.")
            notes.append(s)
            best = best or s
        if row.get('purple', 0) > 0.25:
            notes.append(f"Much of the {tr['name'].lower()} is purple. Purple is not in the rainbow, so it "
                         f"has no single light frequency; the formula gives it the note of deepest red "
                         f"(700 nm), the lowest note there is.")
    warm = [r for r in tonal if r['colour'] in ('red', 'orange', 'yellow')]
    cool = [r for r in tonal if r['colour'] in ('blue', 'green', 'purple')]
    if warm and cool:
        w = min(warm, key=lambda r: np.mean(r['range']))
        c = max(cool, key=lambda r: np.mean(r['range']))
        if np.mean(w['range']) < np.mean(c['range']):
            def lab(r):
                n = r['track']['name'].lower()
                return n if r['colour'] in n else f"{r['colour']} {n}"
            s = (f"The {lab(w)} sounds lower than the {lab(c)}: red and orange light has the lowest "
                 f"frequency, so warm colours sound low and blues sound high.")
            notes.append(s)
            best = best or s
    if not best:
        best = ('Warm colours sound low and blues sound high, because red light has the lowest '
                'frequency of all the colours.')
    return rows, notes, best


def fingerprint(rows, notes):
    """Changes when the parts or what the formula did change: then Claude's sentence is out of date."""
    import hashlib
    key = '|'.join(f"{r['track']['name']}:{r['track']['instrument']}:{r.get('notes', '')}" for r in rows)
    return hashlib.sha1((key + '#' + '|'.join(notes)).encode()).hexdigest()[:16]


def yt_title(proj):
    """The YouTube title: the owner's own (or Claude's suggestion, which he can change), else the template."""
    if proj.data.get('mode') == 'whole':
        import whole
        return whole.yt_title(proj)
    own = ' '.join(str(proj.data.get('yt_title') or '').split())
    if own:
        return own[:100]
    artist, title = proj.artist, proj.title
    emoji = proj.data.get('emoji') or (proj.data.get('claude_desc') or {}).get('emoji') or '🎨'
    if proj.data.get('intro'):
        import intro
        return intro.title(proj)
    t = f"What does {artist + chr(39) + 's ' if artist else ''}{title} sound like? {emoji}🎧"
    if len(t) > 100:
        t = f"What does {title} sound like? {emoji}🎧"
    return t[:100]


def write(proj, score, warnings=()):
    rows, notes, best = analyse(proj, score)
    p = proj.data
    title, artist, year = proj.title, proj.artist, proj.year
    museum = p.get('museum', '').strip()
    cl = p.get('claude_desc') or {}
    fresh = cl.get('fingerprint') == fingerprint(rows, notes)
    if fresh and cl.get('sentence'):
        best = cl['sentence']
    emoji = p.get('emoji') or cl.get('emoji') or '🎨'
    part_emoji = cl.get('parts') or {}

    lines = []
    for row in rows:
        tr = row['track']
        if tr['rhythm']:
            if tr['role'] == 'white':
                lines.append(f"⚪ {tr['name']} → {tr['instrument']} (white has no colour, so no note)")
            else:
                lines.append(f"⚫ {tr['name']} → {tr['instrument']} (black has no colour, so no note)")
        else:
            lines.append(f"{tr.get('emoji') or part_emoji.get(tr['name'].lower()) or emoji_for(tr['color'])} "
                         f"{tr['name']} → {tr['instrument']}")
    credit = ', '.join(x for x in [artist, f"{title} ({year})" if year else title, museum] if x)
    tags = ' '.join(t for t in [hashtag(title), hashtag(artist) if artist else ''] if len(t) > 1)
    first = ''
    if proj.data.get('intro'):                  # the first line in the feed states the idea
        import intro
        first = intro.KEY_LINE + '\n\n'
    desc = (first + f"What does {artist + chr(39) + 's ' if artist else ''}{title} sound like? {emoji}🎧\n\n"
            "Every note in this video comes from the painting itself. Each colour has its own real light "
            "frequency,\nand that frequency becomes a musical note. "
            + ("As the line turns around the picture like a radar, " if score.get('scan') == 'radar'
               else "As the line moves from left to right, ")
            + "the painting plays itself.\n\n"
            + '\n'.join(lines) + '\n\n'
            + best + '\n\n'
            + f"Painting: {credit}\n\n"
            + "Which painting should I turn into music next? Tell me in the comments 👇\n\n"
            + f"{tags} #ArtToMusic #Sonification #Synesthesia #Zamelody #Shorts\n")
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

    W = 22
    rep = [f"ZAMELODY REPORT: {title}" + (f" by {artist}" if artist else '') + (f" ({year})" if year else ''),
           '=' * 70, '',
           'Formula: colour -> dominant wavelength -> THz -> f = 27.5 x 2^((THz - 384.35) / 55.8) -> nearest note.',
           'Black, white and grey have no hue, so no note. Notes are not moved into a key.', '',
           f"{'Part':<{W}}{'Instrument':<16}{'Role':<34}Notes", '-' * 100]
    for row in rows:
        tr = row['track']
        rep.append(f"{tr['name'][:W - 1]:<{W}}{tr['instrument'][:15]:<16}"
                   f"{ROLES[tr['role']]['label'][:33]:<34}{row['notes']}")
        if 'avg' in row and row.get('used'):
            lo, hi = row['hz']
            rep.append(f"{'':<{W}}average colour RGB{row['avg']} ({row['colour']}), "
                       f"{row['wl']:.0f} nm = {thz(row['wl']):.0f} THz; {row['events']} notes, "
                       f"{lo:.0f}-{hi:.0f} Hz")
            top = ', '.join(f"{name(n)} x{c}" for n, c in row['used'].most_common(6))
            rep.append(f"{'':<{W}}most used: {top}")
    rep += ['', 'WHAT THE FORMULA DID', '-' * 20]
    rep += [f"- {n}" for n in (notes or ['Nothing unusual: the notes follow the colours.'])]
    if warnings:
        rep += ['', 'WARNINGS', '-' * 8] + [f"- {w}" for w in warnings]
    rep += ['', 'FILES', '-' * 5,
            (f"midi/       one MIDI file per part (tempo {score.get('bpm', 60)}, all start at bar 1"
             + (', 1 beat = 1 second)' if score.get('bpm', 60) == 60 else ')')),
            'stems/      one WAV per part (General MIDI preview sound)',
            'preview_mix.wav   all parts with light reverb, -14 LUFS, true peak -1.5 dB',
            'short_4k.mp4      the 2160x3840 Short (if exported)',
            ('Timeline: silence 0-4 s, the line turns 360° clockwise from 12 o\'clock 4-56 s, last chord fades to 60 s.'
             if score.get('scan') == 'radar' else
             'Timeline: silence 0-4 s, line crosses the painting 4-56 s, last chord fades to 60 s.')]
    if score.get('intro'):
        rep[-1] = rep[-1].replace('silence 0-4 s', 'the opening 0-8 s (0_intro_piano)').replace(' 4-56 s', ' 8-56 s')
        rep += intro_lines(score)
    with open(os.path.join(proj.out, 'report.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(rep) + '\n')
    return desc, notes


def intro_lines(score):
    """What the opening showed, for report.txt (both modes)."""
    p = score.get('intro') or {}
    out = ['', 'THE OPENING (0-8 s)', '-' * 19,
           'Hook "This painting plays itself", then the rainbow on the 88 piano keys (780 nm = A0, 530 nm = middle C,',
           '380 nm = C8), then the colours below, each note alone. All notes from the formula.']
    for k, word in (('warm', 'warm'), ('cool', 'cool')):
        s = p.get(k)
        if s:
            out.append(f"- {word}: this {s['word']} RGB{tuple(s['rgb'])} -> {s['nm']} nm, {s['thz']} THz -> {s['name']}"
                       + (f" (in the music the harmony filter moved it to {s['plays']} to fit {s['key_name']}; "
                          f"the screen says so)" if s.get('plays') else ''))
    if p.get('warm') and not p.get('cool'):
        out.append('- No cool colour strong enough (or none higher than the warm one), so only one colour is shown.')
    return out
