#!/usr/bin/env python3
"""Median summer NDVI (10 m) from Sentinel-2 L2A (Planetary Computer), saved in EPSG:2056.
Usage: sentinel2_ndvi.py xmin ymin xmax ymax(LV95) start/end out.tif [max_cloud] [n_scenes]"""
import sys, numpy as np, planetary_computer as pc, pystac_client, rasterio
from rasterio.warp import transform_bounds, reproject, Resampling
from rasterio.windows import from_bounds
from rasterio.transform import from_origin
xmin, ymin, xmax, ymax = map(float, sys.argv[1:5]); period, out = sys.argv[5], sys.argv[6]
maxcc = float(sys.argv[7]) if len(sys.argv) > 7 else 5; nmax = int(sys.argv[8]) if len(sys.argv) > 8 else 5
ll = transform_bounds("EPSG:2056", "EPSG:4326", xmin, ymin, xmax, ymax)
cat = pystac_client.Client.open("https://planetarycomputer.microsoft.com/api/stac/v1", modifier=pc.sign_inplace)
items = sorted(cat.search(collections=["sentinel-2-l2a"], bbox=ll, datetime=period,
                          query={"eo:cloud_cover": {"lt": maxcc}}).items(),
               key=lambda i: i.properties["eo:cloud_cover"])[:nmax]
W, H = int((xmax - xmin) / 10), int((ymax - ymin) / 10)
dst_tr = from_origin(xmin, ymax, 10, 10)
stack = []
for it in items:
    with rasterio.open(it.assets["B04"].href) as r4:
        b = transform_bounds("EPSG:2056", r4.crs, xmin, ymin, xmax, ymax)
        win = from_bounds(*b, r4.transform).round_offsets().round_lengths()
        red = r4.read(1, window=win, boundless=True).astype("float32"); tr, crs = r4.window_transform(win), r4.crs
    with rasterio.open(it.assets["B08"].href) as r8:
        nir = r8.read(1, window=win, boundless=True).astype("float32")
    with rasterio.open(it.assets["SCL"].href) as rs:
        w20 = from_bounds(*b, rs.transform).round_offsets().round_lengths()
        scl = rs.read(1, window=w20, boundless=True, out_shape=red.shape)
    # processing baseline >= 04.00 (since 2022-01-25): BOA_ADD_OFFSET = -1000
    off = 1000.0 if it.properties.get("s2:processing_baseline", "04.00") >= "04.00" else 0.0
    ok = np.isin(scl, [4, 5, 6, 7, 11]) & (red > 0)
    red, nir = np.clip(red - off, 0, None), np.clip(nir - off, 0, None)
    ndvi = np.where(ok, (nir - red) / np.maximum(nir + red, 1), np.nan).astype("float32")
    dst = np.full((H, W), np.nan, "float32")
    reproject(ndvi, dst, src_transform=tr, src_crs=crs, dst_transform=dst_tr, dst_crs="EPSG:2056",
              resampling=Resampling.bilinear, src_nodata=np.nan, dst_nodata=np.nan)
    stack.append(dst); print(it.id, it.properties["eo:cloud_cover"], float(np.isfinite(dst).mean()))
med = np.nanmedian(np.stack(stack), axis=0)
with rasterio.open(out, "w", driver="GTiff", height=H, width=W, count=1, dtype="float32", crs="EPSG:2056",
                   transform=dst_tr, nodata=np.nan, compress="deflate") as d:
    d.write(med, 1); d.update_tags(scenes=",".join(i.id for i in items))
