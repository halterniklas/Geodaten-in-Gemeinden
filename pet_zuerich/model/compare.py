#!/usr/bin/env python3
"""Compare the self-computed PET map with the Kanton Zuerich FITNAH-3D PET (5 m).

Our 2.5 m grid is nested in the canton 5 m grid: 2x2 blocks are averaged (outdoor pixels
only, >= 2 of 4 valid). Statistics are computed for outdoor pixels inside the municipality
where both maps have a value, at several spatial scales and per land-cover class.
Usage: compare.py <run_dir> <canton_pet.tif> <canton_ta.tif> <boundary.gpkg> <out_dir>
"""
import json, sys
from pathlib import Path
import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap, TwoSlopeNorm
import numpy as np
import rasterio
from rasterio.features import geometry_mask
from rasterio.windows import from_bounds
from scipy.stats import spearmanr

run, f_pet, f_ta, f_bnd, out = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4], Path(sys.argv[5])
out.mkdir(parents=True, exist_ok=True)
CLS_NAMES = {1: "versiegelt/offen", 2: "Wiese/Rasen", 3: "Wasser", 4: "unter Bäumen"}
VDI = [-99, 18, 23, 29, 35, 41, 99]
VDI_LBL = ["<18", "18–23 keine", "23–29 schwach", "29–35 mässig", "35–41 stark", "≥41 extrem"]


def block2(a, how="mean"):
    h, w = (a.shape[0] // 2) * 2, (a.shape[1] // 2) * 2
    b = a[:h, :w].reshape(h // 2, 2, w // 2, 2)
    if how == "mean":
        n = np.isfinite(b).sum(axis=(1, 3))
        with np.errstate(invalid="ignore"):
            m = np.nanmean(b, axis=(1, 3))
        m[n < 2] = np.nan
        return m
    if how == "mode":
        flat = b.transpose(0, 2, 1, 3).reshape(h // 2, w // 2, 4)
        vals = np.stack([(flat == k).sum(-1) for k in range(10)], -1)
        return vals.argmax(-1).astype(np.uint8)


with rasterio.open(f_pet) as r:
    kp = r.read(1).astype(np.float32); kp[kp == r.nodata] = np.nan; ktr, kshape, kb = r.transform, kp.shape, r.bounds
with rasterio.open(f_ta) as r:
    kt = r.read(1).astype(np.float32); kt[kt == r.nodata] = np.nan


def ours(name, how="mean"):
    with rasterio.open(run / f"{name}.tif") as r:
        win = from_bounds(*kb, r.transform).round_offsets().round_lengths()
        a = r.read(1, window=win)
        if r.nodata is not None and a.dtype.kind == "f":
            a = np.where(a == r.nodata, np.nan, a)
    assert abs(r.window_transform(win).c - ktr.c) < 1e-6 and abs(r.window_transform(win).f - ktr.f) < 1e-6
    return block2(a.astype(np.float32) if how == "mean" else a, how)[: kshape[0], : kshape[1]]


op, ota, otm, owind, osun = ours("pet"), ours("ta"), ours("tmrt"), ours("wind_1p1m"), ours("sunlit_person")
olc = ours("landcover", "mode")
city = gpd.read_file(f_bnd, layer="tlm_hoheitsgebiet")
city = city[city.bfs_nummer == 261].geometry.force_2d()
inside = geometry_mask(city, kshape, ktr, invert=True)
valid = inside & np.isfinite(kp) & np.isfinite(op)
d = op - kp


def stats(x, y, m):
    x, y = x[m], y[m]
    if x.size < 10:
        return None
    e = x - y
    return dict(n=int(x.size), bias=float(e.mean()), mae=float(np.abs(e).mean()), rmse=float(np.sqrt((e**2).mean())),
                r=float(np.corrcoef(x, y)[0, 1]), spearman=float(spearmanr(x[:: max(1, x.size // 200000)], y[:: max(1, x.size // 200000)])[0]),
                ours_mean=float(x.mean()), canton_mean=float(y.mean()),
                ours_sd=float(x.std()), canton_sd=float(y.std()))


res = {"overall_5m": stats(op, kp, valid)}
xs_ = np.broadcast_to(np.arange(kshape[1]) * 5 + ktr.c, kshape)
res["west_x_lt_2683000"] = stats(op, kp, valid & (xs_ < 2683000))
res["east_x_ge_2683000_validation"] = stats(op, kp, valid & (xs_ >= 2683000))
res["by_landcover_5m"] = {CLS_NAMES[k]: stats(op, kp, valid & (olc == k)) for k in CLS_NAMES}
sunlit = valid & (osun > 0.5); shaded = valid & (osun <= 0.5)
res["sunlit_vs_shaded_5m"] = {"sunlit": stats(op, kp, sunlit), "shaded": stats(op, kp, shaded)}
res["air_temperature_5m"] = stats(ota, kt, valid & np.isfinite(kt))
# scale dependence: block means of both maps (only common pixels)
res["by_scale"] = {}
for s in [5, 25, 50, 100, 250]:
    f = s // 5
    hh, ww = (kshape[0] // f) * f, (kshape[1] // f) * f
    def agg(a):
        b = np.where(valid, a, np.nan)[:hh, :ww].reshape(hh // f, f, ww // f, f)
        n = np.isfinite(b).sum(axis=(1, 3))
        with np.errstate(invalid="ignore"):
            m = np.nanmean(b, axis=(1, 3))
        m[n < 0.5 * f * f] = np.nan
        return m
    A, Bk = agg(op), agg(kp)
    res["by_scale"][f"{s}m"] = stats(A, Bk, np.isfinite(A) & np.isfinite(Bk))
# heat-stress classes
co = np.digitize(op[valid], VDI[1:-1]); ck = np.digitize(kp[valid], VDI[1:-1])
cm = np.zeros((6, 6), int)
np.add.at(cm, (ck, co), 1)
po = (co == ck).mean(); pe = sum((cm[i].sum() / cm.sum()) * (cm[:, i].sum() / cm.sum()) for i in range(6))
res["vdi_classes"] = dict(exact_agreement=float(po), within_one_class=float((np.abs(co - ck) <= 1).mean()),
                          cohen_kappa=float((po - pe) / (1 - pe)), confusion_rows_canton_cols_ours=cm.tolist(),
                          labels=VDI_LBL,
                          share_canton=(np.bincount(ck, minlength=6) / ck.size).round(3).tolist(),
                          share_ours=(np.bincount(co, minlength=6) / co.size).round(3).tolist())
res["coverage"] = dict(canton_valid_in_city=int((inside & np.isfinite(kp)).sum()),
                       ours_valid_in_city=int((inside & np.isfinite(op)).sum()), common=int(valid.sum()))
json.dump(res, open(out / "comparison_stats.json", "w"), indent=1, ensure_ascii=False)

# ---------------------------------------------------------------- figures
ext = [kb.left, kb.right, kb.bottom, kb.top]
show_k = np.where(inside, kp, np.nan); show_o = np.where(inside & np.isfinite(kp), op, np.nan)
fig, ax = plt.subplots(1, 3, figsize=(27, 9))
for a_, arr, t in [(ax[0], show_k, "Kanton ZH (FITNAH-3D), 5 m"), (ax[1], show_o, "Eigenes Modell (SOLWEIG-Typ), 2.5 m → 5 m")]:
    a_.set_facecolor("#bbbbbb")
    im = a_.imshow(arr, extent=ext, cmap="inferno", vmin=18, vmax=50, interpolation="nearest")
    city.boundary.plot(ax=a_, color="k", lw=.6); a_.set_title(f"PET 14:00 – {t}"); a_.set_axis_off()
plt.colorbar(im, ax=ax[:2], shrink=.7, label="PET [°C]")
ax[2].set_facecolor("#bbbbbb")
im2 = ax[2].imshow(np.where(valid, d, np.nan), extent=ext, cmap="RdBu_r", norm=TwoSlopeNorm(0, -15, 15), interpolation="nearest")
city.boundary.plot(ax=ax[2], color="k", lw=.6); ax[2].set_axis_off(); ax[2].set_title("Differenz eigenes Modell − Kanton")
plt.colorbar(im2, ax=ax[2], shrink=.7, label="ΔPET [K]")
plt.savefig(out / "compare_maps.png", dpi=80, bbox_inches="tight"); plt.close()

# zooms
zooms = {"Altstadt / HB": (2682300, 1246800, 2684300, 1248600), "Oerlikon": (2682800, 1251000, 2684800, 1252800),
         "Altstetten / Letzigrund": (2679300, 1247300, 2681300, 1249100)}
fig, ax = plt.subplots(len(zooms), 3, figsize=(21, 6.6 * len(zooms)))
for i, (name, (x0, y0, x1, y1)) in enumerate(zooms.items()):
    c0, r0 = ~ktr * (x0, y1); c1, r1 = ~ktr * (x1, y0)
    sl = (slice(int(r0), int(r1)), slice(int(c0), int(c1)))
    for j, (arr, t, cm_, kw) in enumerate([(kp, "Kanton", "inferno", dict(vmin=18, vmax=50)),
                                            (np.where(np.isfinite(kp), op, np.nan), "eigen", "inferno", dict(vmin=18, vmax=50)),
                                            (np.where(valid, d, np.nan), "Differenz", "RdBu_r", dict(norm=TwoSlopeNorm(0, -15, 15)))]):
        a_ = ax[i, j]; a_.set_facecolor("#bbbbbb")
        im = a_.imshow(arr[sl], cmap=cm_, interpolation="nearest", **kw); a_.set_axis_off(); a_.set_title(f"{name}: {t}")
        plt.colorbar(im, ax=a_, shrink=.8)
plt.savefig(out / "compare_zooms.png", dpi=75, bbox_inches="tight"); plt.close()

# scatter + distributions
fig, ax = plt.subplots(1, 3, figsize=(22, 6.5))
hb = ax[0].hexbin(kp[valid], op[valid], gridsize=80, bins="log", cmap="viridis", extent=(15, 55, 15, 55))
ax[0].plot([15, 55], [15, 55], "w--", lw=1); ax[0].set_xlabel("PET Kanton [°C]"); ax[0].set_ylabel("PET eigen [°C]")
ax[0].set_title(f"5 m Pixel: r = {res['overall_5m']['r']:.2f}, Bias = {res['overall_5m']['bias']:+.1f} K, RMSE = {res['overall_5m']['rmse']:.1f} K")
plt.colorbar(hb, ax=ax[0], label="Anzahl Pixel (log)")
for k, col in zip(CLS_NAMES, ["#d95f02", "#66a61e", "#1f78b4", "#1b9e77"]):
    m = valid & (olc == k)
    if m.sum() > 100:
        ax[1].hist(kp[m], bins=np.arange(15, 56, 1), histtype="step", color=col, lw=2, ls="--")
        ax[1].hist(op[m], bins=np.arange(15, 56, 1), histtype="step", color=col, lw=2, label=CLS_NAMES[k])
ax[1].set_title("Verteilung nach Landbedeckung (durchgezogen = eigen, gestrichelt = Kanton)"); ax[1].legend(); ax[1].set_xlabel("PET [°C]")
sc = [5, 25, 50, 100, 250]
ax[2].plot(sc, [res["by_scale"][f"{s}m"]["r"] for s in sc], "o-", label="Korrelation r")
ax2 = ax[2].twinx(); ax2.plot(sc, [res["by_scale"][f"{s}m"]["rmse"] for s in sc], "s-", color="C3", label="RMSE [K]")
ax[2].set_xscale("log"); ax[2].set_xlabel("Aggregationsmassstab [m]"); ax[2].set_ylabel("r"); ax2.set_ylabel("RMSE [K]", color="C3")
ax[2].set_title("Übereinstimmung nach räumlichem Massstab"); ax[2].legend(loc="upper left")
plt.savefig(out / "compare_stats.png", dpi=80, bbox_inches="tight"); plt.close()
print(json.dumps({k: v for k, v in res.items() if k != "vdi_classes"}, indent=1, ensure_ascii=False))
print(json.dumps(res["vdi_classes"], ensure_ascii=False))
