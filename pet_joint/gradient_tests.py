#!/usr/bin/env python3
"""Test the within-patch gradients the canton maps show (lake warmer towards its middle, forest interiors, streets /
railways hotter towards the middle of sealed areas) and whether physics E6 reproduces them.

1. Profiles on ALL 10 m cells: mean canton PET and mean E6 PET per distance bin from the patch edge, per class & site.
2. Tests on the spaced TRAINING points (>= 50 m apart, so roughly independent): within each class
       canton PET = a + b * log2(1 + d/10 m)            (gradient of the canton map, K per doubling of distance)
       E6 PET     = a + b * log2(1 + d/10 m)            (gradient of our map)
       canton - E6 = a + b * log2(1 + d/10 m)           (missing gradient; b != 0 -> E6 misses a real gradient)
   OLS with HC3 standard errors, plus Spearman rho as a rank check.
Usage: gradient_tests.py <joint_points.pkl> <out dir>"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
import statsmodels.api as sm
from scipy.stats import spearmanr
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
sys.path.insert(0, "/home/user/Geodaten-in-Gemeinden/pet_zuerich/model"); sys.path.insert(0, str(Path(__file__).parent))
from metrics_lib import agg_mean
from gradlib import gradient_features

J = pd.read_pickle(sys.argv[1]); OUT = Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
SITES = {"ZH": ("/home/user/data/pet4/base_lrk.npz", "/home/user/data/pet5/feat/features_10m_X_E6.npz"),
         "MST": ("/home/user/data/mst/base_lrk.npz", "/home/user/data/mst/feat/features_10m_X_E6ZH.npz")}
TESTS = [("water", 3, "d_into_water", "distance from shore"), ("forest/trees", 4, "d_into_canopy", "distance from canopy edge"),
         ("streets/squares", 1, "d_into_sealed", "distance to nearest green/water"), ("railway", 5, "d_into_sealed", "distance to nearest green/water")]
BINS = [0, 10, 20, 40, 80, 160, 320, 640, 1e9]
E7 = {"ZH": "/home/user/data/joint/final/ZH/features_10m_X_E7.npz", "MST": "/home/user/data/joint/final/MST/features_10m_X_E7.npz"}
from matplotlib.ticker import FixedLocator, NullFormatter, NullLocator
res = {"profiles": {}, "tests": {}}
fig, axs = plt.subplots(2, 4, figsize=(17, 8), sharey=False)
for i, (site, (bp, fp)) in enumerate(SITES.items()):
    base = np.load(bp); F = dict(np.load(fp)); h, w = F["pet"].shape
    ref = base["ref_pet"][::4, ::4][:h, :w] if site == "MST" else agg_mean(base["ref_pet"], 4)[:h, :w]
    G = gradient_features(F, 10)
    pe7 = np.load(E7[site])["pet"] if Path(E7[site]).exists() else None
    for j, (name, c, dk, lab) in enumerate(TESTS):
        m = (F["cls"] == c) & np.isfinite(ref) & np.isfinite(F["pet"])
        d = G[dk][m]; r, e = ref[m], F["pet"][m]
        rows = []
        for a, b in zip(BINS[:-1], BINS[1:]):
            k = (d >= a) & (d < b)
            if k.sum() >= 20:
                rows.append(dict(d_lo=a, d_hi=b, n=int(k.sum()), canton=float(r[k].mean()), E6=float(e[k].mean()),
                                 canton_sd=float(r[k].std()), diff=float((r[k] - e[k]).mean()),
                                 **({"E7": float(np.nanmean(pe7[m][k]))} if pe7 is not None else {})))
        res["profiles"][f"{site}|{name}"] = rows
        ax = axs[i, j]
        if rows:
            xm = [(q["d_lo"] + min(q["d_hi"], 2 * max(q["d_lo"], 10))) / 2 for q in rows]
            ax.plot(xm, [q["canton"] for q in rows], "o-", c="#c0392b", label="canton")
            ax.fill_between(xm, [q["canton"] - q["canton_sd"] for q in rows], [q["canton"] + q["canton_sd"] for q in rows], color="#c0392b", alpha=.12)
            ax.plot(xm, [q["E6"] for q in rows], "s-", c="#2c3e50", label="E6 (Zurich parameters)")
            if pe7 is not None:
                ax.plot(xm, [q["E7"] for q in rows], "^--", c="#2980b9", label="E7 (joint, gradient terms)")
            ax.set_xscale("log"); ax.xaxis.set_major_locator(FixedLocator([t for t in (10, 20, 50, 100, 200, 500, 1000) if t <= 1.5 * max(xm)]))
            ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0f}")); ax.xaxis.set_minor_locator(NullLocator())
        ax.set_title(f"{site} – {name} (n={int(m.sum())})", fontsize=10); ax.set_xlabel(lab + " [m]"); ax.set_ylabel("PET [°C]")
        if i == 0 and j == 0: ax.legend(fontsize=8)
        # tests on spaced training points
        P = J[(J.site == site) & (J.scale == 10) & (~J.is_test) & (J.cls == c)]
        if len(P) < 15:
            res["tests"][f"{site}|{name}"] = dict(n=len(P), note="too few points"); continue
        x = np.log2(1 + P[dk].values / 10); X = sm.add_constant(x)
        out = dict(n=len(P), d_median=float(P[dk].median()), d_max=float(P[dk].max()))
        for tname, yv in (("canton", P.ref.values), ("E6", P.pet_E6.values), ("canton_minus_E6", P.ref.values - P.pet_E6.values)):
            fit = sm.OLS(yv, X).fit(cov_type="HC3"); lo_, hi_ = fit.conf_int()[1]
            out[tname] = dict(slope_K_per_doubling=float(fit.params[1]), ci95=[float(lo_), float(hi_)], p=float(fit.pvalues[1]),
                              spearman=float(spearmanr(x, yv)[0]))
        res["tests"][f"{site}|{name}"] = out
plt.suptitle("Gradient into the patch at 10 m: canton map vs physics E6 and E7 (mean per distance bin; band = ± sd of the canton map)")
plt.tight_layout(); plt.savefig(OUT / "gradient_profiles.png", dpi=110)
json.dump(res, open(OUT / "gradient_tests.json", "w"), indent=1)
for k, v in res["tests"].items():
    if "canton" in v:
        print(f"{k:24s} n={v['n']:5d} dmax={v['d_max']:6.0f}  canton b={v['canton']['slope_K_per_doubling']:+.2f} p={v['canton']['p']:.1e}  "
              f"E6 b={v['E6']['slope_K_per_doubling']:+.2f}  missing b={v['canton_minus_E6']['slope_K_per_doubling']:+.2f} "
              f"[{v['canton_minus_E6']['ci95'][0]:+.2f},{v['canton_minus_E6']['ci95'][1]:+.2f}] p={v['canton_minus_E6']['p']:.1e}")
    else: print(k, v)
for k, rows in res["profiles"].items():
    print(k, " | ".join(f"{q['d_lo']:.0f}+: c{q['canton']:.1f} e{q['E6']:.1f} n{q['n']}" for q in rows))
