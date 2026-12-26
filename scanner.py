"""Finds the inventory in a picture of the game and recognizes the items in it.

1. The slots form a regular lattice: thin lines at equal distances, 6 columns by 9 rows for the bag. Adding up the
   lines at the expected distances gives a sharp peak at the corner of the bag, for the right slot size only.
2. The slots are redrawn at a fixed size, so every icon covers known pixels. All icons are then compared with all slots
   in one matrix product. Icons of other items take part too, so a look-alike loses to the real one.
"""
import json
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

COLUMNS, ROWS = 6, 9
SPRITE_CELL = 152          # distance between slots, in pixels of the game's icons
CELL = 32                  # the same distance in the redrawn slots
SHIFT = .45                # of a pixel there: the lattice is not found more exactly than that
LEFT = 6.68                # the other container is this many slots to the left of the bag
USUAL = SPRITE_CELL / 2160 # distance between slots / window height: the icons are made for a 4K screen
LATTICE = .33              # how clear the lines must be
MATCH, LEAD = .80, .04     # how alike an item must be, and by how much more than any other


@dataclass
class Found:
    item: dict
    box: tuple             # x1, y1, x2, y2 in the picture
    side: str              # 'bag' or 'other'
    score: float


@dataclass
class Scan:
    items: list = field(default_factory=list)
    area: tuple = None     # box around all slots, None without an inventory
    spot: tuple = None     # ((height, width), distance between slots, (x, y) of the bag)


class Lines:
    """Thin lines in a picture, prepared so that the lines along any stretch can be added up at once."""

    def __init__(self, gray):
        gray = gray.astype(np.float32)
        # clipped, so that the strong edges inside icons do not count for more than the faint ones between slots
        across = np.minimum(np.abs(cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=1)), 12) / 12
        down = np.minimum(np.abs(cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=1)), 12) / 12
        self.height, self.width = gray.shape
        self.across = np.pad(np.cumsum(cv2.dilate(across, np.ones((1, 3))), 0, dtype=np.float32), ((1, 0), (0, 0)))
        self.down = np.pad(np.cumsum(cv2.dilate(down, np.ones((3, 1))), 1, dtype=np.float32), ((0, 0), (1, 0)))

    def lattice(self, pitch, rows, x_range=None, y_range=None, middle=False):
        """Best (score, x, y) for a lattice of slots whose corner lies in these ranges. A line has two edges, so
        several places next to each other fit; middle gives the one between them."""
        wide, tall = round(COLUMNS * pitch), round(rows * pitch)
        x1, x2 = max(0, x_range[0] if x_range else 0), min(x_range[1] if x_range else self.width, self.width - 2 - wide)
        y1, y2 = max(0, y_range[0] if y_range else 0), min(y_range[1] if y_range else self.height, self.height - 2 - tall)
        if x2 < x1 or y2 < y1:
            return 0, 0, 0
        upright = (self.across[y1 + tall:y2 + tall + 1] - self.across[y1:y2 + 1]) / tall
        level = (self.down[:, x1 + wide:x2 + wide + 1] - self.down[:, x1:x2 + 1]) / wide

        def lines(count, at):
            """Mean strength of the lines, less what lies halfway between them."""
            total = np.zeros((y2 - y1 + 1, x2 - x1 + 1), np.float32)
            for k in range(count + 1):
                total += at(round(k * pitch)) / (count + 1)
            for k in range(count):
                total -= at(round((k + .5) * pitch)) / count
            return total

        score = np.minimum(lines(COLUMNS, lambda d: upright[:, x1 + d:x2 + d + 1]),
                           lines(rows, lambda d: level[y1 + d:y2 + d + 1]))
        y, x = divmod(int(score.argmax()), score.shape[1])
        if middle:
            along_x, along_y = (np.flatnonzero(line >= score.max() * .9) for line in (score.max(0), score.max(1)))
            return float(score.max()), x1 + (along_x[0] + along_x[-1]) / 2, y1 + (along_y[0] + along_y[-1]) / 2
        return float(score[y, x]), x1 + x, y1 + y

    def edges(self, pitch, x, y):
        """Strength of the weaker one of the first and the last upright line."""
        tall = round(ROWS * pitch)
        both = []
        for at in (x, x + round(COLUMNS * pitch)):
            near = slice(max(0, at - 2), at + 3)
            both.append(float((self.across[y + tall, near] - self.across[y, near]).max()) / tall)
        return min(both)


class Scanner:
    def __init__(self, data):
        data = Path(data)
        self.catalog = json.loads((data / 'catalog.json').read_text(encoding='utf-8'))
        icons = [(item, Image.open(data / 'icons' / f'{item["id"]}.png').convert('RGBA'), None)
                 for item in self.catalog['items']]
        sheet = Image.open(data / 'other_items.png').convert('RGBA')
        for x, y, w, h, *full in json.loads((data / 'other_items.json').read_text(encoding='utf-8')).values():
            icons.append((None, sheet.crop((x, y, x + w, y + h)), full))
        groups = {}            # slots an item takes -> its icons, so that all of them can be compared at once
        for item, icon, full in icons:
            full = full or icon.size
            slots = tuple(item['slots']) if item else tuple(-(-side // 150) for side in full)
            groups.setdefault(slots, []).append((item, icon, full))
        self.groups = [self.prepare(slots, members) for slots, members in groups.items()]

    @staticmethod
    def prepare(slots, members):
        """Icons drawn exactly as the game does it: centred on their slots, always at the same scale."""
        wide, tall = (n * CELL for n in slots)
        items, colours, masks = [], [], []
        for item, icon, full in members:
            zoom = full[0] / icon.width * CELL / SPRITE_CELL
            small = np.asarray(icon.convert('RGBa'), np.float32)
            if zoom < 1:
                small = cv2.GaussianBlur(small, (0, 0), .45 / zoom)
            move = np.float32([[zoom, 0, (wide - 1 - zoom * (icon.width - 1)) / 2],
                               [0, zoom, (tall - 1 - zoom * (icon.height - 1)) / 2]])
            small = cv2.warpAffine(small, move, (wide, tall), flags=cv2.INTER_LINEAR)
            mask = (small[..., 3] > 215).astype(np.float32)
            mask[tall - round(CELL * .33):, wide - round(CELL * .5):] = 0   # the number of pieces is written here
            mask[tall - round(CELL * .16):] = 0                             # and the bar of half full items here
            mask = np.repeat(mask[..., None], 3, 2).ravel()
            colour = small[..., :3].ravel()
            colour = (colour - (colour * mask).sum() / max(1, mask.sum())) * mask
            strength = float(np.linalg.norm(colour))
            if strength > 200:   # a picture in one flat colour looks like everything
                items.append(item)
                colours.append(colour / strength)
                masks.append(mask)
        return {'items': items, 'slots': slots, 'colours': np.stack(colours, 1), 'masks': np.stack(masks, 1),
                'counts': np.stack(masks).sum(1)}

    # where is the inventory

    def grid_at(self, gray, spot, reach=4):
        """Score of the bag's lattice at a known place."""
        _shape, pitch, (x, y) = spot
        return Lines(gray).lattice(pitch, ROWS, (x - reach, x + reach + 1), (y - reach, y + reach + 1))

    def bag_visible(self, crop, spot):
        """Cheap test on a small picture around the bag; spot is relative to that picture."""
        return self.grid_at(np.asarray(crop.convert('L')), spot)[0] >= LATTICE

    def find_bag(self, gray, quick=False):
        height, width = gray.shape
        lines = Lines(cv2.resize(gray, (width // 2, height // 2), interpolation=cv2.INTER_AREA))
        full = None
        usual = height * USUAL
        ranges = [np.arange(usual * .96, usual * 1.04, .7)]
        if not quick:
            ranges.append(np.arange(max(36, height * .045), min(height / 9.5, width / 7), .7))
        for pitches in ranges:
            peaks = sorted(((*lines.lattice(p / 2, ROWS, (width // 6, width // 2)), p) for p in pitches), reverse=True)
            best = (0, 0, 0, 0)
            tried = []
            for score, x, y, pitch in peaks:
                if score < LATTICE * .4 or len(tried) == 12:
                    break
                if any(abs(x - a) < 5 and abs(y - b) < 5 for a, b in tried):
                    continue
                tried.append((x, y))
                full = full or Lines(gray)
                for p in np.arange(pitch - .9, pitch + .91, .15):
                    best = max(best, (*full.lattice(p, ROWS, (2 * x - 6, 2 * x + 7), (2 * y - 6, 2 * y + 7)), float(p)))
            if best[0] >= LATTICE:
                score, x, y, pitch = best
                # Moved by whole slots most lines still fit, so look at both edges: they must be lines as well.
                places = [full.lattice(pitch, ROWS, (x + round(k * pitch) - 5, x + round(k * pitch) + 6), (y - 4, y + 5))
                          for k in range(-2, 4)]
                _score, x, y = max((p for p in places if p[0] >= score * .7),
                                   key=lambda p: p[0] + full.edges(pitch, p[1], p[2]), default=(score, x, y))
                if abs(pitch / usual - 1) > .012:
                    # several sizes fit about equally well: the middle one keeps the last row in place too
                    close = [(full.lattice(p, ROWS, (x - 2, x + 3), (y - 2, y + 3))[0], p)
                             for p in np.arange(pitch - .8, pitch + .81, .1)]
                    pitch = float(np.mean([p for score, p in close if score >= max(close)[0] * .97]))
                else:
                    pitch = usual
                return (height, width), pitch, (x, y)
        return None

    def find_other(self, gray, spot):
        """Where the slots of the container on the left can be: [(rows, (x, y))]. Its list can start lower, below tabs."""
        _shape, pitch, (x, y) = spot
        x -= round(LEFT * pitch)
        if x < -pitch * .1:
            return []
        lines = Lines(gray)
        tries = [(*lines.lattice(pitch, rows, (x - 8, x + 9), (y - 8, y + round(pitch * 1.6))), rows) for rows in (9, 8, 7)]
        best = max(score for score, *_rest in tries)
        if best < LATTICE * .55:
            return []
        # the same rows found again with fewer of them do not count as another place
        places = []
        for score, left, top, rows in tries:
            offsets = [abs((top - other[1][1] + pitch / 2) % pitch - pitch / 2) for other in places]
            if score >= best * .85 and all(offset > pitch * .08 for offset in offsets):
                places.append((rows, lines.lattice(pitch, rows, (left - 4, left + 5), (top - 4, top + 5), True)[1:]))
        return places

    # what is in it

    def recognize(self, rgb, pitch, corner, rows, side):
        """(collection items, number of slots with any known item) in one lattice."""
        zoom = pitch / CELL
        source = cv2.GaussianBlur(rgb, (0, 0), zoom * .45)

        def redraw(dx, dy):
            """The slots at the fixed size, moved by a part of a pixel."""
            left, top = (at + (zoom - 1) / 2 + d * zoom for at, d in zip(corner, (dx, dy)))
            return cv2.warpAffine(source, np.float32([[zoom, 0, left], [0, zoom, top]]), (COLUMNS * CELL, rows * CELL),
                                  flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                  borderMode=cv2.BORDER_REPLICATE).astype(np.float32)

        views = [redraw(dx, dy) for dy in (-SHIFT, 0, SHIFT) for dx in (-SHIFT, 0, SHIFT)]
        slots = views[4]
        # an empty slot shows the blurred world: hardly any detail
        inner = [[slots[(y := r * CELL + 5):y + CELL - 10, (x := c * CELL + 5):x + CELL - 10]
                  for c in range(COLUMNS)] for r in range(rows)]
        filled = np.array([[np.abs(np.diff(cell, axis=1)).mean() > 2 for cell in line] for line in inner])
        found = []
        for group in self.groups:
            across, down = group['slots']
            places = [(c, r) for r in range(rows - down + 1) for c in range(COLUMNS - across + 1)
                      if filled[r:r + down, c:c + across].any()]
            if not places:
                continue
            best = np.zeros((len(places), len(group['items'])), np.float32)
            for view in views:
                crops = np.stack([view[r * CELL:(r + down) * CELL, c * CELL:(c + across) * CELL].ravel() for c, r in places])
                spread = (crops * crops) @ group['masks'] - (crops @ group['masks']) ** 2 / group['counts']
                best = np.maximum(best, crops @ group['colours'] / np.sqrt(np.maximum(spread, 1)))
            for n, (c, r) in enumerate(places):
                order = np.argsort(best[n])[::-1][:2]
                lead = best[n][order[0]] - (best[n][order[1]] if len(order) > 1 else 0)
                found.append((float(best[n][order[0]]), float(lead), group['items'][order[0]], c, r, across, down))
        # the best match takes its slots
        taken, result = np.zeros((rows, COLUMNS), bool), []
        for score, lead, item, c, r, across, down in sorted(found, key=lambda f: -f[0]):
            if score < MATCH:
                break
            if taken[r:r + down, c:c + across].any():
                continue
            taken[r:r + down, c:c + across] = True
            if item and lead >= LEAD:
                box = [corner[0] + c * pitch, corner[1] + r * pitch,
                       corner[0] + (c + across) * pitch, corner[1] + (r + down) * pitch]
                result.append(Found(item, tuple(round(v) for v in box), side, score))
        return result, int(taken.sum())

    def scan(self, shot, spots=(), only_spots=False, quick=False):
        """Items in a picture of the game window. spots: places where the bag was seen before, tried first."""
        rgb = np.asarray(shot.convert('RGB'))
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        spot = None
        for shape, pitch, corner in spots:
            if tuple(shape) == gray.shape:
                if abs(pitch / (gray.shape[0] * USUAL) - 1) < .012:
                    pitch = gray.shape[0] * USUAL
                score, x, y = self.grid_at(gray, (shape, pitch, corner))
                if score >= LATTICE:
                    spot = gray.shape, pitch, (x, y)
                    break
        if spot is None and not only_spots:
            spot = self.find_bag(gray, quick)
        if spot is None:
            return Scan()
        _shape, pitch, (x, y) = spot
        corner = Lines(gray).lattice(pitch, ROWS, (x - 4, x + 5), (y - 5, y + 6), True)[1:]
        spot = gray.shape, pitch, tuple(round(v) for v in corner)
        grids = [(corner, ROWS, 'bag')]
        items, _slots = self.recognize(rgb, pitch, corner, ROWS, 'bag')
        others = [(*self.recognize(rgb, pitch, at, rows, 'other'), rows, at) for rows, at in self.find_other(gray, spot)]
        if others:
            more, _slots, rows, at = max(others, key=lambda o: o[1])
            items += more
            grids.append((at, rows, 'other'))
        area = (round(min(at[0] for at, _r, _s in grids)), round(min(at[1] for at, _r, _s in grids)),
                max(round(at[0] + COLUMNS * pitch) for at, _r, _s in grids),
                max(round(at[1] + rows * pitch) for at, rows, _s in grids))
        return Scan(items, area, spot)
