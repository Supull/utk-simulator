"""Fold the second OSM export (trees, crossings, lamps, benches, walls, statues) into campus.json."""
import json, math, sys
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree

LAT0, LON0 = 35.9535, -83.92955
KX = math.cos(math.radians(LAT0)) * 111320.0
KY = 110574.0
P = lambda c: (round((c[0] - LON0) * KX, 1), round((c[1] - LAT0) * KY, 1))

camp_path, det_path = sys.argv[1], sys.argv[2]
C = json.load(open(camp_path))
d = json.load(open(det_path))
x0, y0, x1, y1 = C['bounds']
inside = lambda q: x0 <= q[0] <= x1 and y0 <= q[1] <= y1

# car roads for crossing orientation
car = [i for i, n in enumerate(C['rn']) if n not in ('pedestrian', 'footway', 'cycleway', 'path', 'steps')]
segs, segw = [], []
for r in C['roads']:
    if r[0] in car:
        f = r[1]
        for k in range(2, len(f), 2):
            segs.append(LineString([(f[k - 2], f[k - 1]), (f[k], f[k + 1])])); segw.append(C['rw'][r[0]])
tree = STRtree(segs)

out = {'trees': [], 'lamps': [], 'benches': [], 'cross': [], 'walls': [], 'statues': []}
for ft in d['features']:
    p, g = ft['properties'], ft['geometry']
    if g['type'] == 'Point':
        q = P(g['coordinates'])
        if not inside(q):
            continue
        if p.get('natural') == 'tree':
            out['trees'] += q
        elif p.get('highway') == 'street_lamp':
            out['lamps'] += q
        elif p.get('amenity') == 'bench':
            out['benches'] += q
        elif p.get('highway') == 'crossing':
            pt = Point(q)
            i = tree.nearest(pt)
            s = segs[i]
            if s.distance(pt) > 4:
                continue
            (ax, ay), (bx, by) = s.coords
            out['cross'] += [q[0], q[1], round(math.atan2(by - ay, bx - ax), 3), segw[i]]
        elif p.get('tourism') == 'artwork' and p.get('name') in ('Torchbearer Statue', 'Pat Summitt Statue'):
            out['statues'].append({'n': p['name'], 'x': q[0], 'y': q[1]})
    elif 'barrier' in p and g['type'] in ('LineString', 'Polygon'):
        cs = g['coordinates'][0] if g['type'] == 'Polygon' else g['coordinates']
        pts = [P(c) for c in cs]
        if not any(inside(q) for q in pts):
            continue
        kind = {'fence': 0, 'wall': 1, 'retaining_wall': 2, 'city_wall': 1, 'hedge': 3}.get(p['barrier'], 1)
        fl = []
        for q in pts:
            fl += q
        out['walls'].append([kind, fl])

# mapped trees replace procedural trees that are too close
tr = C['trees']
keep = []
real = [(out['trees'][i], out['trees'][i + 1]) for i in range(0, len(out['trees']), 2)]
for i in range(0, len(tr), 2):
    if all(math.hypot(tr[i] - a, tr[i + 1] - b) > 6 for a, b in real):
        keep += [tr[i], tr[i + 1]]
C['trees'] = keep
C['props'] = out
# statues join the campus tour
blurbs = {'Torchbearer Statue': 'Symbol of the Volunteer spirit', 'Pat Summitt Statue': 'Outside Thompson-Boling Arena'}
short = {'Torchbearer Statue': 'The Torchbearer', 'Pat Summitt Statue': 'Pat Summitt Statue'}
names = {l['n'] for l in C['landmarks']}
for s in out['statues']:
    if short[s['n']] not in names:
        C['landmarks'].append({'n': short[s['n']], 'b': blurbs[s['n']], 'x': s['x'], 'y': s['y'], 'r': 14})
json.dump(C, open(camp_path, 'w'), separators=(',', ':'))
print({k: (len(v) if not isinstance(v, list) or not v or not isinstance(v[0], (int, float)) else len(v) // (4 if k == 'cross' else 2)) for k, v in out.items()}, 'procedural trees kept', len(keep) // 2, 'landmarks', len(C['landmarks']))
print(out['statues'])
