#!/usr/bin/env python3
"""Decode a cantonal PET map (geodienste.ch) for all 5 km tiles of a canton and mosaic it, for validate_canton.py.
Per tile inside the canton: pet_pilot/fetch_pet_geodienste.py -> <ref dir>/t_<x0>_<y0>/; then mosaics
<ref dir>/<abbr>_{mid,lo,hi}_<res>m.tif ("mid" written last: its presence marks the reference as ready).
Resumable: decoded tiles are skipped.
Usage: fetch_ref_canton.py <abbr, e.g. zg> <canton number> <tiles.json> <native res m> <ref dir>"""
import sys, json, glob, os, subprocess
from pathlib import Path
import numpy as np, rasterio, geopandas as gpd
from rasterio.merge import merge
from shapely.geometry import box

A, KT, TJ, N, OUT = sys.argv[1], int(sys.argv[2]), sys.argv[3], int(sys.argv[4]), Path(sys.argv[5])
REPO = Path(__file__).resolve().parents[1]
OUT.mkdir(parents=True, exist_ok=True)
g = gpd.read_file("/home/user/data/boundary/swissBOUNDARIES3D_1_5_LV95_LN02.gpkg", layer="tlm_kantonsgebiet")
kt = g[g.kantonsnummer == KT].geometry.force_2d().union_all()
for t in json.load(open(TJ))["tiles"]:
    if not box(t["x0"], t["y0"], t["x0"] + 5000, t["y0"] + 5000).intersects(kt):
        continue
    o = OUT / f"t_{t['x0']}_{t['y0']}"
    if (o / f"{A}_mid_{N}m.tif").exists():
        continue
    r = subprocess.run([sys.executable, str(REPO / "pet_pilot/fetch_pet_geodienste.py"), A, str(t["x0"]), str(t["y0"]),
                        str(t["x0"] + 5000), str(t["y0"] + 5000), str(N), str(o), A], capture_output=True, text=True)
    print(t["x0"], t["y0"], "ok" if r.returncode == 0 else "FAILED " + r.stderr[-300:], flush=True)
for k in ("hi", "lo", "mid"):
    fs = sorted(glob.glob(str(OUT / f"t_*/{A}_{k}_{N}m.tif")))
    arr, tr = merge(fs, nodata=np.nan)
    tmp = OUT / f".{A}_{k}_{N}m.tif"
    with rasterio.open(tmp, "w", driver="GTiff", width=arr.shape[2], height=arr.shape[1], count=1, dtype="float32",
                       crs="EPSG:2056", transform=tr, nodata=np.nan, compress="deflate", predictor=3, tiled=True) as o_:
        o_.write(arr[0], 1)
    os.replace(tmp, OUT / f"{A}_{k}_{N}m.tif")
print("reference mosaic done", len(fs), "tiles")
