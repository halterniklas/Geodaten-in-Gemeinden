#!/usr/bin/env python3
"""Figures for learn_eval.py results (v4). Usage: learn_figures.py <eval_dir> <base_lrk.npz> <out_dir>"""
import json, sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm, ListedColormap
import numpy as np

E, BASE, OUT = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]); OUT.mkdir(parents=True, exist_ok=True)
R = json.load(open(E / "learn_eval_results.json"))
INK, INK2 = "#191919", "#666666"
COL = {"phys_B": "#257de0", "phys_C": "#f47230", "phys_D": "#00b894", "phys_E": "#f2a600", "phys_F": "#ee7fac",
       "L1_F": "#008a17", "L2_F": "#6a4ce2"}
LBL = {"phys_B": "Physics B (LFI trees)", "phys_C": "Physics C (B + LST)", "phys_D": "Physics D (habitat-map trees+bushes)",
       "phys_E": "Physics E (D + evaporative cooling)", "phys_F": "Physics F (LFI∪habitat + LST + evap.)",
       "L1_F": "L1 new linear weights (F inputs)", "L2_F": "L2 gradient boosting (F inputs)"}
plt.rcParams.update({"axes.edgecolor": INK2, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.spines.top": False, "axes.spines.right": False, "font.size": 10})

sc = ["5m", "10m", "100m"]; models = list(COL)
panels = [("R2", "R² (block-CV test) ↑", "cv"), ("C_index", "C-index, all cell pairs (block-CV test) ↑", "cv"),
          ("loss_Huber_1K", "Huber loss δ=1 K (block-CV test) ↓", "cv"), ("R2", "R² west→east holdout (test) ↑", "ho")]
fig, axs = plt.subplots(1, 4, figsize=(22, 4.8))
x = np.arange(len(sc)); bw = 0.12
for ax, (k, title, src) in zip(axs, panels):
    for i, m in enumerate(models):
        v = [R[s]["cv_pooled_test"][m][k] if src == "cv" else R[s]["splits"]["holdout_west_east"][m]["test"][k] for s in sc]
        ax.bar(x + (i - 3) * bw, v, bw - 0.015, color=COL[m], label=LBL[m])
    ax.set_xticks(x, ["5 m", "10 m", "100 m (native run)"]); ax.set_title(title, color=INK, loc="left")
    if k == "C_index":
        ax.set_ylim(0.5, 1)
    elif k == "R2":
        ax.set_ylim(0, 1)
    ax.grid(axis="y", color="#e5e5e5", lw=.6); ax.set_axisbelow(True)
h_, l_ = axs[0].get_legend_handles_labels(); fig.legend(h_, l_, loc="lower center", ncol=4, frameon=False, fontsize=9, bbox_to_anchor=(0.5, -0.12))
plt.savefig(OUT / "metrics_by_scale.png", dpi=110, bbox_inches="tight"); plt.close()

# maps at 10 m: canton, physics C / E errors
z = np.load(E / "oof_10m.npz"); h, w = z["shape"]
def grid(v):
    g = np.full((h, w), np.nan, np.float32); g[z["rr"], z["cc"]] = v; return g
Y = grid(z["y"])
fig, axs = plt.subplots(1, 4, figsize=(26, 6.5))
for ax, arr, t, kw in [(axs[0], Y, "Canton FITNAH-3D (10 m)", dict(cmap="inferno", vmin=18, vmax=48)),
                       (axs[1], grid(z["phys_E"]), "Own physics E (habitat-map trees + evaporative cooling)", dict(cmap="inferno", vmin=18, vmax=48)),
                       (axs[2], grid(z["phys_C"]) - Y, "Error physics C (v3) − canton", dict(cmap="RdBu_r", norm=TwoSlopeNorm(0, -12, 12))),
                       (axs[3], grid(z["phys_E"]) - Y, "Error physics E (v4) − canton", dict(cmap="RdBu_r", norm=TwoSlopeNorm(0, -12, 12)))]:
    ax.set_facecolor("#dddddd"); im = ax.imshow(arr, interpolation="nearest", **kw); ax.set_axis_off(); ax.set_title(t, color=INK, loc="left")
    plt.colorbar(im, ax=ax, shrink=.7, label="ΔPET [K]" if "Error" in t else "PET [°C]")
plt.savefig(OUT / "maps_10m.png", dpi=70, bbox_inches="tight"); plt.close()

# tree maps zoom (2.5 m): canton trees vs LFI vs habitat map, Altstadt/Bahnhofstrasse + Seefeld
b = np.load(BASE); T = b["transform"]
x0, y1, x1, y0 = 2682600, 1248000, 2683800, 1246800
c0, r0 = int((x0 - T[2]) / 2.5), int((T[5] - y1) / 2.5); c1, r1 = int((x1 - T[2]) / 2.5), int((T[5] - y0) / 2.5)
sl = (slice(r0, r1), slice(c0, c1))
canton = np.isin(b["ref_lu"][sl], [24, 25, 26]); bld = b["building"][sl] >= 0.5
lfi = b["vhm_cover"][sl] >= 0.5; lrk = (b["lrk_forest"][sl] + b["lrk_tree"][sl]) >= 0.5; bush = b["lrk_bush"][sl] >= 0.5
def cat(pred):   # 0 none, 1 both, 2 only own (false), 3 only canton (missed), 4 building
    o = np.zeros(pred.shape, np.uint8); o[pred & canton] = 1; o[pred & ~canton] = 2; o[~pred & canton] = 3; o[bld] = 4; return o
cm = ListedColormap(["#ffffff", "#008a17", "#f47230", "#257de0", "#bbbbbb"])
fig, axs = plt.subplots(1, 3, figsize=(21, 7.4))
for ax, (pred, t) in zip(axs, [(lfi, "LFI lidar vegetation height ≥ 3 m"), (lrk, "Habitat map: trees + forest"),
                               (lrk | bush, "Habitat map: trees + forest + bushes")]):
    ax.imshow(cat(pred), cmap=cm, vmin=-0.5, vmax=4.5, interpolation="nearest"); ax.set_axis_off(); ax.set_title(t, color=INK, loc="left")
from matplotlib.patches import Patch
fig.legend(handles=[Patch(color=c, label=l) for c, l in zip(["#008a17", "#f47230", "#257de0", "#bbbbbb"],
           ["tree in both", "tree only in own layer", "tree only in canton land use (missed)", "building"])],
           loc="lower center", ncol=4, frameon=False)
plt.savefig(OUT / "treemaps_zoom_altstadt.png", dpi=80, bbox_inches="tight"); plt.close()
print("ok")
