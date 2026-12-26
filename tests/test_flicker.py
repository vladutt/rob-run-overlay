"""Markers must not blink: hovering an item, a moving background, moving one item, a tooltip over the grid."""
import os; os.environ.setdefault('OPENBLAS_NUM_THREADS', '2')   # as in the program
import sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
import numpy as np
from PIL import Image, ImageEnhance
from scanner import Scanner
import overlay as o
base = Image.new('RGB', (2560, 1440), (70, 65, 60)); base.paste(Image.open(ROOT/'tests/samples/user_storage_2.webp').convert('RGB'), (411, 152))
scene, rect = base, (0, 0, 2560, 1440)
class Fake:
    visible = False; image = None; pos = (0, 0); history = []
    def show(self, image, x, y): self.visible, self.image, self.pos = True, image, (x, y); self.history.append(image if image.width > 2000 else None)
    def hide(self):
        if self.visible: self.history.append('hidden')
        self.visible = False
fake = Fake()
def grab(area):
    s = scene.convert('RGBA')
    if fake.visible: s.alpha_composite(fake.image, fake.pos)
    return s.convert('RGB').crop(area)
det = Scanner(ROOT/'data'); logs = []
app = o.App(det, o.item_tiers(det.catalog), fake, grab, lambda: rect, lambda: None, logs.append); app.marker = 'badge'
def idle(seconds):
    t = time.monotonic()
    while time.monotonic()-t < seconds: app.tick(); time.sleep(.02)
app.tick(True); t = time.monotonic()
while not app.result and time.monotonic()-t < 15: idle(.1)
idle(1); assert len(app.result.items) == 35, logs
stars = [((d.box[2]-16), d.box[1]+16) for d in app.result.items]; boxes = [d.box for d in app.result.items]
def lost(skip=()):
    """How many times a marker was missing in anything shown since the last call."""
    n = sum(len(stars) if h is None or h == 'hidden' else sum(h.getpixel(p)[3] == 0 for k, p in enumerate(stars) if k not in skip) for h in fake.history)
    fake.history.clear(); return n
lost(); results = {}
for k in (3, 20, 33):   # hover: the game lights up the slot
    s = base.copy(); b = boxes[k]; s.paste(ImageEnhance.Brightness(s.crop(b)).enhance(1.45), b); scene = s; idle(1.6)
scene = base; idle(1.6); results['hover'] = lost()
for k in range(3):      # the blurred world behind empty slots moves
    s = base.copy(); s.paste((60+k*40, 90, 80), (1130, 850, 1700, 1040)); scene = s; idle(1.4)
scene = base; idle(1.6); results['background'] = lost()
s = base.copy(); b = boxes[-1]; s.paste((45, 42, 40), b); scene = s; t = time.monotonic()
while fake.image.getpixel(stars[34])[3] and time.monotonic()-t < 8: idle(.02)
took = time.monotonic()-t; print(f'one item left: marker gone after {took:.1f}s'); assert took < 1.2
while len(app.result.items) != 34 and time.monotonic()-t < 8: idle(.1)
idle(.5); assert not fake.image.getpixel(stars[34])[3]; results['other items when one leaves'] = lost({34}); left = len(app.result.items)
scene = base; idle(2.5); lost()
s = base.copy(); s.paste((20, 20, 20), (1250, 420, 1650, 900)); covered = {k for k, b in enumerate(boxes) if b[2] > 1250 and b[0] < 1650 and b[3] > 420 and b[1] < 900}
scene = s; idle(2.5); results['tooltip'] = lost(covered); scene = base; t = time.monotonic()
while any(not fake.image.getpixel(p)[3] for p in stars) and time.monotonic()-t < 8: idle(.02)
took = time.monotonic()-t; print(f'tooltip gone: all markers back after {took:.1f}s'); assert took < 1; print('missing on the way back:', lost()); idle(3); lost_later = lost(); print('blinks afterwards:', lost_later); assert not lost_later; back = len(app.result.items) if app.result else 0
lost(); s = base.copy(); area = (1118, 232, 1800, 1100); s.paste((20, 20, 20), area); scene = s; idle(2)   # almost all of the bag is covered
results['bag covered'] = lost({k for k, b in enumerate(boxes) if b[2] > area[0]}); stay = len(app.result.items) if app.result else 0
scene = base; t = time.monotonic()
while (not app.result or len(app.result.items) != 35) and time.monotonic()-t < 8: idle(.1)
again = len(app.result.items) if app.result else 0; print('bag covered:', stay, 'uncovered:', again); assert stay == 26 and again == 35
scene = Image.new('RGB', (2560, 1440), (70, 65, 60)); idle(1.5); gone = not fake.visible
print(results, 'after one left:', left, 'after tooltip:', back, 'closed -> hidden:', gone)
assert not any(results.values()) and left == 34 and back == 35 and gone; print('flicker OK')
