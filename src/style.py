"""The look of the video text: fonts, text colours, background colour and the bottom line.

Saved per painting in its markings file as "style". The defaults are the approved Zamelody look.
"Use for new paintings" saves the user's choice to <Zamelody Projects>/style_defaults.json.
"""
import glob
import json
import os
import threading

from PIL import ImageFont

import config

FOOTER = 'Each colour\'s light frequency becomes a note, through a math formula.'

DEFAULTS = dict(
    bg='#0B0B0B',
    title_font='Anton', title_color='#FFFFFF',
    artist_font='Inter Medium', artist_color='#F4D35E',      # also the "NOW PLAYING" heading
    text_font='Inter', text_color='#FFFFFF',                  # intro lines, legend, NOW PLAYING rows
    footer=FOOTER, footer_font='Inter', footer_color='#C8C8C8',
    heading='title',          # the big text at the top: 'title' (painting title) or 'footer' (the method line)
)

BUNDLED = {
    'Anton': config.FONT_TITLE,
    'Inter': config.FONT_REGULAR,
    'Inter Medium': config.FONT_MEDIUM,
    'Inter SemiBold': config.FONT_SEMIBOLD,
}


def defaults_path():
    return os.path.join(config.PROJECTS, 'style_defaults.json')


def user_defaults():
    d = dict(DEFAULTS)
    try:
        with open(defaults_path(), encoding='utf-8') as f:
            d.update({k: v for k, v in json.load(f).items() if k in DEFAULTS})
    except Exception:
        pass
    return d


def save_user_defaults(st):
    os.makedirs(config.PROJECTS, exist_ok=True)
    with open(defaults_path(), 'w', encoding='utf-8') as f:
        json.dump(clean(st), f, ensure_ascii=False, indent=1)


def clean(st):
    out = dict(DEFAULTS)
    for k, v in (st or {}).items():
        if k not in DEFAULTS:
            continue
        v = str(v)
        if k.endswith('_color') or k == 'bg':
            v = v.strip()
            if not (len(v) == 7 and v.startswith('#')):
                continue
            try:
                int(v[1:], 16)
            except ValueError:
                continue
            v = v.upper()
        elif k == 'footer':
            v = v.strip()[:160]
        elif k == 'heading' and v not in ('title', 'footer'):
            continue
        out[k] = v
    return out


def get(proj):
    """The painting's style (missing keys = approved defaults)."""
    return clean(proj.data.get('style'))


def rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


# ------------------------------------------------------------------ fonts on this computer
_FONTS = {}
_LOCK = threading.Lock()


def _font_dirs():
    dirs = [os.path.join(config.ASSETS, 'fonts'), os.path.join(config.APP_DIR, 'fonts')]
    if os.name == 'nt':
        win = os.environ.get('WINDIR', r'C:\Windows')
        dirs += [os.path.join(win, 'Fonts'),
                 os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Microsoft', 'Windows', 'Fonts')]
    else:
        dirs += ['/usr/share/fonts', '/usr/local/share/fonts', os.path.expanduser('~/.fonts'),
                 os.path.expanduser('~/.local/share/fonts'), '/Library/Fonts', '/System/Library/Fonts',
                 os.path.expanduser('~/Library/Fonts')]
    return [d for d in dirs if d and os.path.isdir(d)]


def fonts():
    """{display name: path} of every font the video can use: the bundled ones first, then the
    computer's own fonts (and any .ttf/.otf put in a "fonts" folder next to the app)."""
    with _LOCK:
        if _FONTS:
            return _FONTS
        found = {}
        for d in _font_dirs():
            for path in sorted(glob.glob(os.path.join(d, '**', '*'), recursive=True)):
                if os.path.splitext(path)[1].lower() not in ('.ttf', '.otf'):
                    continue
                try:
                    fam, sty = ImageFont.truetype(path, 20).getname()
                except Exception:
                    continue
                if not fam:
                    continue
                nm = fam if sty in ('Regular', 'Book', 'Normal', '', None) else f'{fam} {sty}'
                found.setdefault(nm, path)
        _FONTS.update(BUNDLED)
        for nm in sorted(found, key=str.lower):
            _FONTS.setdefault(nm, found[nm])
        return _FONTS


def font_path(name, fallback):
    if name in BUNDLED:
        return BUNDLED[name]
    if name and os.path.isfile(name):
        return name
    return fonts().get(name) or fallback


def warm_up():
    """Scan the fonts in the background when the app starts (a few hundred files on Windows)."""
    threading.Thread(target=fonts, daemon=True).start()
