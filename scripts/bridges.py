"""Measured bridge deck heights from LiDAR class-17 points; water spans for piers."""
import json, math, sys
import numpy as np
from scipy import ndimage
camp = sys.argv[1]
C = json.load(open(camp))
R = np.load('data/lidar/raster.npz')
X0, Y0, RES, NX, NY = R['meta']; NX = int(NX); NY = int(NY)
br = R['dbr']
gnd = np.load('data/lidar/ground.npy')
def dens(f, L=6):
    o = [f[0], f[1]]
    for i in range(2, len(f), 2):
        ax, ay, bx, by = f[i-2], f[i-1], f[i], f[i+1]
        n = max(1, int(math.ceil(math.hypot(bx-ax, by-ay) / L)))
        for k in range(1, n + 1): o += [ax + (bx-ax)*k/n, ay + (by-ay)*k/n]
    return o
n_ok = 0
for r in C['roads']:
    if not r[2]: continue
    f = dens(r[1]); hs = []; hit = 0
    for i in range(0, len(f), 2):
        ii = int((f[i] - X0) / RES); jj = int((f[i+1] - Y0) / RES)
        win = br[max(jj-2, 0):jj+3, max(ii-2, 0):ii+3]
        v = win[np.isfinite(win)]
        if v.size: hs.append(float(np.median(v))); hit += 1
        else: hs.append(None)
    if hit < max(2, 0.3 * len(hs)):
        continue
    # fill gaps by interpolation, ends from ground
    idx = [k for k, h in enumerate(hs) if h is not None]
    arr = np.interp(range(len(hs)), idx, [hs[k] for k in idx])
    arr = ndimage.median_filter(arr, 3)
    r[1] = [round(v, 1) for v in f]
    while len(r) < 4: r.append(0 if len(r) == 2 else None)
    if len(r) == 4: r.append(None)
    r[4] = [round(float(v), 2) for v in arr]
    n_ok += 1
print('bridges measured', n_ok, 'of', sum(1 for r in C['roads'] if r[2]))
json.dump(C, open(camp, 'w'), separators=(',', ':'))
