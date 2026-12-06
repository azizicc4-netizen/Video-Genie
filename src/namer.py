"""Ask Claude what a marked part of the painting is ("Sky", "Mount Fuji", "Woman's face"...).

Only the name: the user still picks the role and the instrument. Needs an Anthropic API key, entered once
in the app (saved in settings.json next to the app) or set as ANTHROPIC_API_KEY.
"""
import base64
import io
import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import config

MODEL = 'claude-opus-5-5'
SETTINGS = os.path.join(config.APP_DIR, 'settings.json')


# ------------------------------------------------------------------ the key
def _settings():
    try:
        with open(SETTINGS, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def api_key():
    return _settings().get('anthropic_api_key') or os.environ.get('ANTHROPIC_API_KEY') or ''


def save_key(key):
    s = _settings()
    s['anthropic_api_key'] = key.strip()
    with open(SETTINGS, 'w', encoding='utf-8') as f:
        json.dump(s, f, indent=1)


def has_key():
    return bool(api_key())


# ------------------------------------------------------------------ the pictures Claude sees
def _jpeg(im, side):
    im = im.copy()
    im.thumbnail((side, side), Image.LANCZOS)
    buf = io.BytesIO()
    im.convert('RGB').save(buf, 'JPEG', quality=88)
    return base64.standard_b64encode(buf.getvalue()).decode()


def pictures(img, mask):
    """1) the whole painting with the part outlined in magenta and the rest dimmed,
       2) a close-up of the part (what is outside it is dimmed)."""
    H, W = mask.shape
    base = Image.fromarray(img)
    m = Image.fromarray((mask * 255).astype(np.uint8))
    dim = Image.blend(base, Image.new('RGB', base.size, (0, 0, 0)), 0.6)
    whole = Image.composite(base, dim, m)
    r = max(W, H) / 400                                   # outline a smoothed shape, not every speck
    smooth = np.asarray(m.filter(ImageFilter.GaussianBlur(r * 2))) > 60
    sm = Image.fromarray((smooth * 255).astype(np.uint8))
    grown = np.asarray(sm.filter(ImageFilter.MaxFilter(max(3, int(r) | 1)))) > 127
    edge = Image.fromarray(grown & ~smooth)
    whole.paste((255, 0, 200), mask=edge.convert('L').point(lambda v: 255 if v else 0))
    ys, xs = np.where(mask)
    pad = int(0.08 * max(np.ptp(xs) + 1, np.ptp(ys) + 1)) + 10
    box = (max(0, xs.min() - pad), max(0, ys.min() - pad), min(W, xs.max() + pad + 1), min(H, ys.max() + pad + 1))
    close = Image.composite(base, dim, m).crop(box)
    return _jpeg(whole, 1200), _jpeg(close, 1000)


# ------------------------------------------------------------------ the question
PROMPT = """This is the painting "{title}"{by}.
In the first picture one part is outlined in magenta; everything outside it is darkened.
The second picture is a close-up of the same part.

What is this part of the painting? Answer with a short, plain English name of 1 to 3 words, \
Title Case, the way you would label it for a viewer: e.g. "Sky", "Stars", "Mount Fuji", \
"Lightning", "Woman's Face", "River", "Cypress Tree", "Dark Figures".
If the part covers several things, name the main one.
Reply with the name only."""


def name_part(proj, mask):
    if not mask.any():
        raise ValueError('This part has no marked pixels yet.')
    key = api_key()
    if not key:
        raise PermissionError('No Claude API key yet.')
    import anthropic
    whole, close = pictures(proj.img, mask)
    by = f' by {proj.artist}' if proj.artist else ''
    client = anthropic.Anthropic(api_key=key, timeout=120)
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=4000,
        output_config={'effort': 'low'},          # a quick look is enough for a name
        betas=['server-side-fallback-2026-07-01'],
        fallbacks='default',                     # if Opus declines, another model answers
        messages=[{'role': 'user', 'content': [
            {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/jpeg', 'data': whole}},
            {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/jpeg', 'data': close}},
            {'type': 'text', 'text': PROMPT.format(title=proj.title, by=by)},
        ]}],
    )
    if resp.stop_reason == 'refusal':
        raise RuntimeError('Claude did not answer for this part. Type the name yourself.')
    text = ' '.join(b.text for b in resp.content if b.type == 'text').strip()
    text = text.splitlines()[0].strip().strip('"\'“”.').strip() if text else ''
    if not text:
        raise RuntimeError('Claude gave no name. Try again.')
    return text[:40]


def friendly_error(e):
    try:
        import anthropic
    except ImportError:
        return 'The Claude library is missing. Close the app and start Zamelody.bat again.'
    if isinstance(e, PermissionError):
        return str(e)
    if isinstance(e, anthropic.AuthenticationError):
        return 'The API key is not right. Check it (it starts with sk-ant-) and enter it again.'
    if isinstance(e, anthropic.PermissionDeniedError):
        return 'This API key may not use Claude Opus. Check your account at console.anthropic.com.'
    if isinstance(e, anthropic.RateLimitError):
        return 'Too many questions at once, or no credit left. Wait a minute, or add credit at console.anthropic.com.'
    if isinstance(e, anthropic.BadRequestError):
        msg = getattr(e, 'message', str(e))
        if 'credit' in msg.lower() or 'balance' in msg.lower():
            return 'No credit left on your Anthropic account. Add credit at console.anthropic.com (Billing).'
        return f'Claude could not read this request: {msg}'
    if isinstance(e, anthropic.APIConnectionError):
        return 'Cannot reach Claude. Check the internet connection.'
    if isinstance(e, anthropic.APIStatusError):
        return f'Claude had a problem ({e.status_code}). Try again in a minute.'
    return str(e)
