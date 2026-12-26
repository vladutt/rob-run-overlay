"""Control panel: a page served only to this computer (127.0.0.1) and the settings behind it."""
import json
import os
import secrets
import select
import subprocess
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import plants
import watcher

TIERS = ('basic', 'purple', 'gold')
HOTKEYS = [f'F{n}' for n in range(1, 25) if n != 12]   # F12 is reserved by Windows and Steam
DEFAULTS = {'enabled': True, 'hotkey': 'F8', 'window_title': 'ROB RUN', 'tiers': list(TIERS), 'delivered': [],
            'auto_scan': True, 'key_info': True, 'marker': 'badge', 'plants': [],
            'tutorial_done': False}


class Settings:
    """settings.json, shared by the panel thread and the main loop."""

    def __init__(self, path, catalog):
        self.path, self.lock = Path(path), threading.Lock()
        self.collections = catalog['collections']
        self.known = {f'{c["id"]}:{i["id"]}' for c in self.collections for i in c['items']}
        self.data = dict(DEFAULTS)
        if self.path.exists():
            self.data.update(self.clean(json.loads(self.path.read_text(encoding='utf-8-sig'))))
        self.write()

    def clean(self, changes):
        """Keep only valid values; raises ValueError on a bad one."""
        result = {}
        for key, value in changes.items():
            if key in ('enabled', 'auto_scan', 'key_info', 'tutorial_done'):
                ok = isinstance(value, bool)
            elif key == 'hotkey':
                value = str(value).strip().upper()
                ok = value in HOTKEYS
            elif key == 'marker':
                ok = value in ('badge', 'frame')
            elif key == 'window_title':
                ok = isinstance(value, str) and 0 < len(value.strip()) < 200
            elif key == 'tiers':
                ok = isinstance(value, list) and all(v in TIERS for v in value)
            elif key == 'plants':
                value, ok = plants.clean(value), True
            elif key == 'delivered':
                ok = isinstance(value, list) and all(isinstance(v, str) for v in value)
                value = sorted(set(value) & self.known) if ok else value
            else:
                continue
            if not ok:
                raise ValueError(f'Invalid value for {key}')
            result[key] = value
        return result

    def write(self):
        temporary = self.path.with_suffix('.tmp')
        temporary.write_text(json.dumps(self.data, indent=2), encoding='utf-8')
        os.replace(temporary, self.path)

    def update(self, changes):
        changes = self.clean(changes)
        with self.lock:
            self.data = {**self.data, **changes}
            self.write()

    def toggle(self, keys, delivered):
        """Tick or untick items, relative to the current state."""
        with self.lock:
            current = set(self.data['delivered'])
            current = current | (set(keys) & self.known) if delivered else current - set(keys)
            self.data = {**self.data, 'delivered': sorted(current)}
            self.write()

    def needed(self):
        """{item id: (highest tier that still needs it, number of such collections)}."""
        data, found = self.data, {}
        for collection in self.collections:
            if collection['tier'] not in data['tiers']:
                continue
            for item in collection['items']:
                if f'{collection["id"]}:{item["id"]}' not in data['delivered']:
                    found.setdefault(item['id'], []).append(collection['tier'])
        return {key: (max(tiers, key=TIERS.index), len(tiers)) for key, tiers in found.items()}


class Panel:
    def __init__(self, base, catalog, settings, status):
        self.base, self.settings, self.status = Path(base), settings, status
        self.windows, self.closed_at, self.ever_opened = 0, None, False
        self.window_lock = threading.Lock()
        self.token, self.quit = secrets.token_urlsafe(24), threading.Event()
        names = {i['id']: i['name'] for i in catalog['items']}
        self.icons = {key: self.base / 'data' / 'icons' / f'{key}.png' for key in names}
        places = json.loads((self.base / 'data' / 'sources.json').read_text(encoding='utf-8'))
        sources = places['items']
        self.places = {p.stem: p for p in (self.base / 'data' / 'places').glob('*.png')}
        decoders = json.loads((self.base / 'data' / 'decoders.json').read_text(encoding='utf-8'))['groups']
        counts, cards = {}, []
        for c in catalog['collections']:
            counts[c['tier']] = counts.get(c['tier'], 0) + 1
            cards.append({'id': c['id'], 'tier': c['tier'], 'title': f'{c["tier"].title()} {counts[c["tier"]]}',
                          'items': [{'id': i['id'], 'name': names[i['id']], 'quantity': i['quantity'],
                                     **sources.get(i['id'], {})} for i in c['items']]})
        self.page = ((self.base / 'panel.html').read_text(encoding='utf-8')
                     .replace('__TOKEN__', self.token).replace('__HOTKEYS__', json.dumps(HOTKEYS))
                     .replace('__PLACES__', json.dumps(places['icons'])).replace('__DECODERS__', json.dumps(decoders))
                     .replace('__BOOSTERS__', json.dumps(plants.BOOSTERS)).replace('__GROW__', str(plants.GROW))
                     .replace('__CARDS__', json.dumps(cards).replace('<', '\\u003c'))).encode('utf-8')
        panel = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def reply(self, code, body=b'', kind='application/json'):
                self.send_response(code)
                self.send_header('Content-Type', kind)
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'max-age=3600' if kind in ('image/png', 'font/ttf') else 'no-store')
                self.send_header('X-Frame-Options', 'DENY')
                self.end_headers()
                self.wfile.write(body)

            def allowed(self, token):
                """Other websites must not be able to read or change anything here."""
                if self.headers.get('Host') != f'127.0.0.1:{panel.port}':
                    return False
                return not token or secrets.compare_digest(self.headers.get('X-Panel-Token', ''), panel.token)

            def state(self):
                return json.dumps({**panel.settings.data, 'status': dict(panel.status),
                                   'startup': watcher.enabled()}).encode()

            def do_GET(self):
                if not self.allowed(self.path in ('/state', '/alive')):
                    self.reply(403)
                elif self.path == '/':
                    self.reply(200, panel.page, 'text/html; charset=utf-8')
                elif self.path == '/state':
                    self.reply(200, self.state())
                elif self.path == '/alive':
                    self.alive()
                elif self.path == '/font':
                    self.reply(200, (panel.base / 'data' / 'font' / 'Saira.ttf').read_bytes(), 'font/ttf')
                elif self.path == '/app.png':
                    self.reply(200, (panel.base / 'data' / 'app.png').read_bytes(), 'image/png')
                elif self.path.startswith('/place/') and self.path[7:] in panel.places:
                    self.reply(200, panel.places[self.path[7:]].read_bytes(), 'image/png')
                elif self.path.startswith('/icon/') and self.path[6:] in panel.icons:
                    self.reply(200, panel.icons[self.path[6:]].read_bytes(), 'image/png')
                else:
                    self.reply(404)

            def alive(self):
                """Stays open as long as the panel window does; that is how we notice it closing."""
                panel.window(1)
                try:
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/plain')
                    self.end_headers()
                    self.wfile.write(b'.')
                    while not panel.quit.is_set():
                        ready, _, _ = select.select([self.connection], [], [], .5)
                        if ready and not self.connection.recv(1024):
                            break
                except OSError:
                    pass
                finally:
                    panel.window(-1)

            def do_POST(self):
                if not self.allowed(True):
                    return self.reply(403)
                try:
                    size = int(self.headers.get('Content-Length', 0))
                    if size > 100_000:
                        raise ValueError('Too large')
                    body = json.loads(self.rfile.read(size) or b'{}')
                    if self.path == '/settings':
                        panel.settings.update(body)
                    elif self.path == '/deliver':
                        panel.settings.toggle([str(k) for k in body['keys']], bool(body['delivered']))
                    elif self.path == '/startup':
                        watcher.set_enabled(bool(body['on']))
                    elif self.path == '/quit':
                        panel.quit.set()
                    else:
                        return self.reply(404)
                except (ValueError, KeyError, TypeError, AttributeError, OSError) as error:
                    return self.reply(400, json.dumps({'error': str(error)}).encode())
                self.reply(200, self.state())

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        self.url = f'http://127.0.0.1:{self.port}/'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def window(self, change):
        with self.window_lock:
            self.windows += change
            self.ever_opened = True
            self.closed_at = None if self.windows else time.monotonic()

    def closed(self, grace=3):
        """True once the last panel window has been gone for a moment (a reload reconnects at once)."""
        with self.window_lock:
            return self.closed_at is not None and time.monotonic() - self.closed_at > grace

    def stop(self):
        """Ends the open request of the panel window too, so that window closes itself."""
        self.quit.set()
        self.server.shutdown()
        self.server.server_close()

    def open(self):
        """In a window of its own with Edge, otherwise in the default browser."""
        for root in ('ProgramFiles(x86)', 'ProgramFiles'):
            edge = Path(os.environ.get(root, '')) / 'Microsoft/Edge/Application/msedge.exe'
            if edge.is_file():
                subprocess.Popen([str(edge), f'--app={self.url}', '--window-size=976,999'])
                return
        webbrowser.open(self.url)
