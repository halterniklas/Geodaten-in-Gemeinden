#!/usr/bin/env python3
"""Validation of a national-run canton map against the canton's own PET map (decoded from geodienste.ch, native 5 m,
2 K classes, class middle), with the metrics of the earlier reports (metrics_lib.metrics). The canton was not used for
tuning, so all points are test points.
Points: settlement (Arealstatistik AS_17 <= 5) + 200 m inside the canton, spaced >= 50 m (10 m and 5 m); 100 m cells
with >= 50 % of that area (model and reference = mean of their valid 10 m cells, >= 30 cells).
Breakdowns: land-cover class of the model cell, quality flags, elevation band; Wilcoxon test of |error| between
groups is not needed here (one model), confusion of heat classes is reported instead.
Usage: validate_canton.py <kt> <dir> <ref prefix (5 m mosaic, e.g. ref/zg)> <name>"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd, rasterio, geopandas as gpd
from rasterio.features import rasterize
from rasterio.warp import reproject, Resampling
from rasterio.transform import Affine
from scipy.ndimage import binary_dilation
sys.path.insert(0, "/home/user/Geodaten-in-Gemeinden/pet_zuerich/model")
from metrics_lib import metrics, spaced_points

KT, D, REFP, NAME = int(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
g = gpd.read_file("/home/user/data/boundary/swissBOUNDARIES3D_1_5_LV95_LN02.gpkg", layer="tlm_kantonsgebiet")
kt_geom = g[g.kantonsnummer == KT].geometry.force_2d().union_all()
KEYS = ("n", "R2", "MAE", "RMSE", "bias", "C_index", "AUC_stark_35", "AUC_cool_lt23", "kappa_quadratic", "class_acc",
        "class_within1", "loss_Huber_1K", "loss_heatwarning")
short = lambda m: {k: (round(m[k], 4) if isinstance(m[k], float) else m[k]) for k in KEYS if k in m}
AS = pd.read_csv("/home/user/data/areal/arealstatistik_2056.csv", sep=";", usecols=["E_COORD", "N_COORD", "AS_17"])
EDG = [-99, 23, 29, 35, 41, 99]


def load(r):
    pet = np.load(D / f"pet_full_{r}m.npy"); tr = Affine(*json.load(open(D / f"pet_full_{r}m_tr.json")))
    return pet, tr


def ref_on(tr, shape, r):
    """reference class middle on the model grid. Native 5 m map: nearest onto 5 m, then 2x2 mean (all valid) for 10 m;
    native 10 m map (e.g. LU): nearest onto the model grid directly"""
    import os
    nat = 5 if os.path.exists(f"{REFP}_mid_5m.tif") else 10
    f = max(r // nat, 1)
    with rasterio.open(f"{REFP}_mid_{nat}m.tif") as s:
        rr_ = r // f
        tr5 = Affine(rr_, 0, tr.c, 0, -rr_, tr.f); a = np.full((shape[0] * f, shape[1] * f), np.nan, np.float32)
        reproject(s.read(1), a, src_transform=s.transform, src_crs=s.crs, dst_transform=tr5, dst_crs="EPSG:2056",
                  resampling=Resampling.nearest, src_nodata=np.nan, dst_nodata=np.nan)
    if f == 1:
        return a
    b = a.reshape(shape[0], f, shape[1], f)
    return np.where(np.isfinite(b).all(axis=(1, 3)), np.nanmean(b, axis=(1, 3)), np.nan)


def settle_mask(tr, shape, r):
    H, W = shape; x0, y1 = tr.c, tr.f
    sub = AS[(AS.E_COORD >= x0 - 300) & (AS.E_COORD <= x0 + W * r + 300) & (AS.N_COORD >= y1 - H * r - 300) & (AS.N_COORD <= y1 + 300) & (AS.AS_17 <= 5)]
    s = np.zeros((H, W), bool); k = 100 // r
    for e, n in sub[["E_COORD", "N_COORD"]].values:
        c0, r0 = int(round((e - x0) / r)), int(round((y1 - (n + 100)) / r))
        s[max(r0, 0):max(r0 + k, 0), max(c0, 0):max(c0 + k, 0)] = True
    inkt = rasterize([(kt_geom, 1)], (H, W), transform=tr, fill=0, dtype="uint8").astype(bool)
    return binary_dilation(s, iterations=200 // r) & inkt


out = {}
rng = np.random.default_rng(9)
for r in (10, 5):
    if not (D / f"pet_full_{r}m.npy").exists():
        continue
    pet, tr = load(r); ref = ref_on(tr, pet.shape, r); mask = settle_mask(tr, pet.shape, r)
    valid = mask & np.isfinite(ref) & np.isfinite(pet)
    rr, cc = spaced_points(valid, r, 50.0, rng=rng)
    y, p = ref[rr, cc], pet[rr, cc]
    o = out[f"{r}m"] = short(metrics(y, p)); o["share_valid_ref_in_area"] = round(float((mask & np.isfinite(ref)).sum() / mask.sum()), 3)
    if r == 10:
        a = np.load(D / "bands_10m.npy"); cls = a[4]; elev = a[3]
        with rasterio.open(D / "products" / f"quality_{NAME}_10m.tif") as s:
            q = np.zeros(pet.shape, np.uint8)
            reproject(s.read(1), q, src_transform=s.transform, src_crs=s.crs, dst_transform=tr, dst_crs="EPSG:2056", resampling=Resampling.nearest)
        e = p - y
        names = {1: "sealed/open", 2: "lawn", 3: "water", 4: "trees", 5: "tracks", 6: "bushes"}
        out["by_class_10m"] = {names[k]: dict(n=int((cls[rr, cc] == k).sum()), bias=round(float(e[cls[rr, cc] == k].mean()), 2),
                                              MAE=round(float(np.abs(e[cls[rr, cc] == k]).mean()), 2))
                               for k in names if (cls[rr, cc] == k).sum() >= 20}
        z = elev[rr, cc]
        out["by_elevation_10m"] = {f"{lo}-{hi} m": dict(n=int(((z >= lo) & (z < hi)).sum()), bias=round(float(e[(z >= lo) & (z < hi)].mean()), 2),
                                                        MAE=round(float(np.abs(e[(z >= lo) & (z < hi)]).mean()), 2))
                                   for lo, hi in [(0, 450), (450, 600), (600, 800), (800, 1200)] if ((z >= lo) & (z < hi)).sum() >= 20}
        qq = q[rr, cc]
        out["by_quality_flag_10m"] = {nm: dict(n=int(m_.sum()), MAE=round(float(np.abs(e[m_]).mean()), 2), bias=round(float(e[m_].mean()), 2))
                                      for nm, m_ in [("no flag", qq == 0), ("strong relief", (qq != 255) & ((qq & 1) > 0)),
                                                     ("station far", (qq != 255) & ((qq & 2) > 0)), ("input gap", (qq != 255) & ((qq & 4) > 0)),
                                                     ("outside product mask (small clusters, 100-200 m ring)", qq == 255)] if m_.sum() >= 20}
        inp = qq != 255
        out["10m_inside_product_mask"] = short(metrics(y[inp], p[inp]))
        pc = p - e.mean()
        out["10m_bias_removed"] = dict(R2=round(float(1 - np.mean((y - pc) ** 2) / np.var(y)), 4), MAE=round(float(np.abs(y - pc).mean()), 3),
                                       r=round(float(np.corrcoef(y, p)[0, 1]), 4), mean_bias_removed=round(float(e.mean()), 3))
        cy, cp = np.digitize(y, EDG[1:-1]), np.digitize(p, EDG[1:-1])
        out["heatclass_confusion_10m"] = dict(rows_reference_cols_model=["<23", "23-29", "29-35", "35-41", ">=41"],
                                              matrix=[[int(((cy == i) & (cp == j)).sum()) for j in range(5)] for i in range(5)],
                                              exact=round(float((cy == cp).mean()), 3), within1=round(float((np.abs(cy - cp) <= 1).mean()), 3))
        np.savez(D / "val_points_10m.npz", rr=rr, cc=cc, y=y, p=p)
        # 100 m
        h1, w1 = pet.shape[0] // 10, pet.shape[1] // 10
        blk = lambda a_: a_[:h1 * 10, :w1 * 10].reshape(h1, 10, w1, 10)
        pm, rm = blk(np.where(mask, pet, np.nan)), blk(np.where(mask, ref, np.nan))
        both = np.isfinite(pm) & np.isfinite(rm)
        n = both.sum(axis=(1, 3)); msh = blk(mask.astype(np.float32)).mean(axis=(1, 3))
        P = np.where(both, pm, 0).sum(axis=(1, 3)) / np.maximum(n, 1); R = np.where(both, rm, 0).sum(axis=(1, 3)) / np.maximum(n, 1)
        ok = (n >= 30) & (msh >= 0.5)
        out["100m"] = short(metrics(R[ok], P[ok]))
    print(r, out[f"{r}m"], flush=True)
json.dump(out, open(D / f"validation_{NAME}.json", "w"), indent=1)
print(json.dumps({k: v for k, v in out.items() if k not in ("10m", "5m")}, indent=1))
