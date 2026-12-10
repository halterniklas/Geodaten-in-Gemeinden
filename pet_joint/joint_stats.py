#!/usr/bin/env python3
"""Joint statistical models Zurich (ZH) + Münchenstein (MST) at 10 m and 100 m.
Feature sets: F0 = the 40 physical input features (as in v5), F1 = F0 + gradient features (distance into water /
sealed / track / canopy, sealed & green shares within 200 / 500 m), F2 = F1 + Arealstatistik (72 base categories of the
nearest hectare point one-hot, shares of the 17 classes among the 3x3 hectare points).
Regimes: per-site (train on own 70 %), pooled (both 70 % sets, each site weighted equally, +/- site indicator),
cross-site (train on the other site's 70 %). Always scored on each site's own 30 % test points (and, for the
per-site/pooled F0 vs F2, also on the 1 km block test split). Model = mean of RF and GB (as in v5).
Grouped permutation importance of the pooled F2 model on the test points of both sites.
Usage: joint_stats.py <joint_points.pkl> <out dir>"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor
sys.path.insert(0, "/home/user/Geodaten-in-Gemeinden/pet_zuerich/model")
from metrics_lib import FEATS, metrics

J = pd.read_pickle(sys.argv[1]); OUT = Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
GRAD = ["d_into_water", "d_into_sealed", "d_into_rail", "d_into_canopy", "f_sealed_200", "f_sealed_500", "f_green_200", "f_green_500"]
AS17 = [f"as17_s{k}" for k in range(1, 18)]
A72 = sorted(J.as72.unique()); AS72 = [f"as72_{c}" for c in A72]
for c in A72: J[f"as72_{c}"] = (J.as72 == c).astype(np.float32)
J["site_MST"] = (J.site == "MST").astype(np.float32)
FS = {"F0": FEATS, "F1": FEATS + GRAD, "F2": FEATS + GRAD + AS72 + AS17}
BL_EDGES = [20, 22, 23, 24, 25, 27, 33, 35, 37, 38, 39, 40, 41]
GROUPS_IMP = {"physics inputs (F0)": FEATS, "gradient features": GRAD, "Arealstatistik 72": AS72, "Arealstatistik 17 shares": AS17}


def fit_predict(tr, te_list, cols, w=None):
    X = tr[cols].values; y = tr.ref.values
    rf = RandomForestRegressor(n_estimators=250, min_samples_leaf=5, max_features=0.33, n_jobs=4, random_state=0).fit(X, y, sample_weight=w)
    gb = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.06, max_leaf_nodes=31, min_samples_leaf=40,
                                       l2_regularization=1.0, random_state=0).fit(X, y, sample_weight=w)
    pred = lambda d: 0.5 * (rf.predict(d[cols].values) + gb.predict(d[cols].values))
    return [pred(te) for te in te_list], pred


def score(te, p):
    m = metrics(te.ref.values, p)
    out = {k: m[k] for k in ("n", "R2", "MAE", "RMSE", "bias", "AUC_stark_35", "AUC_cool_lt23", "loss_Huber_1K", "C_index")}
    if te.site.iloc[0] == "MST" and te.scale.iloc[0] == 10:      # canton class interval known exactly
        out["in_canton_class"] = float(((p >= te.ref_lo.values) & (p < te.ref_hi.values)).mean())
        g = lambda v: np.digitize(v, [23, 27, 35, 41])
        out["same_heat_group"] = float((g(p) == g(te.ref.values)).mean())
    return out


R = {}
for s in (10, 100):
    D = J[J.scale == s]
    tr = {k: D[(D.site == k) & ~D.is_test] for k in ("ZH", "MST")}
    te = {k: D[(D.site == k) & D.is_test] for k in ("ZH", "MST")}
    trb = {k: D[(D.site == k) & ~D.is_test_block] for k in ("ZH", "MST")}
    teb = {k: D[(D.site == k) & D.is_test_block] for k in ("ZH", "MST")}
    pooled = pd.concat([tr["ZH"], tr["MST"]]); wp = np.where(pooled.site == "ZH", 0.5 / len(tr["ZH"]), 0.5 / len(tr["MST"])) * len(pooled)
    pooledb = pd.concat([trb["ZH"], trb["MST"]]); wpb = np.where(pooledb.site == "ZH", 0.5 / len(trb["ZH"]), 0.5 / len(trb["MST"])) * len(pooledb)
    r = {}
    for k in ("ZH", "MST"):                                    # physics reference rows
        r[f"physics E6 (ZH parameters)|{k}"] = score(te[k], te[k].pet_E6.values)
    r["physics E6BL (MST-tuned)|MST"] = score(te["MST"], te["MST"].pet_E6BL.values)
    for fs, cols in FS.items():
        for k in ("ZH", "MST"):
            (p,), _ = fit_predict(tr[k], [te[k]], cols); r[f"per-site {fs}|{k}"] = score(te[k], p)
            o = "MST" if k == "ZH" else "ZH"
            (p,), _ = fit_predict(tr[o], [te[k]], cols); r[f"cross-site {fs} (trained on {o})|{k}"] = score(te[k], p)
        (pz, pm), _ = fit_predict(pooled, [te["ZH"], te["MST"]], cols, wp)
        r[f"pooled {fs}|ZH"], r[f"pooled {fs}|MST"] = score(te["ZH"], pz), score(te["MST"], pm)
        (pz, pm), predf = fit_predict(pooled, [te["ZH"], te["MST"]], cols + ["site_MST"], wp)
        r[f"pooled {fs}+site|ZH"], r[f"pooled {fs}+site|MST"] = score(te["ZH"], pz), score(te["MST"], pm)
        if fs in ("F0", "F2"):                                 # 1 km block split (spatial leakage check)
            for k in ("ZH", "MST"):
                (p,), _ = fit_predict(trb[k], [teb[k]], cols); r[f"per-site {fs} [block split]|{k}"] = score(teb[k], p)
            (pz, pm), _ = fit_predict(pooledb, [teb["ZH"], teb["MST"]], cols + ["site_MST"], wpb)
            r[f"pooled {fs}+site [block split]|ZH"], r[f"pooled {fs}+site [block split]|MST"] = score(teb["ZH"], pz), score(teb["MST"], pm)
        if fs == "F2":                                         # grouped permutation importance, pooled F2+site
            rng = np.random.default_rng(0); imp = {}
            for k in ("ZH", "MST"):
                base_l = metrics(te[k].ref.values, predf(te[k]))["loss_Huber_1K"]; imp[k] = {}
                for g, gc in dict(GROUPS_IMP, **{"site indicator": ["site_MST"]}).items():
                    inc = []
                    for rep in range(3):
                        d = te[k].copy(); idx = rng.permutation(len(d))
                        d[gc] = d[gc].values[idx]
                        inc.append(metrics(te[k].ref.values, predf(d))["loss_Huber_1K"] - base_l)
                    imp[k][g] = float(np.mean(inc))
            r["importance_pooled_F2_Huber_increase"] = imp
    R[f"{s}m"] = r
    print(f"===== {s} m")
    for name, v in r.items():
        if name.startswith("importance"): print(name, json.dumps(v)); continue
        print(f"{name:52s} R2 {v['R2']:.3f} MAE {v['MAE']:.2f} Huber {v['loss_Huber_1K']:.2f} bias {v['bias']:+.2f} AUC35 {v['AUC_stark_35'] or float('nan'):.3f}"
              + (f" inclass {v['in_canton_class']:.2f} group {v['same_heat_group']:.2f}" if "in_canton_class" in v else ""), flush=True)
json.dump(R, open(OUT / "joint_stats.json", "w"), indent=1)
