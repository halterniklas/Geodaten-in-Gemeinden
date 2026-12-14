#!/usr/bin/env python3
"""Settlement mask and tile list for one canton (national PET run).
Settlement = Arealstatistik hectares with AS_17 <= 5 (buildings, industry, special settlement areas, recreational
areas/green spaces, traffic areas). Connected clusters (8-neighbourhood) smaller than 3 ha are dropped (isolated farms),
then the mask is buffered by 100 m (one hectare ring) and clipped to the canton.
Tiles: 5 x 5 km on the national 5 km grid that contain mask cells; every tile is computed with a 1 km halo and cropped.
Output (in <out dir>): mask_100m.tif (1 = compute), tiles.json
Usage: mask_tiles.py <canton number> <out dir>"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd, rasterio
from rasterio.features import rasterize
from rasterio.transform import from_origin
from scipy.ndimage import label, binary_dilation

KT = int(sys.argv[1]); out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
g = gpd.read_file("/home/user/data/boundary/swissBOUNDARIES3D_1_5_LV95_LN02.gpkg", layer="tlm_kantonsgebiet")
kt = g[g.kantonsnummer == KT].geometry.force_2d().union_all()
x0, y0, x1, y1 = kt.bounds
x0, y0 = np.floor(x0 / 5000) * 5000 - 5000, np.floor(y0 / 5000) * 5000 - 5000
x1, y1 = np.ceil(x1 / 5000) * 5000 + 5000, np.ceil(y1 / 5000) * 5000 + 5000
W, H = int((x1 - x0) / 100), int((y1 - y0) / 100); tr = from_origin(x0, y1, 100, 100)
A = pd.read_csv("/home/user/data/areal/arealstatistik_2056.csv", sep=None, engine="python",
                usecols=["E_COORD", "N_COORD", "AS_17"])
A = A[(A.E_COORD >= x0) & (A.E_COORD < x1) & (A.N_COORD >= y0) & (A.N_COORD < y1)]
s = np.zeros((H, W), bool)
c = ((A.E_COORD - x0) // 100).astype(int).values; r = ((y1 - A.N_COORD) // 100 - 1).astype(int).values
ok = (A.AS_17 <= 5).values
s[r[ok], c[ok]] = True
lab, n = label(s, np.ones((3, 3)))
size = np.bincount(lab.ravel()); keep = size >= 3; keep[0] = False
s2 = keep[lab]
m = binary_dilation(s2, np.ones((3, 3)))
inkt = rasterize([(kt, 1)], (H, W), transform=tr, fill=0, all_touched=True, dtype="uint8").astype(bool)
m &= inkt
with rasterio.open(out / "mask_100m.tif", "w", driver="GTiff", width=W, height=H, count=1, dtype="uint8",
                   crs="EPSG:2056", transform=tr, compress="deflate") as d:
    d.write(m.astype(np.uint8), 1)
tiles = []
for ty in range(int(y0), int(y1), 5000):
    for tx in range(int(x0), int(x1), 5000):
        sub = m[int((y1 - ty - 5000) / 100):int((y1 - ty) / 100), int((tx - x0) / 100):int((tx + 5000 - x0) / 100)]
        if sub.any():
            tiles.append(dict(id=f"{tx // 1000}_{ty // 1000}", x0=tx, y0=ty, km2=round(sub.sum() / 100, 2)))
st = dict(canton=KT, settlement_km2=round(s.sum() / 100, 1), after_drop_km2=round(s2.sum() / 100, 1),
          dropped_clusters=int((~keep[1:]).sum()), mask_km2=round(m.sum() / 100, 1), canton_km2=round(kt.area / 1e6, 1),
          n_tiles=len(tiles), tiles=tiles)
json.dump(st, open(out / "tiles.json", "w"), indent=1)
print({k: v for k, v in st.items() if k != "tiles"})
