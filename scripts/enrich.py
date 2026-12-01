"""Add shrubs, street furniture and routes for walkers and cars to campus.json."""
import json, math, random, sys
from shapely.geometry import Polygon, LineString, Point
from shapely.strtree import STRtree
from shapely.ops import unary_union

path = sys.argv[1]
C = json.load(open(path))
random.seed(11)
pairs = lambda f: list(zip(f[::2], f[1::2]))
x0, y0, x1, y1 = C['bounds']
rn, rw = C['rn'], C['rw']
FOOT = {'pedestrian', 'footway', 'cycleway', 'path', 'steps'}
CAR = {'primary', 'secondary', 'tertiary', 'residential', 'unclassified', 'trunk', 'living_street'}

bpolys = []
for b in C['buildings']:
    try:
        p = Polygon(pairs(b['p']))
        bpolys.append(p if p.is_valid else p.buffer(0))
    except Exception:
        bpolys.append(Polygon())
btree = STRtree(bpolys)
lines, widths = [], []
for r in C['roads']:
    lines.append(LineString(pairs(r[1])) if len(r[1]) >= 4 else None); widths.append(rw[r[0]])
road_buf = unary_union([ln.buffer(w / 2 + 0.6) for ln, w in zip(lines, widths) if ln is not None])
hard = unary_union([Polygon(pairs(a[1])).buffer(0) for a in C['areas'] if a[0] in (5, 6, 7, 10, 11, 12)])
blocked = unary_union([road_buf, hard])

def free(pt, clear=0.8):
    if not (x0 < pt.x < x1 and y0 < pt.y < y1):
        return False
    if any(bpolys[i].distance(pt) < clear for i in btree.query(pt.buffer(clear + 1))):
        return False
    return not blocked.contains(pt)

out = {'shrubs': [], 'bins': [], 'racks': [], 'lamps2': [], 'shelters': [], 'walk': [], 'drive': []}

# shrubs along the walls of campus buildings
for b, poly in zip(C['buildings'], bpolys):
    if not b.get('n') or poly.is_empty or b.get('t') == 5:
        continue
    ring = poly.exterior if poly.geom_type == 'Polygon' else None
    if ring is None:
        continue
    L = ring.length
    k = 0.0
    while k < L:
        pt = ring.interpolate(k)
        q = ring.interpolate(min(L, k + 0.5))
        dx, dy = q.x - pt.x, q.y - pt.y
        l = math.hypot(dx, dy) or 1
        for sgn in (1, -1):
            cand = Point(pt.x + dy / l * 1.4 * sgn, pt.y - dx / l * 1.4 * sgn)
            if not poly.contains(cand):
                if free(cand, 0.6) and random.random() < 0.8:
                    out['shrubs'] += [round(cand.x, 1), round(cand.y, 1)]
                break
        k += 3.2 + random.random() * 1.5
out['shrubs'] = out['shrubs'][:2 * 6000]

# bins and lamps along walkways, routes for walkers
lamp_pts = [Point(a, b) for a, b in pairs(C['props']['lamps'])]
for r, ln in zip(C['roads'], lines):
    if ln is None:
        continue
    cls = rn[r[0]]
    if cls in ('footway', 'pedestrian') and ln.length > 40:
        w = rw[r[0]]
        d = 20 + random.random() * 30
        side = 1
        while d < ln.length:
            pt = ln.interpolate(d); q = ln.interpolate(min(ln.length, d + 1))
            dx, dy = q.x - pt.x, q.y - pt.y; l = math.hypot(dx, dy) or 1
            off = w / 2 + 0.55
            cand = Point(pt.x + dy / l * off * side, pt.y - dx / l * off * side)
            if x0 < cand.x < x1 and y0 < cand.y < y1 and not any(bpolys[i].contains(cand) for i in btree.query(cand)):
                if random.random() < 0.45:
                    out['bins'] += [round(cand.x, 1), round(cand.y, 1)]
                elif all(cand.distance(lp) > 16 for lp in lamp_pts[-40:]):
                    out['lamps2'] += [round(cand.x, 1), round(cand.y, 1)]; lamp_pts.append(cand)
            side = -side
            d += 32 + random.random() * 20
    if cls in FOOT and cls != 'steps' and ln.length > 45:
        out['walk'].append(C['roads'].index(r) if False else None)
# walker routes: indices of long footways/pedestrian ways
out['walk'] = [i for i, (r, ln) in enumerate(zip(C['roads'], lines)) if ln is not None and rn[r[0]] in ('footway', 'pedestrian', 'path') and ln.length > 45 and not r[2]]
# lamps along main roads
for i, (r, ln) in enumerate(zip(C['roads'], lines)):
    if ln is None or rn[r[0]] not in ('primary', 'secondary', 'tertiary'):
        continue
    w = rw[r[0]]
    d = 15.0; side = 1
    while d < ln.length:
        pt = ln.interpolate(d); q = ln.interpolate(min(ln.length, d + 1))
        dx, dy = q.x - pt.x, q.y - pt.y; l = math.hypot(dx, dy) or 1
        cand = Point(pt.x + dy / l * (w / 2 + 1.2) * side, pt.y - dx / l * (w / 2 + 1.2) * side)
        if x0 < cand.x < x1 and y0 < cand.y < y1 and not any(bpolys[j].distance(cand) < 1 for j in btree.query(cand.buffer(2))):
            out['lamps2'] += [round(cand.x, 1), round(cand.y, 1)]
        side = -side; d += 38
# car routes
out['drive'] = [i for i, (r, ln) in enumerate(zip(C['roads'], lines)) if ln is not None and rn[r[0]] in CAR and ln.length > 110]
# bike racks: next to campus buildings, on the nearest walkway
foot_lines = [(ln, rw[r[0]]) for r, ln in zip(C['roads'], lines) if ln is not None and rn[r[0]] in ('footway', 'pedestrian')]
ftree = STRtree([l for l, _ in foot_lines])
for b, poly in zip(C['buildings'], bpolys):
    if b.get('t') not in (2, 3) or poly.is_empty or poly.area < 400:
        continue
    c = poly.centroid
    j = ftree.nearest(c)
    ln, w = foot_lines[j]
    if ln.distance(poly) > 25:
        continue
    pt = ln.interpolate(ln.project(c))
    q = ln.interpolate(min(ln.length, ln.project(c) + 1))
    ang = math.atan2(q.y - pt.y, q.x - pt.x)
    dx, dy = c.x - pt.x, c.y - pt.y; l = math.hypot(dx, dy) or 1
    cand = Point(pt.x + dx / l * (w / 2 + 1.3), pt.y + dy / l * (w / 2 + 1.3))
    if not any(bpolys[i].contains(cand) for i in btree.query(cand)):
        out['racks'] += [round(cand.x, 1), round(cand.y, 1), round(ang, 2)]
# bus shelters along the big campus streets
for name in ('Cumberland Avenue', 'Volunteer Boulevard', 'Neyland Drive', 'Phillip Fulmer Way'):
    segs = [ln for r, ln in zip(C['roads'], lines) if ln is not None and len(r) > 3 and r[3] == name]
    acc = 0
    for ln in segs:
        w = rw[[r for r, l2 in zip(C['roads'], lines) if l2 is ln][0][0]]
        d = 30.0
        while d < ln.length:
            if acc <= 0:
                pt = ln.interpolate(d); q = ln.interpolate(min(ln.length, d + 1))
                dx, dy = q.x - pt.x, q.y - pt.y; l = math.hypot(dx, dy) or 1
                cand = Point(pt.x + dy / l * (w / 2 + 2.2), pt.y - dx / l * (w / 2 + 2.2))
                if x0 < cand.x < x1 and y0 < cand.y < y1 and not any(bpolys[i].distance(cand) < 2 for i in btree.query(cand.buffer(3))):
                    out['shelters'] += [round(cand.x, 1), round(cand.y, 1), round(math.atan2(dy, dx), 2)]
                    acc = 380
            d += 20; acc -= 20
C['props'].update(out)
json.dump(C, open(path, 'w'), separators=(',', ':'))
print({k: len(v) for k, v in out.items()})
