"""Classify the NAIP photo into ground materials (R grass, G dirt/mulch, B concrete, A asphalt) -> splat.png"""
import json, math
import numpy as np, cv2
from PIL import Image
from scipy import ndimage

C = json.load(open('build/campus.json'))
im = np.asarray(Image.open('data/aerial/naip.jpg').convert('RGB')).astype(np.float32) / 255
H, W, _ = im.shape
LAT0, LON0 = 35.9535, -83.92955
KX = math.cos(math.radians(LAT0)) * 111320; KY = 110574
lon0, lon1, lat0, lat1 = -83.942, -83.917, 35.94184433, 35.96515567
def px(x, y): return [((x / KX + LON0) - lon0) / (lon1 - lon0) * W, (lat1 - (y / KY + LAT0)) / (lat1 - lat0) * H]

r, g, b = im[..., 0], im[..., 1], im[..., 2]
mx = im.max(-1); mn = im.min(-1); L = (r + g + b) / 3
S = (mx - mn) / np.maximum(mx, 1e-3)
exg = 2 * g - r - b
veg = np.clip((exg - 0.02) / 0.08, 0, 1)
brown = np.clip(((r - b) - 0.06) / 0.08, 0, 1) * (1 - veg) * np.clip((S - 0.12) / 0.1, 0, 1)
grey = (1 - veg) * (1 - brown)
light = np.clip((L - 0.36) / 0.18, 0, 1)
w = np.stack([veg, brown, grey * light, grey * (1 - light)], -1)

# pixels that are neither clearly bright pavement nor dark asphalt (often shadows) lean to lawn
amb = (veg < 0.5) & (L < 0.42) & (S < 0.25)
w[amb] = w[amb] * 0.35 + np.array([0.75, 0.1, 0.1, 0.05]) * 0.65
# LiDAR: under tree canopy the photo only shows leaves; the ground there is lawn or mulch
R = np.load('data/lidar/raster.npz')
X0, Y0, RES, NX, NY = R['meta']; NX = int(NX); NY = int(NY)
gnd = np.load('data/lidar/ground.npy')
chm = np.nan_to_num(R['dsv'] - gnd, nan=0)
yy, xx = np.mgrid[0:H, 0:W]
lon = lon0 + (xx + .5) / W * (lon1 - lon0); lat = lat1 - (yy + .5) / H * (lat1 - lat0)
lx = (lon - LON0) * KX; ly = (lat - LAT0) * KY
li = np.clip(((lx - X0) / RES).astype(int), 0, NX - 1); lj = np.clip(((ly - Y0) / RES).astype(int), 0, NY - 1)
canopy = ndimage.maximum_filter(chm, 3)[lj, li] > 2.5
w[canopy] = w[canopy] * 0.25 + np.array([0.6, 0.15, 0, 0]) * 0.75

# map polygons: lawns, lots, plazas, fields
def fill(cls_ids, target, strength=1.0, keep_bright_paths=True):
    m = np.zeros((H, W), np.uint8)
    for a in C['areas']:
        if a[0] in cls_ids:
            f = a[1]
            cv2.fillPoly(m, [np.array([px(x, y) for x, y in zip(f[::2], f[1::2])], np.int32)], 1)
            for h in (a[2] if len(a) > 2 else []):
                cv2.fillPoly(m, [np.array([px(x, y) for x, y in zip(h[::2], h[1::2])], np.int32)], 0)
    m = m.astype(bool)
    keep = np.zeros_like(m)
    if keep_bright_paths:
        keep = m & (L > 0.62) & (S < 0.14) & ~canopy
    sel = m & ~keep
    w[sel] = w[sel] * (1 - strength) + np.array(target) * strength
fill([1, 2, 10], [1, 0, 0, 0], 0.85)
fill([3], [0.35, 0.65, 0, 0], 0.9, False)
fill([4], [0.55, 0.45, 0, 0], 0.9, False)
fill([8, 9], [0.1, 0.9, 0, 0], 0.9, False)
fill([6], [0, 0, 0.1, 0.9], 0.95, False)
fill([7], [0, 0, 1, 0], 0.9, False)
fill([11], [0, 0, 0, 1], 1.0, False)

# under buildings: concrete apron
m = np.zeros((H, W), np.uint8)
for bld in C['buildings']:
    f = bld['p']; cv2.fillPoly(m, [np.array([px(x, y) for x, y in zip(f[::2], f[1::2])], np.int32)], 1)
m = cv2.dilate(m, np.ones((5, 5), np.uint8)).astype(bool)
w[m] = [0, 0, 1, 0]

# mapped roads, paths and plazas are drawn as their own meshes; elsewhere away from them prefer lawn
road = np.zeros((H, W), np.uint8)
for rd in C['roads']:
    f = rd[1]; wd = max(2, int(C['rw'][rd[0]] / (0.025 * KX / W) + 6))
    cv2.polylines(road, [np.array([px(x, y) for x, y in zip(f[::2], f[1::2])], np.int32)], False, 1, wd)
far = ~road.astype(bool) & ~m
lean = cv2.dilate(m.astype(np.uint8), np.ones((19, 19), np.uint8)).astype(bool) & far
pav = far & (w[..., 2] > 0.5) & (~((L > 0.6) & (S < 0.12)) | lean)
plaza = np.zeros((H, W), np.uint8)
for a_ in C['areas']:
    if a_[0] in (6, 7, 11):
        f = a_[1]; cv2.fillPoly(plaza, [np.array([px(x, y) for x, y in zip(f[::2], f[1::2])], np.int32)], 1)
pav &= ~plaza.astype(bool)
w[pav] = w[pav] * 0.3 + np.array([0.8, 0.15, 0.05, 0]) * 0.7
w = cv2.GaussianBlur(w, (0, 0), 0.8)
w = w / np.maximum(w.sum(-1, keepdims=True), 1e-4)
pad = 80
out = np.zeros((H + 2 * pad, W + 2 * pad, 4), np.float32); out[..., 0] = 1
out[pad:pad + H, pad:pad + W] = w
yy2, xx2 = np.mgrid[0:H + 2 * pad, 0:W + 2 * pad]
Image.fromarray((out * 255).round().astype(np.uint8), 'RGBA').save('build/splat.png', optimize=True)
prev = (out[..., :3] * 255).astype(np.uint8)
Image.fromarray(prev[pad + 600:pad + 1500, pad + 900:pad + 1900]).save('shots/splat_prev.png')
import os; print('splat', os.path.getsize('build/splat.png'), 'means', w.reshape(-1, 4).mean(0).round(3))
