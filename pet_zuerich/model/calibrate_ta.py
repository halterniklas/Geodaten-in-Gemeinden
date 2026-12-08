#!/usr/bin/env python3
"""Calibrate a land-cover air-temperature correction on a reference Ta map (here FITNAH-3D ZH).
dTa = Ta_ref - Ta_station_lapse = c0 + c1*sealed_r + c2*tree_r + c3*water_r   (fractions within radius r)
Fit uses only pixels WEST of x_split; the east part is kept for independent validation.
Usage: calibrate_ta.py <run_dir> <ref_ta.tif> <boundary.gpkg> <bfs> <x_split> <radius_m> <out.json>"""
import json, sys
import numpy as np, rasterio, geopandas as gpd
from rasterio.windows import from_bounds
from rasterio.features import geometry_mask
from scipy.ndimage import uniform_filter
run, f_ta, f_b, bfs, xs, rad, out = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), float(sys.argv[5]), float(sys.argv[6]), sys.argv[7]
with rasterio.open(f_ta) as r:
    kt = r.read(1).astype(float); kt[kt == r.nodata] = np.nan; ktr, kb, ks = r.transform, r.bounds, kt.shape
def rd(n):
    with rasterio.open(f"{run}/{n}.tif") as r:
        w = from_bounds(*kb, r.transform).round_offsets().round_lengths(); a = r.read(1, window=w).astype(float)
        res = r.res[0]
        if r.nodata is not None: a[a == r.nodata] = np.nan
    return a, res
lc, res = rd("landcover"); ta, _ = rd("ta")
f = int(round(5 / res)); H, W = ks[0] * f, ks[1] * f; lc, ta = lc[:H, :W], ta[:H, :W]
b = lambda a: a.reshape(H // f, f, W // f, f).mean(axis=(1, 3))
s = int(2 * rad / res) + 1
F = {n: b(uniform_filter(m.astype(float), s)) for n, m in
     [("sealed", (lc == 1) | (lc == 9)), ("tree", lc == 4), ("water", lc == 3)]}
city = gpd.read_file(f_b, layer="tlm_hoheitsgebiet"); city = city[city.bfs_nummer == bfs].geometry
m = geometry_mask(city, ks, ktr, invert=True) & np.isfinite(kt)
X = np.broadcast_to(np.arange(ks[1]) * 5 + ktr.c, ks)
y = kt - b(ta)
A = lambda mm: np.column_stack([np.ones(mm.sum()), F["sealed"][mm], F["tree"][mm], F["water"][mm]])
west, east = m & (X < xs), m & (X >= xs)
c, *_ = np.linalg.lstsq(A(west), y[west], rcond=None)
pe = A(east) @ c + b(ta)[east]
val = dict(r=float(np.corrcoef(pe, kt[east])[0, 1]), rmse=float(np.sqrt(((pe - kt[east]) ** 2).mean())),
           bias=float((pe - kt[east]).mean()))
json.dump(dict(radius_m=rad, c0=c[0], sealed=c[1], tree=c[2], water=c[3], x_split=xs,
               fitted_on="west", validation_east=val), open(out, "w"), indent=1)
print(dict(c=np.round(c, 2).tolist(), validation_east=val))
