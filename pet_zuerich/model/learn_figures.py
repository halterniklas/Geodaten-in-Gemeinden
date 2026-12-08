#!/usr/bin/env python3
"""Figures for learn_eval.py results. Usage: learn_figures.py <eval_dir> <out_dir>"""
import json, sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm
import numpy as np

E, OUT = Path(sys.argv[1]), Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
R = json.load(open(E / "learn_eval_results.json"))
INK, INK2 = "#191919", "#666666"
COL = {"phys_A": "#257de0", "phys_B": "#f47230", "phys_C": "#00b894", "L1_ridge": "#f2a600", "L2_hgb": "#ee7fac"}
LBL = {"phys_A": "Physics A (NDVI trees)", "phys_B": "Physics B (LFI trees + tracks)", "phys_C": "Physics C (B + LST/water Ta)",
       "L1_ridge": "L1 new linear weights", "L2_hgb": "L2 gradient boosting"}
plt.rcParams.update({"axes.edgecolor": INK2, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.spines.top": False, "axes.spines.right": False, "font.size": 10})

# --- 1 metrics by scale (block-CV pooled test) + west/east holdout
sc = ["5m", "10m", "100m"]; models = list(COL)
panels = [("R2", "R² (block-CV test)", R, "cv_pooled_test"), ("AUC_stark_35", "ROC-AUC PET ≥ 35 °C (block-CV test)", R, "cv_pooled_test"),
          ("kappa_quadratic", "VDI classes, quadratic κ (block-CV test)", R, "cv_pooled_test"), ("R2", "R² west→east holdout (test)", R, "holdout")]
fig, axs = plt.subplots(1, 4, figsize=(20, 4.6))
x = np.arange(len(sc)); bw = 0.16
for ax, (k, title, _, src) in zip(axs, panels):
    for i, m in enumerate(models):
        if src == "cv_pooled_test":
            v = [R[s]["cv_pooled_test"][m][k] for s in sc]
        else:
            v = [R[s]["splits"]["holdout_west_east"][m]["test"][k] for s in sc]
        ax.bar(x + (i - 2) * bw, v, bw - 0.02, color=COL[m], label=LBL[m])
    ax.set_xticks(x, ["5 m", "10 m", "100 m (native run)"]); ax.set_title(title, color=INK, loc="left")
    ax.set_ylim(min(0, ax.get_ylim()[0]), 1); ax.axhline(0, color=INK2, lw=.6); ax.grid(axis="y", color="#e5e5e5", lw=.6); ax.set_axisbelow(True)
axs[0].legend(loc="lower left", frameon=False, fontsize=8)
plt.savefig(OUT / "metrics_by_scale.png", dpi=110, bbox_inches="tight"); plt.close()

# --- 2 maps at 10 m: canton, physics C, L2 out-of-fold, errors
z = np.load(E / "oof_10m.npz"); h, w = z["shape"]
def grid(v):
    g = np.full((h, w), np.nan, np.float32); g[z["rr"], z["cc"]] = v; return g
Y, P, L2 = grid(z["y"]), grid(z["phys_C"]), grid(z["L2"])
fig, axs = plt.subplots(1, 5, figsize=(30, 6.5))
for ax, arr, t, kw in [(axs[0], Y, "Canton FITNAH-3D (10 m)", dict(cmap="inferno", vmin=18, vmax=48)),
                       (axs[1], P, "Own physics C", dict(cmap="inferno", vmin=18, vmax=48)),
                       (axs[2], L2, "L2 boosting, out-of-fold (block never seen)", dict(cmap="inferno", vmin=18, vmax=48)),
                       (axs[3], P - Y, "Error physics C − canton", dict(cmap="RdBu_r", norm=TwoSlopeNorm(0, -12, 12))),
                       (axs[4], L2 - Y, "Error L2 − canton", dict(cmap="RdBu_r", norm=TwoSlopeNorm(0, -12, 12)))]:
    ax.set_facecolor("#dddddd"); im = ax.imshow(arr, interpolation="nearest", **kw); ax.set_axis_off(); ax.set_title(t, color=INK, loc="left")
    plt.colorbar(im, ax=ax, shrink=.7, label="PET [°C]" if "Error" not in t else "ΔPET [K]")
plt.savefig(OUT / "maps_10m_oof.png", dpi=70, bbox_inches="tight"); plt.close()

# --- 3 land-cover confusion (5 m, variant A vs B/C), row-normalised
names = ["sealed", "lawn/open", "water", "tree", "track", "building"]
fig, axs = plt.subplots(1, 2, figsize=(13, 5.4))
for ax, v in zip(axs, ["A", "C"]):
    cm = R["5m"]["misclassification"][v]["confusion_canton_rows_own_cols"]
    M = np.array([[cm[a][b] for b in cm[a]] for a in cm], float)[:5, :5]
    Mn = M / M.sum(1, keepdims=True)
    ax.imshow(Mn, cmap="Blues", vmin=0, vmax=1)
    for i in range(5):
        for j in range(5):
            ax.text(j, i, f"{Mn[i, j]*100:.0f}", ha="center", va="center", color="#ffffff" if Mn[i, j] > .55 else INK, fontsize=10)
    ax.set_xticks(range(5), names[:5]); ax.set_yticks(range(5), names[:5])
    ax.set_xlabel("own classification"); ax.set_ylabel("canton land use (FITNAH)")
    ax.set_title(f"Variant {v}: agreement {R['5m']['misclassification'][v]['landcover_agreement']*100:.0f} % (row %)", color=INK, loc="left")
plt.savefig(OUT / "landcover_confusion_5m.png", dpi=110, bbox_inches="tight"); plt.close()
print("ok")
