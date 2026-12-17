#!/usr/bin/env python3
"""Canton products of the national PET run, from the finished tile cores (run_canton.py):
  pet_14h_<name>_<res>m.tif   PET 14:00 [°C x 10, int16, nodata -32768], only settlement area + 100 m buffer
                              (mask_100m.tif) inside the canton; buildings have no value
  heatclass_<name>_<res>m.tif heat stress class (uint8): 1 none/slight < 23, 2 slight 23-29, 3 moderate 29-35,
                              4 strong 35-41, 5 extreme >= 41 °C PET (VDI 3787 / Matzarakis classes), 0 no data
  quality_<name>_10m.tif      band 1 flags (bit 1 alpine relief > 300 m within 1 km, bit 2 station far: nearest used
                              station > 20 km or > 300 m height difference, bit 4 input gap: surface model, NDVI or
                              LST missing in the cell); band 2 expected absolute error [K x 10] from the validation
                              (2.3 K Swiss Plateau, 3.0 K alpine or station-far, +0.5 K input gap)
  pet_14h_<name>_100m.tif     100 m overview (mean of >= 30 valid 10 m cells), °C x 10
All written as Cloud Optimized GeoTIFF; tags hold the frozen model config, code version, hot-day set and stations.
Usage: finalize_canton.py <kt> <dir> <smn dir> <name> [res ...]"""
import sys, json, glob, subprocess, hashlib
from pathlib import Path
import numpy as np, rasterio, geopandas as gpd
from rasterio.merge import merge
from rasterio.features import rasterize
from rasterio.warp import reproject, Resampling
from scipy.ndimage import maximum_filter, minimum_filter

KT, D, SMN, NAME = int(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
RES = [int(r) for r in sys.argv[5:]] or [10]
OUT = D / "products"; OUT.mkdir(exist_ok=True)
REPO = Path(__file__).resolve().parents[1]
g = gpd.read_file("/home/user/data/boundary/swissBOUNDARIES3D_1_5_LV95_LN02.gpkg", layer="tlm_kantonsgebiet")
kt_geom = g[g.kantonsnummer == KT].geometry.force_2d().union_all()
st = json.load(open(SMN / f"stations_{KT}.json"))
hd = open(SMN / "hot_days.csv", "rb").read()
commit = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
dirty = bool(subprocess.run(["git", "-C", str(REPO), "status", "--porcelain", "pet_national", "pet_zuerich/model/pet_model2.py"],
                            capture_output=True, text=True).stdout.strip())
TAGS = dict(model="E10 (pet_model2.py variant X)", model_cfg=open(D / "cfg_run.json").read().replace("\n", ""),
            code_version=commit + ("+uncommitted" if dirty else ""), scenario="typical hot summer day, 14:00 CEST",
            hot_days=f"{st['n_common_days']} common days 2020-2026 (hot_days.csv sha256 {hashlib.sha256(hd).hexdigest()[:16]})",
            stations=",".join(s["abbr"].upper() for s in st["stations"]),
            source="swisstopo swissSURFACE3D/swissALTI3D/swissTLM3D, BAFU/WSL habitat map + vegetation height, "
                   "Copernicus Sentinel-2, Landsat 8/9 LST, MeteoSwiss SwissMetNet")


def cog(path, arr, tr, dtype, nodata, tags, desc=None):
    arr = np.atleast_3d(arr) if arr.ndim == 3 else arr[None]
    tmp = Path(str(path) + ".tmp.tif")
    with rasterio.open(tmp, "w", driver="GTiff", width=arr.shape[2], height=arr.shape[1], count=arr.shape[0], dtype=dtype,
                       crs="EPSG:2056", transform=tr, nodata=nodata, compress="deflate", tiled=True) as o:
        o.write(arr.astype(dtype)); o.update_tags(**tags)
        for i, dd in enumerate(desc or [], 1):
            o.set_band_description(i, dd)
    from rasterio.shutil import copy as rcopy
    rcopy(str(tmp), str(path), driver="COG", compress="DEFLATE", predictor=2)
    tmp.unlink()


HALO = 300.0


def feather(r, guard=200.0, ramp=300.0):
    """mosaic of the whole tiles (5 km core + 1 km halo) with linear weights that rise from 0 at <guard> m inside the
    tile edge to 1 at <guard + ramp> m (halo 300 m: at the core edge both tiles weigh 1/3): neighbouring tiles are blended across their overlap, so steps from the
    per-tile scenario or from edge effects (sky view, shading) do not show as seams"""
    fs = sorted(glob.glob(str(D / f"tiles/*/full_{r}m.tif")))
    xs, ys = [], []
    for f in fs:
        with rasterio.open(f) as s_:
            b = s_.bounds; xs += [b.left, b.right]; ys += [b.bottom, b.top]
    x0, x1, y0, y1 = min(xs) + HALO, max(xs) - HALO, min(ys) + HALO, max(ys) - HALO
    H, W = int(round((y1 - y0) / r)), int(round((x1 - x0) / r))
    from rasterio.transform import from_origin as fo
    acc = np.zeros((5, H, W), np.float32); wsum = np.zeros((H, W), np.float32)
    for f in fs:
        with rasterio.open(f) as s_:
            a_ = s_.read().astype(np.float32); n = a_.shape[1]
            d = (np.minimum(np.arange(n), np.arange(n)[::-1]) + 0.5) * r
            w1 = np.clip((d - guard) / ramp, 0, 1); w = np.minimum(w1[:, None], w1[None, :])
            r0, c0 = int(round((y1 - s_.bounds.top) / r)), int(round((s_.bounds.left - x0) / r))
            rs, cs = max(r0, 0), max(c0, 0); re_, ce = min(r0 + n, H), min(c0 + n, W)
            sub = a_[:, rs - r0:re_ - r0, cs - c0:ce - c0]; ww = w[rs - r0:re_ - r0, cs - c0:ce - c0]
            ok = np.isfinite(sub[0]); ww = np.where(ok, ww, 0)
            acc[:, rs:re_, cs:ce] += np.nan_to_num(sub) * ww; wsum[rs:re_, cs:ce] += ww
    # in place (memory: GR mosaic ~150 M cells); same values as np.where(wsum > 0, acc / max(wsum, 1e-9), nan)
    empty = wsum <= 0; np.maximum(wsum, 1e-9, out=wsum); acc /= wsum; acc[:, empty] = np.nan; del wsum, empty
    out = acc
    # land-cover class: no averaging -> class of the tile with the largest weight is not tracked; take the rounded value
    out[4] = np.round(out[4])
    return out, fo(x0, y1, r, r)


summary = {}
for r in RES:
    a, tr = feather(r)
    pet, elev = a[0].copy(), a[3].copy()
    H, W = pet.shape
    with rasterio.open(D / "mask_100m.tif") as s:
        m = np.zeros((H, W), np.float32)
        reproject(s.read(1).astype(np.float32), m, src_transform=s.transform, src_crs=s.crs, dst_transform=tr,
                  dst_crs="EPSG:2056", resampling=Resampling.nearest)
    inkt = rasterize([(kt_geom, 1)], (H, W), transform=tr, fill=0, dtype="uint8").astype(bool)
    keep = (m > 0) & inkt
    pet = np.where(keep, pet, np.nan)
    np.save(D / f"bands_{r}m.npy", a); np.save(D / f"pet_full_{r}m.npy", a[0]); json.dump(list(tr)[:6], open(D / f"pet_full_{r}m_tr.json", "w"))   # for validation
    del a
    p16 = np.where(np.isfinite(pet), np.round(pet * 10), -32768).astype(np.int16)
    cog(OUT / f"pet_14h_{NAME}_{r}m.tif", p16, tr, "int16", -32768, dict(TAGS, units="degC x 10", resolution=f"{r} m"))
    cls = np.zeros((H, W), np.uint8)
    for i, (lo, hi) in enumerate([(-99, 23), (23, 29), (29, 35), (35, 41), (41, 99)], 1):
        cls[(pet >= lo) & (pet < hi)] = i
    cog(OUT / f"heatclass_{NAME}_{r}m.tif", cls, tr, "uint8", 0,
        dict(TAGS, classes="1 <23, 2 23-29, 3 29-35, 4 35-41, 5 >=41 degC PET"))
    summary[f"{r}m"] = dict(cells=int(np.isfinite(pet).sum()), area_km2=round(float(keep.sum()) * r * r / 1e6, 1),
                            pet_pct=np.nanpercentile(pet, [1, 25, 50, 75, 99]).round(1).tolist(),
                            class_share={i: round(float((cls == i).sum() / max((cls > 0).sum(), 1)), 3) for i in range(1, 6)})
    if r != 10:
        continue
    # quality layer (10 m)
    k = int(1000 / r) * 2 + 1
    e_ = np.where(np.isfinite(elev), elev, np.nan)
    relief = maximum_filter(np.nan_to_num(e_, nan=-1e4), k) - minimum_filter(np.nan_to_num(e_, nan=1e4), k)
    flags = np.zeros((H, W), np.uint8); flags[(relief > 300) & np.isfinite(e_)] |= 1
    xs = tr.c + (np.arange(W) + 0.5) * r; ys = tr.f - (np.arange(H) + 0.5) * r
    used = {s for f in glob.glob(str(D / "tiles/*/scenario.json")) for s in json.load(open(f))["stations"]}
    S = [s for s in st["stations"] if s["abbr"] in used]
    for r0_ in range(0, H, 1000):       # row blocks (memory), same float64 arithmetic as on the whole grid
        ysb = ys[r0_:r0_ + 1000]; dmin = np.full((len(ysb), W), np.inf); zst = np.zeros((len(ysb), W))
        for s in S:
            dd = np.hypot(xs[None, :] - s["x"], ysb[:, None] - s["y"]); b = dd < dmin; dmin[b] = dd[b]; zst[b] = s["alt"]
        flags[r0_:r0_ + 1000][(dmin > 20000) | (np.abs(e_[r0_:r0_ + 1000] - zst) > 300)] |= 2
    del dmin, zst
    cov = {}
    for f in glob.glob(str(D / "tiles/*/coverage_10m.npz")):
        tid = Path(f).parent.name; x0, y0 = (int(v) * 1000 for v in tid.split("_"))
        c = np.load(f); gap = (c["dsm"] < 1) | (c["ndvi"] < 1) | (c["lst"] < 1)
        r0, c0 = int((tr.f - (y0 + 5000)) / r), int((x0 - tr.c) / r)
        flags[r0:r0 + 500, c0:c0 + 500][gap] |= 4
    exp_err = np.where((flags & 3) > 0, 30, 23) + np.where(flags & 4, 5, 0)
    ok = np.isfinite(pet)
    q = np.stack([np.where(ok, flags, 255), np.where(ok, exp_err, 0)]).astype(np.uint8)
    cog(OUT / f"quality_{NAME}_10m.tif", q, tr, "uint8", None,
        dict(TAGS, band1="flags: 1 alpine relief >300 m in 1 km, 2 station >20 km or >300 m height difference, 4 input gap; 255 no data",
             band2="expected absolute error, K x 10"), desc=["flags", "expected_error_Kx10"])
    summary["quality_share"] = {"alpine": round(float(((flags & 1) > 0)[ok].mean()), 3),
                                "station_far": round(float(((flags & 2) > 0)[ok].mean()), 3),
                                "input_gap": round(float(((flags & 4) > 0)[ok].mean()), 3)}
    # 100 m overview
    h1, w1 = H // 10, W // 10
    b = pet[:h1 * 10, :w1 * 10].reshape(h1, 10, w1, 10)
    n = np.isfinite(b).sum(axis=(1, 3)); mean = np.nanmean(b, axis=(1, 3))
    o100 = np.where(n >= 30, np.round(mean * 10), -32768).astype(np.int16)
    from rasterio.transform import Affine
    cog(OUT / f"pet_14h_{NAME}_100m.tif", o100, Affine(100, 0, tr.c, 0, -100, tr.f), "int16", -32768,
        dict(TAGS, units="degC x 10", resolution="100 m (mean of >= 30 valid 10 m cells)"))
summary["tags"] = TAGS
json.dump(summary, open(OUT / f"summary_{NAME}.json", "w"), indent=1)
print(json.dumps({k: v for k, v in summary.items() if k != "tags"}, indent=1))
for f in sorted(OUT.glob("*.tif")):
    print(f.name, round(f.stat().st_size / 1e6, 2), "MB")
