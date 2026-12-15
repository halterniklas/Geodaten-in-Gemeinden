#!/usr/bin/env python3
"""Add the BAFU/WSL 'Lebensraumkarte - Gehoelze' layers to the 2.5 m base stack.

Source: Habitat Map of Switzerland v1.2 (WSL/BAFU), canton ZH file geodatabase from
data.geo.admin.ch (collection ch.bafu.lebensraumkarte-schweiz), layers
  HabitatMap_v1_2_..._ZH                 forest polygons, TypoCH 6.x
  einzelbaum_gebuesche_2026_v1_1_..._ZH  single tree crowns (TypoCH STR6000) and bushes/hedges (5.3),
                                         with crown MAX_HGHT / MEAN_HGHT
The geoportal layer 'Lebensraumkarte - Gehoelze' (ch.bafu.lebensraumkarte-schweiz_gehoelze) shows these.
Polygons are rasterised at 0.5 m and aggregated to the 2.5 m base grid as cover fractions; crown heights
(MAX_HGHT) are kept as per-cell maximum.
Usage: prep_lrk.py <HabitatMap.gdb[,more.gdb]> <base.npz> <out base_lrk.npz> [need.npy]
"""
import sys, time
import numpy as np
import pyogrio
from rasterio.features import rasterize
from rasterio.transform import Affine

gdb, base, out = sys.argv[1:4]
NEED = np.load(sys.argv[4]) if len(sys.argv) > 4 else None    # optional 2.5 m mask: only 1 km blocks touching it
z = dict(np.load(base)); T = z["transform"]; H, W = z["dsm"].shape
x0, y0 = T[2], T[5]; X1, Y0 = x0 + W * 2.5, y0 - H * 2.5
bb = (x0, Y0, X1, y0)
import pandas as pd, geopandas as gpd
hms, ebs = [], []
for gd in gdb.split(","):      # several cantons (comma-separated), e.g. a national tile with a halo across borders
    lay = [l for l, _ in pyogrio.list_layers(gd)]
    hms.append(pyogrio.read_dataframe(gd, layer=[l for l in lay if l.startswith("HabitatMap")][0], bbox=bb, columns=["TypoCH"]))
    ebs.append(pyogrio.read_dataframe(gd, layer=[l for l in lay if l.startswith("einzelbaum")][0], bbox=bb,
                                      columns=["TypoCH", "MAX_HGHT", "MEAN_HGHT", "CROWN_AREA"]))
hm = gpd.GeoDataFrame(pd.concat(hms, ignore_index=True)); eb = gpd.GeoDataFrame(pd.concat(ebs, ignore_index=True))
forest = hm[hm.TypoCH.str.startswith("6")].geometry
trees, bushes = eb[eb.TypoCH == "STR6000"], eb[eb.TypoCH == "5.3"]
print(time.strftime("%X"), f"forest polys {len(forest)}, tree crowns {len(trees)}, bushes {len(bushes)}", flush=True)
sidx = {k: g.sindex for k, g in [("forest", forest), ("trees", trees.geometry), ("bushes", bushes.geometry)]}

F = 5                     # 0.5 m sub-pixels per 2.5 m cell
TILE = 400                # 2.5 m cells per tile (1 km)
cov = {k: np.zeros((H, W), np.float32) for k in ("lrk_forest", "lrk_tree", "lrk_bush")}
hmax = {k: np.zeros((H, W), np.float32) for k in ("lrk_tree_h", "lrk_bush_h")}
for r0 in range(0, H, TILE):
    for c0 in range(0, W, TILE):
        h, w = min(TILE, H - r0), min(TILE, W - c0)
        if NEED is not None and not NEED[r0:r0 + h, c0:c0 + w].any():
            continue
        tx, ty = x0 + c0 * 2.5, y0 - r0 * 2.5
        tbox = (tx, ty - h * 2.5, tx + w * 2.5, ty)
        tr = Affine(0.5, 0, tx, 0, -0.5, ty); shp = (h * F, w * F)
        for key, geoms, vals, hkey in [("lrk_forest", forest, None, None),
                                       ("lrk_tree", trees.geometry, trees.MAX_HGHT.values, "lrk_tree_h"),
                                       ("lrk_bush", bushes.geometry, bushes.MAX_HGHT.values, "lrk_bush_h")]:
            name = {"lrk_forest": "forest", "lrk_tree": "trees", "lrk_bush": "bushes"}[key]
            ii = sidx[name].query(__import__("shapely").box(*tbox))
            if ii.size == 0:
                continue
            g = geoms.iloc[ii]
            m = rasterize(((geom, 1) for geom in g), out_shape=shp, transform=tr, fill=0, dtype="uint8")
            cov[key][r0:r0 + h, c0:c0 + w] = m.reshape(h, F, w, F).mean(axis=(1, 3))
            if hkey:
                order = np.argsort(vals[ii])          # draw tallest last -> per-pixel max height
                hh = rasterize(((g.iloc[j], float(vals[ii][j])) for j in order), out_shape=shp, transform=tr,
                               fill=0, dtype="float32")
                hmax[hkey][r0:r0 + h, c0:c0 + w] = hh.reshape(h, F, w, F).max(axis=(1, 3))
    print(time.strftime("%X"), f"row {r0}/{H}", flush=True)
z.update(cov); z.update(hmax)
(np.savez if NEED is not None else np.savez_compressed)(out, **z)   # national run: uncompressed, deleted after the tile
c = z["city"].astype(bool)
print({k: round(float(v[c].mean()) * 100, 2) for k, v in cov.items()})
