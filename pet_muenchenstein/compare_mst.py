#!/usr/bin/env python3
"""Münchenstein: compare three PET maps (14 h) - canton BL (GEO-NET/FITNAH-3D 2020, 10 m, 14 legend classes),
own physics E6 with the Zurich parameters (E6ZH, nothing fitted in BL) and own physics tuned on 70 % of the
Münchenstein points (E6BL). Same metrics as the Zurich short report, adapted to a classed reference:
  - the canton value of a cell is its class (lower, upper]; continuous metrics use the class midpoint,
    "correct" = own value inside the canton's class interval, interval error = distance to that interval
  - heat-stress groups of the canton legend: none <= 23, slight 23-27, moderate 27-35, strong 35-41, extreme > 41
Evaluated on (a) the 30 % test points (independent for both maps; E6BL was tuned on the 70 %),
(b) every cell (independent for E6ZH only). Tests on spaced points (>= 50 m), statistical models as benchmark.
Usage: compare_mst.py <base_lrk.npz> <points dir> <E6ZH pattern> <E6BL pattern> <out dir>"""
import json, sys
from pathlib import Path
import numpy as np
from scipy import stats
from sklearn.metrics import roc_auc_score, cohen_kappa_score
from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor, RandomForestClassifier, HistGradientBoostingClassifier
from scipy.stats import rankdata
import elapid
sys.path.insert(0, "/home/user/Geodaten-in-Gemeinden/pet_zuerich/model")
from metrics_lib import c_index, agg_mean, feature_matrix

BASE, PTS = np.load(sys.argv[1]), Path(sys.argv[2]); PAT = {"E6ZH": sys.argv[3], "E6BL": sys.argv[4]}
OUT = Path(sys.argv[5]); OUT.mkdir(parents=True, exist_ok=True)
GROUPS = [23, 27, 35, 41]          # canton legend: Keine | Schwache | Mässige | Starke | Extreme Wärmebelastung
EDGES = [14, 20, 22, 23, 24, 25, 27, 33, 35, 37, 38, 39, 40, 41, 44]
CLS = {1: "sealed / open", 2: "lawn", 3: "water", 4: "trees", 5: "tracks", 6: "bushes", 9: "buildings"}


def ref_layers(s):
    f = s // 5 * 2 if s >= 5 else 1
    f = int(s / 2.5)
    city = agg_mean(BASE["city"].astype(np.float32), f) >= 0.5
    if s == 10:                                  # native grid: exact class
        g = lambda k: BASE[k][::4, ::4][: city.shape[0], : city.shape[1]]
        return g("ref_pet"), g("ref_lo"), g("ref_hi"), city
    m = agg_mean(BASE["ref_pet"], f)             # coarser: mean of midpoints, interval = mean of bounds
    return m, agg_mean(BASE["ref_lo"], f), agg_mean(BASE["ref_hi"], f), city


def m_all(mid, lo, hi, p):
    e = p - mid; ae = np.abs(e)
    ie = np.where(p < lo, lo - p, np.where(p > hi, p - hi, 0.0))          # distance to the canton interval
    gy, gp = np.digitize(mid, GROUPS, right=True), np.digitize(p, GROUPS, right=True)
    d = dict(n=int(mid.size), in_canton_class=float((ie == 0).mean()), within_1K_of_class=float((ie <= 1).mean()),
             within_2K_of_class=float((ie <= 2).mean()), same_heat_group=float((gy == gp).mean()),
             within_1_group=float((np.abs(gy - gp) <= 1).mean()),
             MAE=float(ae.mean()), MAE_interval=float(ie.mean()), RMSE=float(np.sqrt((e ** 2).mean())), bias=float(e.mean()),
             R2=float(1 - (e ** 2).sum() / ((mid - mid.mean()) ** 2).sum()), r=float(np.corrcoef(mid, p)[0, 1]),
             spearman=float(stats.spearmanr(mid, p)[0]), C_index=c_index(mid, p))
    sy, sp = mid.std(), p.std(); d["lin_ccc"] = float(2 * d["r"] * sy * sp / (sy ** 2 + sp ** 2 + (mid.mean() - p.mean()) ** 2))
    for k, (lab, sc) in {"AUC_ge35": (mid > 35, p), "AUC_ge41": (mid > 41, p), "AUC_cool_le23": (mid <= 23, -p)}.items():
        d[k] = float(roc_auc_score(lab, sc)) if 0 < lab.mean() < 1 else None
    d["kappa_quadratic_groups"] = float(cohen_kappa_score(gy, gp, weights="quadratic"))
    d["loss_Huber_1K"] = float(np.where(ae <= 1, 0.5 * e ** 2, ae - 0.5).mean()); d["loss_MSE"] = float((e ** 2).mean())
    d["loss_heatwarning"] = float((np.where((mid > 35) & (e < 0), 3.0, 1.0) * e ** 2).mean())
    d["loss_ordinal_groups"] = float(np.abs(gy - gp).mean())
    d["confusion_groups"] = [[int(((gy == i) & (gp == j)).sum()) for j in range(5)] for i in range(5)]
    return d


def ceiling(mid, lo, hi):
    """what a perfect continuous map could reach against class midpoints (true PET uniform within the class)"""
    w = hi - lo; within = (w ** 2 / 12).mean()
    return dict(R2_max=float(1 - within / mid.var()), MAE_floor=float((w / 4).mean()), RMSE_floor=float(np.sqrt(within)))


def anova_oneway(y, g):
    gs = [y[g == k] for k in np.unique(g) if (g == k).sum() > 5]
    F, p = stats.f_oneway(*gs); ssb = sum(v.size * (v.mean() - y.mean()) ** 2 for v in gs)
    return dict(F=float(F), p=float(p), eta2=float(ssb / ((y - y.mean()) ** 2).sum()))


def ols_ss(X, y):
    b, *_ = np.linalg.lstsq(X, y, rcond=None); r = y - X @ b; return float(r @ r)


def anova_twoway(ys, g):
    """PET ~ map + class + map:class (type II), maps stacked. ys: {map: values at the same points}"""
    names = list(ys); y = np.concatenate([ys[k] for k in names]); gg = np.concatenate([g] * len(names))
    mm = np.concatenate([np.full(g.size, i) for i in range(len(names))])
    ks = [k for k in np.unique(g) if (g == k).sum() > 5]; keep = np.isin(gg, ks); y, gg, mm = y[keep], gg[keep], mm[keep]
    one = np.ones((y.size, 1)); C = np.column_stack([(gg == k) for k in ks[1:]]).astype(float)
    M = np.column_stack([(mm == i) for i in range(1, len(names))]).astype(float)
    I = np.column_stack([C[:, [a]] * M[:, [b]] for a in range(C.shape[1]) for b in range(M.shape[1])])
    full = np.hstack([one, M, C, I]); ssf = ols_ss(full, y); dfr = y.size - full.shape[1]; sst = float(((y - y.mean()) ** 2).sum())
    add = ols_ss(np.hstack([one, M, C]), y); res = {}
    for name, ss, df in [("map", ols_ss(np.hstack([one, C]), y) - add, M.shape[1]), ("class", ols_ss(np.hstack([one, M]), y) - add, C.shape[1]),
                         ("map x class", add - ssf, I.shape[1])]:
        F = (ss / df) / (ssf / dfr)
        res[name] = dict(F=float(F), p=float(stats.f.sf(F, df, dfr)), partial_eta2=float(ss / (ss + ssf)), share_of_total=float(ss / sst))
    res["residual"] = dict(share_of_total=float(ssf / sst)); return res


R = {}
for s in (10, 100):
    mid, lo, hi, city = ref_layers(s)
    P = {k: np.load(v.format(s=s))["pet"] for k, v in PAT.items()}
    h, w = P["E6ZH"].shape; mid, lo, hi, city = mid[:h, :w], lo[:h, :w], hi[:h, :w], city[:h, :w]
    ok = city & np.isfinite(mid) & np.isfinite(P["E6ZH"]) & np.isfinite(P["E6BL"])
    pts = np.load(PTS / f"points_{s}m.npz"); rr, cc = pts["rr"], pts["cc"]; k = ok[rr, cc]
    rr, cc, te, teb = rr[k], cc[k], pts["is_test"][k], pts["is_test_block"][k]
    d = dict(ceiling_all_cells=ceiling(mid[ok], lo[ok], hi[ok]),
             all_cells={m: m_all(mid[ok], lo[ok], hi[ok], P[m][ok]) for m in P},
             test_points={m: m_all(mid[rr, cc][te], lo[rr, cc][te], hi[rr, cc][te], P[m][rr, cc][te]) for m in P},
             train_points={m: m_all(mid[rr, cc][~te], lo[rr, cc][~te], hi[rr, cc][~te], P[m][rr, cc][~te]) for m in P},
             block_test_points={m: m_all(mid[rr, cc][teb], lo[rr, cc][teb], hi[rr, cc][teb], P[m][rr, cc][teb]) for m in P})
    # statistical benchmark (trained on the 70 %, same inputs as the ensemble)
    X = feature_matrix(dict(np.load(PAT["E6ZH"].format(s=s))), rr, cc); y = mid[rr, cc]; hot = (y > 35).astype(int)
    rf = RandomForestRegressor(300, min_samples_leaf=5, max_features=0.33, n_jobs=4, random_state=0).fit(X[~te], y[~te])
    gb = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.06, max_leaf_nodes=31, min_samples_leaf=40,
                                       l2_regularization=1.0, random_state=0).fit(X[~te], y[~te])
    pens = (rf.predict(X[te]) + gb.predict(X[te])) / 2
    d["test_points"]["Statistics_RF_GB"] = m_all(y[te], lo[rr, cc][te], hi[rr, cc][te], pens)
    sc = {}
    for nm, mdl in [("RF", RandomForestClassifier(300, min_samples_leaf=5, max_features=0.33, n_jobs=4, random_state=0)),
                    ("GB", HistGradientBoostingClassifier(max_iter=300, learning_rate=0.06, max_leaf_nodes=31, min_samples_leaf=40,
                                                          l2_regularization=1.0, random_state=0))]:
        sc[nm] = mdl.fit(X[~te], hot[~te]).predict_proba(X[te])[:, 1]
    me = elapid.MaxentModel(feature_types=["linear", "quadratic", "hinge"], beta_multiplier=1.5, n_cpus=4, random_state=0)
    sc["MaxEnt"] = np.asarray(me.fit(X[~te], hot[~te]).predict(X[te])).ravel()
    d["hot35_AUC_test"] = {k: float(roc_auc_score(hot[te], v)) for k, v in sc.items()}
    d["hot35_AUC_test"]["ENS"] = float(roc_auc_score(hot[te], np.mean([rankdata(v) for v in sc.values()], axis=0)))
    d["hot35_AUC_test"].update({m: float(roc_auc_score(hot[te], P[m][rr, cc][te])) for m in P})
    # tests on all spaced points
    yy = mid[rr, cc]; g = np.load(PAT["E6ZH"].format(s=s))["cls"][rr, cc]
    T = {}
    for m in P:
        ee = P[m][rr, cc] - yy
        T[m] = dict(paired_t_p=float(stats.ttest_rel(P[m][rr, cc], yy).pvalue),
                    TOST_pm1K_p=float(max(stats.ttest_1samp(ee, -1, alternative="greater").pvalue,
                                          stats.ttest_1samp(ee, 1, alternative="less").pvalue)),
                    levene_p=float(stats.levene(yy, P[m][rr, cc]).pvalue), sd_canton=float(yy.std()), sd_own=float(P[m][rr, cc].std()),
                    ks_D=float(stats.ks_2samp(yy, P[m][rr, cc]).statistic),
                    anova_error_by_class=anova_oneway(ee, g),
                    bias_by_class={CLS.get(int(q), str(q)): float(ee[g == q].mean()) for q in np.unique(g) if (g == q).mean() > 0.01})
    T["anova_twoway_pet_map_class"] = anova_twoway({"canton": yy, "E6ZH": P["E6ZH"][rr, cc], "E6BL": P["E6BL"][rr, cc]}, g)
    a1 = np.abs(P["E6ZH"][rr, cc][te] - yy[te]); a2 = np.abs(P["E6BL"][rr, cc][te] - yy[te])
    T["E6BL_vs_E6ZH_abs_error_test_wilcoxon_p"] = float(stats.wilcoxon(a1, a2).pvalue)
    T["n_points"] = int(rr.size)
    d["tests_spaced_points"] = T
    R[f"{s}m"] = d
    for part in ("test_points", "all_cells"):
        for m, v in d[part].items():
            print(f"{s:>3} m {part:11s} {m:17s} n={v['n']:6d} inClass={v['in_canton_class']:.3f} ±1K={v['within_1K_of_class']:.3f} "
                  f"group={v['same_heat_group']:.3f} MAE={v['MAE']:.2f} MAEint={v['MAE_interval']:.2f} R2={v['R2']:.3f} bias={v['bias']:+.2f} "
                  f"C={v['C_index']:.3f} AUC35={v['AUC_ge35']:.3f} AUC41={v['AUC_ge41'] or float('nan'):.3f} kw={v['kappa_quadratic_groups']:.3f} "
                  f"Huber={v['loss_Huber_1K']:.2f} heatw={v['loss_heatwarning']:.1f}", flush=True)
    print(s, "ceiling", d["ceiling_all_cells"], "hot35 AUC", {k: round(v, 3) for k, v in d["hot35_AUC_test"].items()})
json.dump(R, open(OUT / "compare_three_maps.json", "w"), indent=1)

# figure: maps (10 m) + error maps + group confusion + metric bars
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm, TwoSlopeNorm
INK2 = "#666666"
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": INK2, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.labelcolor": INK2, "font.size": 10})
LEGC = np.array([(0, 0, 254), (46, 70, 255), (59, 124, 254), (56, 179, 255), (31, 236, 255), (56, 255, 221), (157, 255, 168),
                 (201, 254, 120), (236, 255, 65), (255, 238, 0), (255, 190, 0), (255, 139, 0), (255, 85, 0), (254, 0, 0)]) / 255
cmap, norm = ListedColormap(LEGC), BoundaryNorm(EDGES, 14)
mid, lo, hi, city = ref_layers(10); P = {k: np.load(v.format(s=10))["pet"] for k, v in PAT.items()}
h, w = P["E6ZH"].shape; mid, city = mid[:h, :w], city[:h, :w]
fig, axs = plt.subplots(2, 3, figsize=(17, 12))
for ax, arr, t in [(axs[0, 0], mid, "Canton BL (FITNAH-3D 2020), PET 14 h"), (axs[0, 1], P["E6ZH"], "Own physics E6, Zurich parameters"),
                   (axs[0, 2], P["E6BL"], "Own physics E6-BL, tuned on 70 % of Münchenstein")]:
    ax.set_facecolor("#dddddd"); im = ax.imshow(np.where(city, arr, np.nan), cmap=cmap, norm=norm, interpolation="nearest")
    ax.set_axis_off(); ax.set_title(t, loc="left")
fig.colorbar(im, ax=axs[0, :], shrink=0.6, ticks=EDGES, label="PET [°C] (canton legend classes)")
for ax, m in [(axs[1, 0], "E6ZH"), (axs[1, 1], "E6BL")]:
    ax.set_facecolor("#dddddd")
    im2 = ax.imshow(np.where(city, P[m] - mid, np.nan), cmap="RdBu_r", norm=TwoSlopeNorm(0, -10, 10), interpolation="nearest")
    ax.set_axis_off(); ax.set_title(f"{m} − canton (class midpoint) [K]", loc="left")
fig.colorbar(im2, ax=axs[1, :2], shrink=0.6)
ax = axs[1, 2]; keys = ["in_canton_class", "within_1K_of_class", "same_heat_group", "R2", "C_index", "AUC_ge35"]
lab = ["inside canton class", "within 1 K of class", "same heat-stress group", "R²", "C-index", "AUC PET > 35"]
col = {"E6ZH": "#257de0", "E6BL": "#f2a600", "Statistics_RF_GB": "#6a4ce2"}
tp = R["10m"]["test_points"]
for i, m in enumerate(["E6ZH", "E6BL", "Statistics_RF_GB"]):
    ax.barh(np.arange(len(keys)) + (i - 1) * 0.27, [tp[m][k] for k in keys], 0.25, color=col[m], label=m)
ax.set_yticks(range(len(keys)), lab); ax.invert_yaxis(); ax.set_xlim(0, 1); ax.legend(frameon=False, fontsize=8, loc="lower right")
ax.set_title("10 m, 30 % test points", loc="left"); ax.grid(axis="x", color="#e5e5e5", lw=.6); ax.set_axisbelow(True)
plt.savefig(OUT / "muenchenstein_three_maps.png", dpi=90, bbox_inches="tight")
print("ok")
