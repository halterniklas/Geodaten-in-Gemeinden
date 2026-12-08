#!/usr/bin/env python3
"""
Surface Urban Heat Island (SUHI) map for Switzerland from Landsat 8/9 TIRS.

Algorithm
---------
1. Load Landsat C2 L2 ST_B10 (STAC asset ``lwir11``) and QA_PIXEL (``qa_pixel``),
   mask fill / dilated cloud / cirrus / cloud / cloud shadow / snow / water,
   convert DN -> degC with  DN * 0.00341802 + 149.0 - 273.15.
   Overlapping scenes of the same date (same path, adjacent rows) are averaged,
   so each pixel contributes at most one observation per day.
2. Aggregate to the JJA (June-August) mean over all years 2022-2026.
3. Load ARE "Siedlung" (map.geo.admin.ch, ch.are.siedlung) and resample it to
   the LST grid (area fraction of settlement per 30 m cell, urban if >= 0.5).
   Outside Switzerland (reference buffer) ARE has no data; there the ESA CCI
   land cover class 190 (urban areas) is used instead.
4. Separate urban and rural pixels.
5. Local rural mean LST with a circular moving-window kernel.
6. UHI = LST_urban - local_rural_mean (urban pixels inside Switzerland only).

Output grid: EPSG:32632 (UTM 32N), 30 m, aligned with the native Landsat
Collection 2 pixel grid, so UTM-32 scenes are copied without resampling.
Scenes delivered in UTM 31N (western Switzerland) are reprojected bilinearly
to the same 30 m grid (no change in resolution).

Data: Microsoft Planetary Computer STAC (collection ``landsat-c2-l2``,
``esa-cci-lc``) and data.geo.admin.ch (ARE Siedlung, swissBOUNDARIES3D).
"""
import argparse
import collections
import concurrent.futures as cf
import json
import logging
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
os.environ.setdefault("GDAL_HTTP_MERGE_CONSECUTIVE_RANGES", "YES")
os.environ.setdefault("GDAL_HTTP_MAX_RETRY", "5")
os.environ.setdefault("GDAL_HTTP_RETRY_DELAY", "2")
os.environ.setdefault("CPL_VSIL_CURL_ALLOWED_EXTENSIONS", ".TIF,.tif")
if os.environ.get("HTTPS_PROXY") and "GDAL_HTTP_PROXY" not in os.environ:
    os.environ["GDAL_HTTP_PROXY"] = os.environ["HTTPS_PROXY"].replace("http://", "")
if os.environ.get("CURL_CA_BUNDLE"):
    os.environ.setdefault("GDAL_CURL_CA_BUNDLE", os.environ["CURL_CA_BUNDLE"])

import geopandas as gpd
import numpy as np
import planetary_computer as pc
import pystac_client
import rasterio
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.transform import Affine
from rasterio.warp import reproject, transform_bounds, transform_geom
from rasterio.windows import Window, from_bounds
from scipy.signal import fftconvolve
from shapely.geometry import box, mapping, shape

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
ARE_URL = "https://data.geo.admin.ch/ch.are.siedlung/siedlung_{year}/siedlung_{year}_2056.tif"
BOUNDARY_URL = ("https://data.geo.admin.ch/ch.swisstopo.swissboundaries3d/"
                "swissboundaries3d_2026-01/swissboundaries3d_2026-01_2056_5728.gpkg.zip")

DST_CRS = "EPSG:32632"
RES = 30.0
GRID_OFFSET = 15.0  # Landsat C2 pixel edges in UTM lie at 15 m mod 30 m

# QA_PIXEL bits: 0 fill, 1 dilated cloud, 2 cirrus, 3 cloud, 4 cloud shadow, 5 snow, 7 water
QA_MASK = (1 << 0) | (1 << 1) | (1 << 2) | (1 << 3) | (1 << 4) | (1 << 5) | (1 << 7)
ST_SCALE, ST_OFFSET, K2C = 0.00341802, 149.0, 273.15

log = logging.getLogger("uhi")


# --------------------------------------------------------------------------- grid / masks
def load_switzerland(data_dir: Path):
    gpkg = next(data_dir.glob("boundary/*.gpkg"), None)
    if gpkg is None:
        import io, urllib.request, zipfile
        (data_dir / "boundary").mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(BOUNDARY_URL) as r:
            zipfile.ZipFile(io.BytesIO(r.read())).extractall(data_dir / "boundary")
        gpkg = next(data_dir.glob("boundary/*.gpkg"))
    g = gpd.read_file(gpkg, layer="tlm_landesgebiet")
    ch = g[g["icc"] == "CH"].geometry.union_all()
    return gpd.GeoSeries([ch], crs="EPSG:2056").force_2d()


def make_grid(ch_2056: gpd.GeoSeries, buffer_m: float):
    aoi = ch_2056.buffer(buffer_m).to_crs(DST_CRS)
    xmin, ymin, xmax, ymax = aoi.total_bounds
    xmin = np.floor((xmin - GRID_OFFSET) / RES) * RES + GRID_OFFSET
    ymin = np.floor((ymin - GRID_OFFSET) / RES) * RES + GRID_OFFSET
    xmax = np.ceil((xmax - GRID_OFFSET) / RES) * RES + GRID_OFFSET
    ymax = np.ceil((ymax - GRID_OFFSET) / RES) * RES + GRID_OFFSET
    width, height = int(round((xmax - xmin) / RES)), int(round((ymax - ymin) / RES))
    transform = Affine(RES, 0, xmin, 0, -RES, ymax)
    ch_u = ch_2056.to_crs(DST_CRS)
    ch_mask = rasterize([mapping(ch_u.iloc[0])], out_shape=(height, width), transform=transform,
                        fill=0, default_value=1, dtype="uint8").astype(bool)
    aoi_mask = rasterize([mapping(aoi.iloc[0])], out_shape=(height, width), transform=transform,
                         fill=0, default_value=1, dtype="uint8").astype(bool)
    return dict(transform=transform, width=width, height=height, ch_mask=ch_mask,
                aoi_mask=aoi_mask, aoi_geom=aoi.iloc[0], ch_geom=ch_u.iloc[0])


# --------------------------------------------------------------------------- STAC search
def search_items(aoi_utm, years, max_cloud=None):
    aoi_ll = shape(transform_geom(DST_CRS, "EPSG:4326", mapping(aoi_utm)))
    cat = pystac_client.Client.open(STAC_URL, modifier=pc.sign_inplace)
    items = []
    for y in years:
        q = {"platform": {"in": ["landsat-8", "landsat-9"]},
             "landsat:collection_category": {"eq": "T1"},
             "landsat:correction": {"eq": "L2SP"}}
        if max_cloud is not None:
            q["eo:cloud_cover"] = {"lt": max_cloud}
        s = cat.search(collections=["landsat-c2-l2"], intersects=mapping(aoi_ll),
                       datetime=f"{y}-06-01/{y}-08-31", query=q)
        items += list(s.items())
    # keep only scenes whose footprint actually intersects the AOI
    items = [i for i in items if shape(i.geometry).intersects(aoi_ll)
             and "_L2SP_" in i.id and i.id.endswith("_T1")]
    groups = collections.defaultdict(list)
    for it in items:
        key = f"{it.properties['landsat:wrs_path']}_{it.datetime:%Y%m%d}"
        groups[key].append(it)
    return items, dict(sorted(groups.items()))


# --------------------------------------------------------------------------- scene processing
def _open(href, retries=4):
    for k in range(retries):
        try:
            return rasterio.open(href)
        except rasterio.errors.RasterioIOError:
            if k == retries - 1:
                raise
            time.sleep(3 * (k + 1))


def _resign(item):
    return pc.sign(item)


def process_scene(item, grid, min_valid_ch):
    """Return (row0, col0, lst_float32_with_nan) on the global grid, or None."""
    item = _resign(item)
    epsg = item.properties.get("proj:code") or f"EPSG:{item.properties['proj:epsg']}"
    gt = grid["transform"]
    g_bounds = (gt.c, gt.f - grid["height"] * RES, gt.c + grid["width"] * RES, gt.f)

    with _open(item.assets["qa_pixel"].href) as qsrc:
        s_bounds = transform_bounds(DST_CRS, qsrc.crs, *g_bounds, densify_pts=51)
        win = from_bounds(*s_bounds, transform=qsrc.transform).round_offsets().round_lengths()
        win = win.intersection(Window(0, 0, qsrc.width, qsrc.height))
        qa = qsrc.read(1, window=win)
        s_tr = qsrc.window_transform(win)
        s_crs = qsrc.crs
    valid = (qa & QA_MASK) == 0
    del qa
    if not valid.any():
        return None, "no clear pixels"

    same_grid = str(epsg) == DST_CRS
    if same_grid:
        col0 = int(round((s_tr.c - gt.c) / RES))
        row0 = int(round((gt.f - s_tr.f) / RES))
        h, w = valid.shape
        # clip to global grid
        r0, c0 = max(row0, 0), max(col0, 0)
        r1, c1 = min(row0 + h, grid["height"]), min(col0 + w, grid["width"])
        if r1 <= r0 or c1 <= c0:
            return None, "outside grid"
        sub = (slice(r0 - row0, r1 - row0), slice(c0 - col0, c1 - col0))
        valid_g = valid[sub]
        n_ch = int((valid_g & grid["ch_mask"][r0:r1, c0:c1]).sum())
        if n_ch < min_valid_ch:
            return None, f"only {n_ch} clear px over CH"
        with _open(item.assets["lwir11"].href) as ssrc:
            dn = ssrc.read(1, window=Window(win.col_off + sub[1].start, win.row_off + sub[0].start,
                                            c1 - c0, r1 - r0))
        lst = dn.astype(np.float32) * ST_SCALE + ST_OFFSET - K2C
        lst[(~valid_g) | (dn == 0)] = np.nan
        return (r0, c0, lst), f"{n_ch} clear px over CH"

    # different UTM zone -> warp onto global grid (bilinear, same 30 m)
    dst_bounds = transform_bounds(s_crs, DST_CRS, *rasterio.windows.bounds(
        Window(0, 0, valid.shape[1], valid.shape[0]), s_tr), densify_pts=51)
    c0 = max(int(np.floor((dst_bounds[0] - gt.c) / RES)), 0)
    c1 = min(int(np.ceil((dst_bounds[2] - gt.c) / RES)), grid["width"])
    r0 = max(int(np.floor((gt.f - dst_bounds[3]) / RES)), 0)
    r1 = min(int(np.ceil((gt.f - dst_bounds[1]) / RES)), grid["height"])
    if r1 <= r0 or c1 <= c0:
        return None, "outside grid"
    d_tr = Affine(RES, 0, gt.c + c0 * RES, 0, -RES, gt.f - r0 * RES)
    vmask = np.zeros((r1 - r0, c1 - c0), np.uint8)
    # encode 2 = clear, 1 = masked, 0 = outside scene (nodata)
    reproject(valid.astype(np.uint8) + 1, vmask, src_transform=s_tr, src_crs=s_crs,
              dst_transform=d_tr, dst_crs=DST_CRS, resampling=Resampling.nearest,
              src_nodata=0, dst_nodata=0)
    n_ch = int(((vmask == 2) & grid["ch_mask"][r0:r1, c0:c1]).sum())
    if n_ch < min_valid_ch:
        return None, f"only {n_ch} clear px over CH"
    with _open(item.assets["lwir11"].href) as ssrc:
        dn = ssrc.read(1, window=win)
    lst_s = dn.astype(np.float32) * ST_SCALE + ST_OFFSET - K2C
    lst_s[(~valid) | (dn == 0)] = np.nan
    del dn, valid
    lst = np.full((r1 - r0, c1 - c0), np.nan, np.float32)
    reproject(lst_s, lst, src_transform=s_tr, src_crs=s_crs, dst_transform=d_tr,
              dst_crs=DST_CRS, resampling=Resampling.bilinear, src_nodata=np.nan,
              dst_nodata=np.nan)
    return (r0, c0, lst), f"{n_ch} clear px over CH (warped from {epsg})"


def process_group(key, items, grid, cache_dir, min_valid_ch):
    """Combine all scenes of one path/date -> per-pixel mean (max. 1 obs per day)."""
    out = cache_dir / f"{key}.npz"
    if out.exists():
        return key, "cached"
    pieces, msgs = [], []
    for it in items:
        for attempt in range(4):
            try:
                res, msg = process_scene(it, grid, min_valid_ch)
                break
            except Exception as e:  # network failure: retry, then give up without caching
                if "not recognized as being in a supported file format" in str(e):
                    # asset is permanently broken on the server (e.g. HTML placeholder): skip scene
                    res, msg = None, f"SKIPPED, asset not a valid GeoTIFF on server"
                    break
                if attempt == 3:
                    return key, f"ERROR (not cached, rerun to retry) {it.id}: {type(e).__name__}: {e}"
                time.sleep(10 * (attempt + 1))
        msgs.append(f"{it.id}: {msg}")
        if res is not None:
            pieces.append(res)
    if not pieces:
        np.savez_compressed(out, empty=np.array(1))
        return key, "; ".join(msgs)
    r0 = min(p[0] for p in pieces); c0 = min(p[1] for p in pieces)
    r1 = max(p[0] + p[2].shape[0] for p in pieces); c1 = max(p[1] + p[2].shape[1] for p in pieces)
    s = np.zeros((r1 - r0, c1 - c0), np.float32)
    n = np.zeros((r1 - r0, c1 - c0), np.uint8)
    for pr, pc_, a in pieces:
        sl = (slice(pr - r0, pr - r0 + a.shape[0]), slice(pc_ - c0, pc_ - c0 + a.shape[1]))
        ok = np.isfinite(a)
        s[sl][ok] += a[ok]
        n[sl][ok] += 1
    with np.errstate(invalid="ignore", divide="ignore"):
        m = s / n
    # store as centi-degC int16 to keep the cache small (0.01 K << sensor noise)
    q = np.where(n > 0, np.round(m * 100), -32768).astype(np.int16)
    np.savez_compressed(out, r0=r0, c0=c0, lst_c100=q)
    return key, "; ".join(msgs)


# --------------------------------------------------------------------------- land cover
def load_urban_mask(grid, data_dir: Path, are_year: int, urban_frac: float):
    are_path = data_dir / "are" / f"siedlung_{are_year}_2056.tif"
    if not are_path.exists():
        import urllib.request
        are_path.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(ARE_URL.format(year=are_year), are_path)
    frac = np.zeros((grid["height"], grid["width"]), np.float32)
    with rasterio.open(are_path) as src:
        a = (src.read(1) == 1).astype(np.float32)  # 1 = Siedlung, 0 = not (no nodata within CH)
        reproject(a, frac, src_transform=src.transform, src_crs=src.crs,
                  dst_transform=grid["transform"], dst_crs=DST_CRS,
                  resampling=Resampling.average)
    are_urban = frac >= urban_frac

    # outside Switzerland: ESA CCI land cover, class 190 = urban areas
    cat = pystac_client.Client.open(STAC_URL, modifier=pc.sign_inplace)
    aoi_ll = shape(transform_geom(DST_CRS, "EPSG:4326", mapping(grid["aoi_geom"])))
    cci = [i for i in cat.search(collections=["esa-cci-lc"], intersects=mapping(aoi_ll)).items()]
    latest = max(int(i.properties.get("esa_cci_lc:year") or i.id.split("-")[7]) for i in cci)
    cci = [i for i in cci if str(latest) in i.id]
    cci_cls = np.zeros((grid["height"], grid["width"]), np.uint8)
    for it in cci:
        with rasterio.open(it.assets["lccs_class"].href) as src:
            tmp = np.zeros_like(cci_cls)
            gt = grid["transform"]
            b = transform_bounds(DST_CRS, src.crs, gt.c, gt.f - grid["height"] * RES,
                                 gt.c + grid["width"] * RES, gt.f, densify_pts=51)
            win = from_bounds(*b, transform=src.transform).round_offsets().round_lengths()
            win = win.intersection(Window(0, 0, src.width, src.height))
            arr = src.read(1, window=win)
            reproject(arr, tmp, src_transform=src.window_transform(win), src_crs=src.crs,
                      dst_transform=gt, dst_crs=DST_CRS, resampling=Resampling.nearest,
                      src_nodata=0, dst_nodata=0)
            cci_cls = np.where(tmp > 0, tmp, cci_cls)
    cci_urban = cci_cls == 190
    urban = np.where(grid["ch_mask"], are_urban, cci_urban)
    return urban, frac, f"ARE Siedlung {are_year}; ESA CCI LC {latest} (outside CH)"


# --------------------------------------------------------------------------- main
def write_tif(path, arr, grid, nodata, dtype, desc=None, tags=None):
    prof = dict(driver="GTiff", height=grid["height"], width=grid["width"], count=1, dtype=dtype,
                crs=DST_CRS, transform=grid["transform"], nodata=nodata, compress="deflate",
                predictor=3 if dtype.startswith("float") else 2, tiled=True, blockxsize=512,
                blockysize=512, BIGTIFF="IF_SAFER")
    with rasterio.open(path, "w", **prof) as dst:
        dst.write(arr.astype(dtype), 1)
        if desc:
            dst.set_band_description(1, desc)
        if tags:
            dst.update_tags(**tags)
        dst.build_overviews([2, 4, 8, 16, 32], Resampling.average)
        dst.update_tags(ns="rio_overview", resampling="average")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", default="data", type=Path)
    ap.add_argument("--out-dir", default="output", type=Path)
    ap.add_argument("--years", default="2022-2026")
    ap.add_argument("--buffer-km", type=float, default=10.0, help="reference buffer around CH")
    ap.add_argument("--kernel-radius-km", type=float, default=5.0, help="moving-window radius")
    ap.add_argument("--min-rural-px", type=int, default=1000,
                    help="min. rural pixels in the window for a valid local mean")
    ap.add_argument("--are-year", type=int, default=2024)
    ap.add_argument("--urban-frac", type=float, default=0.5,
                    help="min. ARE settlement area fraction for a 30 m cell to be urban")
    ap.add_argument("--min-valid-ch", type=int, default=1000,
                    help="skip scenes with fewer clear pixels over Switzerland")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--limit", type=int, default=0, help="debug: process only N date groups")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                        handlers=[logging.StreamHandler(sys.stdout)])
    y0, y1 = map(int, args.years.split("-"))
    args.out_dir.mkdir(parents=True, exist_ok=True)
    cache = args.data_dir / "lst_cache"; cache.mkdir(parents=True, exist_ok=True)

    ch = load_switzerland(args.data_dir)
    grid = make_grid(ch, args.buffer_km * 1000)
    log.info("grid %d x %d px, %s, %.0f m", grid["width"], grid["height"], DST_CRS, RES)

    items, groups = search_items(grid["aoi_geom"], range(y0, y1 + 1))
    log.info("%d scenes in %d path/date groups", len(items), len(groups))
    with open(args.out_dir / "scenes.json", "w") as f:
        json.dump({k: [i.id for i in v] for k, v in groups.items()}, f, indent=1)
    keys = list(groups)[: args.limit or None]

    # ---- steps 1+2: per-day LST (overlaps averaged) and JJA mean
    with cf.ThreadPoolExecutor(args.workers) as ex:
        futs = {ex.submit(process_group, k, groups[k], grid, cache, args.min_valid_ch): k for k in keys}
        for i, fu in enumerate(cf.as_completed(futs), 1):
            k, msg = fu.result()
            log.info("[%d/%d] %s  %s", i, len(keys), k, msg)

    H, W = grid["height"], grid["width"]
    s = np.zeros((H, W), np.float64)
    n = np.zeros((H, W), np.uint16)
    used = []
    missing = [k for k in keys if not (cache / f"{k}.npz").exists()]
    if missing:
        sys.exit(f"{len(missing)} path/dates failed (network); rerun to retry: {missing}")
    for k in keys:
        z = np.load(cache / f"{k}.npz")
        if "empty" in z:
            continue
        r0, c0, q = int(z["r0"]), int(z["c0"]), z["lst_c100"]
        ok = q != -32768
        sl = (slice(r0, r0 + q.shape[0]), slice(c0, c0 + q.shape[1]))
        s[sl][ok] += q[ok] / 100.0
        n[sl][ok] += 1
        used.append(k)
    log.info("%d of %d path/dates contributed observations", len(used), len(keys))
    lst = np.full((H, W), np.nan, np.float32)
    has = n > 0
    lst[has] = (s[has] / n[has]).astype(np.float32)
    del s
    lst[~grid["aoi_mask"]] = np.nan
    n[~grid["aoi_mask"]] = 0

    # ---- steps 3+4: urban / rural
    urban, frac, lc_src = load_urban_mask(grid, args.data_dir, args.are_year, args.urban_frac)
    valid = np.isfinite(lst)
    rural = valid & ~urban & grid["aoi_mask"]

    # ---- step 5: local rural mean (circular moving window)
    rpx = int(round(args.kernel_radius_km * 1000 / RES))
    yy, xx = np.mgrid[-rpx:rpx + 1, -rpx:rpx + 1]
    kern = ((xx ** 2 + yy ** 2) <= rpx ** 2).astype(np.float32)
    log.info("convolving with %d px radius disc (%d px)", rpx, int(kern.sum()))
    num = fftconvolve(np.where(rural, lst, 0).astype(np.float32), kern, mode="same")
    den = fftconvolve(rural.astype(np.float32), kern, mode="same")
    den = np.rint(den)
    with np.errstate(invalid="ignore", divide="ignore"):
        rural_mean = (num / den).astype(np.float32)
    rural_mean[den < args.min_rural_px] = np.nan
    del num

    # ---- step 6: UHI
    target = urban & valid & grid["ch_mask"] & np.isfinite(rural_mean)
    uhi = np.full((H, W), np.nan, np.float32)
    uhi[target] = lst[target] - rural_mean[target]

    tags = dict(
        algorithm="UHI = JJA mean LST(urban) - local rural mean LST (circular window)",
        lst_source="Landsat 8/9 C2 L2SP T1 ST_B10, JJA %d-%d, Planetary Computer" % (y0, y1),
        qa_mask="QA_PIXEL bits 0,1,2,3,4,5,7 (fill, dilated cloud, cirrus, cloud, shadow, snow, water)",
        landcover=lc_src, urban_threshold=f"ARE settlement fraction >= {args.urban_frac}",
        kernel=f"disc radius {args.kernel_radius_km} km, min {args.min_rural_px} rural px",
        n_path_dates=str(len(used)), resolution_note=(
            "30 m = Landsat L2 product grid; TIRS native resolution is 100 m "
            "(USGS resamples to 30 m by cubic convolution)"))
    o = args.out_dir
    write_tif(o / "uhi_switzerland_landsat_jja_30m.tif", np.nan_to_num(uhi, nan=-9999), grid,
              -9999, "float32", "UHI [K] (urban LST - local rural mean LST)", tags)
    write_tif(o / "lst_jja_mean_30m.tif", np.nan_to_num(lst, nan=-9999), grid, -9999, "float32",
              "JJA mean LST [degC]", tags)
    write_tif(o / "rural_mean_lst_30m.tif", np.nan_to_num(rural_mean, nan=-9999), grid, -9999,
              "float32", "local rural mean LST [degC]", tags)
    write_tif(o / "n_observations_30m.tif", n, grid, 0, "uint16", "number of clear JJA observations", tags)
    cls = np.zeros((H, W), np.uint8)
    cls[grid["aoi_mask"] & ~urban] = 1
    cls[grid["aoi_mask"] & urban] = 2
    write_tif(o / "urban_rural_mask_30m.tif", cls, grid, 0, "uint8", "1 rural, 2 urban", tags)

    v = uhi[target]
    summary = dict(urban_pixels=int(target.sum()), uhi_mean=float(v.mean()), uhi_median=float(np.median(v)),
                   uhi_p05=float(np.percentile(v, 5)), uhi_p95=float(np.percentile(v, 95)),
                   n_obs_median_urban=float(np.median(n[target])), scenes=len(items),
                   path_dates=len(keys), path_dates_used=len(used), **tags)
    with open(o / "summary.json", "w") as f:
        json.dump(summary, f, indent=1)
    log.info(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
