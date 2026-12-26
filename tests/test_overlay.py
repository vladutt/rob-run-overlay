"""Item recognition on real pictures, at several sizes. Run: python tests/test_overlay.py [picture ...]"""
import os; os.environ.setdefault('OPENBLAS_NUM_THREADS', '2')   # as in the program
import json, sys, time
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
from PIL import Image
import overlay
from scanner import Scanner
samples, out = ROOT/'tests/samples', ROOT/'tests/out'; out.mkdir(exist_ok=True)
expected = json.loads((samples/'expected.json').read_text(encoding='utf-8'))
scanner = Scanner(ROOT/'data'); tiers = overlay.item_tiers(scanner.catalog); bad = 0
for name in sys.argv[1:] or expected:
    whole = Image.new('RGB', (2560, 1440), (70, 65, 60)); whole.paste(Image.open(samples/name).convert('RGB'), (405, 130)); want = Counter(map(tuple, expected[name]))
    for zoom in (1, .75, 1.5):   # 1440p, 1080p, 4K
        shot = whole.resize((round(whole.width*zoom), round(whole.height*zoom)), Image.Resampling.LANCZOS)
        t = time.monotonic(); result = scanner.scan(shot); took = time.monotonic()-t
        got = Counter((found.item['id'], found.side) for found in result.items); ok = got == want; bad += not ok
        print('OK ' if ok else 'BAD', name, zoom, f'{got.total()}/{want.total()} {took:.2f}s', '' if ok else (want-got, got-want))
        if zoom == 1: Image.alpha_composite(shot.convert('RGBA'), overlay.render(shot.size, result.items, tiers)).convert('RGB').save(out/f'{Path(name).stem}.jpg')
assert scanner.scan(Image.linear_gradient('L').resize((2560, 1440)).convert('RGB')).area is None
sys.exit(bad)
