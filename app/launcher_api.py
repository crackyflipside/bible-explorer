"""Browser choice of the Windows launcher "Bible Explorer.exe" (config/launcher.json in the app folder).

GET  /api/launcher/browser   -> {"browser": ..., "ask_again": ..., "ungoogled_chromium_installed": bool, "config_file": "config/launcher.json"}
POST /api/launcher/browser   {"browser": "default" | "ungoogled-chromium" | "firefox"}  saves the choice
                             {"ask_again": true}  the launcher asks again on its next start
The launcher reads this file; nothing here starts, downloads or opens a browser.
"""
import json, os, threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / 'config' / 'launcher.json'
CHOICES = ('default', 'ungoogled-chromium', 'firefox')
_lock = threading.Lock()


def _read():
    try:
        d = json.loads(CONFIG.read_text(encoding='utf-8-sig'))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _chromium_installed():
    b = ROOT / 'browser'
    if (b / 'ungoogled-chromium' / 'chrome.exe').is_file() or (b / 'chrome.exe').is_file():
        return True
    try:
        return any((d / 'chrome.exe').is_file() for d in b.iterdir() if d.is_dir())
    except OSError:
        return False


def state():
    d = _read()
    b = d.get('browser') if isinstance(d.get('browser'), str) else ''
    return {'browser': b, 'ask_again': bool(d.get('ask_again')), 'ungoogled_chromium_installed': _chromium_installed(),
            'config_file': 'config/launcher.json'}


def save(body):
    if not isinstance(body, dict):
        raise ValueError('expected a JSON object')
    with _lock:
        d = _read()
        if 'browser' in body:
            v = body['browser']
            if v not in CHOICES:
                raise ValueError('browser must be one of: ' + ', '.join(CHOICES))
            d['browser'] = v
            d.pop('ask_again', None)
        if body.get('ask_again') is True:
            d['ask_again'] = True
        elif body.get('ask_again') is False:
            d.pop('ask_again', None)
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        tmp = CONFIG.with_suffix('.json.tmp')
        tmp.write_text(json.dumps(d, indent=2) + '\n', encoding='utf-8')
        os.replace(tmp, CONFIG)
    return state()


def handle(h, method):
    if method == 'GET':
        return h.out(200, state())
    try:
        body = json.loads(h.body(max_n=4096) or b'{}')
        return h.out(200, save(body))
    except ValueError as e:
        return h.out(400, {'error': str(e)})
