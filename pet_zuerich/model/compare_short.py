#!/usr/bin/env python3
"""Short statistical comparison: own PET (physics E6, v5) vs. canton ZH Klimamodell 2024,
Klimaanalysekarte Tag – Status quo, Wärmebelastung PET 14 Uhr (WCS coverage waermebelastung-tag-status-quo).

Every cell inside the city where both maps have a value (5 m, 10 m, 100 m; the canton map aggregated by mean).
Significance tests on spaced points (>= 50 m apart, from learn_ens.py) to limit spatial autocorrelation.
Usage: compare_short.py <base_lrk.npz> <points dir> <out dir>
"""
import json, sys
from pathlib import Path
import numpy as np
from scipy import stats
sys.path.insert(0, str(Path(__file__).parent))
from metrics_lib import metrics, reference, VDI

BASE, PTS, OUT = np.load(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]); OUT.mkdir(parents=True, exist_ok=True)
E6 = "/home/user/data/pet5/feat/features_{s}m_X_E6.npz"
CLS = {1: "sealed / open", 2: "lawn", 3: "water", 4: "trees", 5: "tracks", 6: "bushes", 9: "buildings"}


def anova_oneway(y, g):
    """One-way ANOVA of y over groups g: F, p, eta² (share of variance explained by the group)."""
    groups = [y[g == k] for k in np.unique(g) if (g == k).sum() > 5]
    F, p = stats.f_oneway(*groups)
    ss_b = sum(v.size * (v.mean() - y.mean()) ** 2 for v in groups); ss_t = ((y - y.mean()) ** 2).sum()
    return dict(F=float(F), p=float(p), eta2=float(ss_b / ss_t), df_between=len(groups) - 1, df_within=int(y.size - len(groups)))


def ols_ss(X, y):
    b, *_ = np.linalg.lstsq(X, y, rcond=None); r = y - X @ b
    return float(r @ r)


def anova_twoway(y_ref, y_own, g):
    """Two-way ANOVA PET ~ map + class + map:class (type II, OLS with dummies), stacked long format.
    map effect = systematic level difference, interaction = the two maps rank the classes differently."""
    y = np.concatenate([y_ref, y_own]); m = np.r_[np.zeros(y_ref.size), np.ones(y_own.size)]
    ks = [k for k in np.unique(g) if (g == k).sum() > 5]; gg = np.concatenate([g, g])
    keep = np.isin(gg, ks); y, m, gg = y[keep], m[keep], gg[keep]
    C = np.column_stack([(gg == k).astype(float) for k in ks[1:]])
    one = np.ones((y.size, 1)); M = m[:, None]; I = C * M
    full = np.hstack([one, M, C, I]); ss_full = ols_ss(full, y); df_res = y.size - full.shape[1]
    ss_tot = float(((y - y.mean()) ** 2).sum()); res = {}
    for name, red, df in [("map", np.hstack([one, C]), 1), ("class", np.hstack([one, M]), len(ks) - 1),
                          ("map x class", np.hstack([one, M, C]), len(ks) - 1)]:
        ss_red = ols_ss(red, y) if name != "map x class" else ols_ss(red, y)
        ss = ss_red - (ols_ss(np.hstack([one, M, C]), y) if name != "map x class" else ss_full)
        F = (ss / df) / (ss_full / df_res)
        res[name] = dict(SS=ss, df=df, F=float(F), p=float(stats.f.sf(F, df, df_res)), partial_eta2=float(ss / (ss + ss_full)),
                         share_of_total_SS=float(ss / ss_tot))
    res["residual"] = dict(SS=ss_full, df=int(df_res), share_of_total_SS=float(ss_full / ss_tot))
    return res


R = {}
for s in (5, 10, 100):
    ref, city = reference(BASE, s)
    f = np.load(E6.format(s=s)); own, cls = f["pet"], f["cls"]
    h, w = own.shape; ref, city = ref[:h, :w], city[:h, :w]
    ok = city & np.isfinite(ref) & np.isfinite(own)
    y, p = ref[ok], own[ok]; e = p - y; ae = np.abs(e)
    d = dict(n_cells=int(ok.sum()), area_km2=float(ok.sum() * s * s / 1e6))
    d["all_cells"] = metrics(y, p)
    d["cells_correct"] = dict(same_VDI_class=float((np.digitize(y, VDI) == np.digitize(p, VDI)).mean()),
                              within_1_class=float((np.abs(np.digitize(y, VDI) - np.digitize(p, VDI)) <= 1).mean()),
                              within_2K=float((ae <= 2).mean()), within_4K=float((ae <= 4).mean()),
                              median_abs_error=float(np.median(ae)), p90_abs_error=float(np.percentile(ae, 90)))
    d["bland_altman"] = dict(bias=float(e.mean()), loa_low=float(e.mean() - 1.96 * e.std()), loa_high=float(e.mean() + 1.96 * e.std()))
    sy, sp = y.std(), p.std(); d["lin_ccc"] = float(2 * np.corrcoef(y, p)[0, 1] * sy * sp / (sy ** 2 + sp ** 2 + (y.mean() - p.mean()) ** 2))
    d["mean_std"] = dict(canton_mean=float(y.mean()), own_mean=float(p.mean()), canton_sd=float(sy), own_sd=float(sp))
    # confusion of VDI classes (rows canton, cols own)
    cy, cp = np.digitize(y, VDI), np.digitize(p, VDI)
    d["confusion_VDI"] = [[int(((cy == i) & (cp == j)).sum()) for j in range(6)] for i in range(6)]
    # per land-cover class
    c = cls[ok]
    d["by_class"] = {CLS.get(int(k), str(k)): dict(share=float((c == k).mean()), MAE=float(ae[c == k].mean()), bias=float(e[c == k].mean()))
                     for k in np.unique(c) if (c == k).mean() > 0.002}
    # significance on spaced points
    pt = np.load(PTS / f"points_{s}m.npz"); rr, cc = pt["rr"], pt["cc"]
    k = ok[rr, cc]; rr, cc = rr[k], cc[k]; yy, pp, gg = ref[rr, cc], own[rr, cc], cls[rr, cc]; ee = pp - yy
    t = stats.ttest_rel(pp, yy); wx = stats.wilcoxon(ee)
    tost_lo = stats.ttest_1samp(ee, -1.0, alternative="greater").pvalue; tost_hi = stats.ttest_1samp(ee, 1.0, alternative="less").pvalue
    d["tests_spaced_points"] = dict(
        n=int(yy.size), paired_t=dict(t=float(t.statistic), p=float(t.pvalue)), wilcoxon_p=float(wx.pvalue),
        equivalence_TOST_pm1K_p=float(max(tost_lo, tost_hi)),
        levene_variance_p=float(stats.levene(yy, pp).pvalue),
        ks_distribution=dict(D=float(stats.ks_2samp(yy, pp).statistic), p=float(stats.ks_2samp(yy, pp).pvalue)),
        anova_error_by_class=anova_oneway(ee, gg), kruskal_error_by_class_p=float(stats.kruskal(*[ee[gg == q] for q in np.unique(gg) if (gg == q).sum() > 5]).pvalue),
        anova_twoway_pet_map_class=anova_twoway(yy, pp, gg),
        test_points_only=metrics(yy[pt["is_test"][k]], pp[pt["is_test"][k]]))
    R[f"{s}m"] = d
    m = d["all_cells"]; cc_ = d["cells_correct"]; T = d["tests_spaced_points"]; A2 = T["anova_twoway_pet_map_class"]
    print(f"{s:>3} m n={d['n_cells']:>7} R2={m['R2']:.3f} MAE={m['MAE']:.2f} RMSE={m['RMSE']:.2f} bias={m['bias']:+.2f} "
          f"class={cc_['same_VDI_class']:.3f} ±1cl={cc_['within_1_class']:.3f} ≤2K={cc_['within_2K']:.3f} ≤4K={cc_['within_4K']:.3f} "
          f"AUC35={m['AUC_stark_35']:.3f} AUC41={m['AUC_extrem_41']} macroAUC={m['AUC_macro_all_boundaries']:.3f} C={m['C_index']:.3f} "
          f"kw={m['kappa_quadratic']:.3f} CCC={d['lin_ccc']:.3f} Huber={m['loss_Huber_1K']:.2f} heatw={m['loss_heatwarning']:.1f} | "
          f"t p={T['paired_t']['p']:.2g} TOST p={T['equivalence_TOST_pm1K_p']:.2g} eta2_err|class={T['anova_error_by_class']['eta2']:.3f} "
          f"2way map={A2['map']['share_of_total_SS']:.4f} class={A2['class']['share_of_total_SS']:.3f} inter={A2['map x class']['share_of_total_SS']:.3f}", flush=True)
json.dump(R, open(OUT / "compare_short.json", "w"), indent=1)

# figure: scatter (hexbin), error histogram, class confusion at 10 m
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
INK2 = "#666666"
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": INK2, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.labelcolor": INK2, "font.size": 10})
fig, axs = plt.subplots(1, 3, figsize=(18, 5.4))
ref, city = reference(BASE, 10); own = np.load(E6.format(s=10))["pet"]; h, w = own.shape; ref, city = ref[:h, :w], city[:h, :w]
ok = city & np.isfinite(ref) & np.isfinite(own); y, p = ref[ok], own[ok]
hb = axs[0].hexbin(y, p, gridsize=70, bins="log", cmap="Blues", extent=(15, 50, 15, 50), mincnt=1)
axs[0].plot([15, 50], [15, 50], color="#191919", lw=1); axs[0].set_xlabel("canton PET 14 h [°C]"); axs[0].set_ylabel("own PET E6 [°C]")
axs[0].set_title(f"10 m, every cell (n = {ok.sum():,}) – R² {R['10m']['all_cells']['R2']:.2f}", loc="left")
axs[1].hist(p - y, bins=np.arange(-15, 15.5, 0.5), color="#257de0"); axs[1].axvline(0, color="#191919", lw=1)
ba = R["10m"]["bland_altman"]
for v in (ba["loa_low"], ba["loa_high"]):
    axs[1].axvline(v, color="#f47230", lw=1, ls="--")
axs[1].set_xlabel("own − canton [K]"); axs[1].set_title(f"Error: MAE {R['10m']['all_cells']['MAE']:.2f} K, 95 % of cells within "
                                                          f"{ba['loa_low']:+.1f} … {ba['loa_high']:+.1f} K", loc="left")
cm = np.array(R["10m"]["confusion_VDI"], float); cmn = cm / cm.sum(1, keepdims=True)
axs[2].imshow(cmn, cmap="Blues", vmin=0, vmax=1)
lab = ["<18", "18–23", "23–29", "29–35", "35–41", "≥41"]
for i in range(6):
    for j in range(6):
        if cm[i].sum():
            axs[2].text(j, i, f"{cmn[i, j]:.0%}", ha="center", va="center", fontsize=8, color="white" if cmn[i, j] > .5 else "#191919")
axs[2].set_xticks(range(6), lab); axs[2].set_yticks(range(6), lab); axs[2].set_xlabel("own class"); axs[2].set_ylabel("canton class")
axs[2].set_title(f"PET classes (VDI 3787): {R['10m']['cells_correct']['same_VDI_class']:.0%} identical", loc="left")
plt.savefig(OUT / "compare_short_10m.png", dpi=110, bbox_inches="tight")
print("ok")
