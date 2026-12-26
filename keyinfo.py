"""How many Mini Drills the key under the mouse needs, read from the game's own tooltip on the screen.

The text of every key is known, so this is not general OCR: each word is compared with the same word drawn in a
similar font, and the sentence that fits best wins. Unknown text gives no answer."""
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT = 'C:/Windows/Fonts/bahnschrift.ttf'   # part of Windows 10 and 11
BODY = (58, 59, 56)                         # flat colour of the tooltip
WIDTH = .326                                # tooltip width / height of the game window

# Mini Drills = heavy safes behind the door. Community numbers: https://robrun.city/keys (December 2026).
ROOM, SAFE = 'Opens the locked room in ', 'Opens the safe in '
KEYS = {
    ROOM + 'the Convenience Store in Downtown.': 1,
    ROOM + 'the Convenience Store in Sunny Beach.': 1,
    ROOM + 'the Pharmacy in Downtown.': 1,
    ROOM + 'the Pharmacy in Sunny Beach.': 1,
    'Opens the left hidden room in the Gas Station in Downtown.': 1,
    'Opens the right hidden room in the Gas Station in Downtown.': 2,
    ROOM + 'the Equipment Store in Downtown.': 2,
    ROOM + 'the Equipment Store in Sunny Beach.': 2,
    ROOM + 'the Gun Shop in Downtown.': 2,
    ROOM + 'the Gun Shop in Sunny Beach.': 2,
    ROOM + 'one of the Hotels in Sunny Beach.': 2,
    'Opens the VIP room in the Strip Club.': 2,
    'Opens the secret warehouse in the Grand Hotel in Sunny Beach.': 2,
    'Opens the vault in the Gallery.': 2,
    ROOM + 'the Police Station.': 3,
    ROOM + 'one of the Cottages in Loraine Hills.': {'gold': 2, 'purple': 1},   # Cottage No. 3 and No. 5
    **{SAFE + place + '.': 0 for place in (
        'the Convenience Store in Central Downtown', 'the Convenience Store in Northern Downtown',
        'the Convenience Store in Sunny Beach', 'one of the Cottages in Loraine Hills',
        'the Electronics Store in Sunny Beach', 'the Gas Station in Downtown', 'the Mansion in Loraine Hills',
        'the Café on the pier in Sunny Beach', 'the Pharmacy in Downtown', 'the Pharmacy in Sunny Beach',
        'the Reef Hotel in Sunny Beach', 'the Café in Downtown', 'the Seasons Hotel in Sunny Beach',
        'the Strip Club')},
}


@lru_cache(8)
def font(size, style='Bold Condensed'):
    face = ImageFont.truetype(FONT, size)
    face.set_variation_by_name(style)
    return face


def trim(mask):
    ys, xs = np.flatnonzero(mask.max(1) > 90), np.flatnonzero(mask.max(0) > 90)
    return mask[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1] if len(ys) and len(xs) else mask


@lru_cache(256)
def drawn(word):
    image = Image.new('L', (60 * len(word) + 40, 90))
    ImageDraw.Draw(image).text((10, 10), word, 255, font(48))
    return trim(np.asarray(image))


def likeness(seen, word):
    """0..1: the same shapes when both are stretched to the same size, with a penalty for different proportions."""
    known = drawn(word)
    size = (max(12, 9 * len(word)), 24)
    a, b = (cv2.GaussianBlur(cv2.resize(m, size, interpolation=cv2.INTER_AREA).astype(np.float32), (3, 3), 0)
            for m in (seen, known))
    a, b = a - a.mean(), b - b.mean()
    score = float((a * b).sum() / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-6))
    ratio = (seen.shape[1] / seen.shape[0]) / (known.shape[1] / known.shape[0])
    return score - .5 * max(0, abs(np.log(ratio)) - .25)


def runs(flags, gap):
    """(start, end) of each group of set flags; groups up to gap apart are one."""
    at = np.flatnonzero(flags)
    if not len(at):
        return []
    cuts = np.flatnonzero(np.diff(at) > gap + 1)
    return [(int(a), int(b) + 1) for a, b in zip(at[np.r_[0, cuts + 1]], at[np.r_[cuts, len(at) - 1]])]


def find_tooltip(rgb, height):
    """(x1, y1, x2, y2) of the plain part of the tooltip, below its coloured title."""
    flat = cv2.inRange(rgb, tuple(v - 6 for v in BODY), tuple(v + 6 for v in BODY)) // 255
    least, most = round(height * WIDTH * .93), round(height * WIDTH * 1.07)
    if rgb.shape[1] < least:
        return None
    # opening with a wide line keeps only rows that are plain over the whole width of a tooltip
    rows = np.flatnonzero(flat.sum(1) >= least)   # cheap first look; most of the time this is the end of it
    if not len(rows):
        return None
    wide = np.zeros_like(flat)
    wide[rows] = cv2.morphologyEx(flat[rows], cv2.MORPH_OPEN, np.ones((1, least), np.uint8), borderValue=0)
    for top, bottom in runs(wide.any(1), 0):
        if bottom - top < 3:
            continue
        x1, x2 = (int(v) for v in np.flatnonzero(wide[(top + bottom) // 2])[[0, -1]])
        if x2 - x1 > most:
            continue
        margin = flat[top:, x1 + 3:x1 + round(least * .05)].mean(1) > .8   # nothing is written near the left edge
        end = top + (int(np.argmin(margin)) if not margin.all() else len(margin))
        if end - top > height * .035:
            clear = np.flatnonzero(flat[top:end, x1:x2 + 1].mean(0) > .7)   # without what only looks like an edge
            return x1 + int(clear[0]), top, x1 + int(clear[-1]) + 1, end
    return None


def read(image, height):
    """(number of Mini Drills, where to write it) for the key tooltip in this part of the screen, or None."""
    rgb = np.asarray(image.convert('RGB'))
    box = find_tooltip(rgb, height)
    if box is None:
        return None
    x1, y1, x2, y2 = box
    ink = np.clip((rgb[y1:y2, x1:x2].max(2).astype(np.int16) - 75) * 2, 0, 255).astype(np.uint8)
    ink[:, :4] = ink[:, -4:] = 0
    # the last line is the price, and our own label
    lines = [line for line in runs((ink > 120).any(1), 1) if line[1] - line[0] > height * .006]
    if len(lines) < 2:
        return None
    a, b = lines[-1]
    place = x1 + round((x2 - x1) * .068), y1 + (a + b) // 2
    title = rgb[max(0, y1 - round(height * .03)), x1 + 6:x2 - 6].mean(0)
    drills = recognize(ink, lines[:-1], title, height)
    return None if drills is None else (drills, place)


def recognize(ink, lines, title, height):
    words = []
    for a, b in lines:
        line = ink[a:b]
        words += [trim(line[:, s:e]) for s, e in runs((line > 120).any(0), max(2, round(height * .0026)))]
    scores = sorted(((float(np.mean([likeness(w, k) for w, k in zip(words, text.split())])), text)
                     for text in KEYS if len(text.split()) == len(words)), reverse=True)
    if not scores or scores[0][0] < .55:
        return None
    drills = KEYS[scores[0][1]]
    if isinstance(drills, dict):   # same text on two keys: the title colour tells them apart
        drills = drills['gold' if title[1] > title[2] else 'purple']
    return drills


def label(drills, height):
    """The text for the empty corner of the tooltip, next to the price."""
    text = f'{drills} MINI DRILL{"S" * (drills != 1)}' if drills else 'NO DRILL NEEDED'
    face = font(round(height * .0195))
    x1, y1, x2, y2 = face.getbbox(text)
    image = Image.new('RGBA', (x2 - x1 + 4, y2 - y1 + 4), (*BODY, 255))
    ImageDraw.Draw(image).text((2 - x1, 2 - y1), text, (205, 250, 60, 255), face)
    return image


class KeyInfo:
    """Follows the mouse while the game shows its pointer, and adds to the tooltip of a key or collection item."""

    def __init__(self, overlay, grab, pointer, items=None):
        self.overlay, self.grab, self.pointer, self.items = overlay, grab, pointer, items
        self.next, self.shown = 0, None

    def hide(self):
        if self.shown:
            self.overlay.hide()
        self.shown = None

    def tick(self, now, rect):
        """rect: the game window, or None when it is not in front or the option is off."""
        if rect and now < self.next:
            return
        at = self.pointer() if rect else None
        if at is None or not (rect[0] <= at[0] < rect[2] and rect[1] <= at[1] < rect[3]):
            self.hide()
            return
        height = rect[3] - rect[1]
        reach_x, reach_y = round(height * (WIDTH + .1)), round(height * .3)
        area = (max(rect[0], at[0] - reach_x), max(rect[1], at[1] - reach_y),
                min(rect[2], at[0] + reach_x), min(rect[3], at[1] + reach_y))
        picture = self.grab(area)
        key = read(picture, height)
        item = self.items.read(picture, height) if self.items and not key else None
        if key:
            drills, (x, y) = key
            self.show((drills, area[0] + x, area[1] + y), lambda: label(drills, height), centred=True)
        elif item:
            name, (x1, y1, x2, y2) = item
            place = name, area[0] + x1, area[1] + y2
            if self.shown and self.shown[0] == name and max(abs(a - b) for a, b in zip(self.shown[1:], place[1:])) < 4:
                place = self.shown   # the same tooltip measured a pixel differently: do not jitter
            self.show(place, lambda: self.items.strip(name, x2 - x1, height),
                      above=area[1] + y1, bottom=rect[3])
        else:
            self.hide()
        self.next = now + (.05 if self.shown else .12)

    def show(self, place, draw, centred=False, above=None, bottom=None):
        if place == self.shown:
            return
        image = draw()
        _what, x, y = place
        if centred:
            y -= image.height // 2
        elif y + image.height > bottom:   # no room under the tooltip
            y = above - image.height
        self.overlay.show(image, x, y)
        self.shown = place
