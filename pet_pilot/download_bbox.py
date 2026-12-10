#!/usr/bin/env python3
"""Download swissSURFACE3D raster (DSM 0.5 m), swissALTI3D (DTM 0.5 m) and SWISSIMAGE 2 m tiles for a LV95 bbox
(latest year per 1 km tile), via the data.geo.admin.ch STAC API.
Usage: download_bbox.py <xmin> <ymin> <xmax> <ymax> <out dir>"""
import json, sys, urllib.request, concurrent.futures as cf
from pathlib import Path
import geopandas as gpd
from shapely.geometry import box

B = "https://data.geo.admin.ch/api/stac/v1"
xmin, ymin, xmax, ymax = map(float, sys.argv[1:5]); out = Path(sys.argv[5])
area = box(xmin, ymin, xmax, ymax)
ll = gpd.GeoSeries([area], crs=2056).to_crs(4326).total_bounds


def items(coll):
    res, u = [], f"{B}/collections/{coll}/items?bbox={','.join(map(str, ll))}&limit=100"
    while u:
        d = json.load(urllib.request.urlopen(u)); res += d["features"]
        u = next((l["href"] for l in d["links"] if l["rel"] == "next"), None)
    return res


def latest_tiles(coll, suffix):
    best = {}
    for f in items(coll):
        parts = f["id"].split("_"); year, tile = parts[-2], parts[-1]
        e, n = (int(v) * 1000 for v in tile.split("-"))
        if not box(e, n, e + 1000, n + 1000).intersects(area):
            continue
        href = next((a["href"] for k, a in f["assets"].items() if k.endswith(suffix)), None)
        if href and (tile not in best or year > best[tile][0]):
            best[tile] = (year, href)
    return best


def fetch(href, dst):
    if dst.exists() and dst.stat().st_size > 0:
        return
    tmp = dst.with_suffix(".part"); urllib.request.urlretrieve(href, tmp); tmp.rename(dst)


jobs = []
for coll, suffix, sub in [("ch.swisstopo.swisssurface3d-raster", "_0.5_2056_5728.tif", "dsm"),
                          ("ch.swisstopo.swissalti3d", "_0.5_2056_5728.tif", "dtm"),
                          ("ch.swisstopo.swissimage-dop10", "_2_2056.tif", "rgb")]:
    (out / sub).mkdir(parents=True, exist_ok=True)
    tiles = latest_tiles(coll, suffix)
    print(coll, len(tiles), "tiles, years", sorted({y for y, _ in tiles.values()}), flush=True)
    jobs += [(h, out / sub / f"{t}.tif") for t, (y, h) in tiles.items()]
with cf.ThreadPoolExecutor(8) as ex:
    list(ex.map(lambda j: fetch(*j), jobs))
print("tiles done")
