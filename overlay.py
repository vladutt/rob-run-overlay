"""Rob Run - overlay for collection items.

Inventory opens (or hotkey) -> screenshot of the game window -> icon recognition -> markers on the items.
It only works with the image on screen: it does not open the game process, read its
memory, inject anything or send key presses or clicks.
"""
import ctypes
import json
import math
import os
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes as w
from pathlib import Path

BASE = Path(__file__).resolve().parent
os.environ.setdefault('OPENBLAS_NUM_THREADS', '2')   # before numpy: leave the other cores to the game
VERSION = 24


class Log:
    """Copies everything printed to overlay.log, and to the console when there is one."""

    def __init__(self, console):
        path = BASE / 'overlay.log'
        too_big = path.exists() and path.stat().st_size > 200_000
        self.console, self.file = console, open(path, 'w' if too_big else 'a', encoding='utf-8', buffering=1)

    def write(self, text):
        self.file.write(text)
        if self.console:
            self.console.write(text)
        return len(text)

    def flush(self):
        self.file.flush()
        if self.console:
            self.console.flush()


def fatal(kind, error, trace):
    """Last stop for any error, including libraries that are missing or do not load."""
    print(''.join(traceback.format_exception(kind, error, trace)), flush=True)
    hint = ''
    if isinstance(error, ImportError):
        hint = '\n\nA library is missing or does not load. In this folder, run:\npython -m pip install -r requirements.txt'
    ctypes.windll.user32.MessageBoxW(None, f'Rob Run Overlay stopped.\n\n{error}{hint}\n\nDetails: {BASE / "overlay.log"}',
                                     'Rob Run Overlay', 0x10)


if __name__ == '__main__':   # before the libraries below, so that their errors are caught too
    try:
        sys.stdout = sys.stderr = Log(sys.stdout)
    except OSError:
        pass   # read-only folder: the message box still works
    sys.excepthook = fatal
    print(f'\n--- {time.strftime("%Y-%m-%d %H:%M:%S")} version {VERSION}, Python {sys.version.split()[0]}, '
          f'Windows {sys.getwindowsversion().build}', flush=True)

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from iteminfo import ItemInfo
from keyinfo import KeyInfo
from panel import Panel, Settings
from plants import Alarm
from scanner import COLUMNS, ROWS, Scanner
from watcher import game_open

PANEL_TITLE = 'Rob Run Overlay'
COLORS = {'basic': (112, 220, 154), 'purple': (191, 131, 255), 'gold': (245, 198, 92)}
TIERS = ('basic', 'purple', 'gold')

u32 = ctypes.WinDLL('user32', use_last_error=True)
g32 = ctypes.WinDLL('gdi32', use_last_error=True)
k32 = ctypes.WinDLL('kernel32', use_last_error=True)
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)


class WNDCLASS(ctypes.Structure):
    _fields_ = [('style', w.UINT), ('proc', WNDPROC), ('cls', ctypes.c_int), ('wnd', ctypes.c_int),
                ('inst', w.HINSTANCE), ('icon', w.HANDLE), ('cursor', w.HANDLE), ('brush', w.HANDLE),
                ('menu', w.LPCWSTR), ('name', w.LPCWSTR)]


class BLEND(ctypes.Structure):
    _fields_ = [('op', ctypes.c_byte), ('flags', ctypes.c_byte), ('alpha', ctypes.c_ubyte), ('fmt', ctypes.c_byte)]


class BMI(ctypes.Structure):
    _fields_ = [('size', w.DWORD), ('width', w.LONG), ('height', w.LONG), ('planes', w.WORD), ('bits', w.WORD),
                ('comp', w.DWORD), ('image', w.DWORD), ('xppm', w.LONG), ('yppm', w.LONG),
                ('used', w.DWORD), ('important', w.DWORD), ('colors', w.DWORD * 3)]


def proto(dll, name, res, *args):
    fn = getattr(dll, name)
    fn.restype, fn.argtypes = res, args


for spec in (
    (u32, 'DefWindowProcW', LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM),
    (u32, 'RegisterClassW', w.ATOM, ctypes.POINTER(WNDCLASS)),
    (u32, 'CreateWindowExW', w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int,
     ctypes.c_int, ctypes.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID),
    (u32, 'ShowWindow', w.BOOL, w.HWND, ctypes.c_int),
    (u32, 'DestroyWindow', w.BOOL, w.HWND),
    (u32, 'GetDC', w.HDC, w.HWND),
    (u32, 'ReleaseDC', ctypes.c_int, w.HWND, w.HDC),
    (u32, 'GetForegroundWindow', w.HWND),
    (u32, 'GetAsyncKeyState', ctypes.c_short, ctypes.c_int),
    (u32, 'GetWindowTextW', ctypes.c_int, w.HWND, w.LPWSTR, ctypes.c_int),
    (u32, 'GetClientRect', w.BOOL, w.HWND, ctypes.POINTER(w.RECT)),
    (u32, 'ClientToScreen', w.BOOL, w.HWND, ctypes.POINTER(w.POINT)),
    (u32, 'RegisterHotKey', w.BOOL, w.HWND, ctypes.c_int, w.UINT, w.UINT),
    (u32, 'UnregisterHotKey', w.BOOL, w.HWND, ctypes.c_int),
    (u32, 'PeekMessageW', w.BOOL, ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT),
    (u32, 'DispatchMessageW', LRESULT, ctypes.POINTER(w.MSG)),
    (u32, 'SetProcessDpiAwarenessContext', w.BOOL, w.HANDLE),
    (u32, 'UpdateLayeredWindow', w.BOOL, w.HWND, w.HDC, ctypes.POINTER(w.POINT), ctypes.POINTER(w.SIZE), w.HDC,
     ctypes.POINTER(w.POINT), w.COLORREF, ctypes.POINTER(BLEND), w.DWORD),
    (g32, 'CreateCompatibleDC', w.HDC, w.HDC),
    (g32, 'BitBlt', w.BOOL, w.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HDC, ctypes.c_int,
     ctypes.c_int, w.DWORD),
    (g32, 'DeleteDC', w.BOOL, w.HDC),
    (g32, 'CreateDIBSection', w.HBITMAP, w.HDC, ctypes.POINTER(BMI), w.UINT, ctypes.POINTER(ctypes.c_void_p),
     w.HANDLE, w.DWORD),
    (g32, 'SelectObject', w.HGDIOBJ, w.HDC, w.HGDIOBJ),
    (g32, 'DeleteObject', w.BOOL, w.HGDIOBJ),
    (u32, 'FindWindowExW', w.HWND, w.HWND, w.HWND, w.LPCWSTR, w.LPCWSTR),
    (u32, 'SetForegroundWindow', w.BOOL, w.HWND),
    (u32, 'MessageBoxW', ctypes.c_int, w.HWND, w.LPCWSTR, w.LPCWSTR, w.UINT),
    (k32, 'CreateMutexW', w.HANDLE, w.LPVOID, w.BOOL, w.LPCWSTR),
    (k32, 'GetModuleHandleW', w.HMODULE, w.LPCWSTR),
):
    proto(*spec)


class Overlay:
    """Transparent, always-on-top window that lets clicks through."""

    def __init__(self):
        self.proc = WNDPROC(lambda h, m, a, b: u32.DefWindowProcW(h, m, a, b))
        inst = k32.GetModuleHandleW(None)
        cls = WNDCLASS(proc=self.proc, inst=inst, name='RobRunCollectionOverlay')
        if not u32.RegisterClassW(ctypes.byref(cls)) and ctypes.get_last_error() != 1410:   # there already
            raise ctypes.WinError(ctypes.get_last_error())
        # LAYERED | TRANSPARENT | TOPMOST | TOOLWINDOW | NOACTIVATE, stil POPUP
        self.hwnd = u32.CreateWindowExW(0x80000 | 0x20 | 0x8 | 0x80 | 0x8000000, cls.name, 'Rob Run Collection Overlay',
                                        0x80000000, 0, 0, 1, 1, None, None, inst, None)
        if not self.hwnd:
            raise ctypes.WinError(ctypes.get_last_error())
        self.visible = False

    def show(self, image, x, y):
        width, height = image.size
        data = image.convert('RGBa').tobytes('raw', 'BGRa')  # premultiplied alpha, required by Windows
        screen = u32.GetDC(None)
        mem = g32.CreateCompatibleDC(screen)
        bits = ctypes.c_void_p()
        info = BMI(size=40, width=width, height=-height, planes=1, bits=32)
        bitmap = g32.CreateDIBSection(screen, ctypes.byref(info), 0, ctypes.byref(bits), None, 0)
        try:
            if not bitmap:
                raise OSError('Cannot create the overlay image.')
            ctypes.memmove(bits, data, len(data))
            old = g32.SelectObject(mem, bitmap)
            ok = u32.UpdateLayeredWindow(self.hwnd, screen, ctypes.byref(w.POINT(x, y)),
                                         ctypes.byref(w.SIZE(width, height)), mem, ctypes.byref(w.POINT(0, 0)), 0,
                                         ctypes.byref(BLEND(0, 0, 255, 1)), 2)
            error = ctypes.get_last_error()
            g32.SelectObject(mem, old)
            if not ok:
                raise ctypes.WinError(error)
        finally:
            if bitmap:
                g32.DeleteObject(bitmap)
            g32.DeleteDC(mem)
            u32.ReleaseDC(None, screen)
        u32.ShowWindow(self.hwnd, 4)  # without taking focus from the game
        self.visible = True

    def hide(self):
        u32.ShowWindow(self.hwnd, 0)
        self.visible = False


class CURSORINFO(ctypes.Structure):
    _fields_ = [('size', w.DWORD), ('flags', w.DWORD), ('cursor', w.HANDLE), ('at', w.POINT)]


def pointer():
    """Mouse position, or None while the game hides the pointer (when no menu is open)."""
    info = CURSORINFO(size=ctypes.sizeof(CURSORINFO))
    if not u32.GetCursorInfo(ctypes.byref(info)) or not info.flags & 1:
        return None
    return info.at.x, info.at.y


def grab_screen(rect):
    """Copy just this part of the screen (Pillow's ImageGrab copies every monitor first)."""
    left, top, right, bottom = rect
    width, height = right - left, bottom - top
    screen = u32.GetDC(None)
    mem = g32.CreateCompatibleDC(screen)
    bits = ctypes.c_void_p()
    info = BMI(size=40, width=width, height=-height, planes=1, bits=32)
    bitmap = g32.CreateDIBSection(screen, ctypes.byref(info), 0, ctypes.byref(bits), None, 0)
    try:
        if not bitmap:
            raise OSError('Cannot create the screenshot image.')
        old = g32.SelectObject(mem, bitmap)
        ok = g32.BitBlt(mem, 0, 0, width, height, screen, left, top, 0x00CC0020)
        g32.SelectObject(mem, old)
        if not ok:
            raise OSError('Windows refused the screenshot.')
        return Image.frombuffer('RGB', (width, height), ctypes.string_at(bits, width * height * 4), 'raw', 'BGRX', 0, 1)
    finally:
        if bitmap:
            g32.DeleteObject(bitmap)
        g32.DeleteDC(mem)
        u32.ReleaseDC(None, screen)


def item_tiers(catalog):
    """Collections each item belongs to: {id: (highest tier, number of collections)}."""
    found = {}
    for collection in catalog['collections']:
        for item in collection['items']:
            found.setdefault(item['id'], []).append(collection['tier'])
    return {key: (max(tiers, key=TIERS.index), len(tiers)) for key, tiers in found.items()}


def font(size):
    try:
        return ImageFont.truetype('segoeuib.ttf', size)
    except OSError:
        return ImageFont.load_default(size)


def banner(draw, size, text):
    face = font(max(14, size[1] // 60))
    box = draw.textbbox((0, 0), text, font=face)
    x, y, pad = (size[0] - box[2]) // 2, size[1] // 40, 10
    draw.rounded_rectangle((x - pad, y - pad, x + box[2] + pad, y + box[3] + pad), 8, fill=(20, 20, 24, 225))
    draw.text((x, y), text, font=face, fill=(255, 255, 255, 255))


def badge(color, size):
    """Small round star for the corner of an item, drawn large and scaled down for smooth edges."""
    big = size * 4
    image = Image.new('RGBA', (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((0, 0, big - 1, big - 1), fill=(20, 20, 24, 255))
    edge = big * .09
    draw.ellipse((edge, edge, big - 1 - edge, big - 1 - edge), fill=color + (255,))
    points = []
    for k in range(10):
        radius, angle = big * (.31 if k % 2 == 0 else .135), math.pi * (k / 5 - .5)
        points.append((big / 2 + radius * math.cos(angle), big / 2 + radius * math.sin(angle)))
    draw.polygon(points, fill=(20, 20, 24, 255))
    return image.resize((size, size), Image.Resampling.LANCZOS)


def render(size, detections, tiers, text=None, marker='frame'):
    image = Image.new('RGBA', size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    line = max(3, round(size[1] / 360))
    for found in detections:
        color = COLORS[tiers.get(found.item['id'], ('basic', 1))[0]]
        if marker == 'badge':   # top right: amounts and the search icon use the bottom corners
            x1, y1, x2, y2 = found.box
            cell = (x2 - x1) / found.item['slots'][0]
            star = badge(color, max(16, round(cell * .3)))
            gap = max(2, round(cell * .04))
            image.alpha_composite(star, (max(0, x2 - star.width - gap), max(0, y1 + gap)))
        else:
            draw.rounded_rectangle(found.box, line * 2, fill=color + (45,), outline=color + (255,), width=line)
    if text:
        banner(draw, size, text)
    return image


def game_rect(hwnd, title):
    """The game's area on screen, only while the game is the active window."""
    text = ctypes.create_unicode_buffer(256)
    u32.GetWindowTextW(hwnd, text, 256)
    if text.value.strip().lower() != title.strip().lower():
        return None
    rect, origin = w.RECT(), w.POINT(0, 0)
    if not u32.GetClientRect(hwnd, ctypes.byref(rect)) or not u32.ClientToScreen(hwnd, ctypes.byref(origin)):
        return None
    if rect.right < 300 or rect.bottom < 300:
        return None
    return origin.x, origin.y, origin.x + rect.right, origin.y + rect.bottom


def loader(size, now, spot=None):
    """Spinning wheel: (small image, its position in the game window). Sits just above the bag when we know where."""
    unit = max(34, size[1] // 30)
    image = Image.new('RGBA', (unit, unit), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((0, 0, unit - 1, unit - 1), fill=(20, 20, 24, 235))
    centre, radius, dot, active = (unit - 1) / 2, unit * .3, max(2, unit * .065), int(now * 12) % 8
    for k in range(8):
        angle = k * math.pi / 4
        x, y = centre + radius * math.cos(angle), centre + radius * math.sin(angle)
        draw.ellipse((x - dot, y - dot, x + dot, y + dot), fill=(197, 251, 51, 255 - ((active - k) % 8) * 28))
    if spot:
        _shape, pitch, (x, y) = spot
        return image, (x, max(0, round(y - pitch * .77 - unit)))
    return image, ((size[0] - unit) // 2, size[1] // 40)


def scan(scanner, shot, spots=(), only_spots=False, quick=False):
    """Screenshot -> (result or None, message)."""
    if max(high for _low, high in shot.convert('RGB').getextrema()) < 8:
        return None, 'The screenshot is black: set the game to Borderless / Windowed'
    result = scanner.scan(shot, spots, only_spots, quick)
    if result.area is None:
        return None, 'No inventory found: open your bag, a storage or a car trunk'
    if not result.items:
        return result, 'No collection items recognized'
    return result, f'Collection items: {len(result.items)}'


def cell_means(image, box):
    """Average colour of each 16 px square of the inventory area, to see what changed."""
    part = image.crop(box).convert('RGB')
    small = part.resize((max(1, part.width // 16), max(1, part.height // 16)), Image.Resampling.BOX)
    return np.asarray(small, dtype=np.int16)


def changed(a, b):
    return np.abs(a - b).max(axis=2) > 22


def same_item(before, now, shown, box):
    """Is the same item still in this slot? Compares shapes, not brightness, so a lit-up (hovered) slot still counts.
    before is a picture of just this slot; now and shown are of the whole window."""
    x1, y1, x2, y2 = box
    inner = (x1 + 4, y1 + 4, x2 - 4, y2 - 4)
    free = np.asarray(shown.crop(inner).getchannel('A')) == 0   # leave our own marker out
    if free.mean() < .3:                                        # full frames tint the whole slot evenly
        free[:] = True
    a, b = (np.asarray(image.convert('L'), dtype=np.float32)[free]
            for image in (before.crop((4, 4, x2 - x1 - 4, y2 - y1 - 4)), now.crop(inner)))
    a, b = a - a.mean(), b - b.mean()
    size = float(np.linalg.norm(a) * np.linalg.norm(b))
    return size > 1e-3 and float((a * b).sum()) / size > .93


class App:
    """Scans in the background, on the hotkey or by itself, and keeps the markers current while the inventory is open.

    Automatic mode looks at the spot where the bag was last seen; that also catches storages and safes. Tab and I
    only matter while that spot is unknown or wrong: they start one search of the whole window."""

    POLL = .2

    def __init__(self, scanner, tiers, overlay, grab, foreground, settle, log=print, save=None, keys=lambda: False,
                 spots=(), remember=None):
        self.scanner, self.tiers, self.overlay = scanner, tiers, overlay
        self.grab, self.foreground, self.settle, self.log, self.save = grab, foreground, settle, log, save
        self.keys, self.spots, self.remember = keys, list(spots), remember
        self.auto, self.marker = False, 'frame'
        self.worker = ThreadPoolExecutor(1)
        self.saver = ThreadPoolExecutor(1)
        self.job = None
        self.muted = False       # hidden with the hotkey: stay hidden until the inventory closes
        self.seen, self.next_watch, self.search_at = 0, 0, None
        self.bag = None          # where the bag's grid is, when it can be recognized there
        self.stop()

    def stop(self):
        """Hide everything. A running scan finishes on its own, but its result is ignored."""
        self.overlay.hide()
        self.job = self.result = self.expected = self.last = self.image = None
        self.slots = {}          # every item recognized since the inventory opened, with its picture
        self.hide_at = self.next_poll = 0
        self.dirty_since, self.incomplete = None, False
        self.seen, self.stopped = 0, time.monotonic()

    def start(self, refresh=False, auto=False, spot=None):
        rect = self.foreground()
        if rect is None:
            self.stop()
            if not refresh and not auto:
                self.log('The game is not the active window; no screenshot taken.')
            return
        if refresh:   # hiding would make every marker blink: keep the valid ones and take them out of the picture
            shown = render(self.shot.size, self.kept, self.tiers, None, self.marker)
            if len(self.kept) < len(self.result.items):
                self.overlay.show(shown, *rect[:2])
                self.settle()
                self.image = shown
            shot = self.grab(rect).convert('RGB')
            clean = self.shot.convert('RGB')   # what is under our markers; a tooltip may have covered the last picture
            for found in self.kept:
                clean.paste(self.slots[found.item['id'], found.box][1], found.box)
            shot.paste(clean, (0, 0), self.image.getchannel('A').point(lambda alpha: 255 if alpha else 0))
        else:
            self.overlay.hide()   # otherwise the screenshot would include our own markers
            self.settle()
            shot = self.grab(rect)
        self.rect, self.shot, self.refresh, self.began = rect, shot, refresh, time.monotonic()
        self.automatic, self.spot = auto, spot
        self.job = self.worker.submit(self.work, shot, refresh, auto, self.result.spot if refresh else spot)

    def work(self, shot, refresh, auto, spot):
        return scan(self.scanner, shot, [spot] if spot else [], refresh, auto)

    def tick(self, pressed=False):
        now = time.monotonic()
        if pressed:
            if self.overlay.visible or self.job or self.result:
                self.muted = True
                self.stop()
            else:
                self.muted = False
                self.start(spot=self.known(self.foreground()))
            return
        if not self.overlay.visible and not self.job and not self.result:
            if self.auto:
                self.watch(now)
            return
        if self.foreground() != self.rect:   # another window, or the game moved
            self.stop()
        elif self.job:
            if now > self.next_poll:   # do not wait for the scan when the inventory closes meanwhile
                self.next_poll = now + self.POLL
                picture = self.grab(self.rect) if self.refresh else None
                if (self.closed(picture, self.kept) if self.refresh
                        else self.automatic and self.spot and not self.visible_at(self.rect, self.spot)):
                    self.stop()
                    return
                if self.refresh:
                    self.follow(picture)
            if self.job.done():
                self.finish()
            elif not self.refresh and (self.spot or not self.automatic):
                image, (x, y) = loader(self.shot.size, now, self.spot)
                self.overlay.show(image, self.rect[0] + x, self.rect[1] + y)
        elif self.result is None:
            if now > self.hide_at:
                self.stop()
        elif now > self.next_poll:
            self.next_poll = now + self.POLL
            self.check()

    def known(self, rect):
        """The bag position seen last at this window size."""
        if rect:
            for spot in self.spots:
                if tuple(spot[0]) == (rect[3] - rect[1], rect[2] - rect[0]):
                    return spot
        return None

    def here(self, found, picture):
        """Is this item, as it was recognized, in its slot in this picture?"""
        crop = self.slots.get((found.item['id'], found.box), (None, None))[1]
        shown = self.image or Image.new('RGBA', picture.size)
        return crop is not None and same_item(crop, picture, shown, found.box)

    def with_returned(self, detections, picture):
        """Add items recognized earlier that are visible again, for example when a tooltip goes away."""
        result = list(detections)
        for found, _crop in self.slots.values():
            x1, y1, x2, y2 = found.box
            free = all(x2 <= d.box[0] or d.box[2] <= x1 or y2 <= d.box[1] or d.box[3] <= y1 for d in result)
            if free and self.here(found, picture):
                result.append(found)
        return result

    def redraw(self, detections):
        self.image = render(self.shot.size, detections, self.tiers, None, self.marker)
        self.overlay.show(self.image, *self.rect[:2])

    def closed(self, picture, detections):
        """Did the inventory close? The bag's grid is gone and so are nearly all items; a tooltip leaves some."""
        if not self.bag or self.grid_in(picture, self.bag):
            return False
        there = sum(self.here(found, picture) for found in detections)
        return there * 4 <= len(detections)

    def follow(self, picture):
        """Items taken or uncovered during a rescan: update the markers now, the scan can take another second or two."""
        left = [found for found in self.kept if found not in self.same or self.here(found, picture)]
        now = self.with_returned(left, picture)
        if len(left) < len(self.kept) or len(now) > len(left):
            self.same = [found for found in now if found in self.same or found not in left]
            self.kept = now
            self.redraw(now)

    @staticmethod
    def around(spot, size):
        """The bag with a margin, cut to a window of this size, and the spot as seen from there."""
        shape, pitch, (x, y) = spot
        margin = 40
        left, top = max(0, x - margin), max(0, y - margin)
        box = (left, top, min(size[0], round(x + COLUMNS * pitch) + margin), min(size[1], round(y + ROWS * pitch) + margin))
        return box, (shape, pitch, (x - left, y - top))

    def grid_in(self, picture, spot):
        box, spot = self.around(spot, picture.size)
        return self.scanner.bag_visible(picture.crop(box), spot)

    def visible_at(self, rect, spot):
        box, spot = self.around(spot, (rect[2] - rect[0], rect[3] - rect[1]))
        return self.scanner.bag_visible(self.grab((rect[0] + box[0], rect[1] + box[1], rect[0] + box[2], rect[1] + box[3])), spot)

    def watch(self, now):
        """Automatic mode, nothing on screen yet: wait for the inventory to open."""
        rect = self.foreground()
        if rect is None:
            self.seen, self.search_at = 0, None
            return
        if self.keys() and now - self.stopped > 1:   # the same keys also close the inventory
            self.search_at = now + .7
        if now < self.next_watch:
            return
        self.next_watch = now + .3
        for spot in [s for s in self.spots if tuple(s[0]) == (rect[3] - rect[1], rect[2] - rect[0])]:
            if self.visible_at(rect, spot):
                self.search_at = None
                self.seen += 1
                if self.seen >= 2 and not self.muted:   # twice, so the opening animation is over
                    self.start(auto=True, spot=spot)
                return
        self.seen, self.muted = 0, False
        if self.search_at and now >= self.search_at:
            self.search_at = None
            self.start(auto=True)

    def finish(self):
        job, self.job = self.job, None
        covered = False
        try:
            self.result, text = job.result()
        except Exception as error:
            self.result, text = None, f'Error: {error}'
        if self.result is None and self.refresh and self.same:   # something covers the grid, items are still there
            self.result, self.shot = self.previous, self.previous_shot
            self.result.items = self.kept = self.same
            text, covered = None, True
        if self.result is None and (self.refresh or self.automatic):
            self.stop()   # the inventory was closed, or never open
            self.next_watch = time.monotonic() + 1
            return
        if self.result and text:
            self.learn()
            # Only what the panel says is still needed.
            self.result.items = [d for d in self.result.items if d.item['id'] in self.tiers]
            count = len(self.result.items)
            text = f'Collection items: {count}' if count else 'Nothing here that you still need'
        detections = self.result.items if self.result else []
        if self.result and not self.refresh:
            found = self.result.spot
            self.bag = found if self.grid_in(self.shot, found) else None
            detections = self.result.items = self.remember_items(detections)
            if self.closed(self.grab(self.rect), detections):
                self.stop()   # closed while it was being scanned
                return
        if self.result and self.refresh and not covered:   # taken since the picture was made
            picture = self.grab(self.rect)
            detections = self.result.items = self.remember_items(detections)
            there = [found for found in detections if self.here(found, picture)]
            now = self.with_returned(there, picture)
            covered = len(there) < len(detections) or len(now) > len(there)
            detections = self.result.items = now
        silent = detections or self.automatic or self.refresh
        image = render(self.shot.size, detections, self.tiers, None if silent else text, self.marker)
        if self.image is None or image.tobytes() != self.image.tobytes():
            self.overlay.show(image, *self.rect[:2])
            if text:
                self.log(f'{text} ({time.monotonic() - self.began:.1f}s)')
        self.image = image
        self.hide_at = time.monotonic() + 4
        if self.result:
            whole = Image.alpha_composite(self.shot.convert('RGBA'), image)
            self.expected = cell_means(whole, self.result.area)
            self.last, self.dirty_since = None, None
            self.incomplete = covered   # look again even if the screen returns to what it was
            self.next_poll = time.monotonic() + (.6 if covered else self.POLL)
            if self.save and not self.refresh:
                self.saver.submit(self.save, self.shot)

    def remember_items(self, detections):
        """Keep a picture of every item. One that still looks as before keeps its box and picture: another scan can be
        a pixel off. If it looks different, one of the two pictures was partly covered by a tooltip, so keep both."""
        result, bare = [], Image.new('RGBA', self.shot.size)
        for found in detections:
            same = next((old for old, crop in self.slots.values() if old.item['id'] == found.item['id']
                         and max(abs(a - b) for a, b in zip(old.box, found.box)) <= 4
                         and same_item(crop, self.shot, bare, old.box)), None)
            if same is None:
                self.slots[found.item['id'], found.box] = found, self.shot.crop(found.box).convert('RGB')
            result.append(same or found)
        return result

    def learn(self):
        """Remember where the bag is, for the automatic mode and the next start."""
        (height, width), pitch, (x, y) = self.result.spot
        spot = ((height, width), round(pitch, 2), (x, y))
        near = [s for s in self.spots if tuple(s[0]) == spot[0] and abs(s[2][0] - x) < 4 and abs(s[2][1] - y) < 4]
        if near:
            return
        self.spots = [spot, *self.spots][:6]
        if self.remember:
            self.remember(self.spots)

    def check(self):
        """Compare the screen with what it should show; rescan when something changed."""
        box = self.result.area
        picture = self.grab(self.rect)
        current = cell_means(picture, box)
        different = changed(current, self.expected)
        if different.sum() < 4 and not self.incomplete:
            self.dirty_since = self.last = None
            return
        if self.closed(picture, self.result.items):
            self.stop()
            return
        def altered(found):   # how much of the slot looks different, 0..1
            x1, y1, x2, y2 = ((v - box[k % 2]) // 16 for k, v in enumerate(found.box))
            return different[max(0, y1):y2 + 1, max(0, x1):x2 + 1].mean()

        # Taken, covered or uncovered items: right away, the world behind the inventory may never stand still.
        there = [found for found in self.result.items if altered(found) < .5 or self.here(found, picture)]
        everything = self.with_returned(there, picture)
        if len(there) < len(self.result.items) or len(everything) > len(there):
            self.result.items = everything
            self.redraw(everything)
        now = time.monotonic()
        self.dirty_since = self.dirty_since or now
        steady = self.last is not None and changed(current, self.last).sum() < 4
        self.last = current
        if not steady and now - self.dirty_since < 1:
            return   # wait for the move to finish
        self.kept, self.same = [], []
        for found in self.result.items:
            if self.here(found, picture):
                self.same.append(found)
            if altered(found) < .15 or found in self.same:
                self.kept.append(found)
        returned = self.with_returned(self.kept, picture)   # also swaps a half covered picture for the clean one
        self.same += returned[len(self.kept):]
        self.kept = returned
        self.previous, self.previous_shot = self.result, self.shot
        self.start(refresh=True, auto=self.automatic)


class OpenKeys:
    """Tells when Tab or I goes down. Reads the state of these two keys only, and only while the game is active."""

    def __init__(self):
        self.down = True

    def __call__(self):
        down = any(u32.GetAsyncKeyState(code) & 0x8000 for code in (0x09, 0x49))
        pressed, self.down = down and not self.down, down
        return pressed


def load_spots(path):
    try:
        spots = json.loads(path.read_text(encoding='utf-8'))
        # versions before 24 wrote a scale and half the position
        spots = [[shape, size * 62.33, (x * 2, y * 2)] if size < 10 else [shape, size, (x, y)]
                 for shape, size, (x, y) in spots]
        return [((int(h), int(wd)), float(size), (int(x), int(y))) for (h, wd), size, (x, y) in spots]
    except (OSError, ValueError, TypeError):
        return []


class Hotkey:
    """Registers the chosen key only while the overlay is on. Must be used from the main thread."""

    def __init__(self):
        self.key = None    # the key we tried last
        self.active = False
        self.retry_at = 0

    def sync(self, key):
        """Returns True when something changed. A key held by another program is retried every 2 seconds."""
        now = time.monotonic()
        if key == self.key and (key is None or self.active or now < self.retry_at):
            return False
        self.retry_at = now + 2
        if self.active:
            u32.UnregisterHotKey(None, 1)
        self.key = key
        self.active = bool(key and u32.RegisterHotKey(None, 1, 0x4000, 0x6F + int(key[1:])))
        return True


def panel_windows():
    found, window = [], None
    while True:
        window = u32.FindWindowExW(None, window, None, PANEL_TITLE)
        if not window:
            return found
        found.append(window)


def main():
    u32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    print('Loading icons...', flush=True)
    scanner = Scanner(BASE / 'data')
    settings = Settings(BASE / 'settings.json', scanner.catalog)
    status = {'text': 'Starting...', 'ok': True}
    overlay = Overlay()
    dwm = ctypes.WinDLL('dwmapi')

    def settle():   # two frames, so the hidden overlay is really gone from the screenshot
        dwm.DwmFlush()
        dwm.DwmFlush()

    def log(text):
        print(text, flush=True)
        status.update(text=f'Last scan: {text}', ok=True)

    app = App(scanner, settings.needed(), overlay, grab_screen,
              lambda: game_rect(u32.GetForegroundWindow(), settings.data['window_title']), settle, log,
              lambda shot: shot.convert('RGB').save(BASE / 'last_scan.jpg', quality=95), OpenKeys(),
              load_spots(BASE / 'position.json'),
              lambda spots: (BASE / 'position.json').write_text(json.dumps(spots), encoding='utf-8'))
    key_window, note_window = Overlay(), Overlay()
    alarm = Alarm(note_window, settings.data['plants'])
    keys = KeyInfo(key_window, grab_screen, pointer, ItemInfo(BASE / 'data'))
    panel = Panel(BASE, scanner.catalog, settings, status)
    print(f'Ready (version {VERSION}). Control panel: {panel.url}', flush=True)
    with_panel, started = '--no-panel' not in sys.argv, time.monotonic()
    with_game = '--with-game' in sys.argv   # started by watcher.py: stay out of the way, stop with the game
    others, game_seen, next_look = panel_windows(), time.monotonic(), 0
    if with_panel:
        panel.open()
    message, hotkey, seen = w.MSG(), Hotkey(), None
    panel_only = {'plants': 0, 'tutorial_done': 0}
    try:
        while not panel.quit.is_set():
            if with_panel and panel.closed():   # the panel is the program: closing it stops everything
                break
            now = time.monotonic()
            if with_game and now > next_look:
                next_look = now + .5
                if game_open(settings.data['window_title']):
                    game_seen = now
                elif now - game_seen > 10:   # not at once: the game may recreate its window while loading
                    break
                if others is not None:
                    new = [window for window in panel_windows() if window not in others]
                    for window in new:
                        u32.ShowWindow(window, 7)   # minimized, focus stays with the game
                    if new or now - started > 20:
                        others = None
            if with_panel and not panel.ever_opened and time.monotonic() - started > 45:
                raise RuntimeError(f'The control panel did not open. Tried {panel.url}')
            if settings.data is not seen:   # every change in the panel replaces the dict
                before, seen = seen, settings.data
                if before and {**before, **panel_only} == {**seen, **panel_only}:
                    continue   # nothing the markers depend on
                app.tiers, app.marker = settings.needed(), seen['marker']
                app.auto = seen['enabled'] and seen['auto_scan']
                app.stop()
            if hotkey.sync(seen['hotkey'] if seen['enabled'] else None):
                if not seen['enabled']:
                    status.update(text='Overlay is off', ok=True)
                elif hotkey.active:
                    status.update(text=f'Ready. Open your inventory in game and press {seen["hotkey"]}', ok=True)
                else:
                    status.update(text=f'{seen["hotkey"]} is used by another program. Close it or pick another hotkey', ok=False)
            alarm.tick(settings.data['plants'], app.foreground())
            pressed = False
            while u32.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
                pressed = pressed or message.message == 0x0312
                u32.DispatchMessageW(ctypes.byref(message))
            try:
                app.tick(pressed)
                keys.tick(time.monotonic(), app.foreground() if seen['enabled'] and seen['key_info'] else None)
            except Exception as error:
                app.stop()
                keys.hide()
                print(f'Error: {error}', flush=True)
                status.update(text=f'Error: {error}', ok=False)
            time.sleep(.02)
    except KeyboardInterrupt:
        pass
    finally:
        overlay.hide()
        u32.DestroyWindow(overlay.hwnd)
        u32.DestroyWindow(key_window.hwnd)
        u32.DestroyWindow(note_window.hwnd)
        hotkey.sync(None)
        panel.stop()


def run():
    """One copy at a time; a second start shows the panel of the first."""
    run.mutex = k32.CreateMutexW(None, False, 'RobRunCollectionOverlay')
    if ctypes.get_last_error() == 183:   # already running: show its panel instead
        window = next(iter(panel_windows()), None)
        if window:
            u32.ShowWindow(window, 9)
            u32.SetForegroundWindow(window)
        else:
            u32.MessageBoxW(None, 'Rob Run Overlay is already running.', 'Rob Run Overlay', 0x40)
        return 0
    main()
    return 0


if __name__ == '__main__':
    sys.exit(run())
