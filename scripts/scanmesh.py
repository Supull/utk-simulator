"""Height grids from the LiDAR for structures too complex for boxes (Neyland, Thompson-Boling)."""
import json, sys
import numpy as np
from scipy import ndimage
from shapely.geometry import Polygon, Point
from shapely import prepared

camp = sys.argv[1]
C = json.load(open(camp))
R = np.load('data/lidar/raster.npz')
X0, Y0, RES, NX, NY = R['meta']; NX = int(NX); NY = int(NY)
dsm = R['dsm']
gnd = np.load('data/lidar/ground.npy')

def grid_for(poly, step=1.0, smooth=3):
    x0, y0, x1, y1 = poly.bounds
    x0 -= 2; y0 -= 2; x1 += 2; y1 += 2
    i0 = int((x0 - X0) / RES); i1 = int((x1 - X0) / RES) + 1
    j0 = int((y0 - Y0) / RES); j1 = int((y1 - Y0) / RES) + 1
    sub = dsm[j0:j1, i0:i1].copy()
    m = np.isfinite(sub)
    if (~m).any():
        idx = ndimage.distance_transform_edt(~m, return_distances=False, return_indices=True)
        sub = sub[tuple(idx)]
    sub = ndimage.median_filter(sub, smooth)
    pp = prepared.prep(poly.buffer(0.7))
    h, w = sub.shape
    inside = np.array([[pp.contains(Point(X0 + (i0 + i + .5) * RES, Y0 + (j0 + j + .5) * RES)) for i in range(w)] for j in range(h)])
    base = float(np.nanmin(gnd[j0:j1, i0:i1][inside])) if inside.any() else 0
    k = int(step)
    vals = np.where(inside, np.round((np.maximum(sub, base) - base) * 10).astype(int), -1)[::k, ::k]
    hh, ww = vals.shape
    return {'x0': round(float(X0 + (i0 + .5) * RES), 2), 'y0': round(float(Y0 + (j0 + .5) * RES), 2), 'res': RES * k, 'w': int(ww), 'h': int(hh),
            'z': [int(v) for v in vals.flatten()], 'base': round(base, 2)}  # z in dm above base, -1 = outside

scan = []
ny = C['special']['neyland']
npoly = Polygon(list(zip(ny['outer'][::2], ny['outer'][1::2])))
g = grid_for(npoly)
g['n'] = 'Neyland Stadium'; g['outline'] = ny['outer']
# measured field level
fx, fy = ny['field'][:2]
fi = int((fx - X0) / RES); fj = int((fy - Y0) / RES)
g['field'] = round(float(np.nanmedian(dsm[fj - 15:fj + 15, fi - 30:fi + 30])), 2)
scan.append(g)
print('neyland', g['w'], g['h'], 'field', g['field'], 'base', g['base'])

for b in C['buildings']:
    if b.get('n') in ('Thompson-Boling Arena', 'Thompson-Boling Assembly Center and Arena'):
        p = Polygon(list(zip(b['p'][::2], b['p'][1::2])))
        if not p.is_valid: p = p.buffer(0)
        gg = grid_for(p, 2 if p.area > 20000 else 1); gg['n'] = b['n']; gg['outline'] = b['p']
        b['scan'] = True
        scan.append(gg); print(b['n'], gg['w'], gg['h'])
C['scan'] = scan
json.dump(C, open(camp, 'w'), separators=(',', ':'))
import os; print('campus.json', os.path.getsize(camp))
