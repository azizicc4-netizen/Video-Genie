"""One painting: its image, its details, and the parts the user marked.

Saved as `<folder>/<name>.zamelody.json`:
{
  "app": "zamelody", "version": 1,
  "painting": "painting.jpg",               # next to the json file
  "title": "The Scream", "artist": "Edvard Munch", "year": "1893", "museum": "...",
  "parts": [
    {"name": "Sky", "role": "chords", "instrument": "strings",
     "color": [255, 122, 47],               # dot colour in the video (null = from the part itself)
     "accent": [890, 1215],                 # focal parts: where the accent note goes (null = centre)
     "mask": "data:image/png;base64,..."}   # the brushed area, same size as the analysis image
  ]
}
Parts that share a name and an instrument are joined into one track (one MIDI file, one stem, one legend row).
"""
import base64
import io
import json
import os
import re

import numpy as np
from PIL import Image

from colornote import midi
from instruments import ROLES, PROGRAM

Image.MAX_IMAGE_PIXELS = None
MAX_SIDE = 3000             # bigger paintings are analysed at this size (same colours, fewer pixels)
REF_AREA = 1708 * 2176      # The Scream image the thresholds were tuned on


def slug(s):
    s = re.sub(r'[^a-zA-Z0-9]+', '_', str(s).strip().lower()).strip('_')
    return s or 'part'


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


def note_map(img):
    """MIDI note of every pixel (the Zamelody formula), computed once per distinct colour."""
    flat = img.reshape(-1, 3).astype(np.uint32)
    key = (flat[:, 0] << 16) | (flat[:, 1] << 8) | flat[:, 2]
    uniq, inv = np.unique(key, return_inverse=True)
    cols = np.stack([(uniq >> 16) & 255, (uniq >> 8) & 255, uniq & 255], -1)
    return midi(cols)[inv].reshape(img.shape[:2])


def mask_to_rle(m):
    """'rle:W:H:a,b,c...' = run lengths, starting with an 'off' run. Compact and fast for the app."""
    H, W = m.shape
    flat = np.concatenate([[False], m.ravel(), [not m.ravel()[-1]]]) if m.size else np.array([False])
    edges = np.flatnonzero(flat[1:] != flat[:-1])
    runs = np.diff(np.concatenate([[0], edges]))
    runs = runs[runs >= 0]
    return f'rle:{W}:{H}:' + ','.join(map(str, runs.tolist()))


def rle_to_mask(s):
    _, W, H, body = s.split(':', 3)
    W, H = int(W), int(H)
    runs = np.array([int(x) for x in body.split(',') if x], dtype=np.int64)
    vals = np.zeros(len(runs), bool)
    vals[1::2] = True
    flat = np.repeat(vals, runs)[:W * H]
    flat = np.pad(flat, (0, W * H - flat.size))
    return flat.reshape(H, W)


def decode_mask(data, shape):
    if not data:
        return np.zeros(shape, bool)
    if data.startswith('rle:'):
        m = rle_to_mask(data)
        if m.shape != shape:
            m = np.asarray(Image.fromarray(m).resize((shape[1], shape[0]), Image.NEAREST))
        return m
    if data.startswith('data:'):
        data = data.split(',', 1)[1]
    im = Image.open(io.BytesIO(base64.b64decode(data)))
    if im.mode in ('RGBA', 'LA'):
        a = np.asarray(im.getchannel('A'))
    else:
        a = np.asarray(im.convert('L'))
    if a.shape != shape:
        a = np.asarray(Image.fromarray(a).resize((shape[1], shape[0]), Image.NEAREST))
    return a > 127


def encode_mask(m):
    buf = io.BytesIO()
    Image.fromarray((m.astype(np.uint8) * 255)).convert('1').save(buf, 'PNG', optimize=True)
    return 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode()


def load_analysis_image(path):
    im = Image.open(path)
    im = im.convert('RGB')
    full_size = im.size
    if max(im.size) > MAX_SIDE:
        k = MAX_SIDE / max(im.size)
        im = im.resize((round(im.size[0] * k), round(im.size[1] * k)), Image.LANCZOS)
    return np.asarray(im), full_size


class Project:
    def __init__(self, path, data=None):
        self.path = os.path.abspath(path)
        self.folder = os.path.dirname(self.path)
        if data is None:
            with open(self.path, encoding='utf-8') as f:
                data = json.load(f)
        self.data = data
        for p in self.parts:                      # a stable id per part, used by the app
            p.setdefault('uid', os.urandom(4).hex())
        self._img = None
        self._cache = {}

    # ---------- details ----------
    @property
    def parts(self):
        return self.data.setdefault('parts', [])

    @property
    def title(self):
        return self.data.get('title', '').strip() or 'Untitled'

    @property
    def artist(self):
        return self.data.get('artist', '').strip()

    @property
    def year(self):
        return str(self.data.get('year', '')).strip()

    @property
    def artist_line(self):
        return '  ·  '.join(s for s in (self.artist, self.year) if s)

    @property
    def painting_path(self):
        return os.path.join(self.folder, self.data['painting'])

    @property
    def out(self):
        return self.folder

    def work(self, name):
        d = os.path.join(self.folder, 'work')
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, name)

    def save(self):
        tmp = self.path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(self.data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

    # ---------- image ----------
    def _load(self):
        if self._img is None:
            self._img, self.full_size = load_analysis_image(self.painting_path)
            self.H, self.W = self._img.shape[:2]
        return self._img

    @property
    def img(self):
        return self._load()

    @property
    def shape(self):
        self._load()
        return self.H, self.W

    @property
    def area_scale(self):
        """Pixel thresholds were tuned on The Scream; scale them by image area."""
        H, W = self.shape
        return H * W / REF_AREA

    def _hsv(self):
        if 'hsv' not in self._cache:
            self._cache['hsv'] = hsv(self.img)
        return self._cache['hsv']

    @property
    def SAT(self):
        return self._hsv()[1]

    @property
    def VAL(self):
        return self._hsv()[2]

    @property
    def NOTE(self):
        if 'note' not in self._cache:
            self._cache['note'] = note_map(self.img)
        return self._cache['note']

    def filter(self, name):
        """Pixels that count for a role (see instruments.ROLES)."""
        key = 'f_' + name
        if key not in self._cache:
            _, S, V = self._hsv()
            self._cache[key] = {'coloured': (S > 0.22) & (V > 0.18), 'bright': V > 0.35,
                                'dark': V < 0.32,
                                'white': (S <= 0.22) & (V > 0.55)}.get(name, np.ones(self.shape, bool))
        return self._cache[key]

    # ---------- parts ----------
    def raw_mask(self, i):
        data = self.parts[i].get('mask') or ''
        key = ('raw', i, hash(data), len(data))
        if key not in self._cache:
            for k in [k for k in self._cache if isinstance(k, tuple) and k[:2] == ('raw', i)]:
                del self._cache[k]
            self._cache[key] = decode_mask(data, self.shape)
        return self._cache[key]

    def mask(self, i):
        """The brushed area of part i, keeping only the pixels its role uses."""
        p = self.parts[i]
        return self.effective(self.raw_mask(i), p['role'], p.get('pick'))

    def effective(self, raw, role, pick=None):
        """Brushed pixels -> the pixels that make the part's notes (role filter + optional colour pick)."""
        m = raw & self.filter(ROLES[role]['filter'])
        if pick and pick.get('rgb') and not ROLES[role]['rhythm']:
            m &= self.near_hue(pick['rgb'], float(pick.get('tol', 25)))
        return m

    def near_hue(self, rgb, tol):
        """Pixels whose hue is within tol degrees of the picked colour ("keep only this colour")."""
        h0 = hsv(np.array([[rgb]], np.uint8))[0][0, 0]
        d = np.abs(self._hsv()[0] - h0)
        return np.minimum(d, 360 - d) <= tol

    def part_color(self, i):
        p = self.parts[i]
        if p.get('color'):
            return tuple(int(c) for c in p['color'])
        return auto_color(self, i)

    def tracks(self):
        """Parts grouped by name, in order of first appearance."""
        out = []
        by = {}
        for i, p in enumerate(self.parts):
            if not self.raw_mask(i).any():
                continue
            # same name AND same instrument = one track (e.g. two dark-figure areas -> one drum part)
            k = (p['name'].strip().lower(), p['instrument'])
            if k not in by:
                by[k] = dict(name=p['name'].strip(), instrument=p['instrument'],
                             program=PROGRAM.get(p['instrument']),
                             role=p['role'], parts=[], color=self.part_color(i),
                             volume=volume_of(p))
                out.append(by[k])
            by[k]['parts'].append(i)
        for n, t in enumerate(out, 1):
            t['rhythm'] = ROLES[t['role']]['rhythm'] or t['program'] is None
            t['file'] = f"{n}_{slug(t['name'])}_{slug(t['instrument'])}"
        return out


def volume_of(part):
    """The part's volume slider, in % (100 = normal, 0 = silent)."""
    try:
        return int(min(max(round(float(part.get('volume', 100))), 0), 150))
    except (TypeError, ValueError):
        return 100


def auto_color(proj, i):
    """Dot colour from the part's own average colour, lifted so it reads on black."""
    p = proj.parts[i]
    if ROLES[p['role']]['rhythm']:
        return (200, 200, 200)
    m = proj.mask(i)
    if not m.any():
        return (200, 200, 200)
    c = proj.img[m].reshape(-1, 3).mean(0)
    mx = c.max()
    if mx < 200:
        c = c * (200 / max(mx, 1))
    return tuple(int(round(v)) for v in np.clip(c, 0, 255))


def new_project(folder, painting_file, title='', artist='', year='', museum=''):
    os.makedirs(folder, exist_ok=True)
    data = dict(app='zamelody', version=1, painting=os.path.basename(painting_file), title=title,
                artist=artist, year=year, museum=museum, parts=[], intro=True)   # the opening: on for new paintings
    path = os.path.join(folder, slug(title or os.path.splitext(os.path.basename(painting_file))[0])
                        + '.zamelody.json')
    p = Project(path, data)
    p.save()
    return p


def copy_project(src_json, dest_root):
    """Copy a painting's markings + image into its own folder under dest_root (e.g. the example)."""
    import shutil
    src = Project(src_json)
    folder = os.path.join(dest_root, slug(src.title))
    os.makedirs(folder, exist_ok=True)
    shutil.copy2(src.painting_path, os.path.join(folder, src.data['painting']))
    dest = os.path.join(folder, os.path.basename(src.path))
    if not os.path.exists(dest):
        shutil.copy2(src.path, dest)
    return Project(dest)
