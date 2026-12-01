"""Bin the USGS LiDAR tiles into 1 m rasters in the game's local metre grid.
Outputs (npz): dsm (highest non-noise return), dtm (mean ground return), cnt_ground, cnt_all, classes seen."""
import glob, math, sys
import numpy as np, laspy
from pyproj import Transformer

LAT0, LON0 = 35.9535, -83.92955
KX = math.cos(math.radians(LAT0)) * 111320.0
KY = 110574.0
BASE = 246.5
FT = 1200 / 3937  # US survey foot
X0, Y0, X1, Y1 = -1160, -1100, 1170, 1110  # local metres, a bit beyond the world bounds
RES = 1.0
NX, NY = int((X1 - X0) / RES), int((Y1 - Y0) / RES)

files = sorted(glob.glob('/mnt/user-data/uploads/*.laz'))
crs = laspy.open(files[0]).header.parse_crs()
hcrs = crs.sub_crs_list[0] if crs.is_compound else crs
tr = Transformer.from_crs(hcrs, 'EPSG:4326', always_xy=True)

dsm = np.full(NY * NX, -np.inf, np.float32)
dsb = np.full(NY * NX, -np.inf, np.float32)
dsv = np.full(NY * NX, -np.inf, np.float32)
dbr = np.full(NY * NX, -np.inf, np.float32)
dwt = np.zeros(NY * NX, np.int32)
gsum = np.zeros(NY * NX, np.float64)
gcnt = np.zeros(NY * NX, np.int32)
acnt = np.zeros(NY * NX, np.int32)
classes = {}
for f in files:
    with laspy.open(f) as r:
        for chunk in r.chunk_iterator(4_000_000):
            x = np.asarray(chunk.x); y = np.asarray(chunk.y); z = np.asarray(chunk.z) * FT - BASE
            c = np.asarray(chunk.classification)
            for k, v in zip(*np.unique(c, return_counts=True)):
                classes[int(k)] = classes.get(int(k), 0) + int(v)
            keep = (c != 7) & (c != 18)
            lon, lat = tr.transform(x[keep], y[keep])
            lx = (lon - LON0) * KX; ly = (lat - LAT0) * KY
            z = z[keep]; c = c[keep]
            i = ((lx - X0) / RES).astype(np.int64); j = ((ly - Y0) / RES).astype(np.int64)
            ok = (i >= 0) & (i < NX) & (j >= 0) & (j < NY)
            idx = j[ok] * NX + i[ok]; zz = z[ok].astype(np.float32); cc = c[ok]
            np.maximum.at(dsm, idx, zz)
            b6 = cc == 6
            np.maximum.at(dsb, idx[b6], zz[b6])
            br = cc == 17
            np.maximum.at(dbr, idx[br], zz[br])
            np.add.at(dwt, idx[cc == 9], 1)
            v1 = cc == 1
            np.maximum.at(dsv, idx[v1], zz[v1])
            np.add.at(acnt, idx, 1)
            g = cc == 2
            np.add.at(gsum, idx[g], zz[g]); np.add.at(gcnt, idx[g], 1)
    print('done', f.split('_')[-1], flush=True)
dtm = np.where(gcnt > 0, gsum / np.maximum(gcnt, 1), np.nan).astype(np.float32)
dsm[~np.isfinite(dsm)] = np.nan
dsb[~np.isfinite(dsb)] = np.nan
dsv[~np.isfinite(dsv)] = np.nan
dbr[~np.isfinite(dbr)] = np.nan
np.savez_compressed(sys.argv[1], dbr=dbr.reshape(NY, NX), dwt=dwt.reshape(NY, NX), dsb=dsb.reshape(NY, NX), dsv=dsv.reshape(NY, NX), dsm=dsm.reshape(NY, NX), dtm=dtm.reshape(NY, NX), gcnt=gcnt.reshape(NY, NX), acnt=acnt.reshape(NY, NX),
                    meta=np.array([X0, Y0, RES, NX, NY]))
print('classes', classes)
print('coverage', np.isfinite(dsm).mean(), 'ground cells', (gcnt > 0).mean())
