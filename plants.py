"""Grow timers: when the plants on a table are ready there is a sound and a note over the game.

A Grow Table takes 60 minutes. Each booster shortens that by its percentage and they add up (community numbers,
December 2026)."""
import time
import winsound

from PIL import Image, ImageDraw

from keyinfo import font

GROW = 3600
BOOSTERS = {'fan': 12, 'pump': 14, 'lamp': 24}
LIMIT = 30


def clean(timers):
    """The list from the panel with only valid values; raises ValueError on a bad one."""
    if not isinstance(timers, list) or len(timers) > LIMIT:
        raise ValueError(f'At most {LIMIT} plant timers')
    result = []
    for t in timers:
        name, end = str(t['name']).strip()[:40] or 'Grow table', float(t['end'])
        boosters = [b for b in BOOSTERS if b in t['boosters']]
        length = GROW * (100 - sum(BOOSTERS[b] for b in boosters)) // 100
        if not 0 < end < 1e11:   # also refuses nan
            raise ValueError('Invalid time')
        result.append({'id': str(t['id'])[:40], 'name': name, 'boosters': boosters, 'length': length, 'end': end})
    if len({t['id'] for t in result}) != len(result):
        raise ValueError('Two timers with the same id')
    return result


def note(text, height):
    face = font(round(height * .022))
    x1, y1, x2, y2 = face.getbbox(text)
    pad = round(height * .012)
    image = Image.new('RGBA', (x2 - x1 + pad * 3, y2 - y1 + pad * 2))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, image.width - 1, image.height - 1), pad // 2, (27, 26, 24, 235), (197, 251, 51, 255), 2)
    draw.text((pad * 1.5 - x1, pad - y1), text, (241, 239, 234, 255), face)
    return image


class Alarm:
    """Rings once for each timer that runs out while the program is open."""

    def __init__(self, overlay, timers, sound=lambda: winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)):
        self.overlay, self.sound = overlay, sound
        self.rung = {(t['id'], t['end']) for t in timers if t['end'] <= time.time()}
        self.text, self.hide_at = None, 0

    def tick(self, timers, rect):
        now = time.time()
        ready = [t for t in timers if t['end'] <= now and (t['id'], t['end']) not in self.rung]
        if ready:
            self.rung |= {(t['id'], t['end']) for t in ready}
            self.sound()
            self.text, self.hide_at = 'Plants ready: ' + ', '.join(t['name'] for t in ready[:3]), now + 10
            if len(ready) > 3:
                self.text += f' and {len(ready) - 3} more'
        if self.text and now < self.hide_at:
            if rect and not self.overlay.visible:   # only over the game
                image = note(self.text, rect[3] - rect[1])
                self.overlay.show(image, (rect[0] + rect[2] - image.width) // 2, rect[1] + round((rect[3] - rect[1]) * .09))
            elif not rect and self.overlay.visible:
                self.overlay.hide()
        elif self.text:
            self.text = None
            self.overlay.hide()
        if ready and self.overlay.visible:   # another one while the note is shown: draw it again
            self.overlay.hide()
