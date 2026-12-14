#!/usr/bin/env python3
"""National PET run, one canton: per 5 km tile (with 1 km halo) download -> 2.5 m base stack -> habitat-map layers ->
station-blended scenario -> physics model E10 (pet_model2.py variant X) at 10 m (and 5 m) -> crop to the 5 km core.
Resumable: finished tiles (core_<res>m.tif) are skipped. Raw 0.5 m DSM tiles are cached and deleted as soon as no
remaining tile needs them; the 2.5 m stacks and model features are deleted after each tile.
Inputs in <dir>: tiles.json, mask_100m.tif (mask_tiles.py), ndvi_s2_2025.tif (sentinel2_ndvi.py over the canton bbox
+ halo), water_{dsh,wh}.tif (water_fields.py), lrk/*.gdb (habitat maps of the canton and its neighbours);
<smn dir>/stations_<kt>.json, ta0_<kt>.tif (scenario_national.py).
Usage: run_canton.py <kt> <dir> <smn dir> <cfg json file> [res ...]"""
import sys, os, json, glob, shutil, subprocess, time, urllib.request, concurrent.futures as cf
from pathlib import Path
import numpy as np, rasterio
from rasterio.transform import from_origin
from scipy.ndimage import binary_dilation

REPO = Path(__file__).resolve().parents[1]
MODEL = REPO / "pet_zuerich/model"
KT, D, SMN, CFGF = int(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
RES = [int(r) for r in sys.argv[5:]] or [10]
STAC = "https://data.geo.admin.ch/api/stac/v1/collections/{c}/items/{i}"
HALO = 1000
PY = sys.executable


def log(*a):
    print(time.strftime("%X"), *a, flush=True)


def stac_tile(coll, kind, e, n):
    """latest year of a 1 km tile: try years newest first via the item endpoint"""
    q = f"https://data.geo.admin.ch/api/stac/v1/collections/{coll}/items?bbox=" + ",".join(map(str, wgs_box(e, n))) + "&limit=50"
    feats = json.load(urllib.request.urlopen(q, timeout=60))["features"]
    best = None
    for f in feats:
        parts = f["id"].split("_"); year, tile = parts[-2], parts[-1]
        if tile != f"{e // 1000}-{n // 1000}":
            continue
        href = next((a["href"] for k, a in f["assets"].items() if k.endswith(kind)), None)
        if href and (best is None or year > best[0]):
            best = (year, href)
    return best


def wgs_box(e, n):
    from pyproj import Transformer
    t = Transformer.from_crs(2056, 4326, always_xy=True)
    lo, la = t.transform([e + 300, e + 700], [n + 300, n + 700])
    return [min(lo), min(la), max(lo), max(la)]


def fetch(coll, kind, e, n, dst):
    if dst.exists():
        return True
    for k in range(4):
        try:
            b = stac_tile(coll, kind, e, n)
            if b is None:
                dst.with_suffix(".none").touch(); return False
            tmp = dst.with_suffix(".part"); urllib.request.urlretrieve(b[1], tmp); tmp.rename(dst); return True
        except Exception as ex:
            log("retry", dst.name, ex); time.sleep(5 + 10 * k)
    raise RuntimeError(dst)


def main():
    T = json.load(open(D / "tiles.json"))["tiles"]
    with rasterio.open(D / "mask_100m.tif") as s:
        M = s.read(1).astype(bool); mtr = s.transform
    near = binary_dilation(M, np.ones((21, 21)))        # within 1 km of the mask -> surface model needed
    def need_dsm(e, n):
        r0, c0 = int((mtr.f - n - 1000) / 100), int((e - mtr.c) / 100)
        sub = near[max(r0, 0):r0 + 10, max(c0, 0):c0 + 10]
        return bool(sub.any())
    req = {}
    for t in T:
        km = [(e, n) for n in range(t["y0"] - HALO, t["y0"] + 5000 + HALO, 1000)
              for e in range(t["x0"] - HALO, t["x0"] + 5000 + HALO, 1000)]
        t["dtm"] = km; t["dsm"] = [k for k in km if need_dsm(*k)]
        for k in t["dsm"]:
            req.setdefault(k, set()).add(t["id"])
    cache = D / "cache"; (cache / "dsm").mkdir(parents=True, exist_ok=True); (cache / "dtm").mkdir(exist_ok=True)
    cfg = json.load(open(CFGF))
    cfg.update(ta0_tif=str(SMN / f"ta0_{KT}.tif"), water_tif=str(D / "water"))
    json.dump(cfg, open(D / "cfg_run.json", "w"), indent=1)
    gdbs = ",".join(sorted(glob.glob(str(D / "lrk/*.gdb"))))
    for i, t in enumerate(T):
        tid = t["id"]; td = D / "tiles" / tid; td.mkdir(parents=True, exist_ok=True)
        if all((td / f"full_{r}m.tif").exists() for r in RES):
            log(tid, "done"); [req[k].discard(tid) for k in t["dsm"]]; continue
        log(f"tile {i + 1}/{len(T)} {tid}: {len(t['dsm'])} DSM, {len(t['dtm'])} DTM km tiles")
        jobs = [("ch.swisstopo.swisssurface3d-raster", "_0.5_2056_5728.tif", e, n, cache / "dsm" / f"{e // 1000}-{n // 1000}.tif") for e, n in t["dsm"]]
        jobs += [("ch.swisstopo.swissalti3d", "_2_2056_5728.tif", e, n, cache / "dtm" / f"{e // 1000}-{n // 1000}.tif") for e, n in t["dtm"]]
        with cf.ThreadPoolExecutor(8) as ex:
            list(ex.map(lambda j: fetch(*j), jobs))
        # per-tile input dir with links
        for sub in ("dsm", "dtm"):
            shutil.rmtree(td / sub, ignore_errors=True); (td / sub).mkdir()
        for e, n in t["dsm"]:
            f = cache / "dsm" / f"{e // 1000}-{n // 1000}.tif"
            if f.exists():
                os.symlink(f, td / "dsm" / f.name)
        for e, n in t["dtm"]:
            f = cache / "dtm" / f"{e // 1000}-{n // 1000}.tif"
            if f.exists():
                os.symlink(f, td / "dtm" / f.name)
        if not (td / "ndvi_s2_2025.tif").exists():
            os.symlink(D / "ndvi_s2_2025.tif", td / "ndvi_s2_2025.tif")
        x0, y0, x1, y1 = t["x0"] - HALO, t["y0"] - HALO, t["x0"] + 5000 + HALO, t["y0"] + 5000 + HALO
        if not (td / "base_lrk.npz").exists():
            subprocess.run([PY, str(REPO / "pet_pilot/prep_area2.py"), str(td), "0", *map(str, (x0, y0, x1, y1)), "none", "x",
                            str(td / "base")], check=True, stdout=open(td / "prep.log", "w"), stderr=subprocess.STDOUT)
            subprocess.run([PY, str(MODEL / "prep_lrk.py"), gdbs, str(td / "base.npz"), str(td / "base_lrk.npz")], check=True,
                           stdout=open(td / "lrk.log", "w"), stderr=subprocess.STDOUT)
            (td / "base.npz").unlink()
        # dsm raw tiles no longer needed by later tiles -> delete
        for k in t["dsm"]:
            req[k].discard(tid)
            if not req[k]:
                (cache / "dsm" / f"{k[0] // 1000}-{k[1] // 1000}.tif").unlink(missing_ok=True)
        zb = np.load(td / "base_lrk.npz"); zt = float(np.nanmean(zb["dtm"])); del zb
        subprocess.run([PY, str(REPO / "pet_national/scenario_national.py"), "blend", str(SMN / f"stations_{KT}.json"),
                        str(t["x0"] + 2500), str(t["y0"] + 2500), str(td / "scenario.json"), str(zt)], check=True,
                       stdout=open(td / "scenario.log", "w"))
        for r in RES:
            subprocess.run([PY, str(MODEL / "pet_model2.py"), "--base", str(td / "base_lrk.npz"), "--res", str(r),
                            "--variant", "X", "--cfg", json.dumps(cfg), "--scenario-json", str(td / "scenario.json"),
                            "--station", "0,0,0,0,0", "--out", str(td / "run")], check=True,
                           stdout=open(td / f"model_{r}m.log", "w"), stderr=subprocess.STDOUT)
            f = np.load(td / "run" / f"features_{r}m_X.npz")
            keep = {k: f[k] for k in ("pet", "tmrt", "ta", "elev", "cls")}
            n0 = int(HALO / r); n5 = int(5000 / r)
            prof = dict(driver="GTiff", width=n5, height=n5, crs="EPSG:2056", transform=from_origin(t["x0"], t["y0"] + 5000, r, r),
                        compress="deflate", tiled=True)
            with rasterio.open(td / f"core_{r}m.tif", "w", count=5, dtype="float32", nodata=np.nan, predictor=3, **prof) as o:
                for b, (k, a) in enumerate(keep.items(), 1):
                    o.write(a[n0:n0 + n5, n0:n0 + n5].astype(np.float32), b); o.set_band_description(b, k)
            nf = n5 + 2 * n0      # whole tile incl. halo, for the feathered mosaic (finalize_canton.py)
            prof.update(width=nf, height=nf, transform=from_origin(t["x0"] - HALO, t["y0"] + 5000 + HALO, r, r))
            with rasterio.open(td / f"full_{r}m.tif", "w", count=5, dtype="float32", nodata=np.nan, predictor=3, **prof) as o:
                for b, (k, a) in enumerate(keep.items(), 1):
                    o.write(a[:nf, :nf].astype(np.float32), b); o.set_band_description(b, k)
            shutil.copy(td / "run" / f"meta_{r}m_X.json", td / f"meta_{r}m.json")
        shutil.rmtree(td / "run", ignore_errors=True)
        # keep the 2.5 m stack only for the quality layer inputs (coverage flags), then delete
        zb = np.load(td / "base_lrk.npz"); n0 = int(HALO / 2.5); n5 = 2000
        q = {k: np.isfinite(zb[k][n0:n0 + n5, n0:n0 + n5]).reshape(500, 4, 500, 4).mean(axis=(1, 3)) for k in ("dsm", "ndvi", "lst")}
        np.savez_compressed(td / "coverage_10m.npz", **q); del zb
        (td / "base_lrk.npz").unlink()
        log(tid, "finished")
    log("canton done")


if __name__ == "__main__":
    main()
