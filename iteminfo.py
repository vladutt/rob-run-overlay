"""Where to get the item under the mouse, read from the title of the game's own tooltip on the screen.

The title is compared word by word with pictures of every item name, so an item that is in no collection is
recognized as such instead of being taken for a similar one."""
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from keyinfo import find_tooltip, font, runs, trim

SIZE = 96, 32      # every word picture is stretched to this
SLANT = .19        # the title is written in italics


def normal(mask):
    a = cv2.GaussianBlur(cv2.resize(mask, SIZE, interpolation=cv2.INTER_AREA).astype(np.float32), (3, 3), 0).ravel()
    a -= a.mean()
    return a / (np.linalg.norm(a) + 1e-6)


class ItemInfo:
    def __init__(self, data):
        data = Path(data)
        titles = json.loads((data / 'titles.json').read_text(encoding='utf-8'))
        sheet, columns = np.asarray(Image.open(data / 'titles.png')), titles['columns']
        w, h = SIZE
        self.pictures = np.stack([normal(sheet[i // columns * h:][:h, i % columns * w:][:, :w])
                                  for i in range(len(titles['words']))])
        self.shapes = np.log(list(titles['words'].values()))
        index = {word: i for i, word in enumerate(titles['words'])}
        self.names = {}   # number of words -> [(word numbers, item id or None)]
        for name, item in titles['names'].items():
            words = name.split()
            self.names.setdefault(len(words), []).append(([index[word] for word in words], item))
        places = json.loads((data / 'sources.json').read_text(encoding='utf-8'))
        self.sources = places['items']
        self.icons = {name: Image.open(data / 'places' / f'{file}.png').convert('RGBA')
                      for name, file in places['icons'].items()}

    def item(self, title, height):
        """Item id for the coloured title bar of a tooltip, or None."""
        bright = title.max(2).astype(np.float32)
        bright -= np.median(bright, 1, keepdims=True)
        top = np.percentile(bright, 98)
        if top < 40:
            return None
        ink = np.clip((bright / top - .25) * 400, 0, 255).astype(np.uint8)
        rows = max(runs((ink > 110).any(1), 1), key=lambda r: r[1] - r[0], default=None)
        if not rows or rows[1] - rows[0] < height * .009:
            return None
        ink = ink[rows[0]:rows[1]]
        h, w = ink.shape
        ink = cv2.warpAffine(ink, np.float32([[1, SLANT, 0], [0, 1, 0]]), (w + round(SLANT * h) + 2, h))
        words = [trim(ink[:, a:b]) for a, b in runs((ink > 110).any(0), max(2, round(h * .15)))]
        choices = self.names.get(len(words))
        if not choices:
            return None
        scores = [self.pictures @ normal(word) - .8 * np.maximum(
            0, np.abs(np.log(word.shape[1] / word.shape[0]) - self.shapes) - .08) for word in words]
        best, item = max(((min(s[i] for s, i in zip(scores, numbers)), item) for numbers, item in choices),
                         key=lambda choice: choice[0])
        return item if best > .6 else None

    def read(self, image, height):
        """(item id, box of the whole tooltip) in this part of the screen, or None."""
        rgb = np.asarray(image.convert('RGB'))
        box = find_tooltip(rgb, height)
        if box is None:
            return None
        x1, y1, x2, y2 = box
        top = y1 - round(height * .0495)
        if top < 0:
            return None
        item = self.item(rgb[top + round(height * .003):y1 - round(height * .003), x1 + 8:x2 - 8], height)
        return (item, (x1, top, x2, y2)) if item in self.sources else None

    def strip(self, item, width, height):
        """The note under the tooltip: a row for shops and one for loot, with names when there is room."""
        rows = [(label, self.sources[item][key]) for label, key in (('BUY', 'buy'), ('LOOT', 'loot'))
                if key in self.sources[item]]
        face, small = font(round(height * .0135)), font(round(height * .0125), 'SemiBold Condensed')
        pad, tall, icon = round(height * .009), round(height * .029), round(height * .021)
        image = Image.new('RGBA', (width, pad + tall * len(rows)), (17, 16, 15, 245))
        draw = ImageDraw.Draw(image)
        draw.line((0, 0, width, 0), (197, 251, 51, 255), max(1, round(height / 720)))
        for n, (label, places) in enumerate(rows):
            middle, start = pad // 2 + tall * n + tall // 2 + 1, pad + round(height * .032)
            draw.text((pad, middle), label, (197, 251, 51, 255), face, anchor='lm')
            pictures = {p: fit(self.icons[p], icon) for p in places if p in self.icons}

            def length(named):
                return sum((pictures[p].width + pad if p in pictures else 0)
                           + (small.getlength(p) + pad if named or p not in pictures else 0) for p in places)
            named, x = start + length(True) <= width, start
            for place in places:
                if place in pictures:
                    picture = pictures[place]
                    image.alpha_composite(picture, (round(x), middle - picture.height // 2))
                    x += picture.width + pad * (.5 if named else 1.2)
                if named or place not in pictures:
                    draw.text((x, middle), place, (241, 239, 234, 255), small, anchor='lm')
                    x += small.getlength(place) + pad
        return image


def fit(icon, size):
    scale = min(size / icon.height, size * 1.3 / icon.width)
    return icon.resize((max(1, round(icon.width * scale)), max(1, round(icon.height * scale))), Image.Resampling.LANCZOS)
