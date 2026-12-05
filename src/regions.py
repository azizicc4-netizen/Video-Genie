import numpy as np
from PIL import Image
import config

IMG = np.asarray(Image.open(config.PAINTING).convert('RGB'))
H, W = IMG.shape[:2]


def hsv(img):
    f = img.astype(np.float32) / 255.0
    mx = f.max(-1); mn = f.min(-1); d = mx - mn
    s = np.where(mx > 0, d / np.maximum(mx, 1e-6), 0)
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    h = np.zeros_like(mx)
    m = d > 1e-6
    rc = (mx == r) & m; gc = (mx == g) & m & ~rc; bc = m & ~rc & ~gc
    h[rc] = ((g - b)[rc] / d[rc]) % 6
    h[gc] = ((b - r)[gc] / d[gc]) + 2
    h[bc] = ((r - g)[bc] / d[bc]) + 4
    return h * 60, s, mx


HUE, SAT, VAL = hsv(IMG)
yy, xx = np.mgrid[0:H, 0:W]
coloured = (SAT > 0.22) & (VAL > 0.18)

# rail top edge runs from about (150, 930) down to (1650, 1730)
rail_line = 930 + (xx - 150) * (800 / 1500)

face = ((xx - 885) / 125) ** 2 + ((yy - 1215) / 165) ** 2 <= 1
body = (xx > 650) & (xx < 1085) & (yy > 1360) & (VAL < 0.32)
figure_zone = face | ((xx > 650) & (xx < 1085) & (yy > 1360))
left_people = (xx < 180) & (yy > 760) & (yy < 1180) & (VAL < 0.30)
border = xx > 1625

sky = (yy < 565) & ~border & coloured
water = ((yy >= 565) & (yy < rail_line - 30) & ~figure_zone & ~border & ~left_people
         & (xx > 150) & coloured & (HUE > 170) & (HUE < 260))
rail = ((yy >= rail_line - 30) & ~figure_zone & ~border & coloured
        & ((HUE < 40) | (HUE > 340)) & (SAT > 0.45) & (VAL > 0.45))
face_px = face & (VAL > 0.35)

MASKS = {'sky': sky, 'water': water, 'rail': rail, 'face': face_px,
         'body': body, 'people': left_people, 'border': border & coloured}

if __name__ == '__main__':
    cols = {'sky': (255, 80, 0), 'water': (0, 120, 255), 'rail': (255, 230, 0),
            'face': (255, 0, 255), 'body': (0, 255, 0), 'people': (0, 255, 255),
            'border': (255, 255, 255)}
    out = (IMG * 0.35).astype(np.uint8)
    for k, m in MASKS.items():
        out[m] = cols[k]
        print(k, int(m.sum()))
    Image.fromarray(out).resize((W // 3, H // 3)).save(config.work('masks.png'))
