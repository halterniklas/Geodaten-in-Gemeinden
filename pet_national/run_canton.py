#!/usr/bin/env python3
"""National PET run, one canton: per 5 km tile (with 300 m halo) download -> 2.5 m base stack -> habitat-map layers ->
station-blended scenario -> physics model E10 (pet_model2.py variant X) at 10 m (5 m for tiles marked "res5") ->
whole tile incl. halo saved for the feathered mosaic (finalize_canton.py).
Only the 1 km blocks listed in tiles.json "need" (within 300 m of the mask) get the 0.5 m surface model and the
habitat map; the rest of the tile is bare terrain (swissALTI3D 2 m) and gets no PET.
Tiles run in parallel (WORKERS); raw 0.5 m DSM tiles are cached and deleted as soon as no remaining tile needs them;
2.5 m stacks and model features are deleted after each tile. Resumable: tiles with full_<res>m.tif are skipped.
Progress with throughput (km2 of needed blocks per minute) in <dir>/progress.json.
Inputs in <dir>: tiles.json, mask_100m.tif (mask_tiles.py), ndvi_s2_2025.tif (ndvi_blocks.py), water_{dsh,wh}.tif
(water_fields.py), lrk/*.gdb (habitat maps of the canton and its neighbours); <smn dir>/stations_<kt>.json,
ta0_<kt>.tif (scenario_national.py).
Usage: run_canton.py <kt> <dir> <smn dir> <cfg json file> [workers]"""
import sys, os, json, glob, shutil, subprocess, time, threading, urllib.request, concurrent.futures as cf
from pathlib import Path
import numpy as np, rasterio
from rasterio.transform import from_origin

REPO = Path(__file__).resolve().parents[1]
MODEL = REPO / "pet_zuerich/model"
KT, D, SMN, CFGF = int(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
WORKERS = int(sys.argv[5]) if len(sys.argv) > 5 else 3
HALO = 300
PY = sys.executable
LOCK = threading.Lock()
FLOCK = {}


def log(*a):
    print(time.strftime("%X"), *a, flush=True)


def wgs_box(e, n):
    from pyproj import Transformer
    t = Transformer.from_crs(2056, 4326, always_xy=True)
    lo, la = t.transform([e + 300, e + 700], [n + 300, n + 700])
    return [min(lo), min(la), max(lo), max(la)]


STAC_IDX = {}     # (coll, kind, 5 km block) -> {tile: (year, href)}; one paged query per block instead of one per 1 km tile
STAC_LOCK = {}


def _stac_block(coll, kind, be, bn):
    from pyproj import Transformer
    t = Transformer.from_crs(2056, 4326, always_xy=True)
    lo, la = t.transform([be + 300, be + 4700, be + 300, be + 4700], [bn + 300, bn + 300, bn + 4700, bn + 4700])
    q = (f"https://data.geo.admin.ch/api/stac/v1/collections/{coll}/items?bbox="
         + ",".join(map(str, [min(lo), min(la), max(lo), max(la)])) + "&limit=100")
    idx = {}
    while q:
        js = json.load(urllib.request.urlopen(q, timeout=60))
        for f in js["features"]:
            parts = f["id"].split("_"); year, tile = parts[-2], parts[-1]
            href = next((a["href"] for k, a in f["assets"].items() if k.endswith(kind)), None)
            if href and (tile not in idx or year > idx[tile][0]):
                idx[tile] = (year, href)
        q = next((l["href"] for l in js.get("links", []) if l.get("rel") == "next"), None)
    return idx


def stac_tile(coll, kind, e, n):
    """newest year of a 1 km tile"""
    key = (coll, kind, e // 5000 * 5000, n // 5000 * 5000)
    with LOCK:
        lk = STAC_LOCK.setdefault(key, threading.Lock())
    with lk:
        if key not in STAC_IDX:
            STAC_IDX[key] = _stac_block(coll, kind, key[2], key[3])
    return STAC_IDX[key].get(f"{e // 1000}-{n // 1000}")


def fetch(coll, kind, e, n, dst):
    with LOCK:
        lk = FLOCK.setdefault(str(dst), threading.Lock())
    with lk:
        if dst.exists() or dst.with_suffix(".none").exists():
            return
        for k in range(16):     # swisstopo STAC outages (HTTP 503) can last tens of minutes: back off up to 5 min, ~1 h in total
            try:
                b = stac_tile(coll, kind, e, n)
                if b is None:
                    dst.with_suffix(".none").touch(); return
                tmp = dst.with_suffix(".part"); urllib.request.urlretrieve(b[1], tmp); tmp.rename(dst); return
            except Exception as ex:
                log("retry", dst.name, ex); time.sleep(min(300, 5 + 10 * 2 ** k))
        raise RuntimeError(dst)


def run(cmd, logf):
    subprocess.run(cmd, check=True, stdout=open(logf, "w"), stderr=subprocess.STDOUT)


def main():
    T = json.load(open(D / "tiles.json"))["tiles"]
    cache = D / "cache"; (cache / "dsm").mkdir(parents=True, exist_ok=True); (cache / "dtm").mkdir(exist_ok=True)
    cfg = json.load(open(CFGF))
    cfg.update(ta0_tif=str(SMN / f"ta0_{KT}.tif"), water_tif=str(D / "water"))
    json.dump(cfg, open(D / "cfg_run.json", "w"), indent=1)
    gdbs = ",".join(sorted(glob.glob(str(D / "lrk/*.gdb"))))
    req = {}
    for t in T:
        t["dsm"] = [tuple(b) for b in t["need"]]
        t["dtm"] = [(e, n) for n in range(t["y0"] - 1000, t["y0"] + 6000, 1000) for e in range(t["x0"] - 1000, t["x0"] + 6000, 1000)]
        t["res"] = [10] + ([5] if t.get("res5") else [])
        done = all((D / "tiles" / t["id"] / f"full_{r}m.tif").exists() for r in t["res"])
        t["done"] = done
        if not done:
            for k in t["dsm"]:
                req.setdefault(k, set()).add(t["id"])
    todo = [t for t in T if not t["done"]]
    km2_all = sum(len(t["need"]) for t in todo)
    log(f"canton {KT}: {len(T)} tiles, {len(todo)} to do, {km2_all} km2 of needed blocks, {WORKERS} workers")
    t_start = time.time(); state = dict(done_tiles=0, done_km2=0)

    def tile(t):
        tid = t["id"]; td = D / "tiles" / tid; td.mkdir(parents=True, exist_ok=True)
        jobs = [("ch.swisstopo.swisssurface3d-raster", "_0.5_2056_5728.tif", e, n, cache / "dsm" / f"{e // 1000}-{n // 1000}.tif") for e, n in t["dsm"]]
        jobs += [("ch.swisstopo.swissalti3d", "_2_2056_5728.tif", e, n, cache / "dtm" / f"{e // 1000}-{n // 1000}.tif") for e, n in t["dtm"]]
        with cf.ThreadPoolExecutor(6) as ex:
            list(ex.map(lambda j: fetch(*j), jobs))
        for sub in ("dsm", "dtm"):
            shutil.rmtree(td / sub, ignore_errors=True); (td / sub).mkdir()
        for sub, keys in (("dsm", t["dsm"]), ("dtm", t["dtm"])):
            for e, n in keys:
                f = cache / sub / f"{e // 1000}-{n // 1000}.tif"
                if f.exists():
                    os.symlink(f, td / sub / f.name)
        if not (td / "ndvi_s2_2025.tif").exists():
            os.symlink(D / "ndvi_s2_2025.tif", td / "ndvi_s2_2025.tif")
        x0, y0, x1, y1 = t["x0"] - HALO, t["y0"] - HALO, t["x0"] + 5000 + HALO, t["y0"] + 5000 + HALO
        n25 = int((x1 - x0) / 2.5)
        need = np.zeros((n25, n25), bool)
        for e, n in t["need"]:
            c0, r0 = int((e - x0) / 2.5), int((y1 - n - 1000) / 2.5)
            need[max(r0, 0):max(r0 + 400, 0), max(c0, 0):max(c0 + 400, 0)] = True
        np.save(td / "need.npy", need)
        if not (td / "base_lrk.npz").exists():
            run([PY, str(REPO / "pet_pilot/prep_area2.py"), str(td), "0", *map(str, (x0, y0, x1, y1)), "none", "x", str(td / "base")], td / "prep.log")
            run([PY, str(MODEL / "prep_lrk.py"), gdbs, str(td / "base.npz"), str(td / "base_lrk.npz"), str(td / "need.npy")], td / "lrk.log")
            (td / "base.npz").unlink()
        with LOCK:      # raw DSM tiles no longer needed by any remaining tile -> delete
            for k in t["dsm"]:
                req[k].discard(tid)
                if not req[k]:
                    (cache / "dsm" / f"{k[0] // 1000}-{k[1] // 1000}.tif").unlink(missing_ok=True)
        zb = np.load(td / "base_lrk.npz"); zt = float(np.nanmean(np.where(need, zb["dtm"], np.nan))); del zb
        run([PY, str(REPO / "pet_national/scenario_national.py"), "blend", str(SMN / f"stations_{KT}.json"),
             str(t["x0"] + 2500), str(t["y0"] + 2500), str(td / "scenario.json"), str(zt)], td / "scenario.log")
        for r in t["res"]:
            run([PY, str(MODEL / "pet_model2.py"), "--base", str(td / "base_lrk.npz"), "--res", str(r), "--variant", "X",
                 "--cfg", json.dumps(cfg), "--scenario-json", str(td / "scenario.json"), "--station", "0,0,0,0,0",
                 "--out", str(td / "run")], td / f"model_{r}m.log")
            f = np.load(td / "run" / f"features_{r}m_X.npz")
            keep = {k: f[k] for k in ("pet", "tmrt", "ta", "elev", "cls")}
            nf = int(round((x1 - x0) / r))
            prof = dict(driver="GTiff", width=nf, height=nf, crs="EPSG:2056", transform=from_origin(x0, y1, r, r),
                        compress="deflate", tiled=True, blockxsize=256, blockysize=256)
            with rasterio.open(td / f"full_{r}m.tif.part", "w", count=5, dtype="float32", nodata=np.nan, predictor=3, **prof) as o:
                for b, (k, a) in enumerate(keep.items(), 1):
                    o.write(a[:nf, :nf].astype(np.float32), b); o.set_band_description(b, k)
            os.replace(td / f"full_{r}m.tif.part", td / f"full_{r}m.tif")
            shutil.copy(td / "run" / f"meta_{r}m_X.json", td / f"meta_{r}m.json")
        shutil.rmtree(td / "run", ignore_errors=True)
        zb = np.load(td / "base_lrk.npz"); n0 = int(HALO / 2.5); n5 = 2000      # coverage flags for the quality layer
        q = {k: np.isfinite(zb[k][n0:n0 + n5, n0:n0 + n5]).reshape(500, 4, 500, 4).mean(axis=(1, 3)) for k in ("dsm", "ndvi", "lst")}
        np.savez_compressed(td / "coverage_10m.npz", **q); del zb
        (td / "base_lrk.npz").unlink(); shutil.rmtree(td / "dsm", ignore_errors=True); shutil.rmtree(td / "dtm", ignore_errors=True)
        with LOCK:
            state["done_tiles"] += 1; state["done_km2"] += len(t["need"])
            el = (time.time() - t_start) / 60; rate = state["done_km2"] / max(el, 1e-3)
            p = dict(canton=KT, tiles_done=state["done_tiles"], tiles_todo=len(todo), km2_done=state["done_km2"],
                     km2_todo=km2_all, minutes=round(el, 1), km2_per_min=round(rate, 1),
                     eta_min=round((km2_all - state["done_km2"]) / max(rate, 1e-3), 1))
            json.dump(p, open(D / "progress.json", "w"))
        log(tid, "finished", f"{state['done_tiles']}/{len(todo)}", f"{p['km2_per_min']} km2/min")

    failed = []

    def safe(t):
        try:
            tile(t)
        except Exception as ex:      # one bad tile must not stop the canton; it is retried on the next start
            log(t["id"], "FAILED", repr(ex)[:300]); failed.append(t["id"])
    with cf.ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(safe, todo))
    if failed:
        log("canton finished with failed tiles:", failed); sys.exit(1)
    log("canton done")


if __name__ == "__main__":
    main()
