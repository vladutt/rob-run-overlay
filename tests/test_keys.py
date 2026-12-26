"""Reads the key tooltip: a real one at several sizes, all texts in other fonts, and nothing where there is no key."""
import sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
from PIL import Image, ImageDraw, ImageFont
import keyinfo as k
real = Image.open(ROOT/'tests/samples/key_police.webp').convert('RGB')   # from a 2000x1125 picture
for height in (1080, 1125, 1440, 2160):
    s = height/1125; shot = real.resize((round(real.width*s), round(real.height*s)), Image.Resampling.LANCZOS)
    t = time.perf_counter(); found = k.read(shot, height); ms = (time.perf_counter()-t)*1000
    print('real tooltip,', height, found, f'{ms:.0f} ms'); assert found and found[0] == 3
    tag = k.label(3, height); shot.paste(tag, (found[1][0], found[1][1]-tag.height//2)); assert k.read(shot, height) == found, 'label disturbs reading'
    if height == 1440: ROOT.joinpath('tests/out').mkdir(exist_ok=True); shot.crop((400, 0, 960, 270)).save(ROOT/'tests/out/key.png')
def tooltip(text, face, title):
    im = Image.new('RGB', (700, 400), (40, 45, 60)); d = ImageDraw.Draw(im); d.rectangle((60, 20, 529, 89), title); d.rectangle((60, 90, 529, 300), k.BODY)
    line, y = '', 108
    for word in text.split()+[None]:
        if word is None or d.textlength(f'{line} {word}', face) > 400:
            d.text((92, y), line, (240, 240, 240), face); y += 28; line = word or ''
        else: line = f'{line} {word}'.strip()
    d.text((380, 250), 'PRICE ~ $500', (240, 240, 240), face); return im
wrong = []
for name in ('arialbd.ttf', 'segoeuib.ttf', 'tahomabd.ttf'):
    face = ImageFont.truetype('C:/Windows/Fonts/'+name, 21)
    for text, drills in k.KEYS.items():
        for title, kind in (((137, 116, 36), 'gold'), ((95, 50, 120), 'purple')):
            want = drills[kind] if isinstance(drills, dict) else drills; got = k.read(tooltip(text, face, title), 1440)
            if not got or got[0] != want: wrong.append((name, text, want, got))
    for text in ('Sell it to the Fence for cash.', 'Opens protected safes of other players for eight minutes.', 'Used to hack a computer.', 'Required to open the heavy safe in the city.'):
        got = k.read(tooltip(text, face, (95, 50, 120)), 1440)
        if got: wrong.append((name, text, None, got))
print('other fonts, wrong:', len(wrong), wrong[:6])
none = [p.name for p in (ROOT/'tests/samples').glob('*.*') if p.suffix != '.json' and not p.name.startswith('key_') and k.read(Image.open(p), 1440)]; print('found where there is no key:', none)
import numpy as np
busy = Image.fromarray(np.random.default_rng(1).integers(0, 120, (860, 1240, 3), dtype=np.uint8)); empty = Image.open(ROOT/'tests/samples/user_storage_2.webp').convert('RGB').crop((300, 100, 1540, 960))
for name, shot in (('street', busy), ('inventory', empty), ('key', real.resize((1753, 1114)).crop((300, 0, 1540, 860)))):
    t = time.perf_counter(); [k.read(shot, 1440) for _ in range(10)]; print(name, f'{(time.perf_counter()-t)*100:.0f} ms per look')
class Fake:
    visible = False; n = 0
    def show(self, image, x, y): self.visible, self.at, self.n = True, (x, y), self.n+1
    def hide(self): self.visible = False
fake, spot = Fake(), [(300, 100)]
info = k.KeyInfo(fake, lambda area: real.crop(area), lambda: spot[0]); info.tick(1, (0, 0, real.width, 1125)); assert fake.visible, 'not shown'
info.tick(2, (0, 0, real.width, 1125)); assert fake.n == 1; spot[0] = None; info.tick(3, (0, 0, real.width, 1125)); assert not fake.visible
assert not wrong and not none; print('keys OK')
