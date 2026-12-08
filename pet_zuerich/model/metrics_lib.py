"""Shared metrics, point sampling and split helpers for the v5 evaluation (learn_ens.py, select_e6.py, final_eval.py)."""
import numpy as np
from scipy.stats import spearmanr
from sklearn.metrics import roc_auc_score, cohen_kappa_score, r2_score, brier_score_loss

VDI = [18, 23, 29, 35, 41]
THR = {"moderat_29": 29, "stark_35": 35, "extrem_41": 41}
RNG = np.random.default_rng(42)


def c_index(y, p, n_pairs=2_000_000, rng=None):
    """Share of correctly ordered pairs among random pairs with y_i != y_j (ties in p count 1/2)."""
    rng = rng or np.random.default_rng(0)
    i, j = rng.integers(0, y.size, n_pairs), rng.integers(0, y.size, n_pairs)
    dy, dp = y[i] - y[j], p[i] - p[j]; k = dy != 0
    s = np.sign(dy[k]) * np.sign(dp[k])
    return float(((s > 0).sum() + 0.5 * (s == 0).sum()) / k.sum())


def metrics(y, p):
    """Continuous PET prediction p vs reference y: agreement, ranking, classes, losses."""
    y = np.asarray(y, float); p = np.asarray(p, float)
    e = p - y; ae = np.abs(e)
    d = dict(n=int(y.size), R2=float(r2_score(y, p)), r=float(np.corrcoef(y, p)[0, 1]),
             spearman=float(spearmanr(y, p)[0]), RMSE=float(np.sqrt((e ** 2).mean())), MAE=float(ae.mean()), bias=float(e.mean()))
    for k, t in THR.items():
        lab = y >= t
        d[f"AUC_{k}"] = float(roc_auc_score(lab, p)) if 0 < lab.mean() < 1 else None
    lab = y < 23
    d["AUC_cool_lt23"] = float(roc_auc_score(lab, -p)) if 0 < lab.mean() < 1 else None
    aucs = [roc_auc_score(y >= t, p) for t in VDI if 0.005 < (y >= t).mean() < 0.995]
    d["AUC_macro_all_boundaries"] = float(np.mean(aucs))
    d["C_index"] = c_index(y, p)
    cy, cp = np.digitize(y, VDI), np.digitize(p, VDI)
    d["class_acc"] = float((cy == cp).mean()); d["class_within1"] = float((np.abs(cy - cp) <= 1).mean())
    d["kappa"] = float(cohen_kappa_score(cy, cp)); d["kappa_quadratic"] = float(cohen_kappa_score(cy, cp, weights="quadratic"))
    d["loss_MSE"] = float((e ** 2).mean()); d["loss_MAE"] = d["MAE"]
    d["loss_Huber_1K"] = float(np.where(ae <= 1, 0.5 * e ** 2, ae - 0.5).mean())
    d["loss_heatwarning"] = float((np.where((y >= 35) & (e < 0), 3.0, 1.0) * e ** 2).mean())
    d["loss_ordinal_class"] = float(np.abs(cy - cp).mean())
    return d


def bin_metrics(lab, score, prob=None):
    """Binary target: AUC of any score; Brier score if calibrated probabilities are given."""
    d = dict(n=int(lab.size), prevalence=float(lab.mean()), AUC=float(roc_auc_score(lab, score)))
    if prob is not None:
        d["brier"] = float(brier_score_loss(lab, np.clip(prob, 0, 1)))
    return d


def spaced_points(valid, res, min_dist, rng=RNG, n_cand=600_000):
    """Random sequential adsorption: random valid cells, accepted only if >= min_dist from all accepted points."""
    rr, cc = np.nonzero(valid)
    sel = rng.permutation(rr.size)[:n_cand]
    xs, ys = (cc[sel] + 0.5) * res, (rr[sel] + 0.5) * res
    cell = min_dist / np.sqrt(2)
    grid = {}
    keep = []
    for k in range(sel.size):
        gx, gy = int(xs[k] // cell), int(ys[k] // cell)
        ok = True
        for ix in range(gx - 2, gx + 3):
            for iy in range(gy - 2, gy + 3):
                j = grid.get((ix, iy))
                if j is not None and (xs[j] - xs[k]) ** 2 + (ys[j] - ys[k]) ** 2 < min_dist ** 2:
                    ok = False; break
            if not ok:
                break
        if ok:
            grid[(gx, gy)] = k; keep.append(k)
    keep = np.array(keep)
    return rr[sel[keep]], cc[sel[keep]]


# feature groups of the statistical models (physical INPUT variables only, no physics outputs)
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


def feature_matrix(X1, rr, cc, extra=()):
    """X1: dict of feature grids (a variant-X npz); returns the model matrix at the points (rr, cc)."""
    cls = X1["cls"][rr, cc]; cols = []
    for g in list(FEATS) + list(extra):
        cols.append((cls == int(g[-1])).astype(np.float32) if g.startswith("cls_") else X1[g][rr, cc].astype(np.float32))
    return np.nan_to_num(np.column_stack(cols))


def agg_mean(a, f):
    h, w = a.shape[0] // f, a.shape[1] // f
    b = a[: h * f, : w * f].reshape(h, f, w, f).astype(np.float32)
    n = np.isfinite(b).sum(axis=(1, 3))
    with np.errstate(invalid="ignore"):
        m = np.nanmean(b, axis=(1, 3))
    m[n < 0.5 * f * f] = np.nan
    return m


def reference(base, s):
    """canton PET aggregated to scale s (m), city mask; base grid is 2.5 m."""
    f = s // 5 * 2
    return agg_mean(base["ref_pet"], f), agg_mean(base["city"].astype(np.float32), f) >= 0.5
