import json, os, sys, subprocess
import config
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from regions import MASKS, IMG
from colornote import name

D = json.load(open(config.work('events.json')))
EV, T0, T1, END = D['events'], D['T0'], D['T1'], D['END']
FW, FH, FPS = 2160, 3840, 30
PW, PH = 2160, 2752
PY = FH - PH                                   # painting top (1088)
GOLD = (244, 211, 94)

A = config.FONT_TITLE
IM = config.FONT_MEDIUM
IR = config.FONT_REGULAR
ISB = config.FONT_SEMIBOLD
f_title = ImageFont.truetype(A, 245)
f_sub = ImageFont.truetype(IM, 92)
f_line = ImageFont.truetype(IR, 70)
f_leg = ImageFont.truetype(IR, 50)
f_row = ImageFont.truetype(IM, 54)
f_note = ImageFont.truetype(ISB, 54)
f_head = ImageFont.truetype(ISB, 46)

PART = {  # label, instrument, colour
    'sky': ('Sky', 'strings', (255, 122, 47)),
    'water': ('Water', 'choir', (110, 170, 255)),
    'rail': ('Railing', 'pizzicato', GOLD),
    'face': ('Face', 'voices', (242, 201, 160)),
    'drums': ('Figures', 'drums', (200, 200, 200)),
}

# ---------- static layers ----------
paint = np.asarray(Image.fromarray(IMG).resize((PW, PH), Image.LANCZOS)).astype(np.float32)


def disp_mask(m, blur=5):
    im = Image.fromarray((m * 255).astype(np.uint8)).resize((PW, PH), Image.BILINEAR)
    im = im.filter(ImageFilter.GaussianBlur(blur))
    return (np.asarray(im).astype(np.float32) / 255.0)


GM = {'sky': disp_mask(MASKS['sky'] | MASKS['border']), 'water': disp_mask(MASKS['water']),
      'rail': disp_mask(MASKS['rail']), 'people': disp_mask(MASKS['people'], 8)}
FACE = disp_mask(MASKS['face'], 14)
fy, fx = np.where(FACE > 0.02)
FB = (fy.min(), fy.max() + 1, fx.min(), fx.max() + 1)
FACE_C = FACE[FB[0]:FB[1], FB[2]:FB[3]][..., None]

base = np.zeros((FH, FW, 3), np.float32) + 11
base[PY:, :, :] = paint


def text_c(d, y, s, font, fill):
    w = d.textlength(s, font=font)
    d.text(((FW - w) / 2, y), s, font=font, fill=fill)


top = Image.new('RGB', (FW, PY), (11, 11, 11))
d = ImageDraw.Draw(top)
text_c(d, 215, config.TITLE, f_title, (255, 255, 255))
text_c(d, 525, config.ARTIST_LINE, f_sub, GOLD)
TOP = np.asarray(top).astype(np.float32)
base[:PY] = TOP


def intro_layer():
    im = Image.new('RGBA', (FW, 520), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    text_c(d, 20, 'Every colour has a frequency.', f_line, (255, 255, 255, 255))
    text_c(d, 92, 'Here, every frequency becomes a note.', f_line, (255, 255, 255, 255))
    items = ['sky', 'water', 'rail', 'face', 'drums']
    for i, k in enumerate(items):
        lab, ins, col = PART[k]
        cx = 330 if i % 2 == 0 else 1180
        y = 192 + (i // 2) * 66
        if i == 4:
            cx = 330
        d.ellipse((cx, y + 18, cx + 28, y + 46), fill=col + (255,))
        d.text((cx + 50, y), f'{lab}  →  {ins}', font=f_leg, fill=(225, 225, 225, 255))
    d.text((1180 + 50, 192 + 2 * 66), 'black = no note', font=f_leg, fill=(150, 150, 150, 255))
    return np.asarray(im).astype(np.float32)


INTRO = intro_layer()
INTRO_Y = 655
_panel_cache = {}


def active(part, t, rel=0.35):
    """Envelope 0..1 of the part at time t, and the notes sounding."""
    env, notes = 0.0, []
    for e in EV[part]:
        a, b = e['t'], e['t'] + e['dur']
        if a <= t < b:
            env = max(env, min(1.0, (t - a) / 0.12)); notes.append(e['note'])
        elif b <= t < b + 1.5:
            env = max(env, min(1.0, (b - a) / 0.12) * np.exp(-(t - b) / rel))
    return env, sorted(set(notes))


def panel(state):
    if state in _panel_cache:
        return _panel_cache[state]
    im = Image.new('RGBA', (FW, 520), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    text_c(d, 10, 'N O W    P L A Y I N G', f_head, GOLD + (255,))
    y = 80
    for k, txt in state:
        lab, ins, col = PART[k]
        d.ellipse((300, y + 19, 328, y + 47), fill=col + (255,))
        d.text((360, y), f'{lab} · {ins}', font=f_row, fill=(235, 235, 235, 255))
        w = d.textlength(txt, font=f_note)
        d.text((FW - 300 - w, y), txt, font=f_note, fill=col + (255,))
        y += 66
    arr = np.asarray(im).astype(np.float32)
    _panel_cache[state] = arr
    return arr


def end_layer():
    im = Image.new('RGBA', (FW, 520), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    text_c(d, 60, 'Which painting should I', f_line, (255, 255, 255, 255))
    text_c(d, 150, 'turn into music next?', f_line, (255, 255, 255, 255))
    return np.asarray(im).astype(np.float32)


END_L = end_layer()


def blend(frame, layer, y, alpha):
    if alpha <= 0:
        return
    a = layer[..., 3:4] / 255.0 * alpha
    reg = frame[y:y + layer.shape[0]]
    reg[:] = reg * (1 - a) + layer[..., :3] * a


FADE = 340
_r = np.linspace(0, 1, FADE)
RAMP = (_r * _r * (3 - 2 * _r))[:, None, None].astype(np.float32)


def make_frame(t):
    f = base.copy()
    # text area
    ia = 1.0 if t < 19 else max(0.0, 20 - t)
    blend(f, INTRO, INTRO_Y, ia)
    if 20 <= t < T1 + 0.3:
        rows = []
        for k in ['sky', 'water', 'rail', 'face', 'drums']:
            env, notes = active(k, t)
            if notes:
                txt = '♥ heartbeat' if k == 'drums' else '  '.join(name(n) for n in notes)
                if k == 'drums':
                    txt = 'heartbeat' if D['body_on'] <= t <= D['body_off'] + 0.5 else 'no colour'
                rows.append((k, txt))
        pa = min(1.0, (t - 20) / 0.6)
        blend(f, panel(tuple(rows)), INTRO_Y, pa)
    if t >= T1 + 0.5:
        blend(f, END_L, INTRO_Y, min(1.0, (t - T1 - 0.5) / 0.8))

    # glow + scan line
    if T0 <= t <= T1:
        lx = (t - T0) / (T1 - T0) * PW
        x0, x1 = int(max(0, lx - 170)), int(min(PW, lx + 170))
        xs = np.arange(x0, x1)
        g = np.exp(-((xs - lx) / 75.0) ** 2)[None, :, None]
        w = np.zeros((PH, x1 - x0, 1), np.float32)
        for k, s in [('sky', 0.32), ('water', 0.42), ('rail', 0.6)]:
            env, _ = active(k, t, rel=0.25)
            if env > 0:
                w = np.maximum(w, GM[k][:, x0:x1, None] * env * s)
        dr, _ = active('drums', t, rel=0.2)
        if dr > 0 and t < 10:
            w = np.maximum(w, GM['people'][:, x0:x1, None] * dr * 0.55)
        reg = f[PY:, x0:x1]
        reg[:] = reg + (255 - reg) * w * g
        # the line itself, with a soft halo
        hx = np.arange(max(0, int(lx) - 28), min(PW, int(lx) + 29))
        ha = np.exp(-((hx - lx) / 10.0) ** 2) * 0.35
        ha[np.abs(hx - lx) < 3] = 0.92
        reg2 = f[PY:, hx[0]:hx[-1] + 1]
        reg2[:] = reg2 * (1 - ha[None, :, None]) + 255 * ha[None, :, None]
    # face glow: voices, plus a pulse on every heartbeat
    fe, _ = active('face', t, rel=0.8)
    hb = 0.0
    if D['body_on'] <= t <= D['body_off'] + 0.6:
        ph = (t - np.ceil(D['body_on'] * 2) / 2) % 1.0
        hb = 0.12 * np.exp(-ph / 0.18)
    s = max(fe * 0.28, 0) + hb
    if s > 0:
        r = f[PY + FB[0]:PY + FB[1], FB[2]:FB[3]]
        r[:] = r + (255 - r) * FACE_C * min(s, 0.45)
    # soft top edge: the painting melts into the black
    f[PY:PY + FADE] = 11 + (f[PY:PY + FADE] - 11) * RAMP
    # fade out the last 0.8 s
    if t > END - 0.8:
        f *= max(0.0, (END - t) / 0.8)
    return np.clip(f, 0, 255).astype(np.uint8)


if __name__ == '__main__':
    if sys.argv[1] == 'test':
        for t in [2.0, 15.0, 24.0, 31.5, 45.0, 58.0]:
            Image.fromarray(make_frame(t)).resize((540, 960)).save(config.work(f'test_{int(t*10)}.png'))
        sys.exit()
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(config.OUT, 'short_4k.mp4')
    cmd = [config.FFMPEG, '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
           '-s', f'{FW}x{FH}', '-r', str(FPS), '-i', '-', '-i', config.work('mix.wav'),
           '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '17',
           '-pix_fmt', 'yuv420p', '-profile:v', 'high', '-level', '5.1',
           '-c:a', 'aac', '-b:a', '256k', '-t', str(END), '-movflags', '+faststart', out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = int(END * FPS)
    for i in range(n):
        p.stdin.write(make_frame(i / FPS).tobytes())
        if i % 150 == 0:
            print(i, '/', n, flush=True)
    p.stdin.close(); p.wait()
    print('done', p.returncode)
