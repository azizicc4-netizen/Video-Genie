"""The 4K vertical Short. Style approved by the owner; see CLAUDE.md before changing anything here."""
import os
import subprocess
import threading

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import config
import style as stylemod
from colornote import name
from instruments import ROLES
from render_audio import no_window

FW, FH, FPS = 2160, 3840, 30
MAX_PH = 2752                                  # painting height of the approved Scream layout
GOLD = (244, 211, 94)
BG = 11
TEST_TIMES = [2.0, 15.0, 24.0, 31.5, 45.0, 58.0]
FADE = 340
_r = np.linspace(0, 1, FADE)
RAMP = (_r * _r * (3 - 2 * _r))[:, None, None].astype(np.float32)
_rb = np.linspace(1, 0, 200)
RAMP_B = (_rb * _rb * (3 - 2 * _rb))[:, None, None].astype(np.float32)


def _font(path, size):
    return ImageFont.truetype(path, size)


def fit_font(draw, text, path, size, max_w, min_size=60):
    """The approved size, smaller only if the text would not fit the frame."""
    f = _font(path, size)
    while draw.textlength(text, font=f) > max_w and size > min_size:
        size -= 5
        f = _font(path, size)
    return f


def ellipsize(draw, text, font, max_w):
    if draw.textlength(text, font=font) <= max_w:
        return text
    while text and draw.textlength(text + '…', font=font) > max_w:
        text = text[:-1]
    return text.rstrip() + '…'


def text_c(d, y, s, font, fill):
    w = d.textlength(s, font=font)
    d.text(((FW - w) / 2, y), s, font=font, fill=fill)


def blend(frame, layer, y, alpha):
    if alpha <= 0:
        return
    h = min(layer.shape[0], frame.shape[0] - y)
    a = layer[:h, :, 3:4] / 255.0 * alpha
    reg = frame[y:y + h]
    reg[:] = reg * (1 - a) + layer[:h, :, :3] * a


def active(events, t, rel=0.35):
    """Envelope 0..1 of a list of events at time t, and the notes sounding."""
    env, notes = 0.0, []
    for e in events:
        a, b = e['t'], e['t'] + e['dur']
        if a <= t < b:
            env = max(env, min(1.0, (t - a) / 0.12)); notes.append(e['note'])
        elif b <= t < b + 1.5:
            env = max(env, min(1.0, (b - a) / 0.12) * np.exp(-(t - b) / rel))
    return env, sorted(set(notes))


class Renderer:
    def __init__(self, proj, score):
        self.proj, self.score = proj, score
        self.T0, self.T1, self.END = score['T0'], score['T1'], score['END']
        self.tracks = score['tracks']
        self.pinfo = {int(k): v for k, v in score['parts'].items()}
        self.beat = 60.0 / score.get('bpm', 60)
        self.pev = {}
        for tr in self.tracks:
            for e in tr['events']:
                self.pev.setdefault(e['p'], []).append(e)
        st = self.st = stylemod.get(proj)
        self.bg = stylemod.rgb(st['bg'])
        self.BGA = np.array(self.bg, np.float32)
        self.c_title = stylemod.rgb(st['title_color'])
        self.c_artist = stylemod.rgb(st['artist_color'])
        self.c_text = stylemod.rgb(st['text_color'])
        self.c_footer = stylemod.rgb(st['footer_color'])
        self.p_title = stylemod.font_path(st['title_font'], config.FONT_TITLE)
        self.method_on_top = st.get('heading') == 'footer' and bool(st['footer'])
        self.p_artist = stylemod.font_path(st['artist_font'], config.FONT_MEDIUM)
        if st['text_font'] == 'Inter':          # the approved mix of Inter weights
            reg, med, semi = config.FONT_REGULAR, config.FONT_MEDIUM, config.FONT_SEMIBOLD
        else:
            reg = med = semi = stylemod.font_path(st['text_font'], config.FONT_REGULAR)
        self.p_footer = stylemod.font_path(st['footer_font'], config.FONT_REGULAR)
        self.f_line = _font(reg, 70)
        self.f_leg = _font(reg, 50)
        self.f_row = _font(med, 54)
        self.f_note = _font(semi, 54)
        self.f_head = _font(semi, 46)
        self._layout()
        self.radar = score.get('scan') == 'radar'
        if self.radar:                   # 360° scan: pixel positions around the picture's centre
            yy, xx = np.mgrid[0:self.PH, 0:self.PW].astype(np.float32)
            self.RX, self.RY = xx - (self.PW - 1) / 2, yy - (self.PH - 1) / 2
            self.RR = np.hypot(self.RX, self.RY)
            self.RA = ((np.arctan2(self.RX, -self.RY) / (2 * np.pi)) % 1.0).astype(np.float32)
            # the line reaches as far as the marked parts do (e.g. the edge of the Earth), never into the text
            H, W = proj.shape
            far = 0.0
            for i in self.pinfo:
                m = proj.raw_mask(i)
                if m.any():
                    ys, xs = np.where(m[::4, ::4])
                    far = max(far, float(np.hypot(xs * 4 - (W - 1) / 2, ys * 4 - (H - 1) / 2).max()))
            self.RMAX = min(far * self.PW / W + 10, min(self.PW, self.PH) / 2) if far else min(self.PW, self.PH) / 2
        self._static()
        self._masks()
        self.INTRO = self._intro_layer()
        self.END_L = self._end_layer()
        self.FOOT = self._footer_layer()
        self._panel_cache = {}

    def dim(self, a):
        """The text colour mixed toward the background (the approved greys: 225, 235, 150 on white)."""
        return tuple(int(round(c * (1 - a) + b * a)) for c, b in zip(self.c_text, self.bg))

    # ---------- layout ----------
    def _layout(self):
        im = Image.open(self.proj.painting_path).convert('RGB')
        w, h = im.size
        PW, PH = FW, round(FW * h / w)
        if PH > MAX_PH:                        # tall painting: same height as the approved layout
            PH, PW = MAX_PH, round(MAX_PH * w / h)
        self.PW, self.PH = PW, PH
        # Bottom-aligned like the approved Scream, where the bottom 20% of the frame (Shorts buttons)
        # covers 28% of the painting. A wide painting is lifted so no more of it than that is covered.
        cover = FH // 5
        self.lift = max(0, cover - round(PH * cover / MAX_PH))
        self.PX, self.PY = (FW - PW) // 2, FH - PH - self.lift
        self.dy = self.PY - (FH - MAX_PH)      # text sits low, close to the painting
        # Many parts: the legend / NOW PLAYING panel need more room than in The Scream (5 parts).
        # Then the whole text block moves up just enough that it never covers the painting.
        n = len(self.tracks)
        legend = 192 + ((n + 1 + 1) // 2 - 1) * 66 + 60
        panel = 80 + (66 if n <= 6 else 58) * max(n - 1, 0) + 60
        self.dy -= max(0, max(legend, panel) - ((FH - MAX_PH) - 655))   # 433 px of room in The Scream
        self.INTRO_Y = 655 + self.dy
        self.paint = np.asarray(im.resize((PW, PH), Image.LANCZOS)).astype(np.float32)

    def _static(self):
        base = np.zeros((FH, FW, 3), np.float32) + self.BGA
        base[self.PY:self.PY + self.PH, self.PX:self.PX + self.PW] = self.paint
        top = Image.new('RGB', (FW, self.PY), self.bg)
        d = ImageDraw.Draw(top)
        if self.method_on_top:         # the owner's choice: the method line as the big text
            self._title(d, self.st['footer'].upper(), 215 + self.dy)
            sub = '  ·  '.join(x for x in [self.proj.title, self.proj.artist, self.proj.year] if x)
        else:
            self._title(d, self.proj.title.upper(), 215 + self.dy)
            sub = self.proj.artist_line
        text_c(d, 525 + self.dy, sub, fit_font(d, sub, self.p_artist, 92, FW - 200), self.c_artist)
        base[:self.PY] = np.asarray(top).astype(np.float32)
        self.base = base

    def _title(self, d, title, y):
        """Anton 245 px as approved. A long title gets smaller (not below 190 px), then two lines,
        keeping its bottom where the one-line title's bottom is (just above the artist line)."""
        max_w = FW - 200
        col = self.c_title
        f = _font(self.p_title, 245)
        if d.textlength(title, font=f) <= max_w:
            text_c(d, y, title, f, col)
            return
        bottom = y + d.textbbox((0, 0), 'HX', font=f)[3]
        for size in range(240, 185, -5):
            f = _font(self.p_title, size)
            if d.textlength(title, font=f) <= max_w:
                text_c(d, bottom - d.textbbox((0, 0), 'HX', font=f)[3], title, f, col)
                return
        words = title.split()
        best = None
        for k in range(1, len(words)):                 # the most even split into two lines
            l1, l2 = ' '.join(words[:k]), ' '.join(words[k:])
            w = max(d.textlength(l1, font=f), d.textlength(l2, font=f))
            if best is None or w < best[0]:
                best = (w, l1, l2)
        lines = [best[1], best[2]] if best else [title]
        size = 190
        while size > 80:
            f = _font(self.p_title, size)
            if all(d.textlength(t, font=f) <= max_w for t in lines):
                break
            size -= 5
        lh = int(size * 1.02)
        ink = d.textbbox((0, 0), 'HX', font=f)[3]
        for n, t in enumerate(lines):
            text_c(d, bottom - ink - (len(lines) - 1 - n) * lh, t, f, col)

    def _disp_mask(self, m, blur=5):
        im = Image.fromarray((m * 255).astype(np.uint8)).resize((self.PW, self.PH), Image.BILINEAR)
        im = im.filter(ImageFilter.GaussianBlur(blur))
        return np.asarray(im).astype(np.float32) / 255.0

    def _masks(self):
        self.GM = {}       # part -> glow mask near the line
        self.FOCAL = []    # (part, bbox, mask crop) for focal parts
        self.BEATS = [i for i, v in self.pinfo.items() if v['role'] == 'heartbeat' and 'beat0' in v]
        has_focal = any(v['role'] == 'focal' and 'on' in v for v in self.pinfo.values())
        for i, v in self.pinfo.items():
            role = v['role']
            if 'on' not in v:
                continue
            m = self.proj.mask(i)
            blur = ROLES[role]['blur']
            if role in ('chords', 'pad2', 'strokes', 'hits'):
                self.GM[i] = self._disp_mask(m, blur)
            elif role == 'focal' or (role == 'heartbeat' and not has_focal):
                dm = self._disp_mask(m, blur)
                fy, fx = np.where(dm > 0.02)
                if fy.size:
                    bb = (fy.min(), fy.max() + 1, fx.min(), fx.max() + 1)
                    self.FOCAL.append((i, bb, dm[bb[0]:bb[1], bb[2]:bb[3]][..., None]))

    # ---------- text layers ----------
    def _intro_layer(self):
        im = Image.new('RGBA', (FW, 520), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        white = self.c_text + (255,)
        text_c(d, 20, 'Every colour has a frequency.', self.f_line, white)
        text_c(d, 92, 'Here, every frequency becomes a note.', self.f_line, white)
        n = len(self.tracks)
        for i, tr in enumerate(self.tracks):
            cx = 330 if i % 2 == 0 else 1180
            y = 192 + (i // 2) * 66
            d.ellipse((cx, y + 18, cx + 28, y + 46), fill=tuple(tr['color']) + (255,))
            txt = ellipsize(d, f"{tr['name']}  →  {tr['instrument']}", self.f_leg, 780)
            d.text((cx + 50, y), txt, font=self.f_leg, fill=self.dim(0.123) + (255,))
        cx = 330 if n % 2 == 0 else 1180
        d.text((cx + 50, 192 + (n // 2) * 66),
               'black, white = no note' if any(t['role'] == 'white' for t in self.tracks) else 'black = no note', font=self.f_leg, fill=self.dim(0.43) + (255,))
        return np.asarray(im).astype(np.float32)

    def _panel(self, state):
        if state in self._panel_cache:
            return self._panel_cache[state]
        step = 66 if len(self.tracks) <= 6 else 58
        im = Image.new('RGBA', (FW, 80 + step * max(len(state), 1) + 20), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        text_c(d, 10, 'N O W    P L A Y I N G', self.f_head, self.c_artist + (255,))
        y = 80
        for k, txt in state:
            tr = self.tracks[k]
            col = tuple(tr['color'])
            d.ellipse((300, y + 19, 328, y + 47), fill=col + (255,))
            w = d.textlength(txt, font=self.f_note)
            lab = ellipsize(d, f"{tr['name']} · {tr['instrument']}", self.f_row, FW - 300 - w - 420)
            d.text((360, y), lab, font=self.f_row, fill=self.dim(0.082) + (255,))
            d.text((FW - 300 - w, y), txt, font=self.f_note, fill=col + (255,))
            y += step
        arr = np.asarray(im).astype(np.float32)
        self._panel_cache[state] = arr
        return arr

    def _end_layer(self):
        im = Image.new('RGBA', (FW, 520), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        text_c(d, 60, 'Which painting should I', self.f_line, self.c_text + (255,))
        text_c(d, 150, 'turn into music next?', self.f_line, self.c_text + (255,))
        return np.asarray(im).astype(np.float32)

    def _footer_layer(self):
        """The user's line about the method, just under the text block, where the top of the painting
        has melted into the background (always above the Shorts buttons at the bottom)."""
        txt = self.st['footer']
        if not txt or self.method_on_top:              # already shown as the big text
            return None
        im = Image.new('RGBA', (FW, 200), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        max_w = FW - 260
        size = 48
        f = _font(self.p_footer, size)
        lines = [txt]
        if d.textlength(txt, font=f) > max_w:            # two even lines, smaller if still too long
            words = txt.split()
            best = None
            for k in range(1, len(words)):
                l1, l2 = ' '.join(words[:k]), ' '.join(words[k:])
                w = max(d.textlength(l1, font=f), d.textlength(l2, font=f))
                if best is None or w < best[0]:
                    best = (w, [l1, l2])
            if best:
                lines = best[1]
            while size > 30 and any(d.textlength(t, font=f) > max_w for t in lines):
                size -= 2
                f = _font(self.p_footer, size)
        lh = int(size * 1.3)
        for n, t in enumerate(lines):
            text_c(d, 10 + n * lh, t, f, self.c_footer + (255,))
        h = 10 + len(lines) * lh + 10
        return np.asarray(im).astype(np.float32)[:h]

    def _track_text(self, tr, t, notes):
        if not tr['rhythm']:
            return '  '.join(name(n) for n in notes)
        for i in tr['parts']:
            v = self.pinfo.get(i, {})
            if v.get('role') == 'heartbeat' and 'on' in v and v['on'] <= t <= v['off'] + 0.5:
                return 'heartbeat'
            if v.get('role') == 'white':
                return 'white · no note'
        return 'no colour'

    def _radar(self, f, turn, t):
        """The 360° scan: a line from the centre, turning clockwise from 12 o'clock; parts glow near it."""
        PX, PY, PW, PH = self.PX, self.PY, self.PW, self.PH
        d = (self.RA - turn + 0.5) % 1.0 - 0.5                 # turn between each pixel and the line
        arc = np.abs(d) * (2 * np.pi) * self.RR                # the same distance in pixels, along the circle
        near = arc < 170
        reg = f[PY:PY + PH, PX:PX + PW]
        if self.GM and near.any():
            g = np.where(near, np.exp(-(arc / 75.0) ** 2), 0).astype(np.float32)
            w = np.zeros((PH, PW), np.float32)
            for i, gm in self.GM.items():
                role = self.pinfo[i]['role']
                env, _ = active(self.pev.get(i, []), t, rel=0.2 if role == 'hits' else 0.25)
                if env > 0:
                    w = np.maximum(w, gm * (env * ROLES[role]['glow']))
            a = (w * g)[..., None]
            reg[:] = reg + (255 - reg) * a
        # the line itself, with a soft halo (from the centre to the edge of the picture)
        th = 2 * np.pi * turn
        ux, uy = np.sin(th), -np.cos(th)
        along = self.RX * ux + self.RY * uy
        perp = np.abs(self.RX * uy - self.RY * ux)
        on = (along > 0) & (along < self.RMAX) & (perp < 28)
        ha = np.where(on, np.exp(-(perp / 10.0) ** 2) * 0.35, 0)
        ha[on & (perp < 3)] = 0.92
        ha = ha.astype(np.float32)[..., None]
        reg[:] = reg * (1 - ha) + 255 * ha

    def painting_only(self):
        """The painting with its melted edges and no text (for the opening), and where the text block ends."""
        f = self.base.copy()
        f[:self.PY] = self.BGA
        BGA, PY = self.BGA, self.PY
        f[PY:PY + FADE] = BGA + (f[PY:PY + FADE] - BGA) * RAMP
        if self.lift:
            e = PY + self.PH
            f[e - 200:e] = BGA + (f[e - 200:e] - BGA) * RAMP_B
        return f, PY + int(FADE * 0.3)

    # ---------- one frame ----------
    def frame(self, t):
        T0, T1, END = self.T0, self.T1, self.END
        PX, PY, PW, PH = self.PX, self.PY, self.PW, self.PH
        f = self.base.copy()
        ia = 1.0 if t < 19 else max(0.0, 20 - t)
        blend(f, self.INTRO, self.INTRO_Y, ia)
        if 20 <= t < T1 + 0.3:
            rows = []
            for k, tr in enumerate(self.tracks):
                env, notes = active(tr['events'], t)
                if notes:
                    rows.append((k, self._track_text(tr, t, notes)))
            pa = min(1.0, (t - 20) / 0.6)
            blend(f, self._panel(tuple(rows)), self.INTRO_Y, pa)
        if t >= T1 + 0.5:
            blend(f, self.END_L, self.INTRO_Y, min(1.0, (t - T1 - 0.5) / 0.8))

        # glow + scan line
        if T0 <= t <= T1 and self.radar:
            self._radar(f, (t - T0) / (T1 - T0), t)
        elif T0 <= t <= T1:
            lx = (t - T0) / (T1 - T0) * PW
            x0, x1 = int(max(0, lx - 170)), int(min(PW, lx + 170))
            if x1 > x0:
                xs = np.arange(x0, x1)
                g = np.exp(-((xs - lx) / 75.0) ** 2)[None, :, None]
                w = np.zeros((PH, x1 - x0, 1), np.float32)
                for i, gm in self.GM.items():
                    role = self.pinfo[i]['role']
                    env, _ = active(self.pev.get(i, []), t, rel=0.2 if role == 'hits' else 0.25)
                    if env > 0:
                        w = np.maximum(w, gm[:, x0:x1, None] * env * ROLES[role]['glow'])
                reg = f[PY:PY + PH, PX + x0:PX + x1]
                reg[:] = reg + (255 - reg) * w * g
            # the line itself, with a soft halo
            hx = np.arange(max(0, int(lx) - 28), min(PW, int(lx) + 29))
            if hx.size:
                ha = np.exp(-((hx - lx) / 10.0) ** 2) * 0.35
                ha[np.abs(hx - lx) < 3] = 0.92
                reg2 = f[PY:PY + PH, PX + hx[0]:PX + hx[-1] + 1]
                reg2[:] = reg2 * (1 - ha[None, :, None]) + 255 * ha[None, :, None]
        # focal glow: voices, plus a pulse on every heartbeat
        hb = 0.0
        for i in self.BEATS:
            v = self.pinfo[i]
            if v['on'] <= t <= v['off'] + 0.6:
                ph = (t - v['beat0']) % self.beat
                hb = max(hb, 0.12 * np.exp(-ph / 0.18))
        for i, bb, crop in self.FOCAL:
            if self.pinfo[i]['role'] == 'focal':
                fe, _ = active(self.pev.get(i, []), t, rel=0.8)
                s = max(fe * 0.28, 0) + hb
            else:
                s = hb * 0.6                      # no face to pulse: the dark figure pulses itself
            if s > 0:
                r = f[PY + bb[0]:PY + bb[1], PX + bb[2]:PX + bb[3]]
                r[:] = r + (255 - r) * crop * min(s, 0.45)
        # soft top edge: the painting melts into the black
        BGA = self.BGA
        f[PY:PY + FADE] = BGA + (f[PY:PY + FADE] - BGA) * RAMP
        if self.lift:                              # a lifted painting also melts into the black below
            e = PY + PH
            f[e - 200:e] = BGA + (f[e - 200:e] - BGA) * RAMP_B
        if self.FOOT is not None:
            blend(f, self.FOOT, PY + 6, 1.0)
        # fade out the last 0.8 s
        if t > END - 0.8:
            f *= max(0.0, (END - t) / 0.8)
        return np.clip(f, 0, 255).astype(np.uint8)


def make_renderer(proj, score):
    """The renderer for the painting's mode, and its 6 preview times."""
    if score.get('mode') == 'whole':
        import render_whole
        r, times = render_whole.WholeRenderer(proj, score), render_whole.TEST_TIMES
    else:
        r, times = Renderer(proj, score), TEST_TIMES
    if score.get('intro'):                     # the opening that explains the idea (first 8 s)
        import intro
        return intro.IntroRenderer(r, score), intro.TEST_TIMES
    return r, times


def test_frames(proj, score, log=print):
    r, times = make_renderer(proj, score)
    out = []
    for t in times:
        p = proj.work(f'test_{int(t * 10)}.png')
        Image.fromarray(r.frame(t)).resize((540, 960), Image.LANCZOS).save(p)
        out.append(p)
        log(f'frame at {t:g} s')
    return out


def full_video(proj, score, audio, out, progress=None, cancel=None):
    """Render the 4K Short. progress(i, n) is called as frames are written; cancel is an Event."""
    r, _ = make_renderer(proj, score)
    END = score['END']
    tmp = out + '.part.mp4'
    cmd = [config.FFMPEG, '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
           '-s', f'{FW}x{FH}', '-r', str(FPS), '-i', '-', '-i', audio,
           '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-preset', 'veryfast',
           # YouTube's recommended bitrate for 4K 30 fps (35-45 Mbps), so it keeps the 4K quality
           '-b:v', '40M', '-minrate', '35M', '-maxrate', '50M', '-bufsize', '100M', '-x264-params', 'nal-hrd=vbr',
           '-pix_fmt', 'yuv420p', '-profile:v', 'high', '-level', '5.1',
           '-c:a', 'aac', '-b:a', '256k', '-t', str(END), '-movflags', '+faststart', tmp]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, **no_window())
    err = []
    th = threading.Thread(target=lambda: err.append(p.stderr.read()), daemon=True)
    th.start()
    n = int(END * FPS)
    try:
        for i in range(n):
            if cancel is not None and cancel.is_set():
                raise InterruptedError('cancelled')
            p.stdin.write(r.frame(i / FPS).tobytes())
            if progress:
                progress(i + 1, n)
        p.stdin.close()
        p.wait()
    except BaseException:
        p.kill()
        p.wait()
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    th.join(5)
    if p.returncode != 0:
        raise RuntimeError('ffmpeg failed: ' + (err[0].decode(errors='replace') if err else ''))
    os.replace(tmp, out)
    return out
