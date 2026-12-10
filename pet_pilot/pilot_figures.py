#!/usr/bin/env python3
"""Pilot outputs: paired tests and class biases in Neuchâtel, figure, GeoTIFF exports (10 m, float32 °C, EPSG:2056).
Usage: pilot_figures.py"""
import json, sys
from pathlib import Path
import numpy as np, rasterio
from rasterio.transform import from_origin
from rasterio.enums import Resampling
from scipy.stats import wilcoxon
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap

D = Path("/home/user/data/pilot"); REPO = Path(__file__).parent; OUT = D / "export"; OUT.mkdir(exist_ok=True)
res = json.load(open(D / "pilot_results.json"))
M = ["E7", "E7-nolake", "E7-grid", "E7-lapse", "E8p"]
p = np.load(D / "ne/points_10m.npz"); y = p["ref_cont"]
pet = {m: np.load(D / f"runs/NE/features_10m_X_{m}.npz")["pet"] for m in M}
cls = np.load(D / "runs/NE/features_10m_X_E7.npz")["cls"]
pr = {m: pet[m][p["rr"], p["cc"]] for m in M}
ok = np.isfinite(y) & np.all([np.isfinite(pr[m]) for m in M], axis=0)
tests = {}
for m in M[1:]:
    a, b = np.abs(pr[m][ok] - y[ok]), np.abs(pr["E7"][ok] - y[ok])
    tests[f"{m} vs E7"] = dict(median_abs_err_diff=float(np.median(a - b)), mean_abs_err_diff=float(np.mean(a - b)), p=float(wilcoxon(a, b).pvalue))
CL = {1: "sealed/open", 2: "lawn", 3: "water", 4: "trees", 5: "tracks", 6: "bushes"}
c = cls[p["rr"], p["cc"]][ok]
bias = {m: {CL[k]: [round(float((pr[m][ok] - y[ok])[c == k].mean()), 2), int((c == k).sum())] for k in CL if (c == k).sum() >= 10} for m in M}
json.dump(dict(wilcoxon_NE_10m=tests, bias_by_class_NE_10m=bias), open(REPO / "results/pilot_tests_ne.json", "w"), indent=1)
print(json.dumps(tests, indent=1)); [print(m, bias[m]) for m in M]

# exports
def write(path, a, T, s):
    a = np.where(np.isfinite(a), a, -9999).astype(np.float32)
    with rasterio.open(path, "w", driver="GTiff", width=a.shape[1], height=a.shape[0], count=1, dtype="float32", crs="EPSG:2056",
                       transform=from_origin(T[2], T[5], s, s), nodata=-9999, tiled=True, compress="deflate", predictor=3) as o:
        o.write(a, 1); o.build_overviews([2, 4, 8], Resampling.average); o.update_tags(1, units="degC")
for site, key in (("NE", "ne"), ("CHUR", "chur")):
    T = np.load(D / f"{key}/base_lrk.npz")["transform"]
    for m in ("E7", "E7-grid", "E8p"):
        write(OUT / f"pet_14h_{key}_{m}_10m.tif", np.load(D / f"runs/{site}/features_10m_X_{m}.npz")["pet"], T, 10)
b = np.load(D / "ne/base_lrk.npz"); write(OUT / "canton_ne_pet_class_mid_10m.tif", b["ref_pet"][::4, ::4], b["transform"], 10)

# figure
T = b["transform"]; ref = b["ref_pet"][::4, ::4]
bounds = [15, 17, 19, 21, 23, 25, 27, 29, 31, 33, 35, 37, 39, 41, 43, 45]
cmap = plt.get_cmap("RdYlBu_r", len(bounds) + 1); norm = BoundaryNorm(bounds, cmap.N, extend="both")
fig = plt.figure(figsize=(18, 10))
panels = [("Canton NE (official, 2 K classes)", ref), ("E7 (no local tuning)", pet["E7"]), ("E8p (pilot, ensemble-tuned)", pet["E8p"])]
for i, (t, a) in enumerate(panels):
    ax = fig.add_subplot(2, 3, i + 1); h, w = a.shape
    ax.imshow(np.ma.masked_invalid(a), cmap=cmap, norm=norm, extent=[T[2], T[2] + w * 10, T[5] - h * 10, T[5]])
    ax.set_title(t, fontsize=11); ax.set_xticks([]); ax.set_yticks([])
ax = fig.add_subplot(2, 3, 4)
ax.hexbin(y[ok], pr["E8p"][ok], gridsize=45, mincnt=1, cmap="viridis", bins="log"); ax.plot([15, 48], [15, 48], c="#c0392b", lw=1)
from sklearn.metrics import r2_score
fr = dict(R2=r2_score(y[ok], pr["E8p"][ok]), MAE=float(np.abs(pr["E8p"][ok] - y[ok]).mean()))
ax.set_xlabel("canton PET [°C] (exact value, test point)"); ax.set_ylabel("E8p PET [°C]")
ax.set_title(f"Neuchâtel test points (n={ok.sum()}): R² {fr['R2']:.2f}, MAE {fr['MAE']:.2f} K", fontsize=11)
ax = fig.add_subplot(2, 3, 5)
for m, col in zip(M, ["#2c3e50", "#95a5a6", "#2980b9", "#8e44ad", "#c0392b"]):
    f = res["final"][m]["NE"]; ax.bar(m, f["MAE"], color=col)
    ax.text(m, f["MAE"] + 0.03, f"{f['MAE']:.2f}", ha="center", fontsize=9)
ax.set_ylabel("MAE at 10 m [K]"); ax.set_title("Neuchâtel (held out): variants", fontsize=11); ax.set_ylim(0, 3.2)
ax = fig.add_subplot(2, 3, 6); c_ = np.load(D / "chur/base_lrk.npz")["transform"]; a = np.load(D / "runs/CHUR/features_10m_X_E8p.npz")["pet"]
im = ax.imshow(np.ma.masked_invalid(a), cmap=cmap, norm=norm, extent=[c_[2], c_[2] + a.shape[1] * 10, c_[5] - a.shape[0] * 10, c_[5]])
ax.set_title("Chur, E8p (no official map available)", fontsize=11); ax.set_xticks([]); ax.set_yticks([])
fig.colorbar(im, ax=fig.axes, shrink=0.6, label="PET 14:00 [°C]")
fig.suptitle("Swiss pilot: physics PET 14:00 at 10 m, trained on Zurich + Münchenstein, tested in Neuchâtel", fontsize=13)
fig.savefig(REPO / "results/pilot_neuchatel_chur.png", dpi=110, bbox_inches="tight")
