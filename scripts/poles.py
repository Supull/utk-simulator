"""Find light poles / masts in the LiDAR: tall, thin returns standing alone."""
import json, math, sys
import numpy as np
from scipy import ndimage
camp = sys.argv[1]
C = json.load(open(camp))
R = np.load('data/lidar/raster.npz')
X0, Y0, RES, NX, NY = R['meta']; NX = int(NX); NY = int(NY)
g = np.load('data/lidar/ground.npy')
v = np.nan_to_num(R['dsv'] - g, nan=0)          # unclassified returns (trees, poles, wires, cars)
b = np.isfinite(R['dsb'])
h = v.copy(); h[ndimage.binary_dilation(b, iterations=3)] = 0
h[g < 0.5] = 0
# a pole: a peak 4-30 m high whose 5x5 surroundings are mostly low, and nothing tall in a ring (not a tree)
peak = (h == ndimage.maximum_filter(h, 5)) & (h > 4) & (h < 30)
tall = (h > 2.5).astype(float)
near = ndimage.uniform_filter(tall, 5) * 25        # tall cells in 5x5
ring = ndimage.uniform_filter(tall, 9) * 81 - near  # tall cells in the 9x9 ring
cand = peak & (near <= 4) & (ring <= 6)
jj, ii = np.nonzero(cand)
out = []
for j, i in zip(jj, ii):
    x = X0 + (i + .5) * RES; y = Y0 + (j + .5) * RES
    out.append((round(float(x), 1), round(float(y), 1), round(float(h[j, i]), 1)))
# drop duplicates closer than 4 m
out.sort(key=lambda p: -p[2]); keep = []
for p in out:
    if all((p[0]-q[0])**2 + (p[1]-q[1])**2 > 16 for q in keep): keep.append(p)
bx0, by0, bx1, by1 = C['bounds']
keep = [p for p in keep if bx0 <= p[0] <= bx1 and by0 <= p[1] <= by1]
# drop poles inside Neyland bowl (stands get picked up)
ny_ = C['special']['neyland']['outer']
from shapely.geometry import Polygon, Point
npoly = Polygon(list(zip(ny_[::2], ny_[1::2]))).buffer(8)
keep = [p for p in keep if not npoly.contains(Point(p[0], p[1]))]
from shapely.geometry import LineString
from shapely.ops import unary_union
from shapely import prepared
rd = unary_union([LineString(list(zip(r[1][::2], r[1][1::2]))).buffer(C['rw'][r[0]] / 2 + 6) for r in C['roads'] if len(r[1]) >= 4])
lots = unary_union([Polygon(list(zip(a[1][::2], a[1][1::2]))).buffer(2) for a in C['areas'] if a[0] in (6, 7)])
fields = unary_union([Polygon(list(zip(a[1][::2], a[1][1::2]))).buffer(30) for a in C['areas'] if a[0] in (10, 11)] + [Polygon(list(zip(a[1][::2], a[1][1::2]))).buffer(3) for a in C['areas'] if a[0] == 6 and Polygon(list(zip(a[1][::2], a[1][1::2]))).area > 3000])
okL = prepared.prep(unary_union([rd, lots])); okM = prepared.prep(fields)
keep = [p for p in keep if (p[2] < 16 and okL.contains(Point(p[0], p[1]))) or (p[2] >= 16 and okM.contains(Point(p[0], p[1])))]
lamps = [p for p in keep if p[2] < 16]; masts = [p for p in keep if p[2] >= 16]
print('poles', len(lamps), 'masts', len(masts), 'heights', np.percentile([p[2] for p in keep], [10, 50, 90]))
C['props']['lpoles'] = [v for p in lamps for v in p]
C['props']['lmasts'] = [v for p in masts for v in p]
json.dump(C, open(camp, 'w'), separators=(',', ':'))
# overlay check on the aerial photo
from PIL import Image, ImageDraw
LAT0, LON0 = 35.9535, -83.92955; KX = math.cos(math.radians(LAT0)) * 111320; KY = 110574
im = Image.open('data/aerial/naip.jpg').convert('RGB'); W, H = im.size; d = ImageDraw.Draw(im)
for x, y, hh in keep:
    px = ((x / KX + LON0) + 83.942) / 0.025 * W; py = (35.96515567 - (y / KY + LAT0)) / (35.96515567 - 35.94184433) * H
    c = (255, 0, 255) if hh >= 16 else (0, 255, 255); d.ellipse([px-3, py-3, px+3, py+3], outline=c, width=2)
im.crop((900, 600, 1700, 1250)).save('shots/poles.png')
