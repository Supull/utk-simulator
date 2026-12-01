"""Water features, power lines and retaining walls from LiDAR + OSM."""
import json, math, sys
import numpy as np, cv2
from scipy import ndimage
from shapely.geometry import Polygon, Point, LineString, box
from shapely.ops import unary_union
from shapely import prepared
camp = sys.argv[1]
C = json.load(open(camp))
R = np.load('data/lidar/raster.npz')
X0, Y0, RES, NX, NY = R['meta']; NX = int(NX); NY = int(NY)
gnd = np.load('data/lidar/ground.npy')
bx0, by0, bx1, by1 = C['bounds']
inb = lambda x, y: bx0 <= x <= bx1 and by0 <= y <= by1
def cell(x, y): return int((y - Y0) / RES), int((x - X0) / RES)

# ---- water: OSM water polygons + small LiDAR water clusters
ponds = []
osm = [Polygon(list(zip(a[1][::2], a[1][1::2]))).buffer(0) for a in C['areas'] if a[0] == 5]
for p in osm:
    if p.is_empty or p.area < 15: continue
    pts = [p.representative_point()] + [Point(c) for c in list(p.exterior.coords)[::3]]
    hs = [gnd[cell(q.x, q.y)] for q in pts if 0 <= cell(q.x, q.y)[0] < NY and 0 <= cell(q.x, q.y)[1] < NX]
    if not hs: continue
    lvl = float(np.percentile(hs, 30))
    if lvl < 0.8: continue  # the river itself
    ring = [round(v, 1) for xy in list(p.exterior.coords)[:-1] for v in xy]
    ponds.append([round(lvl + 0.15, 2), ring])
T_ = C['terrain']
rivm = np.zeros((NY, NX), bool)
th = np.array(T_['h']).reshape(T_['ny'], T_['nx'])
for jj_ in range(T_['ny']):
    for ii_ in range(T_['nx']):
        if th[jj_, ii_] < 0:
            j_, i_ = cell(T_['x0'] + ii_ * T_['step'], T_['y0'] + jj_ * T_['step'])
            if 0 <= j_ < NY and 0 <= i_ < NX: rivm[j_, i_] = True
nearRiver = ndimage.binary_dilation(rivm, iterations=60)
wt = R['dwt'] > 0
wt &= ~nearRiver
wt &= gnd > 1.0
lab, n = ndimage.label(ndimage.binary_closing(wt, iterations=2))
osmU = prepared.prep(unary_union(osm).buffer(3)) if osm else None
bld = unary_union([Polygon(list(zip(b['p'][::2], b['p'][1::2]))).buffer(0) for b in C['buildings']])
bldP = prepared.prep(bld)
extra = 0
for k in range(1, n + 1):
    m = lab == k; a = m.sum()
    if a < 12 or a > 4000: continue
    jj, ii = np.nonzero(m); cx = X0 + (ii.mean() + .5) * RES; cy = Y0 + (jj.mean() + .5) * RES
    if not inb(cx, cy) or (osmU and osmU.contains(Point(cx, cy))) or bldP.contains(Point(cx, cy)): continue
    cs, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    c = max(cs, key=cv2.contourArea).reshape(-1, 2)
    poly = Polygon([(X0 + (x + .5) * RES, Y0 + (y + .5) * RES) for x, y in c]).buffer(0.5).simplify(0.7)
    if poly.geom_type != 'Polygon' or poly.area < 12: continue
    lvl = float(np.median(gnd[m]))
    ponds.append([round(lvl + 0.15, 2), [round(v, 1) for xy in list(poly.exterior.coords)[:-1] for v in xy]]); extra += 1
print('ponds', len(ponds), '(lidar-only', extra, ')')

# ---- power lines: pairs of detected poles with elevated, thin returns strung between them
v = np.nan_to_num(R['dsv'] - gnd, nan=0)
poles = [(C['props']['lpoles'][i], C['props']['lpoles'][i+1], C['props']['lpoles'][i+2]) for i in range(0, len(C['props']['lpoles']), 3)]
P = np.array([[p[0], p[1]] for p in poles])
lines = []
from scipy.spatial import cKDTree
kt = cKDTree(P)
for a, b in kt.query_pairs(70):
    pa, pb = poles[a], poles[b]
    d = math.hypot(pb[0]-pa[0], pb[1]-pa[1])
    if d < 18 or min(pa[2], pb[2]) < 7.5: continue
    top = min(pa[2], pb[2]) - 1.0
    ok = 0; tot = 0; thin = 0
    for t in np.linspace(0.15, 0.85, 12):
        x = pa[0] + (pb[0]-pa[0]) * t; y = pa[1] + (pb[1]-pa[1]) * t
        j, i = cell(x, y)
        if not (2 <= j < NY-2 and 2 <= i < NX-2): continue
        tot += 1
        w = v[j-1:j+2, i-1:i+2].max()
        if top - 4 < w < top + 2.5:
            ok += 1
            # perpendicular neighbours 3 m away should be low (a wire, not a tree)
            nx, ny = -(pb[1]-pa[1]) / d, (pb[0]-pa[0]) / d
            j2, i2 = cell(x + nx*3, y + ny*3); j3, i3 = cell(x - nx*3, y - ny*3)
            if v[j2, i2] < top - 3 and v[j3, i3] < top - 3: thin += 1
    if tot >= 8 and ok >= 0.6 * tot and thin >= 0.4 * tot and not bld.buffer(1).intersects(LineString([(pa[0], pa[1]), (pb[0], pb[1])])):
        lines.append((a, b, d))
# keep each pole's two best (shortest) links to avoid webs
deg = {}
keep = []
for a, b, d in sorted(lines, key=lambda l: l[2]):
    if deg.get(a, 0) < 2 and deg.get(b, 0) < 2:
        keep.append((a, b)); deg[a] = deg.get(a, 0) + 1; deg[b] = deg.get(b, 0) + 1
wires = []
for a, b in keep:
    pa, pb = poles[a], poles[b]
    wires += [pa[0], pa[1], round(pa[2] - .6, 1), pb[0], pb[1], round(pb[2] - .6, 1)]
print('power line spans', len(keep))

# ---- retaining walls: sharp ground steps not at building edges
g = ndimage.median_filter(gnd, 3)
gy, gx = np.gradient(g, RES)
slope = np.hypot(gx, gy)
step = (ndimage.maximum_filter(g, 3) - ndimage.minimum_filter(g, 3))
mask = (slope > 1.1) & (step > 1.6)
mask &= ~ndimage.binary_dilation(np.isfinite(R['dsb']), iterations=3)
mask &= g > 1.5
mask &= ~nearRiver
bm = np.zeros((NY, NX), np.uint8)
for b_ in C['buildings']:
    cv2.fillPoly(bm, [np.array([[(x - X0) / RES, (y - Y0) / RES] for x, y in zip(b_['p'][::2], b_['p'][1::2])], np.int32)], 1)
mask &= ~ndimage.binary_dilation(bm.astype(bool), iterations=7)
mask = ndimage.binary_opening(mask, structure=np.ones((1, 2))) | ndimage.binary_opening(mask, structure=np.ones((2, 1)))
from skimage.morphology import skeletonize
sk = skeletonize(mask)
lab, n = ndimage.label(sk, structure=np.ones((3, 3)))
walls = []
roadU = prepared.prep(unary_union([LineString(list(zip(r[1][::2], r[1][1::2]))).buffer(C['rw'][r[0]] / 2 + 1.5) for r in C['roads'] if len(r[1]) >= 4 and not r[2]]))
for k in range(1, n + 1):
    jj, ii = np.nonzero(lab == k)
    if len(jj) < 10: continue
    pts = np.c_[X0 + (ii + .5) * RES, Y0 + (jj + .5) * RES]
    # order by principal axis, simplify
    c = pts.mean(0); u, s_, vt = np.linalg.svd(pts - c); ax = vt[0]
    if s_[1] > 0.35 * s_[0]: continue          # not line-like
    o = np.argsort((pts - c) @ ax); pts = pts[o]
    if len(pts) >= 7:
        pts = np.array([pts[max(0, q-3):q+4].mean(0) for q in range(len(pts))])
    ln = LineString(pts).simplify(1.2)
    if ln.length > 1.35 * np.linalg.norm(pts[-1] - pts[0]): continue   # wiggly -> noise
    if ln.length < 10 or not inb(*c): continue
    mid = ln.interpolate(0.5, normalized=True)
    if roadU.contains(mid): continue           # road cuts are slopes, not walls
    cs = list(ln.coords)
    # wall top/bottom from ground either side
    hs = []
    for (x, y) in cs:
        j, i = cell(x, y); w = g[max(j-2, 0):j+3, max(i-2, 0):i+3]
        hs.append((round(float(w.min()), 2), round(float(w.max()), 2)))
    if max(h[1] - h[0] for h in hs) > 6: continue   # cliffs, not walls
    walls.append([[round(v, 1) for xy in cs for v in xy], [v for h in hs for v in h]])
print('retaining walls', len(walls), 'total length', round(sum(LineString(list(zip(w[0][::2], w[0][1::2]))).length for w in walls)))
C['props']['ponds'] = ponds
C['props']['wires'] = wires
C['props']['rwalls'] = walls
json.dump(C, open(camp, 'w'), separators=(',', ':'))
