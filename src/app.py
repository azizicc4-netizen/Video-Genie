"""Zamelody Art-to-Music: the desktop app (a small local web page that opens in your browser).

    python app.py          then use the page that opens (http://127.0.0.1:7860)

Keep the black window open while you work; closing it closes the app.
"""
import copy
import glob
import io
import json
import os
import shutil
import socket
import sys
import threading
import time
import traceback
import webbrowser
from collections import Counter

import numpy as np
from flask import Flask, abort, jsonify, request, send_file, send_from_directory
from PIL import Image

import config
import pipeline
import style as stylemod
import updater
import namer
import phone
from colornote import dominant_wavelength, name, thz
from instruments import DEFAULT_INSTRUMENT, DRUMS, INSTRUMENTS, ROLES
from project import (Project, copy_project, decode_mask, encode_mask, mask_to_rle, volume_of,
                     new_project, slug)

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'web')
if getattr(sys, 'frozen', False):
    WEB = os.path.join(config.ROOT, 'web')

app = Flask(__name__, static_folder=None)
app.config['MAX_CONTENT_LENGTH'] = 1024 * 1024 * 1024
app.before_request(phone.guard)      # a phone on the Wi-Fi gets in only with the QR code's secret
app.after_request(phone.after)

STATE = dict(proj=None)
LOCK = threading.RLock()
JOB = dict(kind=None, running=False, log=[], progress=0.0, frames=None, started=0, eta=None,
           error=None, result=None, cancel=None)


def proj():
    p = STATE['proj']
    if p is None:
        abort(400, 'Open a painting first.')
    return p


def err(msg, code=400):
    return jsonify(error=msg), code


# ---------------------------------------------------------------- pages and files
@app.route('/')
def index():
    return send_from_directory(WEB, 'index.html', max_age=0)


@app.route('/web/<path:f>')
def web(f):
    return send_from_directory(WEB, f, max_age=0)


@app.route('/fonts/<path:f>')
def fonts(f):
    return send_from_directory(os.path.join(config.ASSETS, 'fonts'), f, max_age=3600)


@app.route('/files/<path:f>')
def files(f):
    resp = send_from_directory(proj().folder, f, max_age=0, conditional=True)
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@app.route('/api/image')
def image():
    p = proj()
    buf = io.BytesIO()
    Image.fromarray(p.img).save(buf, 'JPEG', quality=92)
    buf.seek(0)
    return send_file(buf, mimetype='image/jpeg', max_age=0)


@app.route('/api/thumb/<folder>')
def thumb(folder):
    d = os.path.join(config.PROJECTS, os.path.basename(folder))
    for j in glob.glob(os.path.join(d, '*.zamelody.json')):
        try:
            pr = Project(j)
            im = Image.open(pr.painting_path).convert('RGB')
            im.thumbnail((360, 360))
            buf = io.BytesIO()
            im.save(buf, 'JPEG', quality=85)
            buf.seek(0)
            return send_file(buf, mimetype='image/jpeg', max_age=60)
        except Exception:
            break
    abort(404)


# ---------------------------------------------------------------- projects
def list_projects():
    out = []
    os.makedirs(config.PROJECTS, exist_ok=True)
    for j in sorted(glob.glob(os.path.join(config.PROJECTS, '*', '*.zamelody.json')),
                    key=os.path.getmtime, reverse=True):
        try:
            with open(j, encoding='utf-8') as f:
                d = json.load(f)
            folder = os.path.basename(os.path.dirname(j))
            out.append(dict(folder=folder, title=d.get('title') or folder, artist=d.get('artist', ''),
                            year=d.get('year', ''), parts=len(d.get('parts', [])),
                            video=os.path.exists(os.path.join(os.path.dirname(j), 'short_4k.mp4'))))
        except Exception:
            pass
    return out


def project_info(p, masks=True):
    H, W = p.shape
    d = copy.deepcopy(p.data)
    for i, part in enumerate(d['parts']):
        if masks:
            part['mask'] = mask_to_rle(p.raw_mask(i))
        else:
            part.pop('mask', None)
    have = lambda f: os.path.exists(os.path.join(p.folder, f))
    return dict(data=d, W=W, H=H, full_w=p.full_size[0], full_h=p.full_size[1],
                folder=p.folder, name=os.path.basename(p.folder),
                warnings=pipeline.warnings_for(p),
                has_preview=have('preview_mix.wav'), has_video=have('short_4k.mp4'),
                has_final=have('short_4k_final_music.mp4'), description=read(p, 'description.txt'),
                pinned=read(p, 'pinned_comment.txt'),
                yt_title=report_title(p), video_outdated=video_outdated(p),
                style=stylemod.get(p), style_defaults=stylemod.DEFAULTS, bpm=compose_bpm(p),
                scan=p.data.get('scan') or 'line', mode=p.data.get('mode') or 'scan',
                intro=bool(p.data.get('intro')))


def tracks_of(p):
    """The tracks of the painting's mode: marked parts (scan) or colour groups (whole painting)."""
    import whole
    if whole.is_whole(p):
        return whole.compose(p)['tracks']
    return p.tracks()


def compose_bpm(p):
    import compose
    return compose.bpm_of(p)


def video_fp(p):
    """Everything that changes the picture or the sound of the video."""
    import hashlib
    d = p.data
    keys = dict(parts=[{k: v for k, v in pt.items() if k not in ('uid', 'emoji')} for pt in d.get('parts', [])],
                style=stylemod.get(p), bpm=d.get('bpm'), scan=d.get('scan'), mode=d.get('mode'), whole=d.get('whole'), intro=d.get('intro'),
                details=[d.get(k) for k in ('title', 'artist', 'year')])
    return hashlib.sha1(json.dumps(keys, sort_keys=True, default=str).encode()).hexdigest()[:16]


def video_outdated(p):
    """True if something was changed after the 4K video was made."""
    if not os.path.exists(os.path.join(p.folder, 'short_4k.mp4')):
        return False
    try:
        with open(p.work('video_fp.txt')) as f:
            return f.read().strip() != video_fp(p)
    except OSError:
        return False            # made before this check existed: we cannot tell


def report_title(p):
    import report
    return report.yt_title(p)


def unique_folder(title):
    base = os.path.join(config.PROJECTS, slug(title))
    d, n = base, 2
    while os.path.exists(d):
        d = f'{base}_{n}'; n += 1
    return d


@app.route('/api/state')
def state():
    p = STATE['proj']
    return jsonify(ffmpeg=pipeline.check_ffmpeg(), ffmpeg_help=config.FFMPEG_HELP,
                   projects=list_projects(), projects_dir=config.PROJECTS,
                   project=project_info(p, masks=False) if p else None,
                   roles={k: dict(label=v['label'], help=v['help'], rhythm=v['rhythm'])
                          for k, v in ROLES.items()},
                   instruments=[n for n, _ in INSTRUMENTS], drums=[n for n, _ in DRUMS],
                   default_instrument=DEFAULT_INSTRUMENT,
                   job=job_state())


@app.route('/api/project')
def get_project():
    return jsonify(project_info(proj()))


def save_upload(fs, folder, default_name='painting'):
    ext = os.path.splitext(fs.filename or '')[1].lower()
    if ext not in ('.jpg', '.jpeg', '.png', '.tif', '.tiff', '.webp', '.bmp'):
        raise ValueError('Please choose a JPG or PNG image.')
    path = os.path.join(folder, default_name + ext)
    fs.save(path)
    Image.open(path).verify()
    return path


@app.route('/api/new', methods=['POST'])
def new():
    if JOB['running']:
        return err('Please wait until the current job has finished.')
    f = request.files.get('image')
    if not f:
        return err('Choose a painting image first.')
    title = request.form.get('title', '').strip() or os.path.splitext(f.filename)[0]
    folder = unique_folder(title)
    os.makedirs(folder)
    try:
        img = save_upload(f, folder)
        p = new_project(folder, img, title=title, artist=request.form.get('artist', '').strip(),
                        year=request.form.get('year', '').strip(),
                        museum=request.form.get('museum', '').strip())
        p.data['emoji'] = request.form.get('emoji', '').strip()
        p.data['style'] = stylemod.user_defaults()
        p.save()
        p.shape
    except Exception as e:
        shutil.rmtree(folder, ignore_errors=True)
        return err(f'Could not open this image: {e}')
    STATE['proj'] = p
    return jsonify(project_info(p, masks=False))


@app.route('/api/open', methods=['POST'])
def open_project():
    if JOB['running']:
        return err('Please wait until the current job has finished.')
    folder = os.path.join(config.PROJECTS, os.path.basename(request.json['folder']))
    js = glob.glob(os.path.join(folder, '*.zamelody.json'))
    if not js:
        return err('No markings file in that folder.')
    p = Project(js[0])
    if not os.path.exists(p.painting_path):
        return err(f'The painting image is missing: {p.painting_path}')
    p.shape
    STATE['proj'] = p
    return jsonify(project_info(p, masks=False))


@app.route('/api/example', methods=['POST'])
def example():
    if JOB['running']:
        return err('Please wait until the current job has finished.')
    p = copy_project(os.path.join(config.EXAMPLES, 'the_scream', 'the_scream.zamelody.json'), config.PROJECTS)
    p.shape
    STATE['proj'] = p
    return jsonify(project_info(p, masks=False))


@app.route('/api/import', methods=['POST'])
def import_markings():
    """A markings file (+ its painting) saved earlier, maybe on another PC."""
    if JOB['running']:
        return err('Please wait until the current job has finished.')
    mf, img = request.files.get('markings'), request.files.get('image')
    if not mf or not img:
        return err('Choose both the markings file (.json) and the painting image.')
    try:
        data = json.load(mf)
        assert isinstance(data.get('parts'), list)
    except Exception:
        return err('That is not a Zamelody markings file.')
    folder = unique_folder(data.get('title') or 'painting')
    os.makedirs(folder)
    try:
        path = save_upload(img, folder)
        data['painting'] = os.path.basename(path)
        p = Project(os.path.join(folder, slug(data.get('title') or 'painting') + '.zamelody.json'), data)
        H, W = p.shape
        for i, part in enumerate(p.parts):           # masks are rescaled if the image size differs
            part['mask'] = encode_mask(decode_mask(part.get('mask'), (H, W)))
        p.save()
    except Exception as e:
        shutil.rmtree(folder, ignore_errors=True)
        return err(f'Could not import: {e}')
    STATE['proj'] = p
    return jsonify(project_info(p, masks=False))


@app.route('/api/markings')
def download_markings():
    p = proj()
    return send_file(p.path, as_attachment=True, download_name=os.path.basename(p.path), max_age=0)


@app.route('/api/details', methods=['POST'])
def details():
    p = proj()
    with LOCK:
        for k in ('title', 'artist', 'year', 'museum', 'emoji', 'yt_title'):
            if k in request.json:
                p.data[k] = str(request.json[k]).strip()
        p.save()
    return jsonify(project_info(p, masks=False))


@app.route('/api/parts', methods=['POST'])
def save_parts():
    """The whole parts list. A part with "mask": true keeps its saved mask (it did not change)."""
    p = proj()
    new_parts = request.json['parts']
    old = {pt.get('uid'): pt for pt in p.parts}
    H, W = p.shape
    out = []
    for pt in new_parts:
        pt = dict(pt)
        if pt.get('role') not in ROLES:
            pt['role'] = 'chords'
        m = pt.get('mask')
        if m is True:
            pt['mask'] = old.get(pt.get('uid'), {}).get('mask')
        elif isinstance(m, str):
            pt['mask'] = encode_mask(decode_mask(m, (H, W)))
        out.append(pt)
    with LOCK:
        p.data['parts'] = out
        p.save()
    return jsonify(ok=True, warnings=pipeline.warnings_for(p))


@app.route('/api/stats', methods=['POST'])
def stats():
    """Live info for one part while brushing: its colour and the notes the formula gives."""
    p = proj()
    j = request.json
    role = j.get('role', 'chords')
    H, W = p.shape
    raw = decode_mask(j.get('mask'), (H, W))
    brushed = int(raw.sum())
    m = p.effective(raw, role, j.get('pick'))
    n = int(m.sum())
    res = dict(brushed=brushed, counted=n, role=role)
    if brushed == 0:
        return jsonify(res)
    if n:
        px = p.img[m]
        avg = px.mean(0)
        res['avg'] = '#%02x%02x%02x' % tuple(int(v) for v in avg)
        rgb = tuple(int(v) for v in avg)
        if ROLES[role]['rhythm']:
            res['dot'] = '#c8c8c8'
        else:
            c = avg * (200 / max(avg.max(), 1)) if avg.max() < 200 else avg
            res['dot'] = '#%02x%02x%02x' % tuple(int(v) for v in np.clip(c, 0, 255))
            wl = float(dominant_wavelength(np.array(rgb)))
            res['wl'] = round(wl, 1)
            res['thz'] = round(float(thz(wl)), 1)
            res['hz'] = round(27.5 * 2 ** ((thz(wl) - 384.35) / 55.8), 1)
            cnt = Counter(p.NOTE[m].tolist())
            res['notes'] = [dict(note=name(k), midi=int(k), pct=round(100 * c / n, 1),
                                 hz=round(440 * 2 ** ((k - 69) / 12), 1))
                            for k, c in cnt.most_common(8) if c / n >= 0.005]
            if role == 'focal':
                res['held'] = name(cnt.most_common(1)[0][0])
                res['accent'] = name(cnt.most_common(1)[0][0] + 12)
    cols = np.where(m.any(0))[0]
    if cols.size:
        res['time'] = [round(4 + cols.min() / W * 52, 1), round(4 + cols.max() / W * 52, 1)]
    res['no_colour_pct'] = round(100 * (1 - n / brushed), 1)
    return jsonify(res)


@app.route('/api/effective', methods=['POST'])
def effective():
    """PNG of the pixels that really make notes for a part (to show while brushing)."""
    p = proj()
    j = request.json
    m = p.effective(decode_mask(j.get('mask'), p.shape), j.get('role', 'chords'), j.get('pick'))
    a = np.zeros(m.shape + (4,), np.uint8)
    a[~m] = (0, 0, 0, 200)          # dim what does not count; the note-making pixels show as they are
    buf = io.BytesIO()
    Image.fromarray(a, 'RGBA').save(buf, 'PNG', compress_level=1)
    buf.seek(0)
    return send_file(buf, mimetype='image/png', max_age=0)


@app.route('/api/wand', methods=['POST'])
def wand():
    """Magic wand: the connected area around a point whose colour is close to the colour there."""
    from scipy import ndimage
    p = proj()
    j = request.json
    H, W = p.shape
    x, y = min(max(int(j['x']), 0), W - 1), min(max(int(j['y']), 0), H - 1)
    tol = float(j.get('tol', 40))
    img = p.img.astype(np.float32)
    seed = img[max(0, y - 2):y + 3, max(0, x - 2):x + 3].reshape(-1, 3).mean(0)
    close = ((img - seed) ** 2).sum(-1) <= tol * tol
    close = ndimage.binary_closing(close, structure=np.ones((3, 3)))   # ignore tiny brush-texture specks
    lab, _ = ndimage.label(close)
    region = lab == lab[y, x] if lab[y, x] else np.zeros((H, W), bool)
    return jsonify(mask=mask_to_rle(region), pixels=int(region.sum()))


@app.route('/api/samecolour', methods=['POST'])
def same_colour():
    """Every pixel in the whole painting whose colour is close to the colour clicked (connected or not)."""
    p = proj()
    j = request.json
    H, W = p.shape
    x, y = min(max(int(j['x']), 0), W - 1), min(max(int(j['y']), 0), H - 1)
    tol = float(j.get('tol', 40))
    img = p.img.astype(np.float32)
    seed = img[max(0, y - 2):y + 3, max(0, x - 2):x + 3].reshape(-1, 3).mean(0)
    region = ((img - seed) ** 2).sum(-1) <= tol * tol
    return jsonify(mask=mask_to_rle(region), pixels=int(region.sum()),
                   rgb=[int(round(v)) for v in seed])


@app.route('/api/pixel', methods=['POST'])
def pixel():
    """Colour at a point (averaged over a few pixels), for "keep only this colour"."""
    p = proj()
    x, y = int(request.json['x']), int(request.json['y'])
    H, W = p.shape
    x, y = min(max(x, 0), W - 1), min(max(y, 0), H - 1)
    c = p.img[max(0, y - 2):y + 3, max(0, x - 2):x + 3].reshape(-1, 3).mean(0)
    return jsonify(rgb=[int(v) for v in c])


# ---------------------------------------------------------------- the look of the video
STYLE_LOCK = threading.Lock()


@app.route('/api/update', methods=['GET', 'POST'])
def update():
    """GET: is a newer version out? POST: install it, then restart (Zamelody.bat starts the app again)."""
    if request.method == 'GET':
        if request.args.get('check') or not updater.STATE['checked']:
            updater.check()
        return jsonify(updater.STATE)
    if JOB['running']:
        return err('Please wait until the current job has finished, then update.')
    if not updater.enabled():
        return err('Updates are off for this copy of the app.')
    try:
        updater.apply()
    except Exception as e:
        traceback.print_exc()
        return err(f'The update did not work: {e}. Your paintings are safe. Try again later.')
    print('\n Updated. Restarting...\n', flush=True)
    updater.restart_soon()
    return jsonify(ok=True)


@app.route('/api/claude', methods=['GET', 'POST'])
def claude_key():
    """GET: is a Claude API key set? POST {key}: save it (in settings.json next to the app)."""
    if request.method == 'POST':
        key = str(request.json.get('key', '')).strip()
        if key and not key.startswith('sk-ant-'):
            return err('That does not look like an Anthropic API key (it starts with sk-ant-).')
        namer.save_key(key)
    return jsonify(has_key=namer.has_key())


@app.route('/api/name_part', methods=['POST'])
def name_part():
    """Claude looks at the marked area and says what it is."""
    p = proj()
    m = decode_mask(request.json.get('mask') or '', p.shape)
    try:
        return jsonify(name=namer.name_part(p, m))
    except ValueError as e:
        return err(str(e))
    except Exception as e:
        traceback.print_exc()
        return err(namer.friendly_error(e), 401 if isinstance(e, PermissionError) else 400)


@app.route('/api/identify', methods=['POST'])
def identify():
    """Claude recognises the painting (title, artist, year, museum, emoji). The page fills the fields."""
    try:
        return jsonify(namer.identify(proj()))
    except Exception as e:
        traceback.print_exc()
        return err(namer.friendly_error(e), 401 if isinstance(e, PermissionError) else 400)


@app.route('/api/describe', methods=['POST'])
def describe():
    """Claude picks the emojis and writes the honest sentence; the description keeps the Zamelody template."""
    import compose
    import report
    p = proj()
    with LOCK:
        snap = Project(p.path, copy.deepcopy(p.data))
    snap._img, snap.full_size, snap.H, snap.W = p.img, p.full_size, p.H, p.W
    snap._cache = {k: v for k, v in p._cache.items() if not isinstance(k, tuple)}
    if snap.data.get('mode') == 'whole':          # 'whole painting': Claude suggests the title + emoji only
        import whole
        try:
            sc = whole.compose(snap)
            groups = '\n'.join(f"- {g['name']} ({whole.label(g, sc['style'])}): "
                               + (' '.join(name(x) for x in g['notes']) or 'no note') for g in sc['groups'])
            saved = snap.data.pop('yt_title', None)
            default = whole.yt_title(snap)
            if saved:
                snap.data['yt_title'] = saved
            cl = namer.describe_whole(snap, groups, default)
        except Exception as e:
            traceback.print_exc()
            return err(namer.friendly_error(e), 401 if isinstance(e, PermissionError) else 400)
        with LOCK:
            if cl.get('title'):
                p.data['yt_title'] = snap.data['yt_title'] = cl['title']
            if cl.get('emoji') and not p.data.get('emoji'):
                p.data['emoji'] = snap.data['emoji'] = cl['emoji']
            p.save()
        desc, _ = whole.write_report(snap, sc, pipeline.warnings_for(snap))
        return jsonify(description=desc, report=read(snap, 'report.txt'), yt_title=whole.yt_title(snap))
    if not snap.tracks():
        return err('Mark at least one part first (step 2).')
    try:
        score = compose.compose(snap)
        rows, notes, _ = report.analyse(snap, score)
        cl = namer.describe(snap, rows, notes)
    except Exception as e:
        traceback.print_exc()
        return err(namer.friendly_error(e), 401 if isinstance(e, PermissionError) else 400)
    cl['fingerprint'] = report.fingerprint(rows, notes)
    with LOCK:
        if cl.get('title'):                       # Claude's title goes in the title box; the owner can change it
            p.data['yt_title'] = snap.data['yt_title'] = cl['title']
        p.data['claude_desc'] = cl
        p.save()
        snap.data['claude_desc'] = cl
    desc, _ = report.write(snap, score, pipeline.warnings_for(snap))
    return jsonify(description=desc, report=read(snap, 'report.txt'), yt_title=report.yt_title(snap))


@app.route('/api/phone', methods=['POST'])
def open_on_phone():
    """Let a phone on the same Wi-Fi use the app: start listening on the network, return the link + QR code."""
    try:
        url = phone.start(app)
        return jsonify(url=url, qr=phone.qr_png(url))
    except Exception as e:
        traceback.print_exc()
        return err(f'Could not open the app for the phone: {e}')


@app.route('/api/tempo', methods=['POST'])
def tempo():
    """Save the tempo the owner chose (60 = the usual Zamelody tempo)."""
    import compose
    p = proj()
    with LOCK:
        p.data['bpm'] = request.json.get('bpm', 60)
        p.data['bpm'] = compose.bpm_of(p)
        if p.data['bpm'] == compose.BPM:
            p.data.pop('bpm')
        p.save()
    return jsonify(bpm=compose.bpm_of(p))


@app.route('/api/mode', methods=['POST'])
def mode():
    """'scan' (the line plays the parts you mark) or 'whole' (the whole painting plays at once)."""
    p = proj()
    with LOCK:
        if request.json.get('mode') == 'whole':
            p.data['mode'] = 'whole'
        else:
            p.data.pop('mode', None)
        p.save()
    return jsonify(mode=p.data.get('mode') or 'scan')


@app.route('/api/intro', methods=['POST'])
def intro_switch():
    """The 8-second opening that explains the idea (rainbow on the piano + two colours), on or off."""
    p = proj()
    with LOCK:
        if request.json.get('on'):
            p.data['intro'] = True
        else:
            p.data.pop('intro', None)
        p.save()
    return jsonify(intro=bool(p.data.get('intro')))


def whole_view(p):
    import whole
    sc = whole.compose(p)
    st = whole.settings(p)
    trk = {t['group']: t for t in sc['tracks']}
    steps = {0.5: '8th notes', 1.0: 'quarter notes', 2.0: 'half notes', 4.0: 'whole notes'}
    groups = []
    for g in sc['groups']:
        t = trk.get(g['id'])
        groups.append(dict(
            id=g['id'], name=g['name'], auto_name=g['auto_name'], kind=g['kind'],
            color=list(whole.dot_colour(g)), area=round(g['area'] * 100, 1),
            label=whole.label(g, sc['style']), instrument=g['instrument'],
            formula_instrument=g.get('formula_instrument'), own=str(g['id']) in st['instr'],
            midi=g['notes'],
            cell=' · '.join(g['cell']) if g.get('cell') else '',
            notes=[name(x) for x in g['notes']], formula=[name(x) for x in g['formula']],
            moved=[f'{a} → {b}' for a, b in g.get('moved', [])],
            rhythm=(steps.get(g['step'], '') if t else 'no sound') if g['kind'] != 'white' else 'rolled, every 4 s',
            bass=bool(g.get('bass')), volume=st['volume'].get(str(g['id']), 100) if t else None))
    choices = sorted({n for n, k in INSTRUMENTS if k is not None} | set(whole.GM))
    return dict(settings=dict(style=st['style'], groups=st['groups'], soft=st['soft'], together=st['together']),
                instruments=choices, drums=whole.drum_names(),
                key=sc['key'], groups=groups, honest=whole.honest_lines(sc))


@app.route('/api/whole', methods=['GET', 'POST'])
def whole_route():
    """'Whole painting' mode: the colour groups (GET), or change the settings / names (POST)."""
    p = proj()
    if request.method == 'POST':
        b = request.json or {}
        with LOCK:
            w = p.data.setdefault('whole', {})
            if b.get('style') in ('ensemble', 'piano'):
                w['style'] = b['style']
            if 'groups' in b:
                w['groups'] = b['groups'] if b['groups'] in (3, 4, 5, 6) else 'auto'
                w.pop('names', None)                 # other groups: the old names no longer fit
                w.pop('volume', None)
                w.pop('instr', None)
            if 'together' in b:
                if b['together']:
                    w['together'] = True
                else:
                    w.pop('together', None)
            if 'soft' in b:
                w['soft'] = b['soft'] if b['soft'] in (0, 1, 2) else 0
                w.pop('names', None)
                w.pop('volume', None)
                w.pop('instr', None)
            if 'instr' in b:                         # {"id": 2, "instrument": "flute"} ('' = the formula's)
                ins = w.setdefault('instr', {})
                v = str(b['instr'].get('instrument') or '')
                if v:
                    ins[str(int(b['instr']['id']))] = v
                else:
                    ins.pop(str(int(b['instr']['id'])), None)
            if 'volume' in b:                        # {"id": 2, "volume": 80}
                vol = w.setdefault('volume', {})
                vol[str(int(b['volume']['id']))] = int(min(max(int(b['volume']['volume']), 0), 150))
            if 'name' in b:                          # {"id": 2, "name": "Poppies"}
                names = w.setdefault('names', {})
                nm = ' '.join(str(b['name'].get('name') or '').split())[:40]
                if nm:
                    names[str(int(b['name']['id']))] = nm
                else:
                    names.pop(str(int(b['name']['id'])), None)
            p.save()
    try:
        return jsonify(whole_view(p))
    except Exception as e:
        traceback.print_exc()
        return err(f'Could not read the colours: {e}')


@app.route('/api/whole_sound', methods=['POST'])
def whole_sound():
    """A few seconds of one colour group: its instrument (or drum) on its own notes, at its volume."""
    import render_audio
    import whole
    p = proj()
    sc = whole.compose(p)
    gid = int(request.json.get('id'))
    g = next((x for x in sc['groups'] if x['id'] == gid), None)
    t = next((x for x in sc['tracks'] if x['group'] == gid), None)
    if g is None or t is None:
        return err('This group is silent (black = no light).')
    vol = int(min(max(int(request.json.get('volume', t['volume'])), 0), 150))
    sf = config.SOUNDFONT_GS if os.path.exists(config.SOUNDFONT_GS) else None
    key = ('whole', t['program'], t['channel'], tuple(g['notes']), g['kind'], vol, g['instrument'])
    if key not in SOUNDS:
        try:
            if len(SOUNDS) > 60:
                SOUNDS.clear()
            if g['kind'] == 'black':
                SOUNDS[key] = render_audio.sample('drum', [], 'whole', vol, sf=sf, drum=whole.drum_key(g))
            else:
                SOUNDS[key] = render_audio.sample(g['instrument'], g['notes'], 'whole', vol, sf=sf,
                                                  program=t['program'], rolled=g['kind'] == 'white')
        except Exception as e:
            traceback.print_exc()
            return err(f'Could not play the sound: {e}')
    return send_file(io.BytesIO(SOUNDS[key]), mimetype='audio/wav', max_age=0)


@app.route('/api/whole_map')
def whole_map():
    """The painting, small, with one colour group shown and the rest dimmed (id=-1: the painting)."""
    import whole
    p = proj()
    gid = int(request.args.get('id', -1))
    img = p.img
    k = 700 / max(img.shape[:2])
    im = Image.fromarray(img).resize((max(1, round(img.shape[1] * k)), max(1, round(img.shape[0] * k))), Image.LANCZOS)
    if gid >= 0:
        a = np.asarray(im).astype(np.float32)
        lab = whole.label_image(a.astype(np.uint8), whole.compose(p))
        a = np.where((lab == gid)[..., None], a, a * 0.18 + 8)
        im = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    buf = io.BytesIO()
    im.save(buf, 'JPEG', quality=85)
    buf.seek(0)
    return send_file(buf, mimetype='image/jpeg', max_age=0)


@app.route('/api/whole_name', methods=['POST'])
def whole_name():
    """Claude looks at one colour group (outlined on the painting) and says what it is."""
    import whole
    p = proj()
    sc = whole.compose(p)
    gid = int(request.json.get('id'))
    lab = whole.label_image(p.img, sc)
    m = ndimage_open(lab == gid)
    try:
        return jsonify(name=namer.name_part(p, m))
    except ValueError as e:
        return err(str(e))
    except Exception as e:
        traceback.print_exc()
        return err(namer.friendly_error(e), 401 if isinstance(e, PermissionError) else 400)


def ndimage_open(m):
    """Drop single stray pixels, so the outline Claude sees is the group's real shapes."""
    from scipy import ndimage
    o = ndimage.binary_opening(m, iterations=2)
    return o if o.any() else m


@app.route('/api/scan', methods=['POST'])
def scan():
    """How the line moves: 'line' (left to right, usual) or 'radar' (360°, clockwise from 12 o'clock)."""
    import compose
    p = proj()
    with LOCK:
        if request.json.get('scan') == 'radar':
            p.data['scan'] = 'radar'
        else:
            p.data.pop('scan', None)
        p.save()
    return jsonify(scan=compose.scan_of(p))


@app.route('/api/suggest_tempo', methods=['POST'])
def suggest_tempo():
    """Claude suggests a tempo from the painting's mood. Nothing is saved: the owner decides."""
    try:
        return jsonify(namer.suggest_tempo(proj()))
    except Exception as e:
        traceback.print_exc()
        return err(namer.friendly_error(e), 401 if isinstance(e, PermissionError) else 400)


SOUNDS = {}


@app.route('/api/sound', methods=['POST'])
def sound():
    """A short sample of an instrument playing the part's notes, so the owner can hear it before choosing."""
    import render_audio
    j = request.json
    ins = j.get('instrument', 'strings')
    if ins not in dict(INSTRUMENTS) and ins not in dict(DRUMS):
        return err('Unknown instrument.')
    role = j.get('role') if j.get('role') in ROLES else 'chords'
    notes = [int(n) for n in (j.get('notes') or [])][:3]
    vol = volume_of(j)
    key = (ins, role, tuple(notes), vol)
    if key not in SOUNDS:
        try:
            if len(SOUNDS) > 60:
                SOUNDS.clear()
            SOUNDS[key] = render_audio.sample(ins, notes, role, vol)
        except Exception as e:
            traceback.print_exc()
            return err(f'Could not play the sound: {e}')
    return send_file(io.BytesIO(SOUNDS[key]), mimetype='audio/wav', max_age=0)


@app.route('/api/fonts')
def list_fonts():
    return jsonify(fonts=list(stylemod.fonts()))


@app.route('/api/style', methods=['POST'])
def save_style():
    p = proj()
    st = stylemod.clean(request.json.get('style'))
    with LOCK:
        p.data['style'] = st
        p.save()
    if request.json.get('as_default'):
        stylemod.save_user_defaults(st)
    return jsonify(style=st)


@app.route('/api/style_frame')
def style_frame():
    """One frame of the video with the current style, small, for the live sample."""
    import compose
    import render_video
    p = proj()
    t = min(max(float(request.args.get('t', 2)), 0), 59.9)
    with STYLE_LOCK:
        with LOCK:
            data = copy.deepcopy(p.data)
        key = json.dumps([data.get('parts'), data.get('bpm'), data.get('scan'), data.get('mode'), data.get('whole')],
                         sort_keys=True)
        snap = Project(p.path, data)
        snap._img, snap.full_size, snap.H, snap.W = p.img, p.full_size, p.H, p.W
        snap._cache = {k: v for k, v in p._cache.items() if not isinstance(k, tuple)}
        cached = STATE.get('score')
        whole_mode = data.get('mode') == 'whole'
        if not cached or cached[0] != key:
            import whole
            cached = (key, whole.compose(snap) if whole_mode else compose.compose(snap))
            STATE['score'] = cached
        if whole_mode:                       # the look only: no glow in the sample
            import render_whole
            r = render_whole.WholeRenderer(snap, cached[1], env={})
        else:
            r = render_video.Renderer(snap, cached[1])
        im = Image.fromarray(r.frame(t)).resize((540, 960), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, 'JPEG', quality=90)
    buf.seek(0)
    return send_file(buf, mimetype='image/jpeg', max_age=0)


# ---------------------------------------------------------------- jobs
def job_state():
    j = {k: JOB[k] for k in ('kind', 'running', 'progress', 'frames', 'eta', 'error', 'result')}
    j['log'] = JOB['log'][-12:]
    j['elapsed'] = round(time.time() - JOB['started']) if JOB['started'] else 0
    return j


def start_job(kind, fn):
    with LOCK:
        if JOB['running']:
            return err('A job is already running.')
        if not pipeline.check_ffmpeg():
            return err(config.FFMPEG_HELP)
        p = proj()
        snap = Project(p.path, copy.deepcopy(p.data))        # work on a copy: you can keep editing
        snap._img, snap.full_size, snap.H, snap.W = p._img, p.full_size, p.H, p.W
        snap._cache = {k: v for k, v in p._cache.items() if not isinstance(k, tuple)}
        if not snap.data.get('mode') == 'whole' and not snap.tracks():
            return err('Mark at least one part first (step 2).')
        cancel = threading.Event()
        JOB.update(kind=kind, running=True, log=[], progress=0.0, frames=None, started=time.time(),
                   eta=None, error=None, result=None, cancel=cancel)

    def log(msg):
        JOB['log'].append(str(msg))

    def run():
        try:
            JOB['result'] = fn(snap, log, cancel)
            JOB['progress'] = 1.0
        except InterruptedError:
            JOB['error'] = 'Cancelled.'
        except Exception as e:
            traceback.print_exc()
            JOB['error'] = f'{type(e).__name__}: {e}'
        finally:
            JOB['running'] = False
    threading.Thread(target=run, daemon=True).start()
    return jsonify(job_state())


def read(p, f):
    path = os.path.join(p.folder, f)
    if os.path.exists(path):
        with open(path, encoding='utf-8') as fh:
            return fh.read()
    return ''


@app.route('/api/preview', methods=['POST'])
def preview():
    def fn(p, log, cancel):
        score, frames = pipeline.preview(p, log)
        JOB['progress'] = 1.0
        try:
            with open(p.work('levels.json')) as f:
                levels = json.load(f)
        except (OSError, ValueError):
            levels = {}
        return dict(frames=[os.path.relpath(f, p.folder).replace(os.sep, '/') for f in frames],
                    audio='preview_mix.wav', report=read(p, 'report.txt'),
                    description=read(p, 'description.txt'), yt_title=report_title(p),
                    pinned=read(p, 'pinned_comment.txt'),
                    tracks=[dict(name=t['name'], instrument=t['instrument'], color=t['color'],
                                 file=t['file'], notes=len(t['events']), rhythm=t['rhythm'],
                                 volume=t.get('volume', 100), level=levels.get(t['file'], 0.0),
                                 group=t.get('group'),
                                 used=' '.join(name(n) for n in sorted({e['note'] for e in t['events']}))
                                 if not t['rhythm'] or t.get('kind') == 'white' else 'no note')
                            for t in score['tracks']])
    return start_job('preview', fn)


@app.route('/api/export', methods=['POST'])
def export():
    def fn(p, log, cancel):
        def progress(i, n):
            JOB['frames'] = [i, n]
            JOB['progress'] = 0.05 + 0.95 * i / n
            el = time.time() - t_start[0]
            JOB['eta'] = round(el / i * (n - i)) if i > 30 else None
        t_start = [time.time()]
        log('Preparing notes, stems and audio...')
        score, _ = pipeline.preview(p, log)
        JOB['progress'] = 0.05
        log('Rendering the 4K video (this takes a few minutes)...')
        t_start[0] = time.time()
        out = os.path.join(p.out, 'short_4k.mp4')
        import render_video
        fp = video_fp(p)                      # the settings this video is made with
        render_video.full_video(p, score, os.path.join(p.out, 'preview_mix.wav'), out, progress, cancel)
        with open(p.work('video_fp.txt'), 'w') as f:
            f.write(fp)
        log('Done.')
        return dict(video='short_4k.mp4', description=read(p, 'description.txt'), yt_title=report_title(p),
                    pinned=read(p, 'pinned_comment.txt'),
                    report=read(p, 'report.txt'), folder=p.folder)
    return start_job('export', fn)


MIX_LOCK = threading.Lock()


@app.route('/api/mixer')
def mixer():
    """The mixer of the last preview, with the saved volumes (so it is there again after reopening)."""
    import render_audio
    p = proj()
    tracks = tracks_of(p)
    levels = render_audio.stems_for(p, tracks)
    if levels is None:
        return jsonify(tracks=None)
    return jsonify(tracks=[dict(name=t['name'], instrument=t['instrument'], color=t['color'], file=t['file'],
                                volume=t['volume'], level=levels[t['file']], group=t.get('group'))
                           for t in tracks])


@app.route('/api/remix', methods=['POST'])
def remix():
    """The volumes changed: make preview_mix.wav again from the stems, so the preview music has the mix too."""
    import render_audio
    if JOB['running']:
        return err('Please wait until the current job has finished.')
    p = proj()
    vols = (request.json or {}).get('whole_volume')
    if vols is not None:                       # 'whole painting' mode: the group volumes, saved here
        with LOCK:
            w = p.data.setdefault('whole', {})
            w['volume'] = {str(k): int(min(max(int(v), 0), 150)) for k, v in vols.items()}
            p.save()
    with MIX_LOCK:
        try:
            render_audio.remix(p, tracks_of(p))
        except FileNotFoundError as e:
            return err(str(e))
        except Exception as e:
            traceback.print_exc()
            return err(f'Could not mix: {e}')
    return jsonify(audio='preview_mix.wav')


@app.route('/api/video_state')
def video_state():
    return jsonify(outdated=video_outdated(proj()))


@app.route('/api/cancel', methods=['POST'])
def cancel():
    if JOB['cancel']:
        JOB['cancel'].set()
    return jsonify(job_state())


@app.route('/api/job')
def job():
    return jsonify(job_state())


@app.route('/api/final_music', methods=['POST'])
def final_music():
    p = proj()
    f = request.files.get('music')
    if not f:
        return err('Choose your music file (WAV or MP3).')
    ext = os.path.splitext(f.filename)[1].lower() or '.wav'
    path = p.work('final_music' + ext)
    f.save(path)
    try:
        out, warns = pipeline.replace_audio(p, path)
    except Exception as e:
        return err(str(e))
    return jsonify(video=os.path.basename(out), warnings=warns)


@app.route('/api/open_folder', methods=['POST'])
def open_folder():
    folder = proj().folder
    try:
        if os.name == 'nt':
            os.startfile(folder)
        elif sys.platform == 'darwin':
            os.system(f'open "{folder}"')
        else:
            os.system(f'xdg-open "{folder}" >/dev/null 2>&1 &')
    except Exception as e:
        return err(str(e))
    return jsonify(ok=True, folder=folder)


@app.errorhandler(400)
def bad(e):
    return jsonify(error=getattr(e, 'description', str(e))), 400


def free_port(start=7860):
    for port in range(start, start + 50):
        with socket.socket() as s:
            try:
                s.bind(('127.0.0.1', port))
                return port
            except OSError:
                continue
    return 0


def main():
    port = free_port()
    url = f'http://127.0.0.1:{port}'
    print('=' * 60)
    print(' Zamelody Art-to-Music')
    print(f' Open {url} in your browser (it should open by itself).')
    print(' Keep this window open while you work. Close it to quit.')
    print('=' * 60, flush=True)
    stylemod.warm_up()
    updater.start_background_checks()
    if not pipeline.check_ffmpeg():
        print('\nWARNING: ' + config.FFMPEG_HELP + '\n', flush=True)
    if '--no-browser' not in sys.argv:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    import logging
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    app.run(host='127.0.0.1', port=port, threaded=True, debug=False)


if __name__ == '__main__':
    main()
