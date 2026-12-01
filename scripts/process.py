"""Turn the Overpass GeoJSON export into a compact local-metre campus file."""
import json, math, random, sys, hashlib
from shapely.geometry import Polygon, LineString, Point
from shapely.strtree import STRtree
from shapely.ops import unary_union

src, out = sys.argv[1], sys.argv[2]
d = json.load(open(src))
LAT0, LON0 = 35.9535, -83.92955
KX = math.cos(math.radians(LAT0)) * 111320.0
KY = 110574.0
# world clip box (metres); the export bbox is 35.944..35.963, -83.942..-83.917
XMIN, XMAX = (-83.9420 - LON0) * KX, (-83.9170 - LON0) * KX
YMIN, YMAX = (35.9440 - LAT0) * KY, (35.9630 - LAT0) * KY

def P(c):
    return (round((c[0] - LON0) * KX, 1), round((c[1] - LAT0) * KY, 1))

def flat(pts):
    o = []
    for x, y in pts:
        o += [x, y]
    return o

def ring(pts):
    pts = [P(c) for c in pts]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    return pts

def num(v):
    try:
        return float(str(v).replace('m', '').split(';')[0].strip())
    except Exception:
        return None

def hsh(s):
    return int(hashlib.md5(s.encode()).hexdigest()[:8], 16)

UT_TYPES = {'university', 'dormitory', 'University_Office_Building', 'school', 'yes;school', 'arena'}
buildings, areas, roads, water_lines, specials = [], [], [], [], {}
bpolys, bnames = [], []
road_lines = []

AREA = {  # tag value -> area class id (drawn in this order)
    'park': 1, 'recreation_ground': 1, 'garden': 1, 'dog_park': 1, 'grass': 2, 'flowerbed': 3,
    'shrubbery': 3, 'wood': 4, 'water': 5, 'parking': 6, 'plaza': 7, 'outdoor_seating': 7,
    'construction': 8, 'brownfield': 8, 'sand': 8, 'playground': 9, 'pitch': 10, 'track': 11,
    'swimming_pool': 12, 'farmland': 2,
}
RW = {'motorway': 14, 'trunk': 12, 'primary': 11, 'secondary': 10, 'tertiary': 8.5,
      'motorway_link': 6, 'trunk_link': 6, 'primary_link': 6, 'secondary_link': 6, 'tertiary_link': 6,
      'residential': 7, 'unclassified': 7, 'living_street': 6, 'service': 4.5, 'pedestrian': 5,
      'footway': 2.4, 'cycleway': 2.6, 'path': 1.8, 'steps': 2.6}
RCLS = {k: i for i, k in enumerate(RW)}

pitches = []
for f in d['features']:
    p, g = f['properties'], f['geometry']
    t = g['type']
    if 'building' in p and t == 'Polygon' and p.get('building') not in ('bridge', 'roof', 'tarp') and 'water' not in p:
        outer = ring(g['coordinates'][0])
        if len(outer) < 3:
            continue
        holes = [ring(h) for h in g['coordinates'][1:]]
        name = p.get('name', '')
        bt = p.get('building')
        h = num(p.get('height'))
        lv = num(p.get('building:levels'))
        if h is None and lv is not None:
            h = lv * 3.6 + 1.5
        if h is None:
            h = {'house': 8, 'detached': 8, 'residential': 10, 'garage': 4, 'shed': 3.5, 'greenhouse': 5,
                 'apartments': 13, 'dormitory': 22, 'university': 16, 'commercial': 10, 'church': 14}.get(bt, 11)
        poly = Polygon(outer, holes)
        if not poly.is_valid:
            poly = poly.buffer(0)
        if poly.area < 8:
            continue
        # colour family: 0 brick, 1 tan stone, 2 grey modern, 3 white, 4 light brick
        if bt in UT_TYPES or name:
            fam = [0, 0, 0, 4, 1, 2][hsh(name or str(f.get('id'))) % 6]
        else:
            fam = [0, 1, 2, 3, 4, 2, 1][hsh(str(f.get('id'))) % 7]
        if name == 'Neyland Stadium':
            specials['neyland'] = {'outer': flat(outer), 'h': 34}
            bpolys.append(poly); bnames.append(name)
            continue
        if name == 'Sunsphere':
            c = poly.centroid
            specials['sunsphere'] = [round(c.x, 1), round(c.y, 1)]
            bpolys.append(poly); bnames.append(name)
            continue
        if name == 'Ayres Hall':
            h = 22
            c = poly.centroid
            specials['ayres'] = [round(c.x, 1), round(c.y, 1)]
        if name in ('Andy Holt Tower',) and (num(p.get('height')) is None):
            h = 48
        if name == 'Thompson-Boling Arena':
            h = 30
        b = {'p': flat(outer), 'h': round(h, 1), 'c': fam}
        # building kind: 0 generic, 1 house, 2 university, 3 apartments/dorm, 4 commercial, 5 garage/parking, 6 church
        b['t'] = {'house': 1, 'detached': 1, 'shed': 1, 'university': 2, 'school': 2, 'University_Office_Building': 2, 'arena': 2,
                  'apartments': 3, 'dormitory': 3, 'residential': 3, 'commercial': 4, 'retail': 4, 'hotel': 4,
                  'garage': 5, 'parking': 5, 'church': 6}.get(bt, 0)
        if 'Parking Garage' in name or 'Garage' in name:
            b['t'] = 5
        rs = p.get('roof:shape')
        small = poly.area < 260 and h <= 13
        if (b['t'] in (1, 6) or (small and b['t'] in (0, 3)) or rs in ('gabled', 'hipped', 'pyramidal')) and rs != 'flat':
            rr = poly.minimum_rotated_rectangle
            rc = list(rr.exterior.coords)[:4]
            e1 = (rc[1][0] - rc[0][0], rc[1][1] - rc[0][1]); e2 = (rc[2][0] - rc[1][0], rc[2][1] - rc[1][1])
            l1, l2 = math.hypot(*e1), math.hypot(*e2)
            ang = math.atan2(e1[1], e1[0]) if l1 >= l2 else math.atan2(e2[1], e2[0])
            cc = rr.centroid
            b['roof'] = [round(cc.x, 1), round(cc.y, 1), round(ang, 3), round(max(l1, l2), 1), round(min(l1, l2), 1)]
        if name == 'John C. Hodges Library':
            b['tier'] = 3
            b['h'] = 27
        if holes:
            b['holes'] = [flat(x) for x in holes if len(x) >= 3]
        if name:
            b['n'] = name.split(';')[-1] if 'Thompson-Boling' in name else name
        buildings.append(b)
        bpolys.append(poly); bnames.append(b.get('n', ''))
        continue
    if 'highway' in p and t == 'LineString':
        hw = p['highway']
        if hw not in RW or p.get('tunnel') in ('yes', 'culvert') or p.get('area') == 'yes':
            continue
        pts = [P(c) for c in g['coordinates']]
        r = [RCLS[hw], flat(pts), 1 if p.get('bridge') else 0]
        nm = p.get('name')
        if nm and (RW[hw] > 3 or 'Walkway' in nm or 'Way' in nm):
            r.append(nm)
        roads.append(r)
        road_lines.append((LineString(pts), RW[hw]))
        continue
    if t == 'Polygon':
        v = None
        if 'highway' in p:
            v = 'plaza'
        elif p.get('amenity') == 'parking':
            v = 'parking'
        else:
            for k in ('leisure', 'natural', 'landuse'):
                if p.get(k) in AREA:
                    v = p[k]
                    break
        if v is None:
            continue
        outer = ring(g['coordinates'][0])
        if len(outer) < 3:
            continue
        a = [AREA[v], flat(outer)]
        hs = [flat(ring(h)) for h in g['coordinates'][1:] if len(h) > 3]
        if hs:
            a.append(hs)
        areas.append(a)
        if v == 'pitch':
            pitches.append(Polygon(outer))
        continue
    if 'waterway' in p and t == 'LineString' and p['waterway'] in ('river', 'stream'):
        pts = [P(c) for c in g['coordinates']]
        pts = [q for q in pts if XMIN - 900 < q[0] < XMAX + 900 and YMIN - 900 < q[1] < YMAX + 900]
        if len(pts) > 1:
            water_lines.append([250 if p['waterway'] == 'river' else 5, flat(pts)])

# Neyland: find the pitch inside the bowl for the inner rim
if 'neyland' in specials:
    o = specials['neyland']['outer']
    op = Polygon(list(zip(o[::2], o[1::2])))
    inner = [pp for pp in pitches if op.contains(pp.centroid)]
    if inner:
        ip = max(inner, key=lambda q: q.area)
        rect = ip.minimum_rotated_rectangle
        rc = list(rect.exterior.coords)[:4]
        e1 = (rc[1][0] - rc[0][0], rc[1][1] - rc[0][1]); e2 = (rc[2][0] - rc[1][0], rc[2][1] - rc[1][1])
        l1, l2 = math.hypot(*e1), math.hypot(*e2)
        ang = math.atan2(e1[1], e1[0]) if l1 >= l2 else math.atan2(e2[1], e2[0])
        c = rect.centroid
        specials['neyland']['field'] = [round(c.x, 1), round(c.y, 1), round(ang, 4), round(max(l1, l2), 1), round(min(l1, l2), 1)]
        # resample outer and inner rims by angle around the field centre
        def rim(poly, far):
            res = []
            for i in range(96):
                a = 2 * math.pi * i / 96
                ray = LineString([(c.x, c.y), (c.x + math.cos(a) * 600, c.y + math.sin(a) * 600)])
                ix = ray.intersection(poly.exterior)
                pts = [ix] if ix.geom_type == 'Point' else list(getattr(ix, 'geoms', []))
                if not pts:
                    return None
                dd = [math.hypot(q.x - c.x, q.y - c.y) for q in pts]
                r = max(dd) if far else min(dd)
                res += [round(c.x + math.cos(a) * r, 1), round(c.y + math.sin(a) * r, 1)]
            return res
        inner_poly = rect.buffer(9, join_style=2)
        ro, ri = rim(op, True), rim(inner_poly, False)
        if ro and ri:
            specials['neyland']['ro'], specials['neyland']['ri'] = ro, ri

# sort areas by class so they layer properly
areas.sort(key=lambda a: a[0])

# The Rock: corner of Volunteer Blvd & Pat Head Summitt St, on the Music Center lawn
vol = [LineString([P(c) for c in f['geometry']['coordinates']]) for f in d['features']
       if f['properties'].get('name') == 'Volunteer Boulevard' and f['geometry']['type'] == 'LineString']
pat = [LineString([P(c) for c in f['geometry']['coordinates']]) for f in d['features']
       if f['properties'].get('name') == 'Pat Head Summitt Street' and f['geometry']['type'] == 'LineString']
music = [bp for bp, n in zip(bpolys, bnames) if n == 'Natalie L. Haslam Music Center']
if vol and pat and music:
    ix = unary_union(vol).intersection(unary_union(pat))
    if not ix.is_empty:
        c = ix.centroid if ix.geom_type != 'Point' else ix
        m = music[0].centroid
        dx, dy = m.x - c.x, m.y - c.y
        L = math.hypot(dx, dy) or 1
        specials['rock'] = [round(c.x + dx / L * 16, 1), round(c.y + dy / L * 16, 1)]

# Trees scattered in green areas, kept off buildings and paths
random.seed(7)
btree = STRtree(bpolys)
rbuf = unary_union([ln.buffer(w / 2 + 1.5) for ln, w in road_lines])
trees = []
for a in areas:
    cls = a[0]
    if cls not in (1, 2, 4):
        continue
    pts = list(zip(a[1][::2], a[1][1::2]))
    try:
        poly = Polygon(pts).buffer(-2)
    except Exception:
        continue
    if poly.is_empty or poly.area < 60:
        continue
    dens = {1: 1 / 260, 2: 1 / 420, 4: 1 / 55}[cls]
    n = min(int(poly.area * dens), 400)
    minx, miny, maxx, maxy = poly.bounds
    tries = 0
    while n > 0 and tries < n * 12:
        tries += 1
        q = Point(random.uniform(minx, maxx), random.uniform(miny, maxy))
        if not poly.contains(q) or rbuf.contains(q):
            continue
        if any(bpolys[i].distance(q) < 3 for i in btree.query(q.buffer(4))):
            continue
        trees += [round(q.x, 1), round(q.y, 1)]
        n -= 1

# Landmarks for the campus tour
want = [('Ayres Hall', 'Ayres Hall', 'The Hill'), ('Neyland Stadium', 'Neyland Stadium', 'Home of the Vols'),
        ('John C. Hodges Library', 'Hodges Library', 'The ziggurat library'), ('Student Union', 'Student Union', 'On Cumberland & Volunteer Blvd'),
        ('Thompson-Boling Arena', 'Thompson-Boling Arena', 'Basketball arena'), ('Natalie L. Haslam Music Center', 'Haslam Music Center', 'Arts quad'),
        ('Sunsphere', 'Sunsphere', "World's Fair Park, 1982"), ('McClung Museum', 'McClung Museum', 'Natural history & culture'),
        ('Min H. Kao Electrical Engineering and Computer Science Building', 'Min Kao Building', 'Engineering'),
        ('James A. Haslam II Business Building', 'Haslam Business Building', 'Haslam College of Business'),
        ('Andy Holt Tower', 'Andy Holt Tower', 'Administration tower'), ('Rocky Top Dining Hall', 'Rocky Top Dining', 'Grab a bite'),
        ('Presidential Court Building', 'Presidential Court', 'Dining and dorms'), ('Alumni Memorial Building', 'Alumni Memorial', 'Hoskins & the Hill')]
lm = []
for full, short, blurb in want:
    for bp, n in zip(bpolys, bnames):
        if n == full or (full == 'Thompson-Boling Arena' and n == 'Thompson-Boling Assembly Center and Arena'):
            c = bp.representative_point() if full != 'Neyland Stadium' else bp.centroid
            lm.append({'n': short, 'b': blurb, 'x': round(c.x, 1), 'y': round(c.y, 1), 'r': round(math.sqrt(bp.area) * 0.75 + 12, 1)})
            break
    else:
        print('landmark missing', full)
if 'rock' in specials:
    lm.insert(6, {'n': 'The Rock', 'b': 'Paint it orange', 'x': specials['rock'][0], 'y': specials['rock'][1], 'r': 16})
cp = [a for a in d['features'] if a['properties'].get('name') == 'Circle Park']
if cp:
    c = Polygon(ring(cp[0]['geometry']['coordinates'][0])).representative_point()
    lm.insert(4, {'n': 'Circle Park', 'b': 'Heart of campus', 'x': round(c.x, 1), 'y': round(c.y, 1), 'r': 40})
    specials['spawn'] = [round(c.x, 1), round(c.y, 1)]

data = {'bounds': [round(XMIN), round(YMIN), round(XMAX), round(YMAX)], 'rw': list(RW.values()), 'rn': list(RW.keys()),
        'buildings': buildings, 'areas': areas, 'roads': roads, 'water': water_lines, 'trees': trees,
        'special': specials, 'landmarks': lm}
s = json.dumps(data, separators=(',', ':'))
open(out, 'w').write(s)
print('buildings', len(buildings), 'areas', len(areas), 'roads', len(roads), 'trees', len(trees) // 2, 'landmarks', len(lm), 'bytes', len(s))
print('specials', {k: (v if not isinstance(v, dict) else list(v)) for k, v in specials.items()})
