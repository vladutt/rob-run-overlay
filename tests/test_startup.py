"""Starts a renamed copy next to a fake game window: opens minimized, stops with the game. Does not touch a running overlay."""
import os; os.environ.setdefault('OPENBLAS_NUM_THREADS', '2')   # as in the program
import ctypes, json, shutil, sys, tempfile, threading, time
from ctypes import wintypes as w
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
import overlay as o, watcher
# the watcher launches once per game start
seen, launched = iter([False, True, True, False, False, True, True]), []
left = [7]
def still(): left[0] -= 1; return left[0] >= 0
watcher.watch(False, lambda: launched.append(1), lambda: next(seen), still, 0); assert len(launched) == 2
seen, left[0] = iter([True, True, False, True]), 4; launched.clear()
watcher.watch(True, lambda: launched.append(1), lambda: next(seen), still, 0); assert len(launched) == 1; print('watcher launches once per game start')
base = Path(tempfile.mkdtemp()); shutil.copytree(ROOT/'data', base/'data')
(base/'panel.html').write_text((ROOT/'panel.html').read_text(encoding='utf-8').replace('<title>Rob Run Overlay', '<title>RR Test Panel'), encoding='utf-8')
(base/'settings.json').write_text(json.dumps({'hotkey': 'F20', 'window_title': 'RR TEST GAME'}))
o.BASE, o.PANEL_TITLE, sys.argv = base, 'RR Test Panel', ['overlay.py', '--with-game']
stop = threading.Event()
def game():
    proc = o.WNDPROC(lambda h, m, a, b: o.u32.DefWindowProcW(h, m, a, b)); inst = o.k32.GetModuleHandleW(None)
    c = o.WNDCLASS(proc=proc, inst=inst, name='UnityWndClass'); o.u32.RegisterClassW(ctypes.byref(c))
    h = o.u32.CreateWindowExW(0, 'UnityWndClass', 'RR TEST GAME', 0x80000000, 0, 0, 1, 1, None, None, inst, None); m = w.MSG()
    while not stop.is_set():
        while o.u32.PeekMessageW(ctypes.byref(m), None, 0, 0, 1): o.u32.DispatchMessageW(ctypes.byref(m))
        time.sleep(.05)
    o.u32.DestroyWindow(h)
threading.Thread(target=game, daemon=True).start(); time.sleep(.3); assert watcher.game_open('RR TEST GAME')
o.proto(o.u32, 'IsIconic', w.BOOL, w.HWND); front = o.u32.GetForegroundWindow(); notes = {}
def look():
    time.sleep(8); p = o.panel_windows(); notes.update(panels=len(p), minimized=all(map(o.u32.IsIconic, p)), focus=o.u32.GetForegroundWindow() == front)
    notes['closed'] = time.monotonic(); stop.set()
threading.Thread(target=look, daemon=True).start()
o.main(); took = time.monotonic()-notes['closed']; time.sleep(1.5)
print(notes, f'stopped {took:.0f}s after the game', 'panel windows left:', len(o.panel_windows()))
assert notes['panels'] == 1 and notes['minimized'] and 9 < took < 14 and not o.panel_windows(); print('startup OK')
