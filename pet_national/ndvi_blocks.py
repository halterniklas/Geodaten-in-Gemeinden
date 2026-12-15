#!/usr/bin/env python3
"""Summer NDVI (Sentinel-2 L2A, median of clear scenes 15.6.-31.8.2025, 10 m) for all tiles of a canton, computed in
20 km blocks so that large cantons spanning several Sentinel-2 granules are covered: per block the clearest scenes of
EACH granule (s2:mgrs_tile) are used, not only the clearest scenes overall. Same processing as
pet_zuerich/model/sentinel2_ndvi.py (SCL clear classes 4,5,6,7,11, BOA offset for baseline >= 04.00).
Usage: ndvi_blocks.py <dir with tiles.json> [per_granule]      -> <dir>/ndvi_s2_2025.tif"""
import sys, json, math
from pathlib import Path
from collections import defaultdict
import numpy as np, rasterio, planetary_computer as pc, pystac_client
from rasterio.warp import transform_bounds, reproject, Resampling
from rasterio.windows import from_bounds
from rasterio.transform import from_origin

D = Path(sys.argv[1]); PER = int(sys.argv[2]) if len(sys.argv) > 2 else 4
T = json.load(open(D / "tiles.json"))["tiles"]
B = 20000
x0 = math.floor((min(t["x0"] for t in T) - 1000) / B) * B; y0 = math.floor((min(t["y0"] for t in T) - 1000) / B) * B
x1 = math.ceil((max(t["x0"] for t in T) + 6000) / B) * B; y1 = math.ceil((max(t["y0"] for t in T) + 6000) / B) * B
W, H = int((x1 - x0) / 10), int((y1 - y0) / 10)
out = np.full((H, W), np.nan, np.float32)
cat = pystac_client.Client.open("https://planetarycomputer.microsoft.com/api/stac/v1", modifier=pc.sign_inplace)
blocks = sorted({(math.floor((t["x0"] + dx) / B) * B, math.floor((t["y0"] + dy) / B) * B)
                 for t in T for dx in (-1000, 6000) for dy in (-1000, 6000)})
log = {}
for bx, by in blocks:
    ll = transform_bounds("EPSG:2056", "EPSG:4326", bx, by, bx + B, by + B)
    its = list(cat.search(collections=["sentinel-2-l2a"], bbox=ll, datetime="2025-06-15/2025-08-31",
                          query={"eo:cloud_cover": {"lt": 10}}).items())
    by_g = defaultdict(list)
    for it in its:
        by_g[it.properties.get("s2:mgrs_tile", "?")].append(it)
    sel = [i for g in by_g.values() for i in sorted(g, key=lambda i: i.properties["eo:cloud_cover"])[:PER]]
    w, h = B // 10, B // 10; dst_tr = from_origin(bx, by + B, 10, 10); stack = []
    for it in sel:
        try:
            with rasterio.open(it.assets["B04"].href) as r4:
                b = transform_bounds("EPSG:2056", r4.crs, bx, by, bx + B, by + B)
                win = from_bounds(*b, r4.transform).round_offsets().round_lengths()
                red = r4.read(1, window=win, boundless=True).astype("float32"); tr, crs = r4.window_transform(win), r4.crs
            with rasterio.open(it.assets["B08"].href) as r8:
                nir = r8.read(1, window=win, boundless=True).astype("float32")
            with rasterio.open(it.assets["SCL"].href) as rs:
                w20 = from_bounds(*b, rs.transform).round_offsets().round_lengths()
                scl = rs.read(1, window=w20, boundless=True, out_shape=red.shape)
        except Exception as e:
            print("skip", it.id, e, flush=True); continue
        off = 1000.0 if it.properties.get("s2:processing_baseline", "04.00") >= "04.00" else 0.0
        ok = np.isin(scl, [4, 5, 6, 7, 11]) & (red > 0)
        red, nir = np.clip(red - off, 0, None), np.clip(nir - off, 0, None)
        nd = np.where(ok, (nir - red) / np.maximum(nir + red, 1), np.nan).astype("float32")
        dst = np.full((h, w), np.nan, "float32")
        reproject(nd, dst, src_transform=tr, src_crs=crs, dst_transform=dst_tr, dst_crs="EPSG:2056",
                  resampling=Resampling.bilinear, src_nodata=np.nan, dst_nodata=np.nan)
        stack.append(dst)
    if stack:
        med = np.nanmedian(np.stack(stack), axis=0)
        r0, c0 = int((y1 - by - B) / 10), int((bx - x0) / 10)
        out[r0:r0 + h, c0:c0 + w] = med
        log[f"{bx}_{by}"] = dict(scenes=len(stack), granules=len(by_g), valid=round(float(np.isfinite(med).mean()), 3))
    else:
        log[f"{bx}_{by}"] = dict(scenes=0)
    print(bx, by, log[f"{bx}_{by}"], flush=True)
with rasterio.open(D / "ndvi_s2_2025.tif", "w", driver="GTiff", height=H, width=W, count=1, dtype="float32", crs="EPSG:2056",
                   transform=from_origin(x0, y1, 10, 10), nodata=np.nan, compress="deflate", tiled=True) as d:
    d.write(out, 1); d.update_tags(blocks=json.dumps(log))
json.dump(log, open(D / "ndvi_blocks.json", "w"), indent=1)
print("ndvi done", round(float(np.isfinite(out).mean()), 3))
