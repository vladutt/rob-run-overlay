"""Closing the inventory removes everything at once: fading out, over a moving world, during a scan or a rescan."""
import os; os.environ.setdefault('OPENBLAS_NUM_THREADS', '2')   # as in the program
import sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
import numpy as np
from PIL import Image
from scanner import Scanner
import overlay as o
rng = np.random.default_rng(3)
worlds = [Image.fromarray(rng.integers(20, 150, (45, 80, 3), dtype=np.uint8)).resize((2560, 1440), Image.Resampling.BICUBIC) for _ in range(3)]
opened = worlds[0].copy(); opened.paste(Image.open(ROOT/'tests/samples/user_storage_2.webp').convert('RGB'), (411, 152))
moved = opened.copy(); moved.paste((45, 42, 40), (1130, 700, 1500, 900))
fades = [Image.blend(opened, worlds[0], k/4) for k in range(1, 4)]
rect, closed_at, scene = (0, 0, 2560, 1440), None, opened
def current():
    if closed_at is None: return scene
    t = time.monotonic()-closed_at
    return fades[int(t/.05)] if t < .15 else worlds[int(t/.1) % 3]   # .15 s fade, then the player looks around
class Fake:
    visible = False; image = None; pos = (0, 0); late = 0
    def show(self, image, x, y):
        self.visible, self.image, self.pos = True, image, (x, y)
        if closed_at and time.monotonic()-closed_at > .6: self.late += 1
    def hide(self): self.visible = False
fake = Fake()
def grab(area):
    s = current().convert('RGBA')
    if fake.visible: s.alpha_composite(fake.image, fake.pos)
    return s.convert('RGB').crop(area)
det = Scanner(ROOT/'data')
app = o.App(det, o.item_tiers(det.catalog), fake, grab, lambda: rect, lambda: None, lambda _: None)
def until(cond, limit):
    t = time.monotonic()
    while not cond() and time.monotonic()-t < limit: app.tick(); time.sleep(.02)
    return time.monotonic()-t
bad = []
def close(name):
    """Seconds until nothing is on screen for good."""
    global closed_at, scene
    fake.late = 0; closed_at = time.monotonic(); gone = 0
    while time.monotonic()-closed_at < 2.5:
        app.tick(); time.sleep(.02)
        if fake.visible: gone = time.monotonic()-closed_at
    print(f'{name}: gone after {gone:.2f}s'); bad.extend([name] if gone > .6 or fake.late else [])
    app.stop(); app.muted = False; app.next_watch = 0; closed_at, scene = None, opened
ready = lambda: app.result and not app.job and fake.visible
for marker in ('badge', 'frame'):
    app.marker, app.auto = marker, False
    app.tick(True); until(ready, 10); assert len(app.result.items) == 35; close(f'{marker}, F8')
    app.auto = True; until(ready, 10); close(f'{marker}, automatic')
    until(ready, 10); scene = moved; until(lambda: app.job, 3); assert app.job; close(f'{marker}, during a rescan')
    until(lambda: app.job, 5); assert app.job; close(f'{marker}, during the first scan')
print('close OK' if not bad else f'TOO SLOW: {bad}'); sys.exit(bool(bad))
