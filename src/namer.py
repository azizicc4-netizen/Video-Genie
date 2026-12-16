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


def _ask(content, effort='low', max_tokens=4000):
    key = api_key()
    if not key:
        raise PermissionError('No Claude API key yet.')
    import anthropic
    client = anthropic.Anthropic(api_key=key, timeout=180)
    resp = client.beta.messages.create(
        model=MODEL, max_tokens=max_tokens,
        output_config={'effort': effort},
        betas=['server-side-fallback-2026-07-01'],
        fallbacks='default',                     # if Opus declines, another model answers
        messages=[{'role': 'user', 'content': content}],
    )
    if resp.stop_reason == 'refusal':
        raise RuntimeError('Claude did not answer this time. Fill it in yourself.')
    return ' '.join(b.text for b in resp.content if b.type == 'text').strip()


def _json(text):
    """The JSON object in Claude's answer (it is asked to give only JSON)."""
    a, b = text.find('{'), text.rfind('}')
    if a < 0 or b < a:
        raise RuntimeError('Claude gave an answer the app could not read. Try again.')
    return json.loads(text[a:b + 1])


def _image(img, side=1400):
    return {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/jpeg',
                                        'data': _jpeg(Image.fromarray(img), side)}}


IDENTIFY = """Which painting is this? Reply with JSON only, no other text:
{"sure": true or false, "title": "...", "artist": "...", "year": "...", "museum": "...", "emoji": "..."}

- title: the usual English title. artist: full name as usually written in English.
- year: e.g. "1889", "c. 1831", "1830-1832".
- museum: where the original is kept today, as "Museum name, City". Leave it "" if you are not sure.
- emoji: one emoji that fits the painting (for the YouTube description).
- If you do not recognise the painting with confidence, set "sure" to false and leave title, artist,
  year and museum as "" (still give an emoji). Never guess a title or a museum."""


def identify(proj):
    """Claude recognises the painting: title, artist, year, museum, and an emoji."""
    d = _json(_ask([_image(proj.img), {'type': 'text', 'text': IDENTIFY}], effort='medium'))
    out = {k: str(d.get(k) or '').strip()[:120] for k in ('title', 'artist', 'year', 'museum', 'emoji')}
    out['emoji'] = out['emoji'][:8]
    out['sure'] = bool(d.get('sure'))
    return out


DESCRIBE = """You help write the YouTube description of a Zamelody Short. The video turns this painting into music:
each colour's real light frequency becomes a musical note (red/orange light has the lowest frequency, so warm
colours sound low and blues sound high; black, white and grey have no colour, so no note: they become drums).

Painting: {title}{by}.
The parts of the painting and what they play:
{parts}

What the formula did in this painting (facts from the analysis):
{facts}

Reply with JSON only, no other text:
{{"title": "...", "emoji": "...", "parts": {{"<part name exactly as above>": "<one emoji>", ...}}, "sentence": "..."}}

- title: the YouTube Shorts title, at most 70 characters. It must name the painting (and the artist if there
  is room) and make people curious to hear it, e.g. "What does The Scream sound like? 😱🎧" or
  "I turned Van Gogh's Starry Night into music 🎧". Honest: no false claims, no "you won't believe",
  no hashtags, at most two emoji.
- emoji: one emoji that fits this painting, for the first line.
- parts: one fitting emoji per part (e.g. a part that is a sky at sunset -> 🌅, lightning -> ⚡, a face -> 😱).
  For a drums part use ⚫.
- sentence: ONE honest, plain-English sentence (at most 30 words) about what the formula did in THIS painting,
  for viewers. Use only the facts above; you may name what the parts show. Do not invent notes or claims,
  do not praise, no hashtags, no emoji."""


def describe(proj, rows, facts):
    lines = []
    for r in rows:
        tr = r['track']
        lines.append(f"- {tr['name']} ({tr['instrument']}): " + (
            'drums, no note (dark, no colour)' if tr['rhythm'] else
            f"{r.get('colour', '')} colours, notes {r.get('notes', '')}"))
    by = f' by {proj.artist}' if proj.artist else ''
    text = DESCRIBE.format(title=proj.title, by=by, parts='\n'.join(lines),
                           facts='\n'.join(f'- {f}' for f in facts) or '- nothing unusual')
    if proj.data.get('intro'):     # the video opens by explaining the idea: the title states it too
        text += ('\n- This video opens by laying the rainbow across the piano keys, so prefer a title that states '
                 'the idea, e.g. "Every colour in The Scream is a piano key 😱🎹".')
    d = _json(_ask([_image(proj.img, 1000), {'type': 'text', 'text': text}], effort='medium'))
    names = {r['track']['name'].lower(): r['track']['name'] for r in rows}
    parts = {names[k.lower()].lower(): str(v).strip()[:8] for k, v in (d.get('parts') or {}).items()
             if k.lower() in names and str(v).strip()}
    sentence = ' '.join(str(d.get('sentence') or '').split())[:300]
    title = ' '.join(str(d.get('title') or '').split())[:100]
    return dict(emoji=str(d.get('emoji') or '').strip()[:8], parts=parts, sentence=sentence, title=title)


DESCRIBE_WHOLE = """This painting becomes a 60-second YouTube Short for the channel Zamelody: every colour has a
frequency, and the whole painting plays at once. Painting: {title}{by}{year}.
Its colour groups and what they play:
{groups}

Suggest the YouTube title. Style: short and professional, no emoji walls, no filler, no clickbait.
Default form: "{default}". You may keep that form or write a better one in the same spirit.
Rules: at most 70 characters in all; it names the painting (and the artist if known); exactly one emoji that fits
the painting (not 🎧, not 🎨 unless nothing else fits); it ends with " #Shorts"; nothing untrue.
Reply with JSON only, no other text:
{{"title": "<the title>", "emoji": "<the one emoji you used>"}}"""


def describe_whole(proj, groups, default):
    """'Whole painting' mode: Claude suggests the title (and its one emoji). The description is the owner's template."""
    by = f' by {proj.artist}' if proj.artist else ''
    year = f' ({proj.year})' if proj.year else ''
    text = DESCRIBE_WHOLE.format(title=proj.title, by=by, year=year, groups=groups, default=default)
    d = _json(_ask([_image(proj.img, 1000), {'type': 'text', 'text': text}], effort='low'))
    title = ' '.join(str(d.get('title') or '').split())[:100]
    if title and not title.endswith('#Shorts'):
        title = (title + ' #Shorts')[:100]
    return dict(title=title, emoji=str(d.get('emoji') or '').strip()[:8])


TEMPO = """This painting will become music for a 60-second YouTube Short. The notes come only from the
painting's colours and are never changed; you only suggest the TEMPO (how fast the beat is).
The usual Zamelody tempo is 60 BPM (calm, 1 beat = 1 second). A scan line crosses the painting in 52 seconds
whatever the tempo; the tempo only changes how often the chords, strokes and heartbeat play.

Painting: {title}{by}.
Look at its mood, energy and movement and suggest a tempo between 40 and 120 BPM.
Reply with JSON only, no other text:
{{"bpm": <whole number>, "reason": "<one short, plain-English sentence, at most 18 words, about the painting's mood>"}}"""


def suggest_tempo(proj):
    """Claude suggests a tempo from the painting's mood. Only a suggestion: the owner decides."""
    by = f' by {proj.artist}' if proj.artist else ''
    d = _json(_ask([_image(proj.img, 1000), {'type': 'text', 'text': TEMPO.format(title=proj.title, by=by)}],
                   effort='low', max_tokens=2000))
    try:
        bpm = int(min(max(round(float(d.get('bpm'))), 40), 120))
    except (TypeError, ValueError):
        raise RuntimeError('Claude gave an answer the app could not read. Try again.')
    return dict(bpm=bpm, reason=' '.join(str(d.get('reason') or '').split())[:200])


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
