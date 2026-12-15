#!/usr/bin/env python3
"""National PET run (model E10, 10 m; 5 m for the test cities), canton by canton, Zug first as a check.

Per canton: stations + sea-level Ta field (scenario_national.py), mask V1a + tiles (mask_tiles.py), whole-lake water
fields (water_fields.py), Sentinel-2 NDVI in 20 km blocks (ndvi_blocks.py), habitat maps of the canton and its
neighbours (shared cache, deleted when no later canton needs them) -> run_canton.py (3 tiles in parallel) ->
finalize_canton.py -> export/<kt>/ (files > 6.5 MB split into parts for the OneDrive upload) -> cleanup.
The preparation of the next canton runs while the current one computes.

Zug check (stop before the other cantons if any fails): 10 m validation in the old point set R2 >= 0.43 and
MAE <= 3.04 K (previous run 0.445 / 2.94 K); PET jump at tile edges <= 0.1 K above the jump elsewhere;
throughput >= 40 km2 of needed blocks per minute.
Status: <root>/status.json; STOP file in <root> ends the run after the current canton.
Usage: run_national.py <root, e.g. /home/user/data/nat2> [canton abbreviations ...]"""
import sys, os, json, glob, math, shutil, subprocess, threading, time, zipfile, urllib.request
from pathlib import Path
import numpy as np, geopandas as gpd, rasterio
from shapely.geometry import box

REPO = Path(__file__).resolve().parents[1]; NAT = REPO / "pet_national"; PY = sys.executable
ROOT = Path(sys.argv[1]); ROOT.mkdir(parents=True, exist_ok=True)
SMN = Path("/home/user/data/nat/smn"); LRK = ROOT / "lrk"; LRK.mkdir(exist_ok=True)
EXPORT = NAT / "export"
KT = {"zh": 1, "be": 2, "lu": 3, "ur": 4, "sz": 5, "ow": 6, "nw": 7, "gl": 8, "zg": 9, "fr": 10, "so": 11, "bs": 12, "bl": 13,
      "sh": 14, "ar": 15, "ai": 16, "sg": 17, "gr": 18, "ag": 19, "tg": 20, "ti": 21, "vd": 22, "vs": 23, "ne": 24, "ge": 25, "ju": 26}
ORDER = ["zg", "lu", "nw", "ow", "sz", "ur", "zh", "ag", "sh", "tg", "sg", "ar", "ai", "gl", "gr", "ti", "vs", "be", "so", "bl",
         "bs", "ju", "ne", "fr", "vd", "ge"]
ORDER = sys.argv[2:] or ORDER
TEST_CITIES = {"zg": [1711], "lu": [1061], "zh": [261], "ne": [6458], "bl": [2769], "ow": [1511]}   # 5 m in addition
VALIDATE = {"zg", "lu", "nw"}
CFG = NAT / "cfg_E10.json"
G = gpd.read_file("/home/user/data/boundary/swissBOUNDARIES3D_1_5_LV95_LN02.gpkg", layer="tlm_kantonsgebiet")
GM = gpd.read_file("/home/user/data/boundary/swissBOUNDARIES3D_1_5_LV95_LN02.gpkg", layer="tlm_hoheitsgebiet")
ABBR = {v: k for k, v in KT.items()}
status = json.load(open(ROOT / "status.json")) if (ROOT / "status.json").exists() else {}
SLOCK = threading.Lock()


def log(*a):
    print(time.strftime("%Y-%m-%d %X"), *a, flush=True)


def save(kt, **kw):
    with SLOCK:
        status.setdefault(kt, {}).update(kw); json.dump(status, open(ROOT / "status.json", "w"), indent=1)


def sh(cmd, logf):
    with open(logf, "a") as f:
        subprocess.run(cmd, check=True, stdout=f, stderr=subprocess.STDOUT)


def neighbours(d):
    T = json.load(open(d / "tiles.json"))["tiles"]
    ext = box(min(t["x0"] for t in T) - 1000, min(t["y0"] for t in T) - 1000, max(t["x0"] for t in T) + 6000, max(t["y0"] for t in T) + 6000)
    return sorted(ABBR[int(k)] for k in G[G.intersects(ext)].kantonsnummer.unique())


def lrk_get(a):
    gd = glob.glob(str(LRK / f"HabitatMap_*_{a.upper()}.gdb"))
    if gd:
        return gd[0]
    old = glob.glob(f"/home/user/data/nat/zg/lrk/HabitatMap_*_{a.upper()}.gdb")
    if old:
        shutil.move(old[0], LRK / Path(old[0]).name); return str(LRK / Path(old[0]).name)
    z = LRK / f"{a}.zip"
    for k in range(4):
        try:
            urllib.request.urlretrieve(f"https://data.geo.admin.ch/ch.bafu.lebensraumkarte-schweiz/lebensraumkarte-schweiz_{a}/"
                                       f"lebensraumkarte-schweiz_{a}_2056.gdb.zip", z); break
        except Exception as e:
            log("lrk retry", a, e); time.sleep(10 + 20 * k)
    zipfile.ZipFile(z).extractall(LRK); z.unlink()
    return glob.glob(str(LRK / f"HabitatMap_*_{a.upper()}.gdb"))[0]


def prepare(a):
    """everything a canton needs before run_canton.py"""
    k = KT[a]; d = ROOT / a; d.mkdir(exist_ok=True); lg = d / "prepare.log"
    if status.get(a, {}).get("prepared"):
        return
    t0 = time.time()
    if not (SMN / f"stations_{k}.json").exists() or not (SMN / f"ta0_{k}.tif").exists():
        sh([PY, str(NAT / "scenario_national.py"), "stations", str(k), str(SMN)], lg)
    if not (d / "tiles.json").exists():
        sh([PY, str(NAT / "mask_tiles.py"), str(k), str(d)], lg)
        tj = json.load(open(d / "tiles.json"))
        if a in TEST_CITIES:       # tiles touching a test city's municipality also get 5 m
            city = GM[GM.bfs_nummer.isin(TEST_CITIES[a])].geometry.force_2d().union_all()
            for t in tj["tiles"]:
                t["res5"] = bool(box(t["x0"], t["y0"], t["x0"] + 5000, t["y0"] + 5000).intersects(city))
        json.dump(tj, open(d / "tiles.json", "w"), indent=1)
    if not (d / "water_wh.tif").exists():
        sh([PY, str(NAT / "water_fields.py"), str(k), str(d / "water")], lg)
    if not (d / "ndvi_s2_2025.tif").exists():
        sh([PY, str(NAT / "ndvi_blocks.py"), str(d)], lg)
    nb = neighbours(d); (d / "lrk").mkdir(exist_ok=True)
    for n in nb:
        p = Path(lrk_get(n))
        if not (d / "lrk" / p.name).exists():
            os.symlink(p, d / "lrk" / p.name)
    tj = json.load(open(d / "tiles.json"))
    save(a, prepared=True, neighbours=nb, n_tiles=tj["n_tiles"], need_km2=tj["need_blocks"], mask_km2=tj["mask_km2"],
         prepare_min=round((time.time() - t0) / 60, 1))
    log(a, "prepared", {kk: status[a][kk] for kk in ("n_tiles", "need_km2", "mask_km2", "prepare_min")})


def split_export(src, dst_dir, maxb=6_500_000):
    """copy a COG to the export folder; above maxb split into k x k parts (each a COG), empty parts skipped"""
    dst_dir.mkdir(parents=True, exist_ok=True)
    if src.stat().st_size <= maxb:
        shutil.copy(src, dst_dir / src.name); return [src.name]
    from rasterio.windows import Window
    from rasterio.shutil import copy as rcopy
    k = math.ceil(math.sqrt(src.stat().st_size / 4_500_000)); names = []
    with rasterio.open(src) as s:
        prof = s.profile.copy(); tags = s.tags(); H, W = s.height, s.width
        for i in range(k):
            for j in range(k):
                r0, r1 = H * i // k, H * (i + 1) // k; c0, c1 = W * j // k, W * (j + 1) // k
                win = Window(c0, r0, c1 - c0, r1 - r0); a = s.read(window=win)
                if s.nodata is not None and (a == s.nodata).all():
                    continue
                prof.update(driver="GTiff", width=c1 - c0, height=r1 - r0, transform=s.window_transform(win), tiled=True,
                            compress="deflate", blockxsize=256, blockysize=256)
                tmp = dst_dir / f".{src.stem}_part{i}{j}.tif"
                with rasterio.open(tmp, "w", **prof) as o:
                    o.write(a); o.update_tags(**tags, part=f"{i},{j} of {k}x{k}")
                nm = f"{src.stem}_part{i}{j}.tif"; rcopy(str(tmp), str(dst_dir / nm), driver="COG", compress="DEFLATE", predictor=2)
                tmp.unlink(); names.append(nm)
    return names


def seam_check(d):
    pet = np.load(d / "pet_full_10m.npy"); tr = json.load(open(d / "pet_full_10m_tr.json"))
    c_off = int(round(((5000 - (tr[2] % 5000)) % 5000) / 10)); r_off = int(round((tr[5] % 5000) / 10))
    E = [c - 1 for c in range(c_off, pet.shape[1], 500) if 0 < c < pet.shape[1]]
    R = [r - 1 for r in range(r_off, pet.shape[0], 500) if 0 < r < pet.shape[0]]
    dc = np.abs(np.diff(pet, axis=1)); dr = np.abs(np.diff(pet, axis=0))
    ic = [c for c in range(dc.shape[1]) if all(abs(c - e) > 3 for e in E)]; ir = [r for r in range(dr.shape[0]) if all(abs(r - e) > 3 for e in R)]
    return dict(edge_cols=float(np.nanmean(dc[:, E])), other_cols=float(np.nanmean(dc[:, ic])),
                edge_rows=float(np.nanmean(dr[R, :])), other_rows=float(np.nanmean(dr[ir, :])))


def compute(a):
    k = KT[a]; d = ROOT / a; lg = d / "compute.log"
    st = status.get(a, {})
    if not st.get("computed"):
        t0 = time.time()
        for attempt in range(2):        # failed tiles are retried once
            try:
                sh([PY, str(NAT / "run_canton.py"), str(k), str(d), str(SMN), str(CFG), "3"], lg); break
            except subprocess.CalledProcessError:
                if attempt:
                    raise
                log(a, "retrying failed tiles")
        pr = json.load(open(d / "progress.json")) if (d / "progress.json").exists() else {}
        save(a, computed=True, compute_min=round((time.time() - t0) / 60, 1), km2_per_min=pr.get("km2_per_min"))
    if not status[a].get("finalized"):
        res = ["10"] + (["5"] if a in TEST_CITIES else [])
        sh([PY, str(NAT / "finalize_canton.py"), str(k), str(d), str(SMN), a, *res], lg)
        save(a, finalized=True, summary=json.load(open(d / "products" / f"summary_{a}.json")).get("10m"))
    validate(a)
    if not status[a].get("exported"):
        names = []
        for f in sorted((d / "products").glob("*.tif")):
            names += split_export(f, EXPORT / a)
        shutil.copy(d / "products" / f"summary_{a}.json", EXPORT / a / f"summary_{a}.json")
        save(a, exported=True, export_files=names, uploaded=False)
    if a not in VALIDATE:       # keep disk small: tile mosaics are only needed for validation
        for f in list(d.glob("bands_*.npy")) + list(d.glob("pet_full_*.npy")) + list(d.glob("tiles/*/full_*.tif")):
            f.unlink(missing_ok=True)
        shutil.rmtree(d / "cache", ignore_errors=True)
    log(a, "done", {kk: status[a].get(kk) for kk in ("compute_min", "km2_per_min", "need_km2")})


def ref_ready(a):
    d = ROOT / a / "ref"
    return (d / f"{a}_mid_5m.tif").exists() or (d / f"{a}_mid_10m.tif").exists()


def validate(a):
    d = ROOT / a
    if a in VALIDATE and status.get(a, {}).get("finalized") and not status[a].get("validated") and ref_ready(a):
        sh([PY, str(NAT / "validate_canton.py"), str(KT[a]), str(d), str(d / "ref" / a), a], d / "compute.log")
        v = json.load(open(d / f"validation_{a}.json"))
        save(a, validated=True, validation_10m=v.get("10m"), validation_100m=v.get("100m"), validation_5m=v.get("5m"))
        log(a, "validated", v.get("10m"))


NATIVE = {"lu": 10, "nw": 5}


def decode_refs():
    """decode the canton maps of the test cantons (geodienste.ch) for their tiles inside the canton, then mosaic"""
    from rasterio.merge import merge
    for a in [x for x in ("lu", "nw") if x in ORDER]:
        d = ROOT / a
        while not (d / "tiles.json").exists():
            time.sleep(30)
        if ref_ready(a):
            continue
        n = NATIVE[a]; T = json.load(open(d / "tiles.json"))["tiles"]
        kt_geom = G[G.kantonsnummer == KT[a]].geometry.force_2d().union_all()
        for t in T:
            if not box(t["x0"], t["y0"], t["x0"] + 5000, t["y0"] + 5000).intersects(kt_geom):
                continue
            o = d / "ref" / f"t_{t['x0']}_{t['y0']}"
            if (o / f"{a}_mid_{n}m.tif").exists():
                continue
            try:
                sh([PY, str(REPO / "pet_pilot/fetch_pet_geodienste.py"), a, str(t["x0"]), str(t["y0"]), str(t["x0"] + 5000),
                    str(t["y0"] + 5000), str(n), str(o), a], d / "ref_decode.log")
            except Exception as e:
                log(a, "ref tile failed", t["id"], e)
        for k_ in ("mid", "lo", "hi"):
            fs = sorted(glob.glob(str(d / f"ref/t_*/{a}_{k_}_{n}m.tif")))
            arr, tr = merge(fs, nodata=np.nan)
            with rasterio.open(d / "ref" / f".{a}_{k_}_{n}m.tif", "w", driver="GTiff", width=arr.shape[2], height=arr.shape[1], count=1,
                               dtype="float32", crs="EPSG:2056", transform=tr, nodata=np.nan, compress="deflate", predictor=3, tiled=True) as o_:
                o_.write(arr[0], 1)
        for k_ in ("hi", "lo", "mid"):     # mid last: its presence marks the reference as ready
            os.replace(d / "ref" / f".{a}_{k_}_{n}m.tif", d / "ref" / f"{a}_{k_}_{n}m.tif")
        log(a, "reference decoded")


def zug_check():
    d = ROOT / "zg"
    v = status["zg"].get("validation_10m") or {}
    s = seam_check(d); save("zg", seams=s)
    rate = status["zg"].get("km2_per_min") or 0
    ok = dict(r2=v.get("R2", 0) >= 0.43, mae=v.get("MAE", 99) <= 3.04,
              seams=max(s["edge_cols"] - s["other_cols"], s["edge_rows"] - s["other_rows"]) <= 0.1, speed=rate >= 40)
    save("zg", check=ok, check_passed=all(ok.values()))
    log("Zug check", ok, v.get("R2"), v.get("MAE"), s, rate)
    return all(ok.values())


def cleanup_lrk(remaining):
    need = set(remaining)
    for a in remaining:
        need |= set(status.get(a, {}).get("neighbours", []))
    for p in LRK.glob("HabitatMap_*.gdb"):
        ab = p.name.split("_")[-1].split(".")[0].lower()
        if ab not in need and remaining:
            shutil.rmtree(p, ignore_errors=True); log("deleted habitat map", ab)


def free_gb():
    return shutil.disk_usage("/home/user").free / 1e9


def main():
    if "zg" in ORDER and not (ROOT / "zg" / "ref").exists():
        (ROOT / "zg").mkdir(exist_ok=True); os.symlink("/home/user/data/nat/zg/ref", ROOT / "zg" / "ref")
    nxt = None
    dec_started = False
    for i, a in enumerate(ORDER):
        if (ROOT / "STOP").exists():
            log("STOP file found, ending"); return
        if status.get(a, {}).get("exported") and (a != "zg" or status["zg"].get("check_passed")):
            continue
        if free_gb() < 6:
            log(f"only {free_gb():.1f} GB free, stopping"); save("_run", stopped="disk"); return
        if nxt is not None:
            nxt.join()
        prepare(a)
        # prepare the next canton in the background (network-bound) while this one computes
        nxt = threading.Thread(target=lambda b=ORDER[i + 1]: prepare(b), daemon=True) if i + 1 < len(ORDER) and a != "zg" else None
        if nxt:
            nxt.start()
        compute(a)
        if a == "zg" and not status["zg"].get("check_passed"):
            if not zug_check():
                log("Zug check FAILED, national run stopped"); save("_run", stopped="zug_check"); return
        if not dec_started and (a == "zg" or status.get("zg", {}).get("check_passed")):   # also on a resumed run
            threading.Thread(target=decode_refs, daemon=True).start(); dec_started = True
        for b in VALIDATE:
            validate(b)
        cleanup_lrk(ORDER[i + 1:])
    for b in VALIDATE:      # references decoded late
        for _ in range(120):
            if status.get(b, {}).get("validated") or b not in ORDER or ref_ready(b):
                break
            time.sleep(60)
        validate(b)
    save("_run", finished=time.strftime("%Y-%m-%d %X")); log("national run finished")


if __name__ == "__main__":
    main()
