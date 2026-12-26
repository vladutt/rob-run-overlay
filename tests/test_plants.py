"""Grow timers: times per booster, checks of the saved list, one alarm per timer, note only over the game."""
import json, sys, tempfile, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
import panel, plants as p
def timer(i, left, *boosters): return {'id': i, 'name': i, 'boosters': list(boosters), 'end': time.time()+left}
assert [p.clean([timer('a', 9, *b)])[0]['length'] for b in ((), ('fan',), ('pump',), ('lamp',), ('fan', 'pump', 'lamp'))] == [3600, 3168, 3096, 2736, 1800]
for bad in ('x', [{}], [timer('a', 1), timer('a', 2)], [{**timer('a', 1), 'end': 'nan'}], [timer(str(i), 1) for i in range(31)]):
    try: p.clean(bad)
    except (ValueError, KeyError, TypeError): pass
    else: raise AssertionError(bad)
catalog = json.loads((ROOT/'data/catalog.json').read_text(encoding='utf-8')); path = Path(tempfile.mkdtemp())/'settings.json'
s = panel.Settings(path, catalog); s.update({'plants': [timer('kept', 500, 'fan')]}); assert panel.Settings(path, catalog).data['plants'][0]['name'] == 'kept'
class Fake:
    visible = False; shows = 0
    def show(self, *_): self.visible = True; self.shows += 1
    def hide(self): self.visible = False
fake, rings = Fake(), []; old, soon = timer('old', -50), timer('soon', .3); alarm = p.Alarm(fake, [old, soon], lambda: rings.append(1)); rect = (0, 0, 2560, 1440)
alarm.tick([old, soon], rect); assert not rings; time.sleep(.4)
alarm.tick([old, soon], None); assert len(rings) == 1 and not fake.visible   # game not in front: sound only
alarm.tick([old, soon], rect); assert fake.visible and len(rings) == 1; alarm.tick([old, soon], None); assert not fake.visible
alarm.hide_at = 0; alarm.tick([old, soon], rect); assert not fake.visible; alarm.tick([old, soon], rect); assert not fake.visible and len(rings) == 1
again = {**soon, 'end': time.time()-.01}; alarm.tick([old, again], rect); alarm.tick([old, again], rect); assert len(rings) == 2 and fake.visible
p.note('Plants ready: Grow table 1', 1440).save(ROOT/'tests/out/plants.png')
need = {i['id'] for c in catalog['collections'] for i in c['items']}; places = json.loads((ROOT/'data/sources.json').read_text(encoding='utf-8')); src = places['items']; assert all((ROOT/f'data/places/{f}.png').is_file() for f in places['icons'].values())
assert need == set(src) and all(v.get('buy') or v.get('loot') for v in src.values()); rows = {r[0]: r[1:] for g in json.loads((ROOT/'data/decoders.json').read_text(encoding='utf-8'))['groups'] for r in g['rows']}
assert {k: v[0]+5*v[1] for k, v in rows.items() if v[0]} == {'Mesh Fence': 17, 'Metal Fence': 35, 'Concrete Fence': 55, 'Trailer': 50, 'Small House': 150, 'Mansion (not in the game yet)': 240, 'Car Garage': 34, 'Large Car Garage': 66, 'Grow Room': 50, 'Chemical Laboratory': 33, 'Workshop': 50, 'Warehouse': 85}
print('plants OK')
