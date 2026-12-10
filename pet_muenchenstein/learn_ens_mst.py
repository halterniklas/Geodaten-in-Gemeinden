#!/usr/bin/env python3
"""Münchenstein: statistical ensemble (copy of pet_zuerich/model/learn_ens.py, adapted: canton BL reference at its
native 10 m and at 100 m; residual targets relative to physics E6 with the Zurich parameters, "E6ZH").

v5 statistical ensemble (MaxEnt, Random Forest, Gradient Boosting) on the TRAINING part (70 %) only.

Points   5 m: random points >= 50 m apart (random sequential adsorption); 10 m: the same points on the 10 m grid;
         100 m: all valid cells. Random 70/30 split (test points are never touched here); additionally a 1 km
         block 70/30 split is stored for the leakage comparison in final_eval.py.
Inputs   only physical input variables (geometry, radiation geometry, vegetation, water, built form, LST, terrain,
         wind, class) - NOT the outputs of the physics (PET, Tmrt, Ta), so that effects describe the drivers.
Targets  pet        canton PET (continuous)                       RF, GB
         hot35      canton PET >= 35 degC                         MaxEnt, RF, GB
         hot41      canton PET >= 41 degC (5/10 m)                MaxEnt, RF, GB
         resid      canton PET - physics E (v4)  (continuous)     RF, GB
         E_toocool  physics E more than 3 K below canton           MaxEnt, RF, GB
         E_toowarm  physics E more than 3 K above canton           MaxEnt, RF, GB
Inside the 70 %: 5-fold random CV -> out-of-fold skill, grouped + single permutation importance on held-out
folds; accumulated local effects (ALE) of the final models fitted on the whole 70 %.
Ensemble: rank-averaged scores (binary) / mean (continuous). Outlier rule: a model whose importance share or
effect differs strongly from the two others (which agree) is flagged and excluded from the consensus.
Usage: learn_ens.py <base_lrk.npz> <v4 feat dir> <v5 feat dir> <out dir>
"""
import json, sys, time, warnings
from pathlib import Path
import numpy as np
from scipy.stats import rankdata
from sklearn.ensemble import RandomForestRegressor, RandomForestClassifier, HistGradientBoostingRegressor, HistGradientBoostingClassifier
from sklearn.model_selection import KFold
from sklearn.metrics import roc_auc_score
import elapid
sys.path.insert(0, "/home/user/Geodaten-in-Gemeinden/pet_zuerich/model")
from metrics_lib import spaced_points, bin_metrics, RNG
warnings.filterwarnings("ignore")

BASE, F5, OUT = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]); OUT.mkdir(parents=True, exist_ok=True)
z = np.load(BASE); T = z["transform"]
GROUPS = {
    "radiation_geometry": ["svf", "svf_b", "sun_p", "sun_g"],
    "building_form": ["ndsm", "bfrac", "f_bld_25", "f_bld_50", "f_bld_100"],
    "vegetation": ["fv", "f_tree_25", "f_tree_50", "f_tree_100", "f_bush_25", "f_bush_50", "f_bush_100", "vhm", "ndvi",
                   "d_in", "d_out", "logA"],
    "sealing_tracks": ["f_sealed_25", "f_sealed_50", "f_sealed_100", "f_rail_25", "f_rail_50", "f_rail_100"],
    "water": ["f_water_25", "f_water_50", "f_water_100", "d_water"],
    "surface_temp_terrain": ["lst", "elev"],
    "wind": ["wind"],
    "landcover_class": ["cls_1", "cls_2", "cls_3", "cls_4", "cls_5", "cls_6"],
}
FEATS = [f for g in GROUPS.values() for f in g]
ALE_FEATS = ["sun_p", "svf", "ndsm", "fv", "f_tree_50", "vhm", "ndvi", "d_in", "d_out", "logA", "f_water_50", "d_water",
             "f_sealed_50", "f_bld_50", "lst", "elev", "wind", "f_rail_50", "f_bush_50"]


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def agg(a, f):
    h, w = a.shape[0] // f, a.shape[1] // f
    b = a[: h * f, : w * f].reshape(h, f, w, f).astype(np.float32)
    n = np.isfinite(b).sum(axis=(1, 3)); m = np.nanmean(b, axis=(1, 3)); m[n < 0.5 * f * f] = np.nan; return m


# ------------------------------------------------------------------ models
def make(kind, task):
    if kind == "RF":
        return (RandomForestRegressor if task == "reg" else RandomForestClassifier)(
            n_estimators=250, min_samples_leaf=5, max_features=0.33, n_jobs=4, random_state=0)
    if kind == "GB":
        return (HistGradientBoostingRegressor if task == "reg" else HistGradientBoostingClassifier)(
            max_iter=300, learning_rate=0.06, max_leaf_nodes=31, min_samples_leaf=40, l2_regularization=1.0, random_state=0)
    if kind == "MaxEnt":
        return elapid.MaxentModel(feature_types=["linear", "quadratic", "hinge"], beta_multiplier=1.5, n_hinge_features=10,
                                  transform="cloglog", n_cpus=4, random_state=0)


def predictor(m, kind, task):
    if task == "reg":
        return m.predict
    if kind == "MaxEnt":
        return lambda X: np.asarray(m.predict(X)).ravel()
    return lambda X: m.predict_proba(X)[:, 1]


def score(task, y, p):
    return -float(np.sqrt(((y - p) ** 2).mean())) if task == "reg" else float(roc_auc_score(y, p))


def perm_importance(pred, X, y, task, cols, n_rep=2, rng=None):
    rng = rng or np.random.default_rng(0)
    base = score(task, y, pred(X)); out = {}
    for name, idx in cols.items():
        drops = []
        for _ in range(n_rep):
            Xp = X.copy(); perm = rng.permutation(X.shape[0]); Xp[:, idx] = X[perm][:, idx]   # joint permutation of the group
            drops.append(base - score(task, y, pred(Xp)))
        out[name] = float(np.mean(drops))
    return out


def ale(pred, X, j, K=12):
    q = np.unique(np.quantile(X[:, j], np.linspace(0, 1, K + 1)))
    if q.size < 3:
        return None
    b = np.clip(np.searchsorted(q, X[:, j], side="right") - 1, 0, q.size - 2)
    eff = np.zeros(q.size - 1)
    for k in range(q.size - 1):
        m = b == k
        if not m.any():
            continue
        lo, hi = X[m].copy(), X[m].copy(); lo[:, j] = q[k]; hi[:, j] = q[k + 1]
        eff[k] = (pred(hi) - pred(lo)).mean()
    acc = np.concatenate([[0], np.cumsum(eff)])
    w = np.bincount(b, minlength=q.size - 1)
    acc -= np.sum(0.5 * (acc[:-1] + acc[1:]) * w) / w.sum()        # centre
    return dict(x=q.tolist(), ale=acc.tolist())


def outlier_flags(vals, abs_tol, rel=2.0):
    """vals: {model: value}. A model is an outlier if it deviates from the mean of the two others by more than
    max(abs_tol, rel * |difference of the two others|) - i.e. the two others agree and it does not. Needs 3 models."""
    ks = list(vals); flags = {k: False for k in ks}
    if len(ks) < 3:
        return flags
    for k in ks:
        o = [vals[m] for m in ks if m != k]
        if abs(vals[k] - np.mean(o)) > max(abs_tol, rel * abs(o[0] - o[1])):
            flags[k] = True
    if sum(flags.values()) > 1:          # no clear majority -> no outlier
        flags = {k: False for k in ks}
    return flags


results = {}
for s in (10, 100):
    f = s // 5 * 2
    ref = agg(z["ref_pet"], f); city = agg(z["city"].astype(np.float32), f) >= 0.5
    X1 = dict(np.load(F5 / f"features_{s}m_X_E6ZH.npz")); pe = X1["pet"]
    h, w = pe.shape; ref, city = ref[:h, :w], city[:h, :w]
    valid = city & np.isfinite(ref) & np.isfinite(pe) & np.isfinite(X1["pet"])
    if s == 10:
        rr, cc = spaced_points(valid, 10.0, 50.0)
    else:
        rr, cc = np.nonzero(valid)
    n = rr.size
    is_test = RNG.random(n) < 0.30
    xe, yn = T[2] + (cc + 0.5) * s, T[5] - (rr + 0.5) * s
    blk = (np.floor((xe - T[2]) / 1000) * 100 + np.floor((T[5] - yn) / 1000)).astype(int)
    ub = np.unique(blk); tb = set(ub[RNG.random(ub.size) < 0.30])
    is_test_block = np.array([b in tb for b in blk])
    np.savez(OUT / f"points_{s}m.npz", rr=rr, cc=cc, is_test=is_test, is_test_block=is_test_block)
    cls = X1["cls"][rr, cc]
    cols = []
    for g in FEATS:
        cols.append((cls == int(g[-1])).astype(np.float32) if g.startswith("cls_") else X1[g][rr, cc].astype(np.float32))
    X = np.nan_to_num(np.column_stack(cols))
    y = ref[rr, cc]; resid = y - pe[rr, cc]
    tr = ~is_test; Xtr = X[tr]
    TARGETS = {"pet": ("reg", y), "hot35": ("bin", (y >= 35).astype(int)), "resid": ("reg", resid),
               "E_toocool": ("bin", (resid > 3).astype(int)), "E_toowarm": ("bin", (resid < -3).astype(int))}
    if s <= 10:
        TARGETS["hot41"] = ("bin", (y >= 41).astype(int))
    log(f"scale {s} m: {n} points, train {tr.sum()}, test {is_test.sum()} (block-split test {is_test_block.sum()})")
    R = {"n_points": int(n), "n_train": int(tr.sum()), "n_test": int(is_test.sum()), "targets": {}}
    curves = {}
    gcols = {g: [FEATS.index(v) for v in vs] for g, vs in GROUPS.items()}
    fcols = {v: [FEATS.index(v)] for v in FEATS if not v.startswith("cls_")}
    for tname, (task, yy) in TARGETS.items():
        ytr = yy[tr]
        kinds = ["RF", "GB"] + (["MaxEnt"] if task == "bin" else [])
        if task == "bin" and (ytr.mean() < 0.01 or ytr.mean() > 0.99):
            continue
        TR = {"task": task, "prevalence_train": float(ytr.mean()) if task == "bin" else None, "models": {}}
        oof = {k: np.full(ytr.size, np.nan) for k in kinds}
        gimp = {k: [] for k in kinds}; fimp = {k: [] for k in kinds}
        for fold, (a, b) in enumerate(KFold(5, shuffle=True, random_state=1).split(Xtr)):
            for k in kinds:
                m = make(k, task); m.fit(Xtr[a], ytr[a]); pr = predictor(m, k, task)
                oof[k][b] = pr(Xtr[b])
                gimp[k].append(perm_importance(pr, Xtr[b], ytr[b], task, gcols))
                if fold < 2:
                    fimp[k].append(perm_importance(pr, Xtr[b], ytr[b], task, fcols, n_rep=1))
        # ensemble of out-of-fold predictions
        if task == "reg":
            oof["ENS"] = np.mean([oof[k] for k in kinds], axis=0)
        else:
            oof["ENS"] = np.mean([rankdata(oof[k]) / ytr.size for k in kinds], axis=0)
        for k in oof:
            if task == "reg":
                e = oof[k] - ytr
                TR["models"][k] = dict(R2=float(1 - (e ** 2).mean() / ytr.var()), RMSE=float(np.sqrt((e ** 2).mean())),
                                      MAE=float(np.abs(e).mean()))
            else:
                TR["models"][k] = bin_metrics(ytr, oof[k], oof[k] if k in ("RF", "GB") else None)
        # importance: mean over folds, as share of the total positive importance per model
        for lvl, imp in (("groups", gimp), ("features", fimp)):
            mean = {k: {g: float(np.mean([d[g] for d in imp[k]])) for g in imp[k][0]} for k in kinds}
            share = {k: {g: max(v, 0) / max(sum(max(x, 0) for x in mean[k].values()), 1e-12) for g, v in mean[k].items()} for k in kinds}
            cons, flags = {}, {}
            for g in mean[kinds[0]]:
                vals = {k: share[k][g] for k in kinds}
                fl = outlier_flags(vals, abs_tol=0.08 if lvl == "groups" else 0.05)
                ok = [k for k in kinds if not fl[k]]
                cons[g] = float(np.mean([vals[k] for k in ok])); flags[g] = [k for k in kinds if fl[k]]
            TR[f"importance_{lvl}"] = dict(raw=mean, share=share, consensus_share=dict(sorted(cons.items(), key=lambda t: -t[1])),
                                          outliers={g: v for g, v in flags.items() if v})
        # effects (ALE) from models fitted on the whole training part
        fitted = {}
        for k in kinds:
            m = make(k, task); m.fit(Xtr, ytr); fitted[k] = predictor(m, k, task)
        eff, eff_flags = {}, {}
        sub = RNG.choice(Xtr.shape[0], min(6000, Xtr.shape[0]), replace=False)
        for v in ALE_FEATS:
            j = FEATS.index(v); cv = {}
            for k in kinds:
                a_ = ale(fitted[k], Xtr[sub], j)
                if a_ is not None:
                    cv[k] = a_
            if not cv:
                continue
            curves[f"{tname}|{v}"] = cv
            # effect size: ALE(90th pct) - ALE(10th pct)
            q10, q90 = np.quantile(Xtr[:, j], [0.1, 0.9])
            es = {k: float(np.interp(q90, c["x"], c["ale"]) - np.interp(q10, c["x"], c["ale"])) for k, c in cv.items()}
            fl = outlier_flags(es, abs_tol=0.5 if task == "reg" else 0.05)
            ok = [k for k in es if not fl[k]]
            eff[v] = dict(per_model=es, consensus=float(np.mean([es[k] for k in ok])), outliers=[k for k in es if fl[k]],
                          sign_agreement=bool(len({np.sign(round(x, 3)) for x in es.values()}) == 1), q10=float(q10), q90=float(q90))
        TR["effects_q10_to_q90"] = eff
        R["targets"][tname] = TR
        log(f"  {tname}: " + " | ".join(f"{k} {TR['models'][k].get('R2', TR['models'][k].get('AUC')):.3f}" for k in TR["models"]))
    results[f"{s}m"] = R
    json.dump(results, open(OUT / "ensemble_results.json", "w"), indent=1)
    json.dump(curves, open(OUT / f"ale_curves_{s}m.json", "w"))
log("done")
