#!/usr/bin/env python3
"""Build the 2.5 m base stack for pet_model2.py (grid of run1, nested in the canton 5 m grid).
Layers: dsm, dtm, building, water, rail, ndvi (S2), vhm (LFI lidar), lst (Landsat JJA), elev,
and the reference layers of the canton (PET, Ta, land use) for evaluation only."""
import json, os, sys
os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
if os.environ.get("HTTPS_PROXY"):
    os.environ.setdefault("GDAL_HTTP_PROXY", os.environ["HTTPS_PROXY"].replace("http://", ""))
import numpy as np, rasterio, geopandas as gpd
from rasterio.features import rasterize
from rasterio.transform import Affine
from rasterio.warp import reproject, Resampling
from rasterio.windows import from_bounds

base = sys.argv[1]; out = sys.argv[2]
meta = json.load(open(f"{base}/run1/run_meta.json"))
tr = Affine(*meta["grid"]["transform"]); W, H = meta["grid"]["width"], meta["grid"]["height"]
W, H = (W // 40) * 40, (H // 40) * 40                     # multiples of 100 m
bounds = (tr.c, tr.f - H * 2.5, tr.c + W * 2.5, tr.f)
z = np.load(f"{base}/run1/cache_dsm_dtm.npz"); dsm, dtm = z["dsm"][:H, :W], z["dtm"][:H, :W]
L = dict(dsm=dsm, dtm=dtm)

tlm = f"{base}/src/tlm/swissTLM3D_2026_LV95_LN02.gdb"
bld = gpd.read_file(tlm, layer="TLM_GEBAEUDE_FOOTPRINT", bbox=bounds)
bc = gpd.read_file(tlm, layer="TLM_BODENBEDECKUNG", bbox=bounds)
rail = gpd.read_file(tlm, layer="TLM_EISENBAHN", bbox=bounds)
print("rail objektart", rail.OBJEKTART.value_counts().to_dict(), "kunstbaute", rail.get("KUNSTBAUTE", None) is not None)
ras = lambda geoms: rasterize(((g, 1) for g in geoms), (H, W), transform=tr, fill=0, dtype="uint8")
L["building"] = ras(bld.geometry)
L["water"] = ras(bc[bc.OBJEKTART.isin([5, 10])].geometry)
# tracks at ground level only (no tunnels / bridges); ~4.5 m per track incl. ballast shoulder
r = rail
if "KUNSTBAUTE" in r:
    r = r[r.KUNSTBAUTE.isin([100]) | r.KUNSTBAUTE.isna()]          # 100 = keine Kunstbaute
L["rail"] = ras(r.geometry.buffer(2.25))

def warp(src_path, resampling, band=1, src_nodata=None):
    dst = np.full((H, W), np.nan, np.float32)
    with rasterio.open(src_path) as s:
        reproject(rasterio.band(s, band), dst, dst_transform=tr, dst_crs="EPSG:2056", resampling=resampling,
                  src_nodata=src_nodata if src_nodata is not None else s.nodata, dst_nodata=np.nan)
    return dst
L["ndvi"] = warp(f"{base}/ndvi_s2_2025.tif", Resampling.bilinear)
L["lst"] = warp("/home/user/data/output/lst_jja_mean_30m.tif", Resampling.bilinear, src_nodata=-9999)

# LFI vegetation height model (lidar, 0.5 m) -> mean height and cover fraction (>=3 m) per 2.5 m cell
VHM = ("https://data.geo.admin.ch/ch.bafu.landesforstinventar-vegetationshoehenmodell_lidar/"
       "landesforstinventar-vegetationshoehenmodell_lidar_2025/landesforstinventar-vegetationshoehenmodell_lidar_2025_2056.tif")
vh = np.zeros((H, W), np.float32); vc = np.zeros((H, W), np.float32)
with rasterio.open(VHM) as s:
    step = 400                                               # 2.5 m cells per chunk (1 km)
    for r0 in range(0, H, step):
        for c0 in range(0, W, step):
            h_, w_ = min(step, H - r0), min(step, W - c0)
            x0, y1 = tr * (c0, r0)
            win = from_bounds(x0, y1 - h_ * 2.5, x0 + w_ * 2.5, y1, s.transform).round_offsets().round_lengths()
            a = s.read(1, window=win, boundless=True, fill_value=-9999)
            a = np.where((a < -1000) | ~np.isfinite(a), 0, a).astype(np.float32)   # -9999 = no data -> no vegetation
            b = a[: h_ * 5, : w_ * 5].reshape(h_, 5, w_, 5)
            vh[r0:r0 + h_, c0:c0 + w_] = b.max(axis=(1, 3))
            vc[r0:r0 + h_, c0:c0 + w_] = (b >= 3).mean(axis=(1, 3))
        print("vhm rows", r0, flush=True)
L["vhm_max"], L["vhm_cover"] = vh, vc

# canton reference (evaluation only): 5 m -> 2.5 m nearest (exact nesting)
K = "https://wms.zh.ch/AwelLHKlimaanalyse2024ZHWCS?SERVICE=WCS&VERSION=2.0.1&REQUEST=GetCoverage&FORMAT=image/tiff"
import urllib.request
for cov, name in [("waermebelastung-tag-status-quo", "ref_pet"), ("lufttemperatur-tag-status-quo", "ref_ta"),
                  ("landnutzung", "ref_lu"), ("gebaeude", "ref_bld")]:
    f = f"{out}_{name}.tif"
    if not os.path.exists(f):
        urllib.request.urlretrieve(f"{K}&COVERAGEID={cov}&SUBSET=x({bounds[0]},{bounds[2]})&SUBSET=y({bounds[1]},{bounds[3]})", f)
    a = np.full((H, W), np.nan, np.float32)
    with rasterio.open(f) as s:
        src = s.read(1).astype(np.float32)
        if name in ("ref_pet", "ref_ta"):
            src[src == -32768] = np.nan
        reproject(src, a, src_transform=s.transform, src_crs="EPSG:2056", dst_transform=tr, dst_crs="EPSG:2056",
                  resampling=Resampling.nearest, src_nodata=np.nan, dst_nodata=np.nan)
    L[name] = a
city = gpd.read_file("/home/user/data/boundary/swissBOUNDARIES3D_1_5_LV95_LN02.gpkg", layer="tlm_hoheitsgebiet")
L["city"] = ras(city[city.bfs_nummer == 261].geometry.force_2d())
np.savez(out + ".npz", transform=np.array(list(tr)[:6]), **L)
print({k: (v.dtype.name, float(np.nanmean(v))) for k, v in L.items()})
