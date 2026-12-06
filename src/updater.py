"""Automatic updates: the app checks GitHub for a newer version and installs it with one click.

Only the app's own files are replaced (src, assets, examples, the launcher...). The paintings in
"Zamelody Projects" and the Python setup in ".venv" are never touched.
After an update the app quits with exit code 3; Zamelody.bat sees that and starts it again.
"""
import io
import os
import shutil
import sys
import threading
import time
import urllib.parse
import urllib.request
import zipfile

import config

REPO = 'azizicc4-netizen/Video-Genie'
BRANCH = 'claude/zamelody-art-to-music-g8jxjz'
ITEMS = ['src', 'assets', 'examples', 'README.md', 'CLAUDE.md', 'requirements.txt',
         'requirements-nodeps.txt', 'build_exe.bat', 'zamelody.spec', 'Zamelody.bat']
RESTART_CODE = 3
CHECK_EVERY = 15 * 60          # seconds

STATE = dict(enabled=False, current=None, latest=None, message='', date='', available=False,
             error=None, checked=0, updating=False)
_LOCK = threading.Lock()


def enabled():
    """On for the normal Windows install. Off for the .exe build and for a developer's git checkout
    (it would overwrite the work there). ZAMELODY_UPDATE=1 forces it on, 0 off."""
    force = os.environ.get('ZAMELODY_UPDATE')
    if force is not None:
        return force == '1'
    if getattr(sys, 'frozen', False):
        return False
    if os.path.isdir(os.path.join(config.APP_DIR, '.git')):
        return False
    return os.name == 'nt'


def _version_file():
    return os.path.join(config.APP_DIR, 'version.txt')


def current():
    try:
        with open(_version_file(), encoding='utf-8') as f:
            return f.read().strip() or None
    except OSError:
        return None


def _get(url, timeout=30):
    req = urllib.request.Request(url, headers={'User-Agent': 'Zamelody-app',
                                               'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def check():
    """Ask GitHub for the newest version. Never raises: problems go in STATE['error']."""
    import json
    STATE['enabled'] = enabled()
    STATE['current'] = current()
    if not STATE['enabled']:
        return STATE
    try:
        d = json.loads(_get(f'https://api.github.com/repos/{REPO}/commits/'
                            + urllib.parse.quote(BRANCH, safe='')))
        STATE.update(latest=d['sha'], message=d['commit']['message'].splitlines()[0][:140],
                     date=d['commit']['committer']['date'][:10], error=None)
        STATE['available'] = d['sha'] != STATE['current']
    except Exception as e:
        STATE['error'] = f'Could not check for updates ({type(e).__name__}).'
    STATE['checked'] = time.time()
    return STATE


def apply():
    """Download the newest version and copy it over the app's files. Returns the new version id."""
    with _LOCK:
        STATE['updating'] = True
        try:
            sha = check()['latest']
            if not sha:
                raise RuntimeError(STATE['error'] or 'No update found.')
            data = _get(f'https://codeload.github.com/{REPO}/zip/{sha}', timeout=120)
            root = config.APP_DIR
            tmp = os.path.join(root, '.update_tmp')
            shutil.rmtree(tmp, ignore_errors=True)
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                z.extractall(tmp)
            tops = [d for d in os.listdir(tmp) if os.path.isdir(os.path.join(tmp, d))]
            src_root = os.path.join(tmp, tops[0])
            if not os.path.exists(os.path.join(src_root, 'src', 'app.py')):
                raise RuntimeError('The download does not look like the Zamelody app.')

            def read(p):
                try:
                    with open(p, 'rb') as f:
                        return f.read()
                except OSError:
                    return None
            deps_changed = any(read(os.path.join(root, f)) != read(os.path.join(src_root, f))
                               for f in ('requirements.txt', 'requirements-nodeps.txt'))
            for item in ITEMS:
                s = os.path.join(src_root, item)
                d = os.path.join(root, item)
                if not os.path.exists(s):
                    continue
                if os.path.isdir(s):
                    shutil.copytree(s, d, dirs_exist_ok=True)
                elif item == 'Zamelody.bat':
                    # A running .bat must not be overwritten; Zamelody.bat swaps it in on restart.
                    if read(s) != read(d):
                        shutil.copyfile(s, d + '.new')
                else:
                    shutil.copyfile(s, d)
            if deps_changed:
                os.makedirs(os.path.join(root, '.venv'), exist_ok=True)
                with open(os.path.join(root, '.venv', 'update_deps.txt'), 'w') as f:
                    f.write('install the new requirements on the next start\n')
            with open(_version_file(), 'w', encoding='utf-8') as f:
                f.write(sha + '\n')
            shutil.rmtree(tmp, ignore_errors=True)
            STATE.update(current=sha, available=False)
            return sha
        finally:
            STATE['updating'] = False


def restart_soon(delay=0.8):
    """Quit with the restart code after the page got its answer; Zamelody.bat starts the app again."""
    threading.Timer(delay, lambda: os._exit(RESTART_CODE)).start()


def start_background_checks():
    def loop():
        while True:
            check()
            time.sleep(CHECK_EVERY)
    if enabled():
        threading.Thread(target=loop, daemon=True).start()
