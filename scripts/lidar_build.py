"""Fold USGS LiDAR (2016) into campus.json: 5 m terrain, measured roofs per building, real trees."""
import json, math, sys
import numpy as np
from scipy import ndimage
from scipy.spatial import Delaunay
from shapely.geometry import Polygon, Point
from shapely import prepared

camp = sys.argv[1]
C = json.load(open(camp))
R = np.load('data/lidar/raster.npz')
X0, Y0, RES, NX, NY = R['meta']; NX = int(NX); NY = int(NY)
dsm, dsb, dsv, gcnt = R['dsm'], R['dsb'], R['dsv'], R['gcnt']
dtm = R['dtm']

# ---- ground model: fill holes (under buildings, water) by normalized convolution
def fill(a, sig=4, it=4):
    m = np.isfinite(a)
    out = np.where(m, a, 0).astype(np.float64)
    w = m.astype(np.float64)
    res = np.where(m, a, np.nan)
    for s in [sig * (2 ** k) for k in range(it)]:
        num = ndimage.gaussian_filter(out, s); den = ndimage.gaussian_filter(w, s)
        est = num / np.maximum(den, 1e-6)
        hole = ~np.isfinite(res) & (den > 0.02)
        res[hole] = est[hole]
    hole = ~np.isfinite(res)
    if hole.any():
        idx = ndimage.distance_transform_edt(hole, return_distances=False, return_indices=True)
        res = res[tuple(idx)]
    return res

g = fill(dtm)
g = ndimage.median_filter(g, 3)

# water: old 20 m terrain said river (h<0) and LiDAR has no ground there
T = C['terrain']
oh = np.array(T['h'], float).reshape(T['ny'], T['nx']) / 10
yy, xx = np.mgrid[0:NY, 0:NX]
lx = X0 + (xx + .5) * RES; ly = Y0 + (yy + .5) * RES
gi = np.clip((lx - T['x0']) / T['step'], 0, T['nx'] - 1.001); gj = np.clip((ly - T['y0']) / T['step'], 0, T['ny'] - 1.001)
old = ndimage.map_coordinates(oh, [gj, gi], order=1)
nog = ndimage.uniform_filter((gcnt > 0).astype(float), 9) < 0.08
water = (old < 0.5) & nog
water = ndimage.binary_opening(water, iterations=2)
water = ndimage.binary_closing(water, iterations=3)
g_land = g.copy()
g[water] = -1.0
print('water cells', water.mean())

# ---- 5 m terrain grid for the game
ST = 5
gs = ndimage.uniform_filter(g, ST)
ys = np.arange(ST // 2, NY, ST); xs = np.arange(ST // 2, NX, ST)
tg = gs[np.ix_(ys, xs)]
wm = ndimage.uniform_filter(water.astype(float), ST)[np.ix_(ys, xs)] > 0.5
tg[wm] = -1.0
C['terrain'] = {'x0': float(X0 + (ST // 2 + .5) * RES), 'y0': float(Y0 + (ST // 2 + .5) * RES), 'step': ST, 'nx': int(len(xs)), 'ny': int(len(ys)),
                'h': [int(round(v * 10)) for v in np.clip(tg, -1, 150).flatten()]}
print('terrain', len(xs), len(ys), tg.min(), tg.max())

# ---- buildings
bmask_all = np.zeros((NY, NX), bool)
def cells_in(poly, erode=0.0):
    p = poly.buffer(-erode) if erode else poly
    if p.is_empty:
        p = poly
    x0, y0, x1, y1 = p.bounds
    i0 = max(0, int((x0 - X0) / RES)); i1 = min(NX - 1, int((x1 - X0) / RES) + 1)
    j0 = max(0, int((y0 - Y0) / RES)); j1 = min(NY - 1, int((y1 - Y0) / RES) + 1)
    pp = prepared.prep(p)
    out = [(j, i) for j in range(j0, j1 + 1) for i in range(i0, i1 + 1) if pp.contains(Point(X0 + (i + .5) * RES, Y0 + (j + .5) * RES))]
    return out

dsb_f = np.where(np.isfinite(dsb), dsb, np.nan)
stats = {'lidar_mesh': 0, 'lidar_flat': 0, 'kept': 0}
nbytes = 0
for b in C['buildings']:
    f = b['p']; pts = list(zip(f[::2], f[1::2]))
    poly = Polygon(pts, [list(zip(h[::2], h[1::2])) for h in b.get('holes', [])]) if len(pts) >= 3 else None
    if poly is None:
        continue
    if not poly.is_valid:
        poly = poly.buffer(0)
        if poly.geom_type != 'Polygon':
            stats['kept'] += 1; continue
    cl = cells_in(poly, 0.6)
    if not cl:
        stats['kept'] += 1; continue
    J = np.array([c[0] for c in cl]); I = np.array([c[1] for c in cl])
    for jj, ii in cl:
        bmask_all[jj, ii] = True
    vals = dsb_f[J, I]
    frac = np.isfinite(vals).mean()
    base = np.nanmin(g_land[J, I])
    if frac < 0.35 or np.nanmedian(vals) - base < 2.2:
        stats['kept'] += 1
        continue
    v = vals[np.isfinite(vals)]
    p5, p50, p95 = np.percentile(v, [5, 50, 95])
    # local smoothing of the roof heights inside the footprint
    sub_j0, sub_j1, sub_i0, sub_i1 = J.min(), J.max() + 1, I.min(), I.max() + 1
    patch = dsb_f[sub_j0:sub_j1, sub_i0:sub_i1].copy()
    inside = np.zeros_like(patch, bool); inside[J - sub_j0, I - sub_i0] = True
    patch[~inside] = np.nan
    pf = fill(patch, 1, 3) if np.isnan(patch).any() else patch
    pf = ndimage.median_filter(pf, 3)
    def hat(x, y):
        i = int((x - X0) / RES) - sub_i0; j = int((y - Y0) / RES) - sub_j0
        i = min(max(i, 0), pf.shape[1] - 1); j = min(max(j, 0), pf.shape[0] - 1)
        return float(pf[j, i])
    if b.get('roof'):  # pitched roof already modelled from OSM: just use the measured eave height
        b['lh'] = round(float(np.percentile(v, 15)), 1); stats['lidar_flat'] += 1; continue
    # roof levels: peaks of the height histogram that cover enough area
    hist_lo, hist_hi = p5 - 1, p95 + 1
    bins = np.arange(hist_lo, hist_hi + 0.5, 0.5)
    hv = pf[inside]
    hist, edges = np.histogram(hv, bins)
    hs_ = ndimage.gaussian_filter1d(hist.astype(float), 1.2)
    minc = max(30, 0.05 * inside.sum())
    peaks = [k for k in range(len(hs_)) if hs_[k] >= hs_[max(k - 1, 0)] and hs_[k] >= hs_[min(k + 1, len(hs_) - 1)] and hs_[k] > 0]
    levels = []
    for k in sorted(peaks, key=lambda k: -hs_[k]):
        c = (edges[k] + edges[k + 1]) / 2
        mass = ((hv > c - 1.0) & (hv < c + 1.0)).sum()
        if mass >= minc and all(abs(c - L) > 2.2 for L in levels):
            levels.append(c)
    levels = sorted(levels)
    if not levels:
        levels = [float(p50)]
    # the lowest level covers the whole footprint; each higher level is the area at least halfway up to it
    parts = [[round(float(levels[0]), 1), None]]
    for k in range(1, len(levels)):
        thr = (levels[k - 1] + levels[k]) / 2
        m = np.zeros_like(inside)
        m[inside] = hv >= thr
        m = ndimage.binary_opening(m, iterations=2)
        m = ndimage.binary_closing(m, iterations=1)
        lab, nl = ndimage.label(m)
        for q in range(1, nl + 1):
            mm = lab == q
            if mm.sum() < max(25, 0.02 * inside.sum()):
                continue
            # vectorise the cell mask
            jj2, ii2 = np.nonzero(mm)
            from shapely.geometry import box
            from shapely.ops import unary_union
            cellsq = [box(X0 + (sub_i0 + i) * RES, Y0 + (sub_j0 + j) * RES, X0 + (sub_i0 + i + 1) * RES, Y0 + (sub_j0 + j + 1) * RES) for j, i in zip(jj2, ii2)]
            shp = unary_union(cellsq).buffer(1.4, join_style=2).buffer(-1.4, join_style=2).buffer(-0.8, join_style=2).buffer(0.8, join_style=2).simplify(1.7).intersection(poly)
            geoms = getattr(shp, 'geoms', [shp])
            for gg in geoms:
                if gg.geom_type != 'Polygon' or gg.area < 20:
                    continue
                ring = [round(v, 1) for xy in list(gg.exterior.coords)[:-1] for v in xy]
                if len(ring) >= 6:
                    parts.append([round(float(levels[k]), 1), ring, round(float(levels[k - 1]), 1)])
    b['lv'] = parts
    b['lh'] = round(float(max(p[0] for p in parts)), 1)
    stats['lidar_mesh'] += 1
    nbytes += sum(len(p[1] or []) for p in parts) * 6
print(stats, 'mesh bytes ~', nbytes)

# ---- trees: local maxima of the vegetation canopy, away from buildings
chm = np.where(np.isfinite(dsv), dsv, np.nan) - g_land
chm = np.nan_to_num(chm, nan=0)
chm[ndimage.binary_dilation(bmask_all, iterations=2)] = 0
chm[water] = 0
ny_ = C['special'].get('neyland')
if ny_:
    npoly = Polygon(list(zip(ny_['outer'][::2], ny_['outer'][1::2]))).buffer(10)
    for jj_, ii_ in cells_in(npoly):
        chm[jj_, ii_] = 0
raw_chm = chm.copy()
chm = ndimage.gaussian_filter(chm, 1.0)
mx = ndimage.maximum_filter(chm, size=7)
peaks = (chm == mx) & (chm > 4.5) & (chm < 45)
jj, ii = np.nonzero(peaks)
hgt = chm[jj, ii]
# crown radius: distance to where canopy drops below 55% of the peak (sampled in 8 directions)
trees = []
dirs = [(math.cos(a), math.sin(a)) for a in np.linspace(0, 2 * math.pi, 8, endpoint=False)]
for j, i, h in zip(jj, ii, hgt):
    win = raw_chm[max(j - 2, 0):j + 3, max(i - 2, 0):i + 3]
    if (win > 0.5 * h).mean() < 0.6:  # thin things (poles, wires) are not trees
        continue
    rs = []
    for dx, dy in dirs:
        r = 1
        while r < 10:
            a, b2 = int(j + dy * r), int(i + dx * r)
            if not (0 <= a < NY and 0 <= b2 < NX) or chm[a, b2] < 0.55 * h:
                break
            r += 1
        rs.append(r)
    rad = float(np.clip(np.median(rs), 1.5, 9))
    x = X0 + (i + .5) * RES; y = Y0 + (j + .5) * RES
    trees += [round(x, 1), round(y, 1), round(float(h), 1), round(rad, 1)]
bx0, by0, bx1, by1 = C['bounds']
tt = [trees[k:k + 4] for k in range(0, len(trees), 4) if bx0 <= trees[k] <= bx1 and by0 <= trees[k + 1] <= by1]
C['ltrees'] = [v for t in tt for v in t]
C['trees'] = []
C['props']['trees'] = []
print('trees', len(tt))
C['lidar'] = '2016 USGS 3DEP (TN_Eastern_TN_LiDAR_2016_B16)'
json.dump(C, open(camp, 'w'), separators=(',', ':'))
import os
print('campus.json', os.path.getsize(camp))
np.save('data/lidar/ground.npy', g.astype(np.float32))
