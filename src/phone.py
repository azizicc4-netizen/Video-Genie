"""Use the app from a phone on the same Wi-Fi.

The app normally listens on this computer only (127.0.0.1). "📱 Open on phone" starts a second listener on the
home network and shows a QR code. Only a phone that opened the QR link (it carries a secret code) gets in;
anyone else on the network sees "Scan the QR code again".
"""
import base64
import io
import secrets
import socket
import threading

from flask import request

def _token():
    """Kept in settings.json, so a phone stays signed in after the app restarts."""
    import json
    import namer
    s = namer._settings()
    if not s.get('phone_token'):
        s['phone_token'] = secrets.token_urlsafe(9)
        try:
            with open(namer.SETTINGS, 'w', encoding='utf-8') as f:
                json.dump(s, f, indent=1)
        except OSError:
            pass
    return s['phone_token']


TOKEN = _token()
COOKIE = 'zamelody_phone'
STATE = dict(url=None, error=None)
_LOCK = threading.Lock()


def local_ip():
    """This computer's address on the home network (no data is sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('10.255.255.255', 1))
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def _free_port(start=7870):
    for port in range(start, start + 50):
        with socket.socket() as s:
            try:
                s.bind(('0.0.0.0', port))
                return port
            except OSError:
                continue
    return None


def start(app):
    """Start the network listener once. Returns the link for the phone (with the secret code)."""
    with _LOCK:
        if STATE['url']:
            return STATE['url']
        ip = local_ip()
        if not ip or ip.startswith('127.'):
            raise RuntimeError('This computer is not on a network. Connect it to your Wi-Fi first.')
        port = _free_port()
        if not port:
            raise RuntimeError('No free network port found.')
        from werkzeug.serving import make_server
        srv = make_server('0.0.0.0', port, app, threaded=True)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        STATE['url'] = f'http://{ip}:{port}/?t={TOKEN}'
        return STATE['url']


def qr_png(text):
    import qrcode
    img = qrcode.make(text, box_size=8, border=2)
    buf = io.BytesIO()
    img.save(buf, 'PNG')
    return 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode()


def guard():
    """Flask before_request: this computer always gets in; a phone only with the secret code."""
    if request.remote_addr in ('127.0.0.1', '::1'):
        return None
    if request.cookies.get(COOKIE) == TOKEN:
        return None
    if request.args.get('t') == TOKEN:
        return None                     # the page sets the cookie (see after())
    return ('<h2 style="font-family:sans-serif">Zamelody: scan the QR code again</h2>'
            '<p style="font-family:sans-serif">On the computer: click 📱 Phone, then scan the code.</p>', 403)


def after(resp):
    if request.remote_addr not in ('127.0.0.1', '::1') and request.args.get('t') == TOKEN:
        resp.set_cookie(COOKIE, TOKEN, max_age=7 * 24 * 3600, samesite='Lax', httponly=True)
    return resp
