#!/usr/bin/env python3
"""Evaluate physics variants and learn new weights against the canton FITNAH-3D PET,
with spatially blocked train/test validation, at several scales (5, 10, 100 m).

Validation design
  * 1 km x 1 km blocks, 5-fold GroupKFold (blocks never split between train and test)
  * test cells closer than 100 m to their block edge are dropped (spatial autocorrelation buffer)
  * additional fixed holdout: train west of E 2'683'000, test east
Models
  phys_A/B/C  physics only, no fitted parameter
  L1_ridge    linear re-weighting of physical terms (the "new weights"), fitted on train folds
  L2_hgb      gradient boosting on all features (data-driven upper bound)
Metrics: R2, r2, RMSE, MAE, bias, ROC-AUC for PET >= 29/35/41 degC (VDI 'moderate', 'strong', 'extreme'),
VDI class accuracy, Cohen's kappa (unweighted + quadratic), on train and test.
"""
import json, sys, time, warnings
from pathlib import Path
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import RidgeCV
from sklearn.metrics import roc_auc_score, cohen_kappa_score, r2_score
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler
from sklearn.inspection import permutation_importance
warnings.filterwarnings("ignore")

BASE, FEAT, OUT = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]); OUT.mkdir(parents=True, exist_ok=True)
SCALES = [5, 10, 100]
VDI = [18, 23, 29, 35, 41]
THR = {"moderat_29": 29, "stark_35": 35, "extrem_41": 41}
z = np.load(BASE); T = z["transform"]
L1_FEATS = ["pet", "tmrt", "ta", "wind", "sun_p", "svf", "lst_anom", "f_sealed_50", "f_tree_50", "f_water_50", "f_rail_50"]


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


def metrics(y, p):
    e = p - y
    d = dict(n=int(y.size), R2=float(r2_score(y, p)), r2=float(np.corrcoef(y, p)[0, 1] ** 2), r=float(np.corrcoef(y, p)[0, 1]),
             RMSE=float(np.sqrt((e ** 2).mean())), MAE=float(np.abs(e).mean()), bias=float(e.mean()))
    for k, t in THR.items():
        lab = y >= t
        d[f"AUC_{k}"] = float(roc_auc_score(lab, p)) if 0 < lab.mean() < 1 else None
        d[f"prev_{k}"] = float(lab.mean())
    cy, cp = np.digitize(y, VDI), np.digitize(p, VDI)
    d["class_acc"] = float((cy == cp).mean()); d["class_within1"] = float((np.abs(cy - cp) <= 1).mean())
    d["kappa"] = float(cohen_kappa_score(cy, cp)); d["kappa_quadratic"] = float(cohen_kappa_score(cy, cp, weights="quadratic"))
    return d


def lu_map(lu):
    """canton land use -> own classes (1 sealed, 2 lawn/open, 3 water, 4 tree, 5 rail, 9 building)"""
    m = np.zeros_like(lu, dtype=np.uint8)
    for codes, k in [([22], 1), ([9, 15, 16, 23, 28], 2), ([14], 3), ([24, 25, 26], 4), ([7], 5), ([20], 9)]:
        m[np.isin(lu, codes)] = k
    return m


results, fold_preds = {}, {}
for s in SCALES:
    f = s // 5 * 2 if s >= 5 else 1         # base stack is 2.5 m
    ref = agg(z["ref_pet"], f); city = agg(z["city"].astype(np.float32), f) >= 0.5
    ref_lu = agg(z["ref_lu"], f, "mode") if s <= 10 else None
    X = {v: dict(np.load(FEAT / f"features_{s}m_{v}.npz")) for v in "ABC"}
    h, w = X["A"]["pet"].shape; ref, city = ref[:h, :w], city[:h, :w]
    valid = city & np.isfinite(ref) & np.isfinite(X["A"]["pet"]) & np.isfinite(X["B"]["pet"]) & np.isfinite(X["C"]["pet"])
    rr, cc = np.nonzero(valid)
    xe = T[2] + (cc + 0.5) * s; yn = T[5] - (rr + 0.5) * s
    bx, by = np.floor((xe - T[2]) / 1000).astype(int), np.floor((T[5] - yn) / 1000).astype(int)
    block = bx * 1000 + by
    edge = np.minimum.reduce([(xe - T[2]) % 1000, 1000 - (xe - T[2]) % 1000, (T[5] - yn) % 1000, 1000 - (T[5] - yn) % 1000])
    inner = edge >= 100 if s < 100 else np.ones_like(edge, bool)
    y = ref[valid]
    names = sorted(k for k in X["C"] if X["C"][k].shape == (h, w) and k not in ("cls",))
    feats_all = np.column_stack([X["C"][k][valid] for k in names] + [X["C"]["cls"][valid]]).astype(np.float32)
    names_all = names + ["cls"]
    feats_l1 = np.column_stack([X["C"][k][valid] for k in L1_FEATS]).astype(np.float32)
    log(f"scale {s} m: {y.size} cells, {len(np.unique(block))} blocks")

    R = {"physics_only_all_cells": {v: metrics(y, X[v]["pet"][valid]) for v in "ABC"}}
    rng = np.random.default_rng(0)
    ub = np.unique(block); perm = rng.permutation(len(ub)); fold_of_block = dict(zip(ub[perm], np.arange(len(ub)) % 5))
    folds = np.array([fold_of_block[b] for b in block])
    splits = {f"cv_fold{k}": (folds != k, (folds == k) & inner) for k in range(5)}
    splits["holdout_west_east"] = (xe < 2683000, (xe >= 2683000) & inner)
    pred = {m: np.full(y.size, np.nan, np.float32) for m in ["L1_ridge", "L2_hgb"]}
    split_res = {}
    for sp, (tr_m, te_m) in splits.items():
        sr = {}
        for v in "ABC":
            sr[f"phys_{v}"] = {"test": metrics(y[te_m], X[v]["pet"][valid][te_m])}
        idx = np.nonzero(tr_m)[0]
        if idx.size > 600_000:
            idx = rng.choice(idx, 600_000, replace=False)
        sc = StandardScaler().fit(feats_l1[idx])
        l1 = RidgeCV(alphas=np.logspace(-3, 3, 13)).fit(sc.transform(feats_l1[idx]), y[idx])
        p1_tr, p1_te = l1.predict(sc.transform(feats_l1[idx])), l1.predict(sc.transform(feats_l1[te_m]))
        sr["L1_ridge"] = {"train": metrics(y[idx], p1_tr), "test": metrics(y[te_m], p1_te),
                          "weights_std": dict(zip(L1_FEATS, np.round(l1.coef_, 3).tolist())), "intercept": float(l1.intercept_)}
        hgb = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.08, max_leaf_nodes=63, min_samples_leaf=200,
                                            l2_regularization=1.0, categorical_features=[len(names_all) - 1], random_state=0)
        hgb.fit(feats_all[idx], y[idx])
        p2_te = hgb.predict(feats_all[te_m])
        sr["L2_hgb"] = {"train": metrics(y[idx], hgb.predict(feats_all[idx])), "test": metrics(y[te_m], p2_te)}
        if sp.startswith("cv"):
            pred["L1_ridge"][te_m] = p1_te; pred["L2_hgb"][te_m] = p2_te
        if sp == "cv_fold0":
            sub = rng.choice(np.nonzero(te_m)[0], min(60000, te_m.sum()), replace=False)
            pi = permutation_importance(hgb, feats_all[sub], y[sub], n_repeats=3, random_state=0, scoring="neg_root_mean_squared_error")
            sr["L2_hgb"]["permutation_importance_rmse"] = dict(sorted(zip(names_all, np.round(pi.importances_mean, 3).tolist()),
                                                                      key=lambda t: -t[1])[:15])
        split_res[sp] = sr
        log(f"  {sp}: phys_C test R2 {sr['phys_C']['test']['R2']:.2f} | L1 test R2 {sr['L1_ridge']['test']['R2']:.2f} "
            f"(train {sr['L1_ridge']['train']['R2']:.2f}) | L2 test R2 {sr['L2_hgb']['test']['R2']:.2f} (train {sr['L2_hgb']['train']['R2']:.2f})")
    R["splits"] = split_res
    # pooled out-of-fold test metrics (each test cell predicted by a model that never saw its block)
    oof = np.isfinite(pred["L1_ridge"])
    R["cv_pooled_test"] = {**{f"phys_{v}": metrics(y[oof], X[v]["pet"][valid][oof]) for v in "ABC"},
                           "L1_ridge": metrics(y[oof], pred["L1_ridge"][oof]), "L2_hgb": metrics(y[oof], pred["L2_hgb"][oof])}
    # spread of test metrics over the 5 folds
    R["cv_fold_spread"] = {m: {k: [float(np.min(vals)), float(np.max(vals))] for k, vals in
                               {kk: [split_res[f"cv_fold{i}"][m]["test"][kk] for i in range(5)] for kk in ("R2", "RMSE", "AUC_stark_35")}.items()}
                           for m in ["phys_A", "phys_B", "phys_C", "L1_ridge", "L2_hgb"]}
    # misclassification analysis (land cover + PET error per canton land-use class)
    if ref_lu is not None:
        lu = ref_lu[:h, :w][valid]; lum = lu_map(lu)
        mis = {}
        for v in "ABC":
            own = X[v]["cls"][valid]
            cm = {int(a): {int(b): int(((lum == a) & (own == b)).sum()) for b in (1, 2, 3, 4, 5, 9)} for a in (1, 2, 3, 4, 5, 9)}
            agree = own == lum
            mis[v] = dict(landcover_agreement=float(agree.mean()), confusion_canton_rows_own_cols=cm,
                          pet_error_when_lc_agrees=metrics(y[agree], X[v]["pet"][valid][agree]),
                          pet_error_when_lc_differs=metrics(y[~agree], X[v]["pet"][valid][~agree]))
        err = {}
        for code in np.unique(lu):
            m = lu == code
            if m.sum() > 500:
                err[int(code)] = dict(n=int(m.sum()), canton=float(y[m].mean()),
                                      **{f"bias_phys_{v}": float((X[v]["pet"][valid][m] - y[m]).mean()) for v in "ABC"},
                                      bias_L2_oof=float(np.nanmean(pred["L2_hgb"][m] - y[m])),
                                      rmse_L2_oof=float(np.sqrt(np.nanmean((pred["L2_hgb"][m] - y[m]) ** 2))))
        R["misclassification"] = mis; R["error_by_canton_landuse"] = err
        # where do VDI classes go wrong for the best physics variant / best learned model?
        for name, p in [("phys_C", X["C"]["pet"][valid]), ("L2_hgb", pred["L2_hgb"])]:
            ok = np.isfinite(p); cy, cp = np.digitize(y[ok], VDI), np.digitize(p[ok], VDI)
            wrong = cy != cp; sun = X["C"]["sun_p"][valid][ok] > 0.5
            R[f"class_errors_{name}"] = dict(
                share_wrong=float(wrong.mean()),
                too_low=float((cp < cy).mean()), too_high=float((cp > cy).mean()),
                wrong_rate_sunlit=float(wrong[sun].mean()), wrong_rate_shade=float(wrong[~sun].mean()),
                wrong_rate_lc_agree=float(wrong[(X["C"]["cls"][valid] == lum)[ok]].mean()),
                wrong_rate_lc_differ=float(wrong[(X["C"]["cls"][valid] != lum)[ok]].mean()),
                wrong_rate_near_water_50m=float(wrong[X["C"]["f_water_50"][valid][ok] > 0.05].mean()),
                wrong_rate_rail=float(wrong[(lu == 7)[ok]].mean()) if (lu == 7).any() else None)
    results[f"{s}m"] = R
    np.savez_compressed(OUT / f"oof_{s}m.npz", y=y, rr=rr, cc=cc, phys_A=X["A"]["pet"][valid], phys_B=X["B"]["pet"][valid],
                        phys_C=X["C"]["pet"][valid], L1=pred["L1_ridge"], L2=pred["L2_hgb"], folds=folds, inner=inner,
                        lu=(ref_lu[:h, :w][valid] if ref_lu is not None else np.zeros(1)), shape=np.array([h, w]))

# 5 m physics aggregated to 100 m vs physics run at 100 m
y5 = np.load(OUT / "oof_5m.npz")
results["5m_aggregated_to_100m"] = {}
for k in ["phys_A", "phys_B", "phys_C", "L2"]:
    h, w = y5["shape"]; A = np.full((h, w), np.nan, np.float32); Y = np.full((h, w), np.nan, np.float32)
    A[y5["rr"], y5["cc"]] = y5[k]; Y[y5["rr"], y5["cc"]] = y5["y"]
    a, yy = agg(A, 20), agg(Y, 20); m = np.isfinite(a) & np.isfinite(yy)
    results["5m_aggregated_to_100m"][k] = metrics(yy[m], a[m])
json.dump(results, open(OUT / "learn_eval_results.json", "w"), indent=1)
log("done")
