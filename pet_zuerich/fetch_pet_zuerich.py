#!/usr/bin/env python3
"""Fetch PET 14:00 (and 2 m air temperature 14:00), status quo, for the City of Zurich
from the Canton of Zurich climate model 2024 (FITNAH-3D, 5 m) via WCS and clip it to the
municipal boundary (swissBOUNDARIES3D, BFS no. 261). Native 5 m grid, no resampling."""
import sys, urllib.request
from pathlib import Path
import geopandas as gpd, numpy as np, rasterio
from rasterio.mask import mask

WCS = "https://wms.zh.ch/AwelLHKlimaanalyse2024ZHWCS"
COVERAGES = {"waermebelastung-tag-status-quo": "pet_14h_zuerich_5m.tif",
             "lufttemperatur-tag-status-quo": "airtemp_14h_zuerich_5m.tif"}
boundary_gpkg = Path(sys.argv[1] if len(sys.argv) > 1 else "data/boundary/swissBOUNDARIES3D_1_5_LV95_LN02.gpkg")
work, out = Path("data/pet"), Path("output")
work.mkdir(parents=True, exist_ok=True); out.mkdir(exist_ok=True)

g = gpd.read_file(boundary_gpkg, layer="tlm_hoheitsgebiet")
z = g[g["bfs_nummer"] == 261]
z = gpd.GeoDataFrame(z[["name", "bfs_nummer"]], geometry=z.geometry.force_2d(), crs=g.crs)
xmin, ymin, xmax, ymax = z.total_bounds + np.array([-200, -200, 200, 200])
# snap the request to the native 5 m pixel edges (x.5 m in LV95), otherwise the WCS resamples
EDGE_X, EDGE_Y, RES = 2668147.5, 1284442.5, 5.0
xmin = EDGE_X + np.floor((xmin - EDGE_X) / RES) * RES; xmax = EDGE_X + np.ceil((xmax - EDGE_X) / RES) * RES
ymin = EDGE_Y + np.floor((ymin - EDGE_Y) / RES) * RES; ymax = EDGE_Y + np.ceil((ymax - EDGE_Y) / RES) * RES

for cov, name in COVERAGES.items():
    raw = work / f"{cov}_raw.tif"
    url = (f"{WCS}?SERVICE=WCS&VERSION=2.0.1&REQUEST=GetCoverage&FORMAT=image/tiff&COVERAGEID={cov}"
           f"&SUBSET=x({xmin:.1f},{xmax:.1f})&SUBSET=y({ymin:.1f},{ymax:.1f})")
    urllib.request.urlretrieve(url, raw)
    with rasterio.open(raw) as r:
        a, tr = mask(r, z.geometry, crop=True, nodata=-32768, filled=True)
        prof = r.profile | dict(driver="GTiff", height=a.shape[1], width=a.shape[2], transform=tr,
                                nodata=-32768, compress="deflate", predictor=2, tiled=True,
                                blockxsize=256, blockysize=256)
    with rasterio.open(out / name, "w", **prof) as d:
        d.write(a)
        d.set_band_description(1, ("PET" if "waerme" in cov else "Air temperature 2 m")
                               + " 14:00 [degC], status quo, FITNAH-3D Klimamodell ZH 2024")
        d.update_tags(source=f"Kanton Zuerich, AWEL, Klimamodell 2024 Analysekarten, WCS coverage {cov}")
    print("wrote", out / name)
