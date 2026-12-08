#!/usr/bin/env python3
"""Score physics PET maps on the v5 sample points (train = 70 % or test = 30 %).
Usage: eval_points.py <base_lrk.npz> <points dir> <train|test|test_block|all> <out.json> name=path_pattern ...
path_pattern contains {s} for the scale, e.g. E=/home/user/data/pet3/feat/features_{s}m_E.npz"""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from metrics_lib import metrics, reference


def score_on_points(base, pts_dir, part, models, scales=(5, 10, 100)):
    out = {}
    for s in scales:
        ref, _ = reference(base, s)
        p = np.load(Path(pts_dir) / f"points_{s}m.npz")
        sel = {"train": ~p["is_test"], "test": p["is_test"], "test_block": p["is_test_block"],
               "all": np.ones(p["rr"].size, bool)}[part]
        rr, cc = p["rr"][sel], p["cc"][sel]; y = ref[rr, cc]
        out[f"{s}m"] = {}
        for name, pat in models.items():
            pet = np.load(pat.format(s=s))["pet"][rr, cc]
            ok = np.isfinite(pet) & np.isfinite(y)
            out[f"{s}m"][name] = metrics(y[ok], pet[ok])
    return out


if __name__ == "__main__":
    base = np.load(sys.argv[1])
    models = dict(a.split("=", 1) for a in sys.argv[5:])
    res = score_on_points(base, sys.argv[2], sys.argv[3], models)
    json.dump(res, open(sys.argv[4], "w"), indent=1)
    K = ["R2", "RMSE", "bias", "C_index", "AUC_stark_35", "AUC_cool_lt23", "kappa_quadratic", "loss_Huber_1K", "loss_heatwarning", "loss_ordinal_class"]
    for s, d in res.items():
        print("==", s, "n =", next(iter(d.values()))["n"])
        print(f"{'model':8s}" + "".join(f"{k[:12]:>13s}" for k in K))
        for m, v in d.items():
            print(f"{m:8s}" + "".join(f"{v[k]:13.3f}" for k in K))
