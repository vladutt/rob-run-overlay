"""Simulates the game: F8, loading, moved items, closed inventory. The fake screen includes the overlay, as in reality."""
import os; os.environ.setdefault('OPENBLAS_NUM_THREADS', '2')   # as in the program
import sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
from PIL import Image
from scanner import Scanner
import overlay as o
def full(name):
    f = Image.new('RGB', (2560, 1440), (70, 65, 60))
    if name: f.paste(Image.open(ROOT/'tests/samples'/name).convert('RGB'), (411, 152) if name == 'user_storage_2.webp' else (400, 130))  # cropped differently: align the inventories
    return f
class Fake:
    visible = False; loads = 0; image = None
    def show(self, image, x, y):
        self.visible, self.image, self.pos = True, image, (x, y)
        if image.width < 2000: self.loads += 1; self.sample = image; self.spin = (x, y)
    def hide(self): self.visible = False
scene, rect, fake = full('user_storage_full.webp'), (0, 0, 2560, 1440), Fake()
active = True
def grab(_):
    s = scene.convert('RGBA')
    if fake.visible: s.alpha_composite(fake.image, fake.pos)
    return s.convert('RGB').crop(_)
det = Scanner(ROOT/'data'); logs = []
app = o.App(det, o.item_tiers(det.catalog), fake, grab, lambda: rect if active else None, lambda: None, logs.append)
def run(cond, limit=20):
    t = time.monotonic()
    while not cond():
        assert time.monotonic()-t < limit, ('timeout', logs)
        app.tick(); time.sleep(.02)
    return round(time.monotonic()-t, 2)
count = lambda: len(app.result.items) if app.result and not app.job else -1
app.tick(True); print('F8 -> 29 items', run(lambda: count() == 29), 's; loading frames:', fake.loads); assert fake.loads > 2
ROOT.joinpath('tests/out').mkdir(exist_ok=True); fake.sample.save(ROOT/'tests/out/loader.png')
n = len(logs); t = time.monotonic()
while time.monotonic()-t < 1.5: app.tick(); time.sleep(.02)
assert len(logs) == n, 'needless rescan'; print('unchanged: no rescan')
scene = full('user_storage_2.webp'); print('items moved -> 35 items', run(lambda: count() == 35), 's')
Image.alpha_composite(scene.convert('RGBA'), fake.image).convert('RGB').save(ROOT/'tests/out/live.jpg')
scene = full(None); print('inventory closed -> hidden', run(lambda: not fake.visible and not app.job), 's')
app.tick(True); print('no inventory -> message', run(lambda: not app.job and fake.visible and 'No inventory' in logs[-1]), 's')
app.tick(True); assert not fake.visible
scene = full('user_storage_2.webp'); app.tick(True); app.tick(True); assert not fake.visible and app.job is None; print('F8 cancels loading')
app.tick(True); run(lambda: count() == 35); active = False; app.tick(); assert not fake.visible; print('alt-tab -> hidden')
active = True; app.tiers = {k: v for k, v in app.tiers.items() if k != 'lighter_3'}
app.tick(True); print('delivered item not framed', run(lambda: count() == 33), 's')
app.stop(); app.tiers = {}; app.tick(True); run(lambda: count() == 0); assert 'Nothing' in logs[-1]
# automatic mode
def idle(seconds):
    t = time.monotonic()
    while time.monotonic()-t < seconds: app.tick(); time.sleep(.02)
app.stop(); app.tiers = o.item_tiers(det.catalog); app.auto, app.marker = True, 'badge'; saved = app.spots
scene = full(None); idle(1); assert not fake.visible and not app.job
fake.loads = 0; scene = full('user_storage_2.webp'); print('auto: opened -> 35 badges', run(lambda: count() == 35), 's; wheel frames', fake.loads, 'at', fake.spin)
assert fake.loads > 2 and fake.spin[1] < 200 and 1000 < fake.spin[0] < 1200
Image.alpha_composite(scene.convert('RGBA'), fake.image).convert('RGB').save(ROOT/'tests/out/badges.png'); fake.sample.save(ROOT/'tests/out/wheel.png')
app.tick(True); idle(1.5); assert not fake.visible and not app.job; print('F8 hides, stays hidden while open')
scene = full(None); idle(.6); scene = full('user_storage_full.webp'); run(lambda: count() == 29); print('reopened -> shown again')
scene = full(None); run(lambda: not fake.visible and not app.job)
app.spots = []; key = [False]; app.keys = lambda: key.pop() if key else False
idle(1.2); scene = full('user_storage_2.webp'); idle(1); assert not app.job and not fake.visible
key.append(True); print('unknown position: Tab -> found', run(lambda: count() == 35), 's'); assert app.spots
scene = full(None); run(lambda: not fake.visible and not app.job); n = len(logs); idle(1.2); key.append(True); idle(2.5); assert len(logs) == n and not fake.visible; print('Tab without inventory: silent')
app.auto = False; scene = full('user_storage_2.webp'); idle(1); assert not fake.visible; print('auto off: nothing')
t = time.monotonic(); [app.visible_at(rect, saved[0]) for _ in range(10)]; print('watch cost', round((time.monotonic()-t)*100), 'ms per look (fake screen included)')
print('OK')
