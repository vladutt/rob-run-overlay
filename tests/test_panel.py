"""Panel settings, access rules and filtering. Uses a temporary settings file."""
import json, sys, tempfile, urllib.error, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
from panel import Panel, Settings
catalog = json.loads((ROOT/'data/catalog.json').read_text(encoding='utf-8'))
path = Path(tempfile.mkdtemp())/'settings.json'
path.write_text('{"hotkey": "F9", "window_title": "ROB RUN"}')   # file from the previous version
s = Settings(path, catalog); assert s.data['hotkey'] == 'F9' and s.data['enabled'] and len(s.needed()) == 108
p = Panel(ROOT, catalog, s, {'text': 'x', 'ok': True})
def call(url, body=None, **headers):
    r = urllib.request.Request(p.url+url, None if body is None else json.dumps(body).encode(), {'X-Panel-Token': p.token, **headers})
    try:
        with urllib.request.urlopen(r, timeout=5) as f: return f.status, f.read()
    except urllib.error.HTTPError as e: return e.code, e.read()
assert call('')[0] == 200 and b'__' not in call('')[1].split(b'<script>')[1][:200]
assert all(call('icon/'+i['id'])[0] == 200 for i in catalog['items'])
assert call('icon/../settings.json')[0] == 404
assert call('settings', {'enabled': False}, **{'X-Panel-Token': 'wrong'})[0] == 403
assert call('state', Host='evil.example')[0] == 403 and call('', Host='evil.example')[0] == 403
for bad in ({'hotkey': 'F12'}, {'tiers': ['x']}, {'enabled': 'yes'}, {'delivered': [1]}): assert call('settings', bad)[0] == 400, bad
assert call('deliver', [])[0] == 400 and s.data['enabled'] and s.data['hotkey'] == 'F9'
# Alcohol x10 is in collections 0 and 7: it stays needed until both are ticked
call('deliver', {'keys': ['0:alcohol_box_1'], 'delivered': True}); assert s.needed()['alcohol_box_1'] == ('basic', 1)
call('deliver', {'keys': ['7:alcohol_box_1', 'nope'], 'delivered': True}); assert 'alcohol_box_1' not in s.needed()
call('deliver', {'keys': ['14:toy_3'], 'delivered': True}); assert 'toy_3' not in s.needed() and 'cigar_2' in s.needed()
assert not s.data['tutorial_done']; call('settings', {'tutorial_done': True}); assert Settings(path, catalog).data['tutorial_done']
assert Settings(path, catalog).data['delivered'] == ['0:alcohol_box_1', '14:toy_3', '7:alcohol_box_1']
call('settings', {'tiers': ['gold']}); assert {t for t, _ in s.needed().values()} == {'gold'}
# the window's open request: a reload is fine, closing is noticed
import socket, time
def window():
    c = socket.create_connection(('127.0.0.1', p.port)); c.sendall(f'GET /alive HTTP/1.1\r\nHost: 127.0.0.1:{p.port}\r\nX-Panel-Token: {p.token}\r\n\r\n'.encode()); c.recv(100); return c
assert not p.closed(0); c = window(); time.sleep(.7); assert p.windows == 1 and not p.closed(0)
c.close(); time.sleep(.3); c = window(); time.sleep(1); assert not p.closed(1)
c.close(); time.sleep(.8); assert p.closed(.5) and not p.closed(3)
call('quit', {}); assert p.quit.is_set(); print('panel OK')
