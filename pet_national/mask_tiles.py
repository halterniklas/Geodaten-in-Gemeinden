#!/usr/bin/env python3
"""Computation mask and tile list for one canton (national PET run, mask "V1a").

Settlement = Arealstatistik hectares with AS_17 <= 5 (buildings, industry, special settlement areas, recreation and
green spaces, traffic). Connected clusters (8-neighbourhood) are measured on the canton bbox + 10 km.
- scattered settlement is dropped: clusters < 5 ha where settlement covers < 10 % within ~500 m (single farms, hamlets)
- buffer by size, all land cover (open fields, forest, water) included:
    every kept settlement 200 m, clusters >= 20 ha 300 m, clusters >= 100 ha (towns) 500 m
- clipped to the canton.
Tiles: 5 x 5 km on the national 5 km grid that contain mask cells. Per tile the 1 km blocks within 300 m of the mask
are listed ("need"): only those are prepared in detail (habitat map, surface model); the rest of the tile is
computed from the terrain model only and never shown.
Output (in <out dir>): mask_100m.tif (1 = product area), tiles.json
Usage: mask_tiles.py <canton number> <out dir>"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd, rasterio
from rasterio.features import rasterize
from rasterio.transform import from_origin
from scipy.ndimage import label, uniform_filter, distance_transform_edt

KT = int(sys.argv[1]); out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
MARGIN = 300.0
g = gpd.read_file("/home/user/data/boundary/swissBOUNDARIES3D_1_5_LV95_LN02.gpkg", layer="tlm_kantonsgebiet")
kt = g[g.kantonsnummer == KT].geometry.force_2d().union_all()
x0, y0, x1, y1 = kt.bounds
x0, y0 = np.floor(x0 / 5000) * 5000 - 10000, np.floor(y0 / 5000) * 5000 - 10000
x1, y1 = np.ceil(x1 / 5000) * 5000 + 10000, np.ceil(y1 / 5000) * 5000 + 10000
W, H = int((x1 - x0) / 100), int((y1 - y0) / 100); tr = from_origin(x0, y1, 100, 100)
A = pd.read_csv("/home/user/data/areal/arealstatistik_2056.csv", sep=";", usecols=["E_COORD", "N_COORD", "AS_17"])
A = A[(A.E_COORD >= x0) & (A.E_COORD < x1) & (A.N_COORD >= y0) & (A.N_COORD < y1) & (A.AS_17 <= 5)]
S = np.zeros((H, W), bool)
S[((y1 - A.N_COORD) // 100 - 1).astype(int).values, ((A.E_COORD - x0) // 100).astype(int).values] = True
lab, n = label(S, np.ones((3, 3))); sz = np.bincount(lab.ravel()); sz[0] = 0; size = sz[lab]
dens = uniform_filter(S.astype(np.float32), 11)
core = S & ((size >= 5) | (dens >= 0.10))
dist = lambda m: distance_transform_edt(~m) * 100 if m.any() else np.full(m.shape, np.inf)
m = (dist(core) <= 200) | (dist(S & (size >= 20)) <= 300) | (dist(S & (size >= 100)) <= 500)
inkt = rasterize([(kt, 1)], (H, W), transform=tr, fill=0, all_touched=False, dtype="uint8").astype(bool)
m &= inkt
with rasterio.open(out / "mask_100m.tif", "w", driver="GTiff", width=W, height=H, count=1, dtype="uint8",
                   crs="EPSG:2056", transform=tr, compress="deflate") as d:
    d.write(m.astype(np.uint8), 1)
near = dist(m) <= MARGIN
tiles = []
for ty in range(int(y0), int(y1), 5000):
    for tx in range(int(x0), int(x1), 5000):
        r0, c0 = int((y1 - ty - 5000) / 100), int((tx - x0) / 100)
        if not m[r0:r0 + 50, c0:c0 + 50].any():
            continue
        need = []        # 1 km blocks (incl. the halo ring around the tile) within 300 m of the mask
        for ny in range(ty - 1000, ty + 6000, 1000):
            for nx in range(tx - 1000, tx + 6000, 1000):
                rr, cc = int((y1 - ny - 1000) / 100), int((nx - x0) / 100)
                if 0 <= rr and 0 <= cc and near[rr:rr + 10, cc:cc + 10].any():
                    need.append([nx, ny])
        tiles.append(dict(id=f"{tx // 1000}_{ty // 1000}", x0=tx, y0=ty, km2=round(m[r0:r0 + 50, c0:c0 + 50].sum() / 100, 2),
                          need=need))
st = dict(canton=KT, mask="V1a", settlement_in_canton_km2=round((S & inkt).sum() / 100, 1),
          kept_in_canton_km2=round((core & inkt).sum() / 100, 1), mask_km2=round(m.sum() / 100, 1),
          canton_km2=round(kt.area / 1e6, 1), n_tiles=len(tiles), need_blocks=sum(len(t["need"]) for t in tiles), tiles=tiles)
json.dump(st, open(out / "tiles.json", "w"), indent=1)
print({k: v for k, v in st.items() if k != "tiles"})
