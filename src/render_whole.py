"""The 4K Short for 'whole painting' mode: no scan line; each colour group lights up on its own notes.

Same look as the approved style (fonts, colours, background, text low and close to the painting), with the
owner's rules for this mode: the sentence stays the whole video, legend 0-20 s, NOW PLAYING with a live
level bar from 20 s, the end question after 57 s. The painting never moves and its colours never change:
pixels only brighten, keeping their hue, never reaching white.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import config
import style as stylemod
import whole
from colornote import name
from render_video import FW, FH, MAX_PH, Renderer, _font, active, blend, ellipsize, fit_font, text_c

TEST_TIMES = [2.0, 15.0, 24.0, 31.5, 45.0, 58.0]   # the same moments as the scan mode
LEG_STEP = 66


def _ramp(n, up=True):
    r = np.linspace(0, 1, n) if up else np.linspace(1, 0, n)
    return (r * r * (3 - 2 * r))[:, None, None].astype(np.float32)


class WholeRenderer:
    _title = Renderer._title           # the approved title (shrinks, then two lines)
    dim = Renderer.dim

    def __init__(self, proj, score, env=None):
        self.proj, self.score = proj, score
        self.T0, self.T1, self.END = score['T0'], score['T1'], score['END']
        self.tracks = score['tracks']
        self.groups = {g['id']: g for g in score['groups']}
        self.style = score['style']
        st = self.st = stylemod.get(proj)
        self.bg = stylemod.rgb(st['bg'])
        self.BGA = np.array(self.bg, np.float32)
        self.c_title = stylemod.rgb(st['title_color'])
        self.c_artist = stylemod.rgb(st['artist_color'])
        self.c_text = stylemod.rgb(st['text_color'])
        self.p_title = stylemod.font_path(st['title_font'], config.FONT_TITLE)
        self.p_artist = stylemod.font_path(st['artist_font'], config.FONT_MEDIUM)
        if st['text_font'] == 'Inter':
            reg, med, semi = config.FONT_REGULAR, config.FONT_MEDIUM, config.FONT_SEMIBOLD
        else:
            reg = med = semi = stylemod.font_path(st['text_font'], config.FONT_REGULAR)
        self.f_line = _font(reg, 70)
        self.f_leg = _font(reg, 50)
        self.f_row = _font(med, 52)
        self.f_note = _font(semi, 52)
        self.f_head = _font(semi, 46)
        self.env = env if env is not None else whole.envelopes(proj, score)
        # every group, sounding or not (black in piano mode is silent but still in the legend)
        self.rows = []
        for g in score['groups']:
            tr = next((t for t in self.tracks if t['group'] == g['id']), None)
            self.rows.append(dict(g=g, tr=tr, color=tuple(whole.dot_colour(g)), name=g['name'],
                                  label=whole.label(g, self.style)))
        self._layout()
        self._static()
        self._glow_masks()
        self.TEXT = self._text_layer()
        self.LEGEND = self._legend_layer()
        self.END_L = self._end_layer()
        self._row_cache = {}

    # ---------- layout ----------
    def _layout(self):
        im = Image.open(self.proj.painting_path).convert('RGB')
        w, h = im.size
        PW, PH = FW, round(FW * h / w)
        self.landscape = w > h
        if PH > MAX_PH:                            # tall painting: the approved height, centred
            PH, PW = MAX_PH, round(MAX_PH * w / h)
        self.PW, self.PH = PW, PH
        self.PX = (FW - PW) // 2
        if self.landscape:                         # bottom of the painting ~560 px above the frame bottom
            self.PY = FH - 560 - PH
            self.fade_top, self.fade_bot = 190, 150
        else:                                      # portrait: bottom-aligned
            self.PY = FH - PH
            self.fade_top, self.fade_bot = 340, 0
        # text block, sitting low, just above the painting (its lowest line on the melted top edge)
        n = len(self.rows)
        bottom = self.PY + int(self.fade_top * 0.3)   # the lowest line, on the melted top edge
        gaps = (310, 115, 195)                     # title, artist line, the sentence
        self.step = LEG_STEP if n <= 6 else 58
        for _ in range(2):
            legend = 30 + ((n + 1) // 2) * LEG_STEP
            panel = 80 + self.step * n + 10
            self.list_h = max(legend, panel)
            if sum(gaps) + self.list_h <= bottom - 150:
                break
            gaps, self.step = (285, 105, 185), min(self.step, 60)     # tall painting: a little tighter
            self.f_row = _font(self.f_row.path, 48)
            self.f_note = _font(self.f_note.path, 48)
        self.y0 = max(150, bottom - sum(gaps) - self.list_h)
        self.Y_ART = self.y0 + gaps[0]
        self.Y_LINE = self.Y_ART + gaps[1]
        self.Y_LIST = self.Y_LINE + gaps[2]
        self.paint = np.asarray(im.resize((PW, PH), Image.LANCZOS)).astype(np.float32)

    def _static(self):
        base = np.zeros((FH, FW, 3), np.float32) + self.BGA
        base[self.PY:self.PY + self.PH, self.PX:self.PX + self.PW] = self.paint
        top = Image.new('RGB', (FW, self.PY), self.bg)
        d = ImageDraw.Draw(top)
        self._title(d, self.proj.title.upper(), self.y0)
        sub = self.proj.artist_line
        text_c(d, self.Y_ART, sub, fit_font(d, sub, self.p_artist, 92, FW - 200), self.c_artist)
        base[:self.PY] = np.asarray(top).astype(np.float32)
        self.base = base

    # ---------- glow ----------
    def _glow_masks(self):
        """Soft mask of each group at video size (smoothed so JPEG blocks never show) + a wide halo."""
        lab = whole.label_image(self.paint.astype(np.uint8), self.score)
        self.MASK, self.HALO, self.K = {}, {}, {}
        hs = (self.PW // 4, self.PH // 4)
        for tr in self.tracks:
            gid = tr['group']
            m = Image.fromarray(((lab == gid) * 255).astype(np.uint8))
            m = m.filter(ImageFilter.GaussianBlur(3))
            self.MASK[gid] = np.asarray(m).astype(np.float32) / 255.0
            small = m.resize(hs, Image.BILINEAR).filter(ImageFilter.GaussianBlur(10))
            self.HALO[gid] = np.asarray(small).astype(np.float32) / 255.0
            g = self.groups[gid]
            vel = np.mean([e['vel'] for e in tr['events']]) if tr['events'] else 40
            self.K[gid] = (0.18 + 0.5 * vel / 127) * (1 - 0.7 * min(g['area'] / 0.4, 1))
        self.HALO_COL = {tr['group']: np.array(tr['color'], np.float32) for tr in self.tracks}

    def _glow(self, f, i):
        PX, PY, PW, PH = self.PX, self.PY, self.PW, self.PH
        G = np.zeros((PH, PW), np.float32)
        halo = np.zeros((PH // 4, PW // 4, 3), np.float32)
        any_ = False
        for tr in self.tracks:
            e = self.env.get(tr['file'])
            if e is None or i >= len(e['level']):
                continue
            k = self.K[tr['group']] * (0.25 * e['level'][i] + 0.9 * e['attack'][i])
            if k <= 0.004:
                continue
            any_ = True
            G += self.MASK[tr['group']] * k
            halo += self.HALO[tr['group']][..., None] * (k * self.HALO_COL[tr['group']] * 0.10)
        if not any_:
            return
        h = np.asarray(Image.fromarray(np.clip(halo, 0, 255).astype(np.uint8)).resize((PW, PH), Image.BILINEAR),
                       np.float32)
        reg = f[PY:PY + PH, PX:PX + PW]
        reg[:] = np.minimum(self.paint * (1.0 + G)[..., None] + h, 246)     # brighter, same hue, never white

    # ---------- text ----------
    def _text_layer(self):
        im = Image.new('RGBA', (FW, 200), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        white = self.c_text + (255,)
        second = ('Here, the whole painting plays one piano.' if self.style == 'piano'
                  else 'Here, the whole painting plays at once.')
        text_c(d, 10, 'Every colour has a frequency.', self.f_line, white)
        text_c(d, 92, second, self.f_line, white)
        return np.asarray(im).astype(np.float32)

    def _legend_layer(self):
        n = len(self.rows)
        im = Image.new('RGBA', (FW, 40 + ((n + 1) // 2) * LEG_STEP), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for i, r in enumerate(self.rows):
            cx = 250 if i % 2 == 0 else 1150
            y = 10 + (i // 2) * LEG_STEP
            d.ellipse((cx, y + 18, cx + 28, y + 46), fill=r['color'] + (255,))
            txt = f"{r['name']}  →  {r['label']}"
            if r['g']['kind'] == 'black':
                txt += ' (no note)'
            d.text((cx + 50, y), ellipsize(d, txt, self.f_leg, 840), font=self.f_leg, fill=self.dim(0.123) + (255,))
        return np.asarray(im).astype(np.float32)

    def _row_text(self, k, notes_txt):
        key = (k, notes_txt)
        if key in self._row_cache:
            return self._row_cache[key]
        r = self.rows[k]
        im = Image.new('RGBA', (FW, self.step), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.ellipse((230, 15, 256, 41), fill=r['color'] + (255,))
        lab = ellipsize(d, f"{r['name']} · {r['label']}", self.f_row, 860)
        d.text((285, 0), lab, font=self.f_row, fill=self.dim(0.082) + (255,))
        w = d.textlength(notes_txt, font=self.f_note)
        d.text((FW - 230 - w, 0), notes_txt, font=self.f_note, fill=r['color'] + (255,))
        arr = np.asarray(im).astype(np.float32)
        self._row_cache[key] = arr
        return arr

    def _panel(self, f, t, i, alpha):
        head = self._row_cache.get('head')
        if head is None:
            im = Image.new('RGBA', (FW, 70), (0, 0, 0, 0))
            text_c(ImageDraw.Draw(im), 5, 'N O W    P L A Y I N G', self.f_head, self.c_artist + (255,))
            head = self._row_cache['head'] = np.asarray(im).astype(np.float32)
        blend(f, head, self.Y_LIST, alpha)
        y = self.Y_LIST + 80
        for k, r in enumerate(self.rows):
            tr = r['tr']
            if tr is None:
                txt = 'silence'
            elif r['g']['kind'] == 'black':
                txt = 'no note'
            else:
                _, notes = active(tr['events'], t)
                txt = '  '.join(name(x) for x in notes[:6])
            blend(f, self._row_text(k, txt), y, alpha)
            e = self.env.get(tr['file']) if tr else None
            if e is not None:                       # live level bar, in the group's colour
                bx, bw, bh = 1160, 300, 14
                yy = y + 26
                f[yy:yy + bh, bx:bx + bw] = f[yy:yy + bh, bx:bx + bw] * (1 - 0.18 * alpha) + 255 * 0.18 * alpha * 0.35
                v = float(e['bar'][min(i, len(e['bar']) - 1)])
                fw = int(bw * v)
                if fw > 0:
                    c = np.array(r['color'], np.float32)
                    f[yy:yy + bh, bx:bx + fw] = f[yy:yy + bh, bx:bx + fw] * (1 - alpha) + c * alpha
            y += self.step

    def _end_layer(self):
        im = Image.new('RGBA', (FW, 220), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        text_c(d, 20, 'Which painting should I', self.f_line, self.c_text + (255,))
        text_c(d, 110, 'turn into music next?', self.f_line, self.c_text + (255,))
        return np.asarray(im).astype(np.float32)

    def painting_only(self):
        """The painting with its melted edges and no text (for the opening), and where the text block ends."""
        f = self.base.copy()
        f[:self.PY] = self.BGA
        PY, PH, BGA, ft = self.PY, self.PH, self.BGA, self.fade_top
        f[PY:PY + ft] = BGA + (f[PY:PY + ft] - BGA) * _ramp(ft)
        if self.fade_bot:
            e, fb = PY + PH, self.fade_bot
            f[e - fb:e] = BGA + (f[e - fb:e] - BGA) * _ramp(fb, False)
        return f, PY + int(ft * 0.3)

    # ---------- one frame ----------
    def frame(self, t):
        i = int(round(t * 30))
        f = self.base.copy()
        self._glow(f, i)
        PY, PH, BGA = self.PY, self.PH, self.BGA
        ft = self.fade_top
        f[PY:PY + ft] = BGA + (f[PY:PY + ft] - BGA) * _ramp(ft)
        if self.fade_bot:
            e = PY + PH
            fb = self.fade_bot
            f[e - fb:e] = BGA + (f[e - fb:e] - BGA) * _ramp(fb, False)
        # the sentence: the whole video, until the music ends
        blend(f, self.TEXT, self.Y_LINE, 1.0 if t < 57 else max(0.0, 1 - (t - 57) / 0.5))
        if t < 20:
            blend(f, self.LEGEND, self.Y_LIST, 1.0 if t < 19 else max(0.0, 20 - t))
        elif t < 57.3:
            self._panel(f, t, i, min(1.0, (t - 20) / 0.6) * (1.0 if t < 56.8 else max(0.0, (57.3 - t) / 0.5)))
        if t >= 57:
            blend(f, self.END_L, self.Y_LINE + 40, min(1.0, (t - 57) / 0.8))
        if t > self.END - 0.8:
            f *= max(0.0, (self.END - t) / 0.8)
        return np.clip(f, 0, 255).astype(np.uint8)
