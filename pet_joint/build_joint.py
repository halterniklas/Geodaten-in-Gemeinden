#!/usr/bin/env python3
"""Joint point tables Zurich (ZH) + Münchenstein (MST) for the combined analysis.

For each site and scale (10 m, 100 m), on the existing spaced random points (>= 50 m apart, 70/30 split, unchanged):
  - the 40 physical input features of the v5 ensemble (metrics_lib.FEATS)
  - NEW gradient features (distance from the edge INTO a patch, on the scale grid):
        d_into_water   distance from the shore, for water cells (0 elsewhere)
        d_into_sealed  distance to the nearest vegetation/water cell, for sealed/open and track cells (street/square/
                       railway "fetch"; 0 elsewhere)
        d_into_rail    distance to the nearest non-track cell, for track cells
        d_into_canopy  distance from the canopy edge for tree cells (= d_in of the physics)
        f_sealed_200, f_sealed_500, f_green_200, f_green_500   larger-scale shares (fetch context)
  - NEW Arealstatistik (BFS, NOAS04; latest survey: ZH 2016, MST 2024): 72 base categories of the hectare sample
    point nearest to the cell (as72, categorical) and the shares of the 17 classes among the 3x3 hectare points
    around it (as17_s1 ... as17_s17)
  - reference (ZH: canton PET, mean of the 5 m map; MST: class midpoint + class bounds), physics PET
    (E6 with the Zurich parameters on both sites, E6BL for MST), land-cover class
Usage: build_joint.py <out dir>"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy.ndimage import uniform_filter
sys.path.insert(0, "/home/user/Geodaten-in-Gemeinden/pet_zuerich/model")
from metrics_lib import FEATS, feature_matrix, agg_mean
sys.path.insert(0, str(Path(__file__).parent))
from gradlib import gradient_features

OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
SITES = {
    "ZH": dict(base="/home/user/data/pet4/base_lrk.npz", feat="/home/user/data/pet5/feat/features_{s}m_X_E6.npz",
               pts="/home/user/data/pet5/ens/points_{s}m.npz", gmde=261),
    "MST": dict(base="/home/user/data/mst/base_lrk.npz", feat="/home/user/data/mst/feat/features_{s}m_X_E6ZH.npz",
                feat_bl="/home/user/data/mst/feat/features_{s}m_X_E6BL.npz", pts="/home/user/data/mst/ens/points_{s}m.npz", gmde=2769),
}
AS = pd.read_csv("/home/user/data/areal/arealstatistik_2056.csv", sep=";", usecols=["E_COORD", "N_COORD", "AS_72", "AS_17", "FJ"])
GRAD = ["d_into_water", "d_into_sealed", "d_into_rail", "d_into_canopy", "f_sealed_200", "f_sealed_500", "f_green_200", "f_green_500"]
AS17 = [f"as17_s{k}" for k in range(1, 18)]


def areal(x, y):
    """as72 of the nearest hectare sample point, shares of the 17 classes among the 3x3 points around it"""
    e0, n0 = np.floor(x.min() / 100) * 100 - 200, np.floor(y.min() / 100) * 100 - 200
    e1, n1 = np.ceil(x.max() / 100) * 100 + 200, np.ceil(y.max() / 100) * 100 + 200
    sub = AS[(AS.E_COORD >= e0) & (AS.E_COORD <= e1) & (AS.N_COORD >= n0) & (AS.N_COORD <= n1)]
    W, H = int((e1 - e0) / 100) + 1, int((n1 - n0) / 100) + 1
    a72 = np.zeros((H, W), np.int16); a17 = np.zeros((H, W), np.int16)
    ci, ri = ((sub.E_COORD - e0) / 100).astype(int).values, ((sub.N_COORD - n0) / 100).astype(int).values
    a72[ri, ci] = sub.AS_72.values; a17[ri, ci] = sub.AS_17.values
    sh = np.stack([uniform_filter((a17 == k).astype(np.float32), 3) for k in range(1, 18)])
    ix, iy = np.round((x - e0) / 100).astype(int), np.round((y - n0) / 100).astype(int)
    return a72[iy, ix], sh[:, iy, ix].T, sorted(sub.FJ.unique().tolist())


frames = []
for site, c in SITES.items():
    base = np.load(c["base"]); T = base["transform"]
    for s in (10, 100):
        F = dict(np.load(c["feat"].format(s=s))); h, w = F["pet"].shape
        f = int(s / 2.5)
        if site == "MST" and s == 10:          # native classes, exact
            ref, lo, hi = (base[k][::4, ::4][:h, :w] for k in ("ref_pet", "ref_lo", "ref_hi"))
        else:
            ref = agg_mean(base["ref_pet"], f)[:h, :w]
            lo = agg_mean(base["ref_lo"], f)[:h, :w] if "ref_lo" in base else ref
            hi = agg_mean(base["ref_hi"], f)[:h, :w] if "ref_hi" in base else ref
        G = gradient_features(F, s)
        p = np.load(c["pts"].format(s=s)); rr, cc = p["rr"], p["cc"]
        ok = np.isfinite(ref[rr, cc]) & np.isfinite(F["pet"][rr, cc])
        rr, cc = rr[ok], cc[ok]
        X = feature_matrix(F, rr, cc)
        d = pd.DataFrame(X, columns=FEATS)
        for k, v in G.items():
            d[k] = v[rr, cc]
        x, y = T[2] + (cc + 0.5) * s, T[5] - (rr + 0.5) * s
        a72, a17, fj = areal(x, y)
        d["as72"] = a72
        for k in range(17):
            d[AS17[k]] = a17[:, k]
        d["site"], d["scale"], d["x"], d["y"], d["rr"], d["cc"] = site, s, x, y, rr, cc
        d["is_test"], d["is_test_block"] = p["is_test"][ok], p["is_test_block"][ok]
        d["ref"], d["ref_lo"], d["ref_hi"] = ref[rr, cc], lo[rr, cc], hi[rr, cc]
        d["pet_E6"] = F["pet"][rr, cc]; d["cls"] = F["cls"][rr, cc]
        d["pet_E6BL"] = np.load(c["feat_bl"].format(s=s))["pet"][rr, cc] if "feat_bl" in c else np.nan
        frames.append(d)
        print(site, s, len(d), "test", int(d.is_test.sum()), "Arealstatistik survey years", fj, "as72 n categories", d.as72.nunique(), flush=True)
J = pd.concat(frames, ignore_index=True)
J.to_pickle(OUT / "joint_points.pkl")
print(J.groupby(["site", "scale"]).size())
