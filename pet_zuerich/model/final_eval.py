#!/usr/bin/env python3
"""v5 final evaluation on the held-out 30 % test points (touched once, after all choices were made on the 70 %).

Physics (no fitting to the canton map; E6 parameters chosen on the 70 %): B, C, D, E, F (v3/v4), E1-E5, E6.
Statistics, trained on the 70 % (raw physical inputs, see metrics_lib.GROUPS):
  continuous PET:  RF, GB, ensemble mean            binary PET >= 35: MaxEnt, RF, GB, rank-averaged ensemble
  hybrid:          RF/GB with the E6 physics outputs (PET, Tmrt, Ta) as additional inputs
Leakage check: the same statistical models trained/tested with the 1 km block 70/30 split.
Usage: final_eval.py <base_lrk.npz> <points dir> <e6 feature pattern> <out dir>
"""
import json, sys, time, warnings
from pathlib import Path
import numpy as np
from scipy.stats import rankdata
from sklearn.ensemble import RandomForestRegressor, RandomForestClassifier, HistGradientBoostingRegressor, HistGradientBoostingClassifier
import elapid
sys.path.insert(0, str(Path(__file__).parent))
from metrics_lib import metrics, bin_metrics, feature_matrix, reference
from eval_points import score_on_points
warnings.filterwarnings("ignore")

BASE, PTS, E6, OUT = sys.argv[1], Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4]); OUT.mkdir(parents=True, exist_ok=True)
base = np.load(BASE)
PHYS = {**{v: f"/home/user/data/pet3/feat/features_{{s}}m_{v}.npz" for v in "BCDEF"},
        **{e: f"/home/user/data/pet5/feat/features_{{s}}m_X_{e}.npz" for e in ["E1", "E2", "E3", "E4", "E5"]}, "E6": E6}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def rf(task):
    return (RandomForestRegressor if task == "reg" else RandomForestClassifier)(n_estimators=300, min_samples_leaf=5, max_features=0.33,
                                                                                 n_jobs=4, random_state=0)


def gb(task):
    return (HistGradientBoostingRegressor if task == "reg" else HistGradientBoostingClassifier)(
        max_iter=300, learning_rate=0.06, max_leaf_nodes=31, min_samples_leaf=40, l2_regularization=1.0, random_state=0)


R = {"physics_test": score_on_points(base, PTS, "test", PHYS), "physics_train": score_on_points(base, PTS, "train", PHYS),
     "physics_all_cells_note": "E1-E6 were chosen/derived on the training points; only the test-point scores are independent"}
log("physics scored")
R["statistics"] = {}
for s in (5, 10, 100):
    ref, _ = reference(base, s)
    p = np.load(PTS / f"points_{s}m.npz"); rr, cc = p["rr"], p["cc"]
    X1 = dict(np.load(f"/home/user/data/pet5/feat/features_{s}m_X_E1.npz"))
    X = feature_matrix(X1, rr, cc)
    ph = np.load(E6.format(s=s)); Xh = np.column_stack([X, ph["pet"][rr, cc], ph["tmrt"][rr, cc], ph["ta"][rr, cc]])
    Xh = np.nan_to_num(Xh)
    y = ref[rr, cc]; hot = (y >= 35).astype(int)
    out = {}
    for split in ("is_test", "is_test_block"):
        te = p[split]; tr = ~te; d = {}
        preds = {}
        for name, mk in (("RF", rf), ("GB", gb)):
            m = mk("reg").fit(X[tr], y[tr]); preds[name] = m.predict(X[te]); d[f"{name}_pet"] = metrics(y[te], preds[name])
            mh = mk("reg").fit(Xh[tr], y[tr]); d[f"{name}_hybrid_pet"] = metrics(y[te], mh.predict(Xh[te]))
        d["ENS_pet"] = metrics(y[te], (preds["RF"] + preds["GB"]) / 2)
        sc = {}
        for name, mk in (("RF", rf), ("GB", gb)):
            m = mk("bin").fit(X[tr], hot[tr]); pr = m.predict_proba(X[te])[:, 1]; sc[name] = pr
            d[f"{name}_hot35"] = bin_metrics(hot[te], pr, pr)
        me = elapid.MaxentModel(feature_types=["linear", "quadratic", "hinge"], beta_multiplier=1.5, n_cpus=4, random_state=0)
        me.fit(X[tr], hot[tr]); sc["MaxEnt"] = np.asarray(me.predict(X[te])).ravel()
        d["MaxEnt_hot35"] = bin_metrics(hot[te], sc["MaxEnt"])
        d["ENS_hot35"] = bin_metrics(hot[te], np.mean([rankdata(v) / v.size for v in sc.values()], axis=0))
        e6 = ph["pet"][rr, cc][te]; ok = np.isfinite(e6)
        d["E6_physics_hot35"] = bin_metrics(hot[te][ok], e6[ok])
        out[split] = d
        log(s, split, "RF R2 %.3f GB %.3f ENS %.3f hybrid-GB %.3f | hot35 AUC RF %.3f GB %.3f MaxEnt %.3f ENS %.3f E6 %.3f" % (
            d["RF_pet"]["R2"], d["GB_pet"]["R2"], d["ENS_pet"]["R2"], d["GB_hybrid_pet"]["R2"], d["RF_hot35"]["AUC"],
            d["GB_hot35"]["AUC"], d["MaxEnt_hot35"]["AUC"], d["ENS_hot35"]["AUC"], d["E6_physics_hot35"]["AUC"]))
    R["statistics"][f"{s}m"] = out
    json.dump(R, open(OUT / "final_results.json", "w"), indent=1)
log("done")
