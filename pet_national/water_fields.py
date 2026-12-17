#!/usr/bin/env python3
"""Distance to shore and half-width of every water body, from the whole swissTLM3D water outlines (land cover
OBJEKTART 5 standing water, 10 flowing water), on a 10 m grid covering the canton bbox + 20 km, so that lakes cut by a
5 km model tile keep their true size. Used by pet_model2.py (cfg water_tif) for the size-dependent water term:
  dsh = distance of a water cell to the shore [m], wh = maximum dsh of its connected water body (half-width) [m].
Usage: water_fields.py <canton number> <out prefix>   -> <prefix>_dsh.tif, <prefix>_wh.tif"""
import sys
import numpy as np, geopandas as gpd, rasterio
from rasterio.features import rasterize
from rasterio.transform import from_origin
from scipy.ndimage import distance_transform_edt, label, maximum

KT, out = int(sys.argv[1]), sys.argv[2]
g = gpd.read_file("/home/user/data/boundary/swissBOUNDARIES3D_1_5_LV95_LN02.gpkg", layer="tlm_kantonsgebiet")
x0, y0, x1, y1 = g[g.kantonsnummer == KT].total_bounds
x0, y0 = np.floor(x0 / 1000) * 1000 - 20000, np.floor(y0 / 1000) * 1000 - 20000
x1, y1 = np.ceil(x1 / 1000) * 1000 + 20000, np.ceil(y1 / 1000) * 1000 + 20000
R = 10.0; W, H = int((x1 - x0) / R), int((y1 - y0) / R); tr = from_origin(x0, y1, R, R)
bc = gpd.read_file("/home/user/data/pet2/src/tlm/swissTLM3D_2026_LV95_LN02.gdb", layer="TLM_BODENBEDECKUNG",
                   bbox=(x0, y0, x1, y1), columns=["OBJEKTART"])
wat = rasterize(((geom, 1) for geom in bc[bc.OBJEKTART.isin([5, 10])].geometry.force_2d()), (H, W), transform=tr,
                fill=0, dtype="uint8").astype(bool)
del bc


def edt_blocks(m, scale, B=4000, P=1000):
    """distance_transform_edt in B x B blocks with P cells overlap (memory: large cantons such as GR were killed
    when the whole grid was done at once). Exact: a value below P cells cannot come from outside the padded block,
    and no water body in Switzerland is wider than 2 x P x R = 20 km (checked)."""
    out = np.zeros(m.shape, np.float32); Hh, Ww = m.shape
    for r in range(0, Hh, B):
        for c in range(0, Ww, B):
            r0, c0, r1, c1 = max(r - P, 0), max(c - P, 0), min(r + B + P, Hh), min(c + B + P, Ww)
            sub = m[r0:r1, c0:c1]
            if not sub[r - r0:r - r0 + B, c - c0:c - c0 + B].any():
                continue
            d = distance_transform_edt(sub)[r - r0:r - r0 + B, c - c0:c - c0 + B]
            assert d.max() < P, ("water body wider than the block overlap", r, c, d.max())
            out[r:r + B, c:c + B] = d * scale     # same rounding as the former (edt * R).astype(float32)
    return out


dsh = edt_blocks(wat, R)
lab, n = label(wat)
wh = np.asarray(maximum(dsh, lab, index=np.arange(n + 1)), np.float32)[lab]
dsh[~wat] = np.nan; wh[~wat] = np.nan
for k, a in [("dsh", dsh), ("wh", wh)]:
    with rasterio.open(f"{out}_{k}.tif", "w", driver="GTiff", width=W, height=H, count=1, dtype="float32", crs="EPSG:2056",
                       transform=tr, nodata=np.nan, compress="deflate", predictor=3, tiled=True) as d:
        d.write(a, 1)
big = np.sort(np.asarray(maximum(dsh, lab, index=np.arange(1, n + 1))))[::-1][:5]
print(f"water {wat.mean():.3f}, bodies {n}, largest half-widths [m] {big.round(0)}")
