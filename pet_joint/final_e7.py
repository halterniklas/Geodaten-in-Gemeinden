#!/usr/bin/env python3
"""Final runs and evaluation of physics E7 (E6 + gradient terms, jointly tuned on the training points of Zurich and
Münchenstein; choice in <grid>/choice.json).
  1. E7 at 5, 10 and 100 m for both sites; GeoTIFFs (float32, °C, EPSG:2056, nodata -9999) at 5 and 10 m
  2. scores on each site's 30 % TEST points (scored once): E6 (Zurich parameters), E6BL (MST only), E7;
     paired Wilcoxon on the absolute error E7 vs E6; bias by land-cover class
  3. gradient re-test: slope of (canton - model) vs log2(1 + d/10 m) within water / trees / streets / tracks
     on the training points, for E6 and E7
Usage: final_e7.py <grid dir> <joint_points.pkl> <work dir> <repo dir>"""
import sys, json, glob, subprocess
from pathlib import Path
import numpy as np, pandas as pd, rasterio
from rasterio.transform import from_origin
from rasterio.enums import Resampling
from scipy.stats import wilcoxon
import statsmodels.api as sm
sys.path.insert(0, "/home/user/Geodaten-in-Gemeinden/pet_zuerich/model")
from metrics_lib import metrics

GRID, J, WORK, REPO = Path(sys.argv[1]), pd.read_pickle(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
CH = json.load(open(GRID / "choice.json")); CFG = CH["cfg"]
SITES = {"ZH": dict(base="/home/user/data/pet4/base_lrk.npz", csv=sorted(glob.glob("/home/user/data/pet2/src/ogd-smn_sma_t_*.csv")), station=None,
                    e6="/home/user/data/pet5/feat/features_{s}m_X_E6.npz", tif=REPO / "pet_zuerich/model/output/pet_14h_v6E7_{s}m.tif"),
         "MST": dict(base="/home/user/data/mst/base_lrk.npz", csv=["/home/user/data/mst/src/ogd-smn_bas_t_historical_2020-2029.csv",
                     "/home/user/data/mst/src/ogd-smn_bas_t_recent.csv"], station="47.541142,7.583525,316,2610909,1265612",
                     e6="/home/user/data/mst/feat/features_{s}m_X_E6ZH.npz", tif=REPO / "pet_muenchenstein/output/pet_14h_muenchenstein_E7_{s}m.tif")}
CLS = {1: "sealed/open", 2: "lawn", 3: "water", 4: "trees", 5: "tracks", 6: "bushes"}
out = {"cfg": CFG, "test": {}, "bias_by_class": {}, "wilcoxon_absErr_E7_vs_E6": {}, "gradient_missing_slope": {}}
for site, c in SITES.items():
    d = WORK / site; d.mkdir(parents=True, exist_ok=True); T = np.load(c["base"])["transform"]
    for s in (5, 10, 100):
        f = d / f"features_{s}m_X_E7.npz"
        if not f.exists():
            cmd = [sys.executable, "/home/user/Geodaten-in-Gemeinden/pet_zuerich/model/pet_model2.py", "--base", c["base"], "--res", str(s),
                   "--variant", "X", "--tag", "_E7", "--cfg", json.dumps(CFG), "--station-csv", *c["csv"], "--out", str(d)]
            if c["station"]: cmd += ["--station", c["station"]]
            subprocess.run(cmd, check=True, capture_output=True)
        if s in (5, 10):
            pet = np.load(f)["pet"]; a = np.where(np.isfinite(pet), pet, -9999).astype(np.float32)
            with rasterio.open(str(c["tif"]).format(s=s), "w", driver="GTiff", width=a.shape[1], height=a.shape[0], count=1, dtype="float32",
                               crs="EPSG:2056", transform=from_origin(T[2], T[5], s, s), nodata=-9999, tiled=True, compress="deflate", predictor=3) as o:
                o.write(a, 1); o.build_overviews([2, 4, 8], Resampling.average); o.update_tags(1, units="degC", quantity="PET 14h, physics E7")
                o.set_band_description(1, "PET 14:00 [degC], physics model E7")
    for s in (10, 100):
        P = J[(J.site == site) & (J.scale == s)].copy()
        P["pet_E7"] = np.load(d / f"features_{s}m_X_E7.npz")["pet"][P.rr.values, P.cc.values]
        te = P[P.is_test & np.isfinite(P.pet_E7)]
        models = {"E6 (Zurich parameters)": "pet_E6", "E7 (joint, gradient terms)": "pet_E7"}
        if site == "MST": models["E6BL (Münchenstein-tuned)"] = "pet_E6BL"
        for name, col in models.items():
            m = metrics(te.ref.values, te[col].values)
            r = {k: m[k] for k in ("n", "R2", "MAE", "RMSE", "bias", "C_index", "AUC_stark_35", "AUC_cool_lt23", "kappa_quadratic",
                                   "loss_Huber_1K", "loss_heatwarning")}
            if site == "MST" and s == 10:
                p = te[col].values; g = lambda v: np.digitize(v, [23, 27, 35, 41])
                r["in_canton_class"] = float(((p >= te.ref_lo.values) & (p < te.ref_hi.values)).mean())
                r["same_heat_group"] = float((g(p) == g(te.ref.values)).mean())
            out["test"][f"{site}|{s}m|{name}"] = r
            out["bias_by_class"][f"{site}|{s}m|{name}"] = {CLS[k]: [float((te[col] - te.ref)[te.cls == k].mean()), int((te.cls == k).sum())]
                                                          for k in CLS if (te.cls == k).sum() >= 10}
        for other in [k for k in models if k != "E7 (joint, gradient terms)"]:
            ae7, aeo = np.abs(te.pet_E7 - te.ref), np.abs(te[models[other]] - te.ref)
            out["wilcoxon_absErr_E7_vs_E6"][f"{site}|{s}m|vs {other}"] = dict(median_diff=float(np.median(ae7 - aeo)), p=float(wilcoxon(ae7, aeo).pvalue))
        if s == 10:
            tr = P[~P.is_test]
            for nm, k, dk in (("water", 3, "d_into_water"), ("trees", 4, "d_into_canopy"), ("streets", 1, "d_into_sealed"), ("tracks", 5, "d_into_sealed")):
                q = tr[tr.cls == k]
                if len(q) < 15: continue
                X = sm.add_constant(np.log2(1 + q[dk].values / 10)); rr_ = {}
                for mm in ("pet_E6", "pet_E7"):
                    fit = sm.OLS(q.ref.values - q[mm].values, X).fit(cov_type="HC3")
                    rr_[mm] = dict(slope=float(fit.params[1]), ci95=[float(v) for v in fit.conf_int()[1]], p=float(fit.pvalues[1]))
                out["gradient_missing_slope"][f"{site}|{nm}"] = dict(n=len(q), **rr_)
json.dump(out, open(REPO / "pet_joint/comparison/final_e7.json", "w"), indent=1)
for k, v in out["test"].items():
    print(f"{k:50s} R2 {v['R2']:.3f} MAE {v['MAE']:.2f} RMSE {v['RMSE']:.2f} bias {v['bias']:+.2f} AUC35 {v['AUC_stark_35']:.3f} Huber {v['loss_Huber_1K']:.2f} kq {v['kappa_quadratic']:.3f}"
          + (f" inclass {v['in_canton_class']:.2f} group {v['same_heat_group']:.2f}" if "in_canton_class" in v else ""))
for k, v in out["wilcoxon_absErr_E7_vs_E6"].items(): print(k, v)
for k, v in out["bias_by_class"].items(): print(k, {a: round(b[0], 2) for a, b in v.items()})
for k, v in out["gradient_missing_slope"].items(): print(k, v["n"], {m: (round(x["slope"], 2), f"{x['p']:.1e}") for m, x in v.items() if m != "n"})
