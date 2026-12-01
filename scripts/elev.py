"""Build a regular height grid (metres above river level) from the sampled elevation paths."""
import json, math, sys
import numpy as np
from scipy.interpolate import griddata
from scipy.ndimage import gaussian_filter

LAT0, LON0 = 35.9535, -83.92955
KX = math.cos(math.radians(LAT0)) * 111320.0
KY = 110574.0
W, E = -83.942, -83.917
BASE = 246.5
STEP = 20.0

def m(lat, lon):
    return ((lon - LON0) * KX, (lat - LAT0) * KY)

def path_samples(verts, vals):
    pts = [m(*v) for v in verts]
    seg = [math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    tot = sum(seg)
    n = len(vals)
    out = []
    for k, v in enumerate(vals):
        d = tot * k / (n - 1)
        i = 0
        while i < len(seg) - 1 and d > seg[i]:
            d -= seg[i]; i += 1
        t = d / seg[i] if seg[i] else 0
        x = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t
        y = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t
        out.append((x, y, v))
    return out

urls = open('data/elev/urls2.txt').read().split()
pairs = open('data/elev/pairs.txt').read().strip().split('\n')
bad = {2, 11, 12, 13, 14}
S = []
for i, line in enumerate(pairs):
    if i in bad:
        continue
    vals = [float(v) for v in line.split(',')]
    q = urls[i].split('locations=')[1].split('&')[0].split('|')
    verts = [tuple(map(float, s.split(','))) for s in q]
    if i == 21:
        verts = verts[:2]
    assert len(vals) == 100, (i, len(vals))
    S += path_samples(verts, vals)
for line in open('data/elev/rows.txt'):
    lat, v = line.split('|')
    vals = [float(x) for x in v.split(',')]
    S += path_samples([(float(lat), W), (float(lat), E)], vals)
S = np.array(S)
print('samples', len(S), 'min', S[:, 2].min(), 'max', S[:, 2].max())

x0, y0 = m(35.9440, W); x1, y1 = m(35.9630, E)
nx, ny = int((x1 - x0) / STEP) + 1, int((y1 - y0) / STEP) + 1
gx, gy = np.meshgrid(x0 + np.arange(nx) * STEP, y0 + np.arange(ny) * STEP)
G = griddata(S[:, :2], S[:, 2], (gx, gy), method='linear')
Gn = griddata(S[:, :2], S[:, 2], (gx, gy), method='nearest')
G = np.where(np.isnan(G), Gn, G)
water = G < 247.0
G = gaussian_filter(G, 0.8)
G[water] = np.minimum(G[water], BASE)
H = np.clip(G - BASE, -1, 120)
H[water] = -1.0  # river bed sits under the water plane
out = {'x0': round(x0, 1), 'y0': round(y0, 1), 'step': STEP, 'nx': nx, 'ny': ny,
       'h': [int(round(v * 10)) for v in H.flatten()]}
json.dump(out, open(sys.argv[1], 'w'), separators=(',', ':'))
print('grid', nx, ny, 'h range', H.min(), H.max())

# hillshade preview for checking
from PIL import Image
dx = np.gradient(G, axis=1) / STEP; dy = np.gradient(G, axis=0) / STEP
shade = np.clip(0.6 + (-dx * 0.7 + dy * 0.7) * 1.5, 0, 1)
img = np.stack([shade * 200 + 30 * (H / H.max())] * 3, -1)
img[water] = [70, 120, 180]
Image.fromarray(np.flipud(img.astype(np.uint8))).resize((nx * 4, ny * 4), Image.NEAREST).save(sys.argv[2])
