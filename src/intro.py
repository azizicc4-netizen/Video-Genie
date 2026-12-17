"""The opening that explains the idea (owner, Dec 2026): 'people don't understand what we are doing'.

Optional per painting (`intro: true`; new paintings start with it on). The first 8 seconds:
  0.0-1.5 s  THIS PAINTING PLAYS ITSELF + SOUND ON, the painting's most common note, softly
  1.5-4.3 s  the rainbow laid across the 88 piano keys (the formula: 780 nm = A0, lowest key,
             530 nm = middle C, 380 nm = C8, highest key); a quick run up the keys
  4.3-8.0 s  two colours of this painting, each with its circle, nm, THz and note, each note alone:
             warm sounds low, cool sounds high
Then the music starts at 8 s (the scan line 8-56 s, or the whole painting 8-58 s); the video stays 60 s.
Every note here comes from the formula. The demo plays the formula's own note of that spot; in
'whole painting' mode the harmony filter and the brightness octave may then move it, and the report says so.
"""
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

import colornote
import config
from project import hsv

T_MUSIC = 8.0
HOOK_END, PIANO_END = 1.5, 4.3
WARM_AT, COOL_AT = 4.4, 6.1
TEST_TIMES = [0.5, 3.0, 6.9, 24.0, 45.0, 58.0]
BLACK_PC = {1, 4, 6, 9, 11}          # piano keys counted from A: these are the black keys
GLISS = [(1.62 + i * 0.08, 21 + 3 * i) for i in range(30)]   # A0 ... C8, every third key


KEY_LINE = ("Light is a wave. We lay the rainbow across the 88 piano keys (red = lowest, violet = highest), "
            "so every colour in this painting plays its own note.")


def pinned(score):
    """A first comment to pin under the Short (written only when the opening is on): how it works, in plain words."""
    if score.get('mode') == 'whole':
        bw = ("Black has no colour, so it plays no note (just a soft drum). White holds every colour, "
              "so it plays all the painting's notes together." if score.get('style') != 'piano' else
              "Black has no colour, so it stays silent. White holds every colour, "
              "so it plays all the painting's notes together.")
        moved = sum(len(g.get('moved') or []) for g in score.get('groups', []))
        k = score.get('key') or {}
        fit = (f" To sound good together, {moved} note{'s were' if moved != 1 else ' was'} moved by at most a whole "
               f"tone to fit {k['name']}." if moved and k.get('name') else '')
    else:
        bw = "Black, white and grey have no colour, so they play no note: they become the rhythm."
        fit = ''
    return ("How it works: every colour is light, and light is a wave with its own frequency (in THz). "
            "We lay the rainbow across the 88 piano keys: red light vibrates the slowest, so it is the lowest key; "
            "violet vibrates the fastest, so it is the highest. " + bw + fit + "\n\n"
            "Which colour did you follow? 🎧\n")


def title(proj, end=''):
    """The default YouTube title with the opening: it states the idea instead of asking a question."""
    emoji = proj.data.get('emoji') or '🎨'
    for t in ([f"Every colour in {proj.title} is a piano key {emoji}🎹{end}",
               f"{proj.title}: every colour is a piano key {emoji}🎹{end}",
               f"{proj.title}, every colour a piano key {emoji}🎹{end}"] if proj.title else []):
        if len(t) <= 70:
            return t
    return f"Every colour in this painting is a piano key {emoji}🎹{end}"


def enabled(proj):
    return bool(proj.data.get('intro'))


def music_start(proj, default):
    return T_MUSIC if enabled(proj) else default


# ---------------------------------------------------------------- the two colours
def _colour_name(h, warm):
    if warm:
        return 'red' if (h < 15 or h >= 300) else ('orange' if h < 40 else 'yellow')
    return 'green' if h < 170 else ('turquoise' if h < 195 else 'blue')


def _safe_rows(proj):
    """Rows of the painting (0..1) where a circle and its label are fully seen: below the melted top edge,
    above the bottom 20% of the frame (Shorts buttons). Same layout rules as the two renderers."""
    FW, FH, MAX_PH = 2160, 3840, 2752
    H, W = proj.shape
    PH = FW * H / W
    if PH > MAX_PH:
        PH = MAX_PH
    if proj.data.get('mode') == 'whole':
        if W > H:
            PY, fade = FH - 560 - PH, 190
        else:
            PY, fade = FH - PH, 340
    else:
        cover = FH // 5
        PY, fade = FH - PH - max(0, cover - PH * cover / MAX_PH), 340
    lo = (fade + 80) / PH
    hi = (0.8 * FH - 95 - PY) / PH            # the circle stays above the line; its label goes above it
    return max(0.05, lo), min(0.95, hi)


def _spot(proj, mask, h, s):
    """The densest patch of this colour (its stronger half) inside the safe area of the frame.
    The note is the formula's note of that patch's average colour, shown and played as it is."""
    H, W = proj.shape
    lo, hi = _safe_rows(proj)
    area = np.zeros_like(mask)
    area[int(lo * H):int(hi * H), int(0.08 * W):int(0.92 * W)] = True
    mask = mask & area
    if mask.sum() < 0.0005 * H * W:             # about a 60 px patch of the 4K picture at least
        return None
    m = mask & (s >= np.percentile(s[mask], 50))         # the stronger half of this colour
    dens = ndimage.uniform_filter(m.astype(np.float32), size=max(9, W // 30))
    dens[~area] = -1
    y, x = np.unravel_index(int(dens.argmax()), dens.shape)
    if dens[y, x] <= 0.12:
        return None
    r = max(4, W // 120)
    sl = (slice(max(0, y - r), y + r + 1), slice(max(0, x - r), x + r + 1))
    px = proj.img[sl][m[sl]]
    rgb = px.reshape(-1, 3).mean(0)
    wl = float(colornote.dominant_wavelength(rgb))
    note = int(colornote.midi(rgb))
    hh = float(np.median(h[sl][m[sl]]))
    return dict(x=x / W, y=y / H, rgb=[int(round(c)) for c in rgb], nm=round(wl), thz=round(colornote.thz(wl)),
                hz=round(float(colornote.freq(rgb)), 1), note=note, name=colornote.name(note), hue=hh)


def plan(proj):
    """What the opening shows and plays for this painting (all from the formula)."""
    h, s, v = hsv(proj.img)
    col = (s > 0.15) & (v > 0.25)
    warm = _spot(proj, col & ((h < 65) | (h >= 300)), h, s)
    cool = _spot(proj, col & (h >= 150) & (h < 250), h, s)
    if warm:
        warm['word'] = _colour_name(warm['hue'], True)
    if cool:
        cool['word'] = _colour_name(cool['hue'], False)
    if warm and cool and cool['note'] <= warm['note']:      # never show 'cool sounds high' if it isn't
        cool = None
    coloured = proj.NOTE[(s > 0.2) & (v > 0.18)]
    first = None
    if coloured.size:
        vals, cnt = np.unique(coloured, return_counts=True)
        first = int(vals[cnt.argmax()])
    return dict(warm=warm, cool=cool, first=first, t_music=T_MUSIC)


# ---------------------------------------------------------------- audio
def track(score):
    """The opening's piano notes, as one extra stem/MIDI file ('0_intro_piano')."""
    p = score['intro']
    ev = []
    if p.get('first'):
        ev.append(dict(t=0.15, dur=1.3, note=p['first'], vel=62))
    for t, k in GLISS:
        ev.append(dict(t=t, dur=0.3, note=k, vel=int(48 + 22 * (k - 21) / 87)))
    if p.get('warm'):
        ev.append(dict(t=WARM_AT, dur=1.55, note=p['warm']['note'], vel=104))
    if p.get('cool'):
        ev.append(dict(t=COOL_AT, dur=1.6, note=p['cool']['note'], vel=108))
    sf = config.SOUNDFONT_GS if getattr(config, 'SOUNDFONT_GS', None) else config.SOUNDFONT
    import os
    if not os.path.exists(sf):
        sf = config.SOUNDFONT
    return dict(file='0_intro_piano', name='Intro', instrument='piano', gm=0, program=0, channel=0,
                role='intro', rhythm=False, events=ev, sf=sf, pan=0.0, gain=1.0, volume=100)


# ---------------------------------------------------------------- video
def _key_nm(k):
    """Piano key k (1-88) -> the wavelength that the formula turns into it."""
    return 299792.458 / (384.35 + 55.8 * (k - 1) / 12)


def _wl_rgb(nm):
    """An approximate colour for a wavelength (drawing only)."""
    if nm < 440: r, g, b = -(nm - 440) / 60, 0, 1
    elif nm < 490: r, g, b = 0, (nm - 440) / 50, 1
    elif nm < 510: r, g, b = 0, 1, -(nm - 510) / 20
    elif nm < 580: r, g, b = (nm - 510) / 70, 1, 0
    elif nm < 645: r, g, b = 1, -(nm - 645) / 65, 0
    else: r, g, b = 1, 0, 0
    k = 0.3 + 0.7 * (nm - 380) / 40 if nm < 420 else (0.3 + 0.7 * (780 - nm) / 80 if nm > 700 else 1)
    return tuple(int(255 * (max(c, 0) * k) ** 0.8) for c in (r, g, b))


def _ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


class IntroRenderer:
    """Wraps the mode's renderer: draws the opening before T_MUSIC, then hands over (0.5 s cross-fade)."""

    def __init__(self, inner, score):
        self.r = inner
        self.p = score['intro']
        self.T1, self.END = inner.T1, inner.END
        base, bottom = inner.painting_only()
        self.base = base
        self.bg = inner.bg
        self.W, self.H = base.shape[1], base.shape[0]
        self.y0 = max(150, bottom - 1000)
        r = inner
        self.c_title = r.c_title
        self.c_gold = r.c_artist
        self.c_text = r.c_text
        self.f_hook = ImageFont.truetype(r.p_title, 230)
        self.f_big = ImageFont.truetype(r.p_title, 190)
        self.f_big2 = ImageFont.truetype(r.p_title, 165)
        self.f_sub = ImageFont.truetype(r.p_artist, 74)
        self.f_lab = ImageFont.truetype(config.FONT_MEDIUM, 52)
        self.f_semi = ImageFont.truetype(config.FONT_SEMIBOLD, 58)
        self.f_badge = ImageFont.truetype(config.FONT_SEMIBOLD, 64)
        self.KX0, self.KX1 = 80, self.W - 80
        self.KY, self.KH = self.y0 + 470, 300
        self._keys()
        self._spots()
        self.L_HOOK = self._hook_layer()
        self.L_PIANO_T = self._piano_title()
        self.L_DEMO_T = self._demo_title()
        self.L_RANGE = self._range_labels()
        self._label_setup()
        self._end_setup()
        self._strip_setup(score)

    # ----- static pieces
    def _keys(self):
        whites = [k for k in range(1, 89) if (k - 1) % 12 not in BLACK_PC]
        kw = (self.KX1 - self.KX0) / len(whites)
        self.kw = kw
        self.rect, self.cx = {}, {}
        for i, k in enumerate(whites):
            x = self.KX0 + i * kw
            self.rect[k] = (x, self.KY, x + kw - 3, self.KY + self.KH)
            self.cx[k] = x + kw / 2
        for k in range(1, 89):
            if (k - 1) % 12 in BLACK_PC:
                x = self.cx[k - 1] + kw / 2 - kw * 0.32
                self.rect[k] = (x, self.KY, x + kw * 0.64, self.KY + self.KH * 0.6)
                self.cx[k] = x + kw * 0.32
        im = Image.new('RGBA', (self.W, self.KH + 40), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for k in whites:
            x0, y0, x1, y1 = self.rect[k]
            d.rectangle([x0, 20, x1, 20 + self.KH], fill=_wl_rgb(_key_nm(k)) + (255,))
        for k in range(1, 89):
            if (k - 1) % 12 in BLACK_PC:
                x0, y0, x1, y1 = self.rect[k]
                c = tuple(int(v * 0.45) for v in _wl_rgb(_key_nm(k)))
                d.rectangle([x0, 20, x1, 20 + self.KH * 0.6], fill=c + (255,), outline=self.bg + (255,), width=2)
        self.L_KEYS = im

    def _spots(self):
        r = self.r
        self.spots = []
        for key, at in (('warm', WARM_AT), ('cool', COOL_AT)):
            s = self.p.get(key)
            if not s:
                continue
            x = r.PX + s['x'] * r.PW
            y = r.PY + s['y'] * r.PH
            self.spots.append(dict(s, X=x, Y=y, at=at, k=s['note'] - 20))

    def _layer(self):
        return Image.new('RGBA', (self.W, self.H), (0, 0, 0, 0))

    def _ctext(self, d, y, s, font, fill):
        w = d.textlength(s, font=font)
        d.text(((self.W - w) / 2, y), s, font=font, fill=fill)

    def _fit(self, d, s, font, max_w):
        size = font.size
        while d.textlength(s, font=font) > max_w and size > 60:
            size -= 6
            font = ImageFont.truetype(font.path, size)
        return font

    def _hook_layer(self):
        im = self._layer(); d = ImageDraw.Draw(im); y = self.y0
        self._ctext(d, y + 110, 'THIS PAINTING', self._fit(d, 'THIS PAINTING', self.f_hook, self.W - 160),
                    self.c_title + (255,))
        self._ctext(d, y + 370, 'PLAYS ITSELF', self._fit(d, 'PLAYS ITSELF', self.f_hook, self.W - 160),
                    self.c_title + (255,))
        self._ctext(d, y + 690, 'Every colour you see is a note you hear.', self.f_sub, self.c_gold + (255,))
        pw = 560; px = (self.W - pw) / 2; by = y + 830
        d.rounded_rectangle([px, by, px + pw, by + 120], 60, fill=(255, 255, 255, 255))
        sx, sy, s = px + 50, by + 20, 80                 # a small speaker
        ink = (11, 11, 11, 255)
        d.polygon([(sx, sy + s * .35), (sx + s * .3, sy + s * .35), (sx + s * .62, sy + s * .05),
                   (sx + s * .62, sy + s * .95), (sx + s * .3, sy + s * .65), (sx, sy + s * .65)], fill=ink)
        for rr in (.25, .45):
            d.arc([sx + s * .6 - s * rr, sy + s * .5 - s * rr, sx + s * .6 + s * rr, sy + s * .5 + s * rr],
                  -50, 50, fill=ink, width=int(s * .08))
        d.text((px + 160, by + 25), 'SOUND ON', font=self.f_badge, fill=ink)
        return im

    def _piano_title(self):
        im = self._layer(); d = ImageDraw.Draw(im); y = self.y0
        self._ctext(d, y, 'LIGHT VIBRATES TOO', self._fit(d, 'LIGHT VIBRATES TOO', self.f_big, self.W - 160),
                    self.c_title + (255,))
        self._ctext(d, y + 280, 'We lay the rainbow across the 88 piano keys.', self.f_sub, self.c_gold + (255,))
        return im

    def _demo_title(self):
        im = self._layer(); d = ImageDraw.Draw(im); y = self.y0
        if len(self.spots) == 2:
            lines = ('WARM COLOURS SOUND LOW', 'COOL COLOURS SOUND HIGH')
        elif self.spots:
            s = self.spots[0]
            lines = (f"THIS {s['word'].upper()} IS {s['name']}", 'ITS LIGHT, AS A NOTE')
        else:
            lines = ('BLACK, WHITE AND GREY', 'HAVE NO COLOUR, SO NO NOTE')
        f = self._fit(d, max(lines, key=len), self.f_big2, self.W - 160)
        self._ctext(d, y + 10, lines[0], f, self.c_title + (255,))
        self._ctext(d, y + 225, lines[1], f, self.c_title + (255,))
        return im

    def _range_labels(self):
        im = self._layer(); d = ImageDraw.Draw(im)
        y = self.KY + self.KH + 30
        white = self.c_text + (255,)
        items = [(1, 'deep red · 384 THz', 'lowest key', _wl_rgb(700), 'l'),
                 (40, 'green · 566 THz', 'middle C', _wl_rgb(530), 'c'),
                 (88, 'violet · 789 THz', 'highest key', (200, 140, 255), 'r')]
        for k, a, b, c, al in items:
            for j, (txt, fill) in enumerate(((a, c + (255,)), (b, white))):
                w = d.textlength(txt, font=self.f_lab)
                x = self.KX0 if al == 'l' else (self.KX1 - w if al == 'r' else self.cx[k] - w / 2)
                d.text((x, y + j * 66), txt, font=self.f_lab, fill=fill)
        return im

    # ----- after the opening: a label on the scan line, and the end line
    def _label_setup(self):
        """Scan line only (not the radar, not 'whole painting'): the colour under the line and the note it plays."""
        r = self.r
        self.lab_on = hasattr(r, 'pinfo') and getattr(r, 'radar', True) is False
        if not self.lab_on:
            return
        proj = r.proj
        self.A_H, self.A_W = proj.shape
        self.A_NOTE, self.A_IMG = proj.NOTE, proj.img
        self.A_MASK = {i: proj.mask(i) for i in r.pinfo}
        self.pitched = [tr for tr in r.tracks if not tr['rhythm']]
        self._lab_cache = {}
        self.f_chip = ImageFont.truetype(config.FONT_SEMIBOLD, 60)

    def _label_at(self, k):
        """The label of half-second window k after the scan starts: (row 0..1, rgb, text) or None."""
        if k in self._lab_cache:
            return self._lab_cache[k]
        r = self.r
        tk = r.T0 + (k + 0.5) * 0.5
        out = None
        best = None
        for tr in self.pitched:
            on = [e for e in tr['events'] if e['t'] <= tk < e['t'] + e['dur']]
            if on:
                v = max(e['vel'] for e in on)
                if best is None or v > best[0]:
                    best = (v, on)
        if best and r.T0 <= tk <= r.T1:
            on = best[1]
            e = max(on, key=lambda e: e['vel'])
            W = self.A_W
            x = int((tk - r.T0) / (r.T1 - r.T0) * W)
            x0, x1 = max(0, x - W // 80), min(W, x + W // 80 + 1)
            m = self.A_MASK.get(e['p'])
            if m is not None and x1 > x0:
                m = m[:, x0:x1] & (self.A_NOTE[:, x0:x1] % 12 == e['note'] % 12)
                if m.sum() >= 20:
                    ys = np.nonzero(m)[0]
                    rgb = self.A_IMG[:, x0:x1][m].reshape(-1, 3).mean(0)
                    wl = float(colornote.dominant_wavelength(rgb))
                    out = (float(np.median(ys)) / self.A_H, tuple(int(c) for c in rgb),
                           f"{round(wl)} nm  →  {colornote.name(e['note'])}")
        self._lab_cache[k] = out
        return out

    def _line_label(self, f, t):
        r = self.r
        if not self.lab_on or not (r.T0 + 0.3 <= t <= r.T1 - 0.3):
            return f
        k = int((t - r.T0) / 0.5)
        cur = self._label_at(k)
        if not cur:
            return f
        nxt = self._label_at(k + 1)
        u = (t - r.T0) / 0.5 - k                          # glide toward the next window's height
        y = cur[0] if not nxt else cur[0] + (nxt[0] - cur[0]) * _ease(u)
        lx = r.PX + (t - r.T0) / (r.T1 - r.T0) * r.PW
        Y = r.PY + y * r.PH
        Y = min(max(Y, r.PY + 380), 0.8 * self.H - 90)
        img = Image.fromarray(f).convert('RGBA')
        lay = Image.new('RGBA', img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        txt = cur[2]
        tw = d.textlength(txt, font=self.f_chip)
        w = 60 + 50 + tw + 40
        bx = lx + 50 if lx + 50 + w < self.W - 20 else lx - 50 - w
        d.ellipse([lx - 30, Y - 30, lx + 30, Y + 30], outline=(255, 255, 255, 235), width=7)
        d.rounded_rectangle([bx, Y - 58, bx + w, Y + 58], 30, fill=(11, 11, 11, 225))
        d.ellipse([bx + 30, Y - 28, bx + 86, Y + 28], fill=cur[1] + (255,))
        d.text((bx + 110, Y - 36), txt, font=self.f_chip, fill=(255, 255, 255, 255))
        return np.asarray(Image.alpha_composite(img, lay).convert('RGB'))

    def _end_setup(self):
        """Under the end question: invite a second watch (Shorts loop by themselves)."""
        r = self.r
        if hasattr(r, 'Y_LINE'):                            # whole painting: the question appears at 57 s
            self.end_t, y = 57.0, r.Y_LINE + 40
        else:
            self.end_t, y = r.T1 + 0.5, r.INTRO_Y
        self.end_y = int(y + 215)
        im = Image.new('RGBA', (self.W, 110), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        txt = 'Watch it again and follow one colour.'
        self._ctext(d, 10, txt, self._fit(d, txt, ImageFont.truetype(r.p_artist, 70), self.W - 200),
                    self.c_gold + (255,))
        self.L_END = np.asarray(im).astype(np.float32)

    def _end_line(self, f, t):
        if t < self.end_t:
            return f
        from render_video import blend
        a = min(1.0, (t - self.end_t - 0.4) / 0.8)
        if a <= 0:
            return f
        if t > self.END - 0.8:
            a *= max(0.0, (self.END - t) / 0.8)
        g = f.astype(np.float32)
        blend(g, self.L_END, self.end_y, a)
        return np.clip(g, 0, 255).astype(np.uint8)

    # ----- the piano strip that stays (owner, Dec 2026: "keep that piano")
    def _strip_setup(self, score):
        """A small rainbow keyboard on the melted top edge of the painting for the rest of the video: the keys
        this painting's music uses are bright, the others dim; each key lights up while its note sounds."""
        r = self.r
        self.pitched_ev = [e for tr in score['tracks'] if tr.get('channel') != 9 for e in tr['events']]
        used = {e['note'] - 20 for e in self.pitched_ev if 1 <= e['note'] - 20 <= 88}
        self.used = used
        if hasattr(r, 'fade_top'):                          # whole painting: under its text block
            top = r.PY + int(r.fade_top * 0.3) + 22
        else:                                               # scan: under the method line, if there is one
            foot = r.FOOT.shape[0] if getattr(r, 'FOOT', None) is not None else 0
            top = r.PY + 6 + foot + 18
        self.SY, self.SH = int(top), 140
        self.SX0, self.SX1 = 80, self.W - 80
        whites = [k for k in range(1, 89) if (k - 1) % 12 not in BLACK_PC]
        kw = (self.SX1 - self.SX0) / len(whites)
        self.srect = {}
        cx = {}
        for i, k in enumerate(whites):
            x = self.SX0 + i * kw
            self.srect[k] = (x, 24, x + kw - 2, 24 + self.SH)
            cx[k] = x + kw / 2
        for k in range(1, 89):
            if (k - 1) % 12 in BLACK_PC:
                x = cx[k - 1] + kw / 2 - kw * 0.32
                self.srect[k] = (x, 24, x + kw * 0.64, 24 + self.SH * 0.6)
        im = Image.new('RGBA', (self.W, self.SH + 40), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for black in (False, True):
            for k in range(1, 89):
                if (((k - 1) % 12) in BLACK_PC) != black:
                    continue
                c = _wl_rgb(_key_nm(k))
                if black:
                    c = tuple(int(v * 0.5) for v in c)
                a = 255 if k in used else 70                  # unused keys: faint
                d.rectangle(self.srect[k], fill=c + (a,), outline=(11, 11, 11, 255) if black else None,
                            width=2 if black else 0)
        self.STRIP = im

    def _strip(self, f, t):
        a = _ease((t - T_MUSIC + 0.4) / 0.8)
        if t > self.END - 0.8:
            a *= max(0.0, (self.END - t) / 0.8)
        if a <= 0:
            return f
        im = self.STRIP.copy()
        d = ImageDraw.Draw(im)
        for e in self.pitched_ev:
            if e['t'] <= t < e['t'] + e['dur']:
                k = e['note'] - 20
                if k in self.srect:
                    x0, y0, x1, y1 = self.srect[k]
                    v = 1 - 0.5 * min(1.0, (t - e['t']) / 0.6)     # bright on the attack, then glows
                    d.rectangle([x0 - 2, y0 - 18 * v, x1 + 2, y1], outline=(255, 255, 255, int(255 * v)), width=5)
        from render_video import blend
        y = self.SY - 24
        g = f[y:y + im.size[1]].astype(np.float32)
        blend(g, np.asarray(im).astype(np.float32), 0, a)
        f = f.copy()
        f[y:y + im.size[1]] = np.clip(g, 0, 255).astype(np.uint8)
        return f

    # ----- per frame
    def _put(self, img, layer, a):
        if a <= 0:
            return img
        if a < 1:
            al = layer.getchannel('A').point(lambda v: int(v * a))
            layer = layer.copy()
            layer.putalpha(al)
        return Image.alpha_composite(img, layer)

    def _keyboard(self, img, t, a):
        if a <= 0:
            return img
        lay = self._layer()
        lay.paste(self.L_KEYS, (0, self.KY - 20))
        d = ImageDraw.Draw(lay)
        lit = {}
        for tk, k in GLISS:                              # the run up the keys
            if tk <= t < tk + 0.45:
                lit[k - 20] = max(lit.get(k - 20, 0), 1 - (t - tk) / 0.45)
        if t < PIANO_END:                                # the three keys the labels point at
            for k in (1, 40, 88):
                lit[k] = max(lit.get(k, 0), 0.6 * _ease((t - 2.0) / 0.4))
        for s in self.spots:
            if t >= s['at']:
                lit[s['k']] = 1.0
        for k, v in lit.items():
            if v <= 0 or k not in self.rect:
                continue
            x0, y0, x1, y1 = self.rect[k]
            d.rectangle([x0 - 2, y0 - 22 * v, x1 + 2, y1], outline=(255, 255, 255, int(255 * v)), width=6)
        return self._put(img, lay, a)

    def _loupes(self, img, t):
        lay = self._layer(); d = ImageDraw.Draw(lay)
        for s in self.spots:
            a = _ease((t - s['at']) / 0.35)
            if a <= 0:
                continue
            A = int(255 * a)
            X, Y = s['X'], s['Y']
            rr = 70 * (0.7 + 0.3 * a)
            kx = self.cx[s['k']]
            ky = self.KY + self.KH + 18
            d.line([(kx, ky), (X, Y - rr)], fill=(255, 255, 255, int(170 * a)), width=4)
            d.ellipse([X - rr, Y - rr, X + rr, Y + rr], outline=(255, 255, 255, A), width=8)
            d.ellipse([X - 40, Y - 40, X + 40, Y + 40], fill=tuple(s['rgb']) + (A,), outline=(11, 11, 11, A), width=4)
            lines = [f"this {s['word']}", f"{s['nm']} nm · {s['thz']} THz", f"note {s['name']}"]
            if s.get('plays'):        # 'whole painting': the harmony filter moved this note a little
                lines.append(f"moved to {s['plays']} to fit {s['key_name']}")
            tw = max(d.textlength(x, font=self.f_semi) for x in lines)
            bx = X - 110 - tw - 60 if X > self.W / 2 else X + 110
            bx = min(max(bx, 30), self.W - tw - 90)
            by = Y - 75
            if by + 75 * len(lines) + 30 > 0.8 * self.H - 20:      # low circle: the label sits above it
                by = Y - rr - 40 - (75 * len(lines) + 30)
            d.rounded_rectangle([bx, by, bx + tw + 60, by + 75 * len(lines) + 30], 24, fill=(11, 11, 11, int(235 * a)))
            for i, x in enumerate(lines):
                d.text((bx + 30, by + 18 + i * 75), x, font=self.f_semi,
                       fill=(tuple(max(c, 90) for c in s['rgb']) if i == 0 else
                             tuple(self.c_gold) if i == 3 else (255, 255, 255)) + (A,))
            nm = s['name']
            w = d.textlength(nm, font=self.f_semi)
            d.text((kx - w / 2, self.KY + self.KH + 40), nm, font=self.f_semi, fill=(255, 255, 255, A))
        return Image.alpha_composite(img, lay)

    def intro_frame(self, t):
        img = Image.fromarray(np.clip(self.base, 0, 255).astype(np.uint8)).convert('RGBA')
        img = self._put(img, self.L_HOOK, 1.0 if t < HOOK_END - 0.2 else 1 - _ease((t - HOOK_END + 0.2) / 0.3))
        pa = _ease((t - HOOK_END) / 0.3)
        img = self._keyboard(img, t, pa)
        img = self._put(img, self.L_PIANO_T, pa * (1 - _ease((t - PIANO_END + 0.15) / 0.3)))
        img = self._put(img, self.L_RANGE, pa * (1 - _ease((t - PIANO_END + 0.15) / 0.3)))
        img = self._put(img, self.L_DEMO_T, _ease((t - PIANO_END) / 0.3))
        if t >= WARM_AT:
            img = self._loupes(img, t)
        return np.asarray(img.convert('RGB'))

    def frame(self, t):
        if t >= T_MUSIC:
            return self._end_line(self._line_label(self._strip(self.r.frame(t), t), t), t)
        # hand over without the two texts on top of each other:
        # the opening fades out (7.25-7.6 s), then the title and legend fade in (7.6-8 s)
        plain = np.clip(self.base, 0, 255)
        if t >= T_MUSIC - 0.4:
            a = _ease((t - (T_MUSIC - 0.4)) / 0.4)
            return (plain * (1 - a) + self.r.frame(t).astype(np.float32) * a).astype(np.uint8)
        f = self.intro_frame(t)
        if t > T_MUSIC - 0.75:
            a = _ease((t - (T_MUSIC - 0.75)) / 0.35)
            f = (f.astype(np.float32) * (1 - a) + plain * a).astype(np.uint8)
        return f
