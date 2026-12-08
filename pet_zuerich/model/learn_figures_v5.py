#!/usr/bin/env python3
"""Figures for v5. Usage: learn_figures_v5.py <ens dir> <final_results.json> <base_lrk.npz> <out dir>"""
import json, sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from metrics_lib import reference

ENS, FIN, BASE, OUT = Path(sys.argv[1]), sys.argv[2], sys.argv[3], Path(sys.argv[4]); OUT.mkdir(parents=True, exist_ok=True)
E = json.load(open(ENS / "ensemble_results.json")); F = json.load(open(FIN))
INK, INK2 = "#191919", "#666666"
MC = {"RF": "#257de0", "GB": "#f47230", "MaxEnt": "#00b894"}
plt.rcParams.update({"axes.edgecolor": INK2, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.spines.top": False, "axes.spines.right": False, "font.size": 10})
GN = {"radiation_geometry": "radiation /\nshading", "vegetation": "vegetation", "water": "water", "building_form": "buildings",
      "sealing_tracks": "sealing /\ntracks", "surface_temp_terrain": "LST /\nterrain", "wind": "wind", "landcover_class": "class"}

# 1 grouped importance per model, with consensus and outlier marks (5 m)
tg = [("resid", "Error of physics E (canton − E), continuous"), ("hot35", "Canton PET ≥ 35 °C"),
      ("E_toocool", "Physics E > 3 K too cool"), ("E_toowarm", "Physics E > 3 K too warm")]
fig, axs = plt.subplots(1, 4, figsize=(24, 4.8), sharey=True)
for ax, (t, title) in zip(axs, tg):
    d = E["5m"]["targets"][t]["importance_groups"]; groups = list(GN)
    models = list(d["share"]); bw = 0.8 / len(models)
    for i, m in enumerate(models):
        v = [d["share"][m][g] for g in groups]
        bars = ax.bar(np.arange(len(groups)) + (i - (len(models) - 1) / 2) * bw, v, bw * 0.92, color=MC[m], label=m)
        for b, g in zip(bars, groups):
            if m in d["outliers"].get(g, []):
                b.set_hatch("///"); b.set_edgecolor("#ffffff")
    ax.scatter(np.arange(len(groups)), [d["consensus_share"][g] for g in groups], marker="_", s=500, color=INK, zorder=5, label="consensus")
    ax.set_xticks(range(len(groups)), [GN[g] for g in groups], fontsize=8); ax.set_title(title, loc="left", color=INK)
    ax.grid(axis="y", color="#e5e5e5", lw=.6); ax.set_axisbelow(True)
axs[0].set_ylabel("share of permutation importance"); axs[0].legend(frameon=False, fontsize=8)
fig.text(0.5, -0.04, "hatched = outlier (differs from the two other models, excluded from the consensus); 5 m, training points, 5-fold CV",
         ha="center", color=INK2)
plt.savefig(OUT / "importance_groups_5m.png", dpi=110, bbox_inches="tight"); plt.close()

# 2 ALE effects on the error of physics E (5 m)
C = json.load(open(ENS / "ale_curves_5m.json"))
feats = [("sun_p", "person sunlit (0-1)"), ("wind", "wind 1.1 m [m/s]"), ("d_in", "distance inside canopy [m]"),
         ("d_out", "distance outside canopy [m]"), ("logA", "log10 canopy area within 300 m [m²]"), ("d_water", "distance to water [m]"),
         ("lst", "Landsat LST [°C]"), ("f_bush_50", "bush share within 50 m"), ("ndvi", "NDVI")]
fig, axs = plt.subplots(2, 9, figsize=(30, 6.5))
for j, (v, lab) in enumerate(feats):
    for row, t in enumerate(["resid", "E_toocool"]):
        ax = axs[row, j]; cv = C.get(f"{t}|{v}", {})
        for m, c in cv.items():
            ax.plot(c["x"], c["ale"], "-o", ms=3, lw=2, color=MC[m], label=m)
        ax.axhline(0, color=INK2, lw=.6); ax.set_xlabel(lab, fontsize=8)
        if v in ("d_out", "d_water", "d_in"):
            ax.set_xscale("symlog", linthresh=10)
        if j == 0:
            ax.set_ylabel("ALE: Δ(canton − E) [K]" if t == "resid" else "ALE: Δ P(E too cool)")
axs[0, 0].legend(frameon=False, fontsize=8)
fig.suptitle("Accumulated local effects on the error of physics E (5 m, training points). Positive = canton warmer than E → E too cool there",
             x=0.01, ha="left", color=INK)
plt.savefig(OUT / "ale_error_effects_5m.png", dpi=90, bbox_inches="tight"); plt.close()

# 3 final test metrics
PH = {"E": "#257de0", "E1": "#f47230", "E4": "#00b894", "E6": "#f2a600"}
ML = {"ENS_pet": "#6a4ce2", "GB_hybrid_pet": "#ee7fac"}
lbl = {"E": "Physics E (v4)", "E1": "E1 patch cooling", "E4": "E4 + water", "E6": "E6 ensemble-informed physics",
       "ENS_pet": "Statistics: RF+GB ensemble", "GB_hybrid_pet": "Hybrid: GB with E6 physics inputs"}
sc = ["5m", "10m", "100m"]
fig, axs = plt.subplots(1, 4, figsize=(22, 4.8))
for ax, (k, title) in zip(axs, [("R2", "R² ↑"), ("C_index", "C-index ↑"), ("loss_Huber_1K", "Huber loss δ=1 K ↓"), ("AUC_stark_35", "AUC PET ≥ 35 °C ↑")]):
    series = [(m, [F["physics_test"][s][m][k] for s in sc], c) for m, c in PH.items()] + \
             [(m, [F["statistics"][s]["is_test"][m][k] for s in sc], c) for m, c in ML.items()]
    bw = 0.8 / len(series)
    for i, (m, v, c) in enumerate(series):
        ax.bar(np.arange(3) + (i - (len(series) - 1) / 2) * bw, v, bw * 0.92, color=c, label=lbl[m])
    ax.set_xticks(range(3), ["5 m", "10 m", "100 m"]); ax.set_title(f"{title} – 30 % test points", loc="left", color=INK)
    if k == "C_index":
        ax.set_ylim(0.5, 1)
    ax.grid(axis="y", color="#e5e5e5", lw=.6); ax.set_axisbelow(True)
h_, l_ = axs[0].get_legend_handles_labels()
fig.legend(h_, l_, loc="lower center", ncol=6, frameon=False, bbox_to_anchor=(0.5, -0.08))
plt.savefig(OUT / "final_test_metrics.png", dpi=110, bbox_inches="tight"); plt.close()

# 4 error maps 10 m: E vs E6
b = np.load(BASE); ref, city = reference(b, 10)
pe = np.load("/home/user/data/pet3/feat/features_10m_E.npz")["pet"]; p6 = np.load("/home/user/data/pet5/feat/features_10m_X_E6.npz")["pet"]
h, w = pe.shape; ref, city = ref[:h, :w], city[:h, :w]
fig, axs = plt.subplots(1, 3, figsize=(21, 6.6))
for ax, arr, t, kw in [(axs[0], np.where(city, p6, np.nan), "Physics E6 (10 m)", dict(cmap="inferno", vmin=18, vmax=48)),
                       (axs[1], np.where(city, pe - ref, np.nan), "Error E (v4) − canton", dict(cmap="RdBu_r", norm=TwoSlopeNorm(0, -12, 12))),
                       (axs[2], np.where(city, p6 - ref, np.nan), "Error E6 (v5) − canton", dict(cmap="RdBu_r", norm=TwoSlopeNorm(0, -12, 12)))]:
    ax.set_facecolor("#dddddd"); im = ax.imshow(arr, interpolation="nearest", **kw); ax.set_axis_off(); ax.set_title(t, loc="left", color=INK)
    plt.colorbar(im, ax=ax, shrink=.7)
plt.savefig(OUT / "maps_10m_E_vs_E6.png", dpi=70, bbox_inches="tight"); plt.close()
print("ok")
