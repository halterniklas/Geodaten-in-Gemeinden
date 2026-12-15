#!/usr/bin/env python3
"""2.5 m base stack for pet_model2.py for any area (generalised prep_layers.py), here Münchenstein (BFS 2769).

The 2.5 m grid is nested in the reference's native grid (canton BL: 10 m, pixel edges x = 5 mod 10, y = 0 mod 10).
Layers: dsm, dtm (swissSURFACE3D / swissALTI3D 0.5 m, cell mean), building, water, rail (swissTLM3D),
ndvi (Sentinel-2 median JJA 2025), lst (Landsat 8/9 JJA mean 2022-26, national 30 m mosaic of the UHI project),
vhm_max / vhm_cover (WSL/LFI vegetation height model, lidar), city (municipality mask) and the reference
PET of the canton (class midpoint, lower and upper class bound), nearest-neighbour onto 2.5 m (exact nesting).
Generalised for the pilot: the reference files are <ref dir>/<prefix>_{mid,lo,hi}_10m.tif; ref dir "none" = no reference
(model-only area, e.g. Chur).
Usage: prep_area2.py <data dir> <bfs> <xmin> <ymin> <xmax> <ymax> <ref dir|none> <ref prefix> <out base (without .npz)>
"""
import glob, os, sys
os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
if os.environ.get("HTTPS_PROXY"):
    os.environ.setdefault("GDAL_HTTP_PROXY", os.environ["HTTPS_PROXY"].replace("http://", ""))
from pathlib import Path
import numpy as np, rasterio, geopandas as gpd
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.warp import reproject, Resampling
from rasterio.windows import from_bounds
sys.path.insert(0, "/home/user/Geodaten-in-Gemeinden/pet_zuerich/model")
from pet_model import mosaic

D = Path(sys.argv[1]); bfs = int(sys.argv[2]); xmin, ymin, xmax, ymax = map(float, sys.argv[3:7])
REF, PREFIX, out = sys.argv[7], sys.argv[8], sys.argv[9]
W, H = int((xmax - xmin) / 2.5), int((ymax - ymin) / 2.5)
tr = from_origin(xmin, ymax, 2.5, 2.5); bounds = (xmin, ymin, xmax, ymax)
L = {}
L["dsm"] = mosaic(sorted(glob.glob(str(D / "dsm/*.tif"))), tr, H, W, Resampling.average, -9999)[0]
L["dtm"] = mosaic(sorted(glob.glob(str(D / "dtm/*.tif"))), tr, H, W, Resampling.average, -9999)[0]
print("dsm/dtm", np.isfinite(L["dsm"]).mean(), flush=True)

tlm = "/home/user/data/pet2/src/tlm/swissTLM3D_2026_LV95_LN02.gdb"
bld = gpd.read_file(tlm, layer="TLM_GEBAEUDE_FOOTPRINT", bbox=bounds)
bc = gpd.read_file(tlm, layer="TLM_BODENBEDECKUNG", bbox=bounds)
rail = gpd.read_file(tlm, layer="TLM_EISENBAHN", bbox=bounds)
ras = lambda geoms: rasterize(((g, 1) for g in geoms), (H, W), transform=tr, fill=0, dtype="uint8")
L["building"] = ras(bld.geometry)
L["water"] = ras(bc[bc.OBJEKTART.isin([5, 10])].geometry)
r = rail[rail.KUNSTBAUTE.isin([100]) | rail.KUNSTBAUTE.isna()] if "KUNSTBAUTE" in rail else rail
L["rail"] = ras(r.geometry.buffer(2.25))


def warp(src_path, resampling, src_nodata=None):
    dst = np.full((H, W), np.nan, np.float32)
    with rasterio.open(src_path) as s:
        reproject(rasterio.band(s, 1), dst, dst_transform=tr, dst_crs="EPSG:2056", resampling=resampling,
                  src_nodata=src_nodata if src_nodata is not None else s.nodata, dst_nodata=np.nan)
    return dst


L["ndvi"] = warp(D / "ndvi_s2_2025.tif", Resampling.bilinear)
L["lst"] = warp("/home/user/data/output/lst_jja_mean_30m.tif", Resampling.bilinear, src_nodata=-9999)

# the LFI vegetation height model is published per lidar flight year; use, per pixel, the newest year with data
VHM = ("https://data.geo.admin.ch/ch.bafu.landesforstinventar-vegetationshoehenmodell_lidar/"
       "landesforstinventar-vegetationshoehenmodell_lidar_{y}/landesforstinventar-vegetationshoehenmodell_lidar_{y}_2056.tif")
vh = np.zeros((H, W), np.float32); vc = np.zeros((H, W), np.float32); have = np.zeros((H, W), bool); vyear = {}
for y in range(2025, 2016, -1):
    if have.all():
        break
    with rasterio.open(VHM.format(y=y)) as s:
        win = from_bounds(xmin, ymin, xmax, ymax, s.transform).round_offsets().round_lengths()
        # cheap probe on the overviews: skip a flight year without any data in this area (most years for one area)
        pr = s.read(1, window=win, boundless=True, fill_value=-9999, out_shape=(max(1, H // 20), max(1, W // 20)))
        if not ((pr > -1000) & np.isfinite(pr)).any():
            continue
        a = s.read(1, window=win, boundless=True, fill_value=-9999)[: H * 5, : W * 5]
    ok = (a > -1000) & np.isfinite(a)
    b = np.where(ok, a, 0).reshape(H, 5, W, 5); okc = ok.reshape(H, 5, W, 5).mean(axis=(1, 3)) > 0.5
    new = okc & ~have
    if new.any():
        vh[new] = b.max(axis=(1, 3))[new]; vc[new] = (b >= 3).mean(axis=(1, 3))[new]; have |= new
        vyear[y] = round(float(new.mean()), 3)
print("vhm years (share of cells)", vyear, flush=True)
L["vhm_max"], L["vhm_cover"] = vh, vc
print("vhm done", flush=True)

for f, name in [(f"{PREFIX}_mid_10m.tif", "ref_pet"), (f"{PREFIX}_lo_10m.tif", "ref_lo"), (f"{PREFIX}_hi_10m.tif", "ref_hi")]:
    a = np.full((H, W), np.nan, np.float32)
    if REF == "none":
        L[name] = a; continue
    with rasterio.open(Path(REF) / f) as s:
        src = s.read(1).astype(np.float32); src[src == -9999] = np.nan
        reproject(src, a, src_transform=s.transform, src_crs="EPSG:2056", dst_transform=tr, dst_crs="EPSG:2056",
                  resampling=Resampling.nearest, src_nodata=np.nan, dst_nodata=np.nan)
    L[name] = a
g = gpd.read_file("/home/user/data/boundary/swissBOUNDARIES3D_1_5_LV95_LN02.gpkg", layer="tlm_hoheitsgebiet")
L["city"] = ras(g[g.bfs_nummer == bfs].geometry.force_2d()) if bfs else np.zeros((H, W), np.uint8)   # bfs 0: no city mask
np.savez(out + ".npz", transform=np.array(list(tr)[:6]), **L)
print({k: (v.dtype.name, round(float(np.nanmean(v)), 3)) for k, v in L.items()})
