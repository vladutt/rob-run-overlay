"""Item tooltip: the real one at several sizes, every name, items of no collection, and the note under it."""
import json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
import cv2, numpy as np
from PIL import Image
import keyinfo as k
from iteminfo import ItemInfo, SLANT
info = ItemInfo(ROOT/'data'); real = Image.open(ROOT/'tests/samples/item_hubrid.png').convert('RGB'); names = {i['id']: i['name'] for i in json.loads((ROOT/'data/catalog.json').read_text(encoding='utf-8'))['items']}
for height in (1080, 1440, 2160):
    s = height/1440; shot = real.resize((round(real.width*s), round(real.height*s)), Image.Resampling.LANCZOS); t = time.perf_counter(); found = info.read(shot, height); ms = (time.perf_counter()-t)*1000
    print('real tooltip,', height, found and (names[found[0]], found[1]), f'{ms:.0f} ms'); assert found and names[found[0]] == 'HUBRID Laptop' and k.read(shot, height) is None
    x1, y1, x2, y2 = found[1]; note = info.strip(found[0], x2-x1, height); shot.paste(note, (x1, y2)); again = info.read(shot, height); assert again and again[0] == found[0] and abs(again[1][3]-y2) < 3, again
    if height == 1440: shot.crop((430, 180, 1001, 481)).save(ROOT/'tests/out/item.png')
titles = json.loads((ROOT/'data/titles.json').read_text(encoding='utf-8')); sheet = np.asarray(Image.open(ROOT/'data/titles.png')); order = list(titles['words'])
def bar(name, px, colour, shade):   # the title bar of a tooltip, drawn from the word pictures
    can, x = np.zeros((round(px*2.2), 2000), np.uint8), 40
    for word in name.split():
        i = order.index(word); w = max(2, round(px*titles['words'][word])); m = cv2.resize(sheet[i//16*32:][:32, i%16*96:][:, :96], (w, px), interpolation=cv2.INTER_AREA); can[round(px*.6):round(px*.6)+px, x:x+w] = m; x += w+round(px*.28)
    can = cv2.warpAffine(can, np.float32([[1, -SLANT, 0], [0, 1, 0]]), (max(round(px*16), x+40), can.shape[0])); a = cv2.GaussianBlur(can, (3, 3), .7)[..., None]/255.
    back = np.linspace(1, .5, len(can))[:, None, None]*np.array(shade); return (back*(1-a)+np.array(colour)*a).astype(np.uint8)
wrong, looks = [], [((235, 130, 255), (105, 63, 117)), ((250, 200, 30), (137, 116, 36)), ((120, 230, 130), (45, 95, 50)), ((225, 225, 225), (80, 80, 78))]
for px, height in ((28, 1440), (21, 1080)):
    for n, (name, item) in enumerate(titles['names'].items()):
        got = info.item(bar(name, px, *looks[n%4]), height)
        if got != item: wrong.append((px, name, item, got))
print('names checked:', len(titles['names']), 'wrong:', wrong); assert not wrong
none = [p.name for p in (ROOT/'tests/samples').glob('*.*') if p.suffix != '.json' and not p.name.startswith('item_') and info.read(Image.open(p), 1440)]; print('found where there is none:', none); assert not none
rows = [info.strip(i, 470, 1440) for i in ('alcohol_1', 'alcohol_4', 'laptop_4' if 'laptop_4' in info.sources else 'laptop_3', 'antique_1', 'car_device_1', 'baseball_card_1', 'burner_3', 'ring_1')]
out = Image.new('RGB', (960, 420), (70, 65, 60)); [out.paste(r, (5+i%2*480, 5+i//2*100)) for i, r in enumerate(rows)]; out.save(ROOT/'tests/out/strips.png')
class Fake:
    visible = False; at = None; n = 0
    def show(self, image, x, y): self.visible, self.at, self.n = True, (x, y, image.height), self.n+1
    def hide(self): self.visible = False
fake, at = Fake(), [(400, 270)]; big = Image.new('RGB', (2560, 1440), (30, 40, 60)); big.paste(real, (0, 0)); low = Image.new('RGB', (2560, 1440), (30, 40, 60)); low.paste(real.crop((0, 0, 1001, 370)), (0, 1070)); scene = big
hover = k.KeyInfo(fake, lambda area: scene.crop(area), lambda: at[0], info); r = (0, 0, 2560, 1440)
hover.tick(1, r); assert fake.visible and fake.n == 1 and 350 < fake.at[1] < 365, fake.at; hover.tick(2, r); assert fake.n == 1; at[0] = None; hover.tick(3, r); assert not fake.visible
scene, at[0] = low, (400, 1330); hover.tick(4, r); assert fake.visible and fake.at[1]+fake.at[2] <= 1070+200, fake.at; print('items OK')
