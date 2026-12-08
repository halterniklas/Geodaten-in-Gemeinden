#!/usr/bin/env python3
"""Evaluate physics variants and learn new weights against the canton FITNAH-3D PET,
with spatially blocked train/test validation, at several scales (5, 10, 100 m).

Validation design
  * 1 km x 1 km blocks, 5-fold block cross-validation (blocks never split between train and test)
  * test cells closer than 100 m to their block edge are dropped (spatial autocorrelation buffer)
  * additional fixed holdout: train west of E 2'683'000, test east
Models
  phys_A..F   physics only, no fitted parameter (variants see pet_model2.py)
  L1_<set>    linear re-weighting of physical terms (the "new weights"), ridge, fitted on train folds
  L2_<set>    gradient boosting on all features (data-driven upper bound)
              <set> = C (inputs of v3) or F (v3 inputs + habitat map trees/bushes + evaporative cooling)
Metrics
  agreement  R2, r, Spearman rho, RMSE, MAE, bias
  ranking    ROC-AUC for PET >= 29/35/41 (heat) and PET < 23 (cool end), macro-AUC over all VDI class
             boundaries 18/23/29/35/41, concordance index (C-index, AUC generalised to the continuous target)
  classes    VDI class accuracy, within +-1 class, Cohen's kappa (unweighted + quadratic)
  losses     MSE, MAE, Huber (delta 1 K), heat-warning loss (squared error, x3 where a PET>=35 cell is
             underestimated), ordinal class loss (mean |class difference|)
"""
import json, sys, time, warnings
from pathlib import Path
import numpy as np
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import RidgeCV
from sklearn.metrics import roc_auc_score, cohen_kappa_score, r2_score
from sklearn.preprocessing import StandardScaler
from sklearn.inspection import permutation_importance
warnings.filterwarnings("ignore")

BASE, FEAT, OUT = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]); OUT.mkdir(parents=True, exist_ok=True)
SENS = Path(sys.argv[4]) if len(sys.argv) > 4 else None
SCALES = [5, 10, 100]
VARIANTS = "ABCDEF"
VDI = [18, 23, 29, 35, 41]
THR = {"moderat_29": 29, "stark_35": 35, "extrem_41": 41}
z = np.load(BASE); T = z["transform"]
L1_BASE = ["pet", "tmrt", "ta", "wind", "sun_p", "svf", "lst_anom", "f_sealed_50", "f_tree_50", "f_water_50", "f_rail_50"]
L1_FEATS = {"C": L1_BASE, "F": L1_BASE + ["dta_evap", "f_bush_50"]}
RNG = np.random.default_rng(0)


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def agg(a, f, how="mean"):
    h, w = a.shape[0] // f, a.shape[1] // f
    b = a[: h * f, : w * f].reshape(h, f, w, f).astype(np.float32)
    if how == "mean":
        n = np.isfinite(b).sum(axis=(1, 3)); m = np.nanmean(b, axis=(1, 3)); m[n < 0.5 * f * f] = np.nan; return m
    if how == "mode":
        vals = np.nan_to_num(b.transpose(0, 2, 1, 3).reshape(h, w, f * f), nan=0).astype(np.uint8)
        best, bestn = np.zeros((h, w), np.uint8), np.zeros((h, w), np.uint8)
        for k in np.unique(vals):
            n = (vals == k).sum(-1).astype(np.uint8); u = n > bestn; best[u] = k; bestn[u] = n[u]
        return best


def c_index(y, p, n_pairs=2_000_000):
    """P(order of p agrees with order of y) over random pairs with y_i != y_j; ties in p count 1/2."""
    i, j = RNG.integers(0, y.size, n_pairs), RNG.integers(0, y.size, n_pairs)
    dy, dp = y[i] - y[j], p[i] - p[j]; k = dy != 0
    s = np.sign(dy[k]) * np.sign(dp[k])
    return float(((s > 0).sum() + 0.5 * (s == 0).sum()) / k.sum())


def metrics(y, p):
    e = p - y; ae = np.abs(e)
    sub = slice(None, None, max(1, y.size // 300_000))
    d = dict(n=int(y.size), R2=float(r2_score(y, p)), r=float(np.corrcoef(y, p)[0, 1]),
             spearman=float(spearmanr(y[sub], p[sub])[0]),
             RMSE=float(np.sqrt((e ** 2).mean())), MAE=float(ae.mean()), bias=float(e.mean()))
    for k, t in THR.items():
        lab = y >= t
        d[f"AUC_{k}"] = float(roc_auc_score(lab, p)) if 0 < lab.mean() < 1 else None
        d[f"prev_{k}"] = float(lab.mean())
    lab = y < 23
    d["AUC_cool_lt23"] = float(roc_auc_score(lab, -p)) if 0 < lab.mean() < 1 else None
    d["prev_cool_lt23"] = float(lab.mean())
    aucs = [roc_auc_score(y >= t, p) for t in VDI if 0.005 < (y >= t).mean() < 0.995]
    d["AUC_macro_all_boundaries"] = float(np.mean(aucs)); d["AUC_macro_n"] = len(aucs)
    d["C_index"] = c_index(y, p)
    cy, cp = np.digitize(y, VDI), np.digitize(p, VDI)
    d["class_acc"] = float((cy == cp).mean()); d["class_within1"] = float((np.abs(cy - cp) <= 1).mean())
    d["kappa"] = float(cohen_kappa_score(cy, cp)); d["kappa_quadratic"] = float(cohen_kappa_score(cy, cp, weights="quadratic"))
    # loss functions (lower = better)
    d["loss_MSE"] = float((e ** 2).mean())
    d["loss_MAE"] = d["MAE"]
    d["loss_Huber_1K"] = float(np.where(ae <= 1, 0.5 * e ** 2, ae - 0.5).mean())
    wgt = np.where((y >= 35) & (e < 0), 3.0, 1.0)
    d["loss_heatwarning"] = float((wgt * e ** 2).mean())
    d["loss_ordinal_class"] = float(np.abs(cy - cp).mean())
    return d


def lu_map(lu):
    """canton land use -> own classes (1 sealed, 2 lawn/open, 3 water, 4 tree, 5 rail, 9 building); no bush class"""
    m = np.zeros_like(lu, dtype=np.uint8)
    for codes, k in [([22], 1), ([9, 15, 16, 23, 28], 2), ([14], 3), ([24, 25, 26], 4), ([7], 5), ([20], 9)]:
        m[np.isin(lu, codes)] = k
    return m


results = {}
for s in SCALES:
    f = s // 5 * 2                         # base stack is 2.5 m
    ref = agg(z["ref_pet"], f); city = agg(z["city"].astype(np.float32), f) >= 0.5
    ref_lu = agg(z["ref_lu"], f, "mode") if s <= 10 else None
    X = {v: dict(np.load(FEAT / f"features_{s}m_{v}.npz")) for v in VARIANTS}
    h, w = X["A"]["pet"].shape; ref, city = ref[:h, :w], city[:h, :w]
    valid = city & np.isfinite(ref)
    for v in VARIANTS:
        valid &= np.isfinite(X[v]["pet"])
    rr, cc = np.nonzero(valid)
    xe = T[2] + (cc + 0.5) * s; yn = T[5] - (rr + 0.5) * s
    block = np.floor((xe - T[2]) / 1000).astype(int) * 1000 + np.floor((T[5] - yn) / 1000).astype(int)
    edge = np.minimum.reduce([(xe - T[2]) % 1000, 1000 - (xe - T[2]) % 1000, (T[5] - yn) % 1000, 1000 - (T[5] - yn) % 1000])
    inner = edge >= 100 if s < 100 else np.ones_like(edge, bool)
    y = ref[valid]
    P = {v: X[v]["pet"][valid] for v in VARIANTS}
    FS = {}
    for fs in ("C", "F"):
        names = sorted(k for k in X[fs] if X[fs][k].shape == (h, w) and k != "cls")
        FS[fs] = dict(names=names + ["cls"],
                      all=np.column_stack([X[fs][k][valid] for k in names] + [X[fs]["cls"][valid]]).astype(np.float32),
                      l1=np.column_stack([X[fs][k][valid] for k in L1_FEATS[fs]]).astype(np.float32))
    log(f"scale {s} m: {y.size} cells, {len(np.unique(block))} blocks")

    R = {"physics_only_all_cells": {v: metrics(y, P[v]) for v in VARIANTS}}
    ub = np.unique(block); perm = RNG.permutation(len(ub)); fold_of_block = dict(zip(ub[perm], np.arange(len(ub)) % 5))
    folds = np.array([fold_of_block[b] for b in block])
    splits = {f"cv_fold{k}": (folds != k, (folds == k) & inner) for k in range(5)}
    splits["holdout_west_east"] = (xe < 2683000, (xe >= 2683000) & inner)
    learners = [f"{m}_{fs}" for fs in ("C", "F") for m in ("L1", "L2")]
    pred = {m: np.full(y.size, np.nan, np.float32) for m in learners}
    split_res = {}
    for sp, (tr_m, te_m) in splits.items():
        sr = {f"phys_{v}": {"test": metrics(y[te_m], P[v][te_m])} for v in VARIANTS}
        idx = np.nonzero(tr_m)[0]
        if idx.size > 600_000:
            idx = RNG.choice(idx, 600_000, replace=False)
        for fs in ("C", "F"):
            A1, AA = FS[fs]["l1"], FS[fs]["all"]
            sc = StandardScaler().fit(A1[idx])
            l1 = RidgeCV(alphas=np.logspace(-3, 3, 13)).fit(sc.transform(A1[idx]), y[idx])
            p1 = l1.predict(sc.transform(A1[te_m]))
            sr[f"L1_{fs}"] = {"train": metrics(y[idx], l1.predict(sc.transform(A1[idx]))), "test": metrics(y[te_m], p1),
                              "weights_std": dict(zip(L1_FEATS[fs], np.round(l1.coef_, 3).tolist())), "intercept": float(l1.intercept_)}
            hgb = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.08, max_leaf_nodes=63, min_samples_leaf=200,
                                                l2_regularization=1.0, categorical_features=[AA.shape[1] - 1], random_state=0)
            hgb.fit(AA[idx], y[idx]); p2 = hgb.predict(AA[te_m])
            sr[f"L2_{fs}"] = {"train": metrics(y[idx], hgb.predict(AA[idx])), "test": metrics(y[te_m], p2)}
            if sp.startswith("cv"):
                pred[f"L1_{fs}"][te_m] = p1; pred[f"L2_{fs}"][te_m] = p2
            if sp == "cv_fold0" and fs == "F":
                sub = RNG.choice(np.nonzero(te_m)[0], min(60000, te_m.sum()), replace=False)
                pi = permutation_importance(hgb, AA[sub], y[sub], n_repeats=3, random_state=0, scoring="neg_root_mean_squared_error")
                sr["L2_F"]["permutation_importance_rmse"] = dict(sorted(zip(FS[fs]["names"], np.round(pi.importances_mean, 3).tolist()),
                                                                       key=lambda t: -t[1])[:15])
        split_res[sp] = sr
        log(f"  {sp}: " + " | ".join(f"{m} {sr[m]['test']['R2']:.2f}" for m in ["phys_C", "phys_E", "phys_F"] + learners))
    R["splits"] = split_res
    oof = np.isfinite(pred["L1_C"])
    R["cv_pooled_test"] = {**{f"phys_{v}": metrics(y[oof], P[v][oof]) for v in VARIANTS},
                           **{m: metrics(y[oof], pred[m][oof]) for m in learners}}
    R["cv_fold_spread"] = {m: {k: [float(np.min(vals)), float(np.max(vals))] for k, vals in
                               {kk: [split_res[f"cv_fold{i}"][m]["test"][kk] for i in range(5)]
                                for kk in ("R2", "RMSE", "C_index", "AUC_stark_35", "loss_Huber_1K")}.items()}
                           for m in [f"phys_{v}" for v in VARIANTS] + learners}
    if ref_lu is not None:
        lu = ref_lu[:h, :w][valid]; lum = lu_map(lu)
        mis = {}
        for v in VARIANTS:
            own = X[v]["cls"][valid]
            cm = {int(a): {int(b): int(((lum == a) & (own == b)).sum()) for b in (1, 2, 3, 4, 5, 6, 9)} for a in (1, 2, 3, 4, 5, 9)}
            agree = own == lum
            mis[v] = dict(landcover_agreement=float(agree.mean()), confusion_canton_rows_own_cols=cm,
                          pet_error_when_lc_agrees=metrics(y[agree], P[v][agree]),
                          pet_error_when_lc_differs=metrics(y[~agree], P[v][~agree]))
        err = {}
        for code in np.unique(lu):
            m = lu == code
            if m.sum() > 500:
                err[int(code)] = dict(n=int(m.sum()), canton=float(y[m].mean()),
                                      **{f"bias_phys_{v}": float((P[v][m] - y[m]).mean()) for v in VARIANTS},
                                      **{f"rmse_phys_{v}": float(np.sqrt(((P[v][m] - y[m]) ** 2).mean())) for v in "CEF"},
                                      bias_L2_F_oof=float(np.nanmean(pred["L2_F"][m] - y[m])))
        R["misclassification"] = mis; R["error_by_canton_landuse"] = err
        for name, p in [("phys_C", P["C"]), ("phys_F", P["F"]), ("L2_F", pred["L2_F"])]:
            ok = np.isfinite(p); cy, cp = np.digitize(y[ok], VDI), np.digitize(p[ok], VDI)
            wrong = cy != cp; sun = X["F"]["sun_p"][valid][ok] > 0.5; ownF = X["F"]["cls"][valid][ok]
            R[f"class_errors_{name}"] = dict(
                share_wrong=float(wrong.mean()), too_low=float((cp < cy).mean()), too_high=float((cp > cy).mean()),
                wrong_rate_sunlit=float(wrong[sun].mean()), wrong_rate_shade=float(wrong[~sun].mean()),
                wrong_rate_lc_agree=float(wrong[ownF == lum[ok]].mean()), wrong_rate_lc_differ=float(wrong[ownF != lum[ok]].mean()),
                wrong_rate_near_water_50m=float(wrong[X["F"]["f_water_50"][valid][ok] > 0.05].mean()),
                wrong_rate_under_trees=float(wrong[np.isin(lu[ok], [24, 25, 26])].mean()))
    if SENS is not None and s == 10:
        R["evap_sensitivity_10m"] = {"scale_0 (=D)": metrics(y, P["D"]), "scale_1 (=E)": metrics(y, P["E"])}
        for sc_ in ("0.5", "2.0"):
            fn = SENS / f"features_10m_E_evap{sc_}.npz"
            if fn.exists():
                R["evap_sensitivity_10m"][f"scale_{sc_}"] = metrics(y, np.load(fn)["pet"][valid])
    results[f"{s}m"] = R
    np.savez_compressed(OUT / f"oof_{s}m.npz", y=y, rr=rr, cc=cc, **{f"phys_{v}": P[v] for v in VARIANTS},
                        **pred, folds=folds, inner=inner, shape=np.array([h, w]),
                        lu=(ref_lu[:h, :w][valid] if ref_lu is not None else np.zeros(1)))
    json.dump(results, open(OUT / "learn_eval_results.json", "w"), indent=1)

# 5 m computation aggregated to 100 m vs physics run natively at 100 m
y5 = np.load(OUT / "oof_5m.npz")
results["5m_aggregated_to_100m"] = {}
for k in [f"phys_{v}" for v in VARIANTS] + ["L2_C", "L2_F"]:
    h, w = y5["shape"]; A = np.full((h, w), np.nan, np.float32); Y = np.full((h, w), np.nan, np.float32)
    A[y5["rr"], y5["cc"]] = y5[k]; Y[y5["rr"], y5["cc"]] = y5["y"]
    a, yy = agg(A, 20), agg(Y, 20); m = np.isfinite(a) & np.isfinite(yy)
    results["5m_aggregated_to_100m"][k] = metrics(yy[m], a[m])
json.dump(results, open(OUT / "learn_eval_results.json", "w"), indent=1)
log("done")
