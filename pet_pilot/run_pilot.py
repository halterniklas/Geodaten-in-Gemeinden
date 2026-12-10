#!/usr/bin/env python3
"""Swiss pilot: E7 variants on the training sites (Zurich, Münchenstein) and the held-out cities (Neuchâtel with the
canton's official map, Chur model-only), statistical (ensemble) tuning of the best variant on the TRAINING points of
the training sites, and the final test in Neuchâtel (never used for any choice).

Stages (run in this order):
  variants   E7 / E7-nolake / E7-grid / E7-lapse at 10 m (+100 m for scoring) on all sites
  select     best variant = lowest joint Huber loss on the ZH + MST 10 m training points
  ens        RF + GB ensemble on the residual (canton - best variant) at the ZH + MST training points:
             grouped permutation importance -> the 3 most important feature groups -> parameters to tune
  grid       grid over those parameters (3 values each) on ZH + MST training points (10 m), check of the best 3 at
             100 m -> E8p (pilot)
  nepoints   spaced test points (>= 50 m) in Neuchâtel's settlement area + 200 m, continuous canton values from the
             SITN WMS (GetFeatureInfo)
  final      E8p on all sites; scores on ZH/MST 30 % test points and on Neuchâtel; maps
Usage: run_pilot.py <stage>"""
import sys, json, subprocess, itertools, glob
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, "/home/user/Geodaten-in-Gemeinden/pet_zuerich/model"); sys.path.insert(0, str(Path(__file__).parent))
from metrics_lib import metrics, feature_matrix, FEATS, GROUPS, agg_mean, spaced_points
from eval_points import score_on_points

stage = sys.argv[1]
D = Path("/home/user/data/pilot"); RUNS = D / "runs"; RES_F = D / "pilot_results.json"
REPO = Path("/home/user/Geodaten-in-Gemeinden/pet_pilot"); (REPO / "results").mkdir(exist_ok=True)
SITES = {
    "ZH": dict(base="/home/user/data/pet4/base_lrk.npz", pts="/home/user/data/pet5/ens", tgrid=str(D / "zh_tgrid_dT.tif"),
               csv=sorted(glob.glob("/home/user/data/pet2/src/ogd-smn_sma_t_*.csv")), station="47.381003,8.567194,604,2685223,1248410"),
    "MST": dict(base="/home/user/data/mst/base_lrk.npz", pts="/home/user/data/mst/ens", tgrid=str(D / "mst_tgrid_dT.tif"),
                csv=sorted(glob.glob("/home/user/data/mst/src/ogd-smn_bas_t_*.csv")), station="47.541142,7.583525,316,2610909,1265612"),
    "NE": dict(base=str(D / "ne/base_lrk.npz"), tgrid=str(D / "ne/tgrid_dT.tif"), bfs=6458,
               csv=sorted(glob.glob(str(D / "ogd-smn_neu_t_*.csv"))), station="47.000067,6.953297,485,2563087,1205560"),
    "CHUR": dict(base=str(D / "chur/base_lrk.npz"), tgrid=str(D / "chur/tgrid_dT.tif"), bfs=3901,
                 csv=sorted(glob.glob(str(D / "ogd-smn_chu_t_*.csv"))), station="46.870572,9.530761,556,2759485,1193176"),
}
E7 = {"subgrid_mix": True, "water": True, "lst_sealed": True, "dmax_large": 2.5, "L_in": 15.0, "tau_veg": 0.06, "wind_scale": 1.0,
      "lawn_dtg_scale": 1.4, "fetch_cut": 2.0, "fetch_L": 20.0, "rail_dtg_scale": 1.0, "wg_shore": 5.0, "wg_amp": 8.0, "wg_L": 400.0}
VARIANTS = {"E7": {}, "E7-nolake": {"wg_shore": 0.0, "wg_amp": 0.0}, "E7-grid": {"ta_grid": "__SITE__"}, "E7-lapse": {"lapse": 0.003}}
res = json.load(open(RES_F)) if RES_F.exists() else {}
save = lambda: json.dump(res, open(RES_F, "w"), indent=1)


def cfg_for(site, cfg):
    c = dict(cfg)
    if c.get("ta_grid") == "__SITE__": c["ta_grid"] = SITES[site]["tgrid"]
    return c


def run(site, s, tag, cfg):
    c = SITES[site]; d = RUNS / site; d.mkdir(parents=True, exist_ok=True)
    out = d / f"features_{s}m_X_{tag}.npz"
    if not out.exists():
        subprocess.run([sys.executable, "/home/user/Geodaten-in-Gemeinden/pet_zuerich/model/pet_model2.py", "--base", c["base"],
                        "--res", str(s), "--variant", "X", "--tag", f"_{tag}", "--cfg", json.dumps(cfg_for(site, cfg)),
                        "--station-csv", *c["csv"], "--station", c["station"], "--out", str(d)], check=True, capture_output=True)
    return str(d / f"features_{{s}}m_X_{tag}.npz")


def train_score(tag, cfg, s, part="train"):
    r = {}
    for site in ("ZH", "MST"):
        pat = run(site, s, tag, cfg)
        r[site] = score_on_points(np.load(SITES[site]["base"]), SITES[site]["pts"], part, {tag: pat}, scales=(s,))[f"{s}m"][tag]
    r["joint_Huber"] = (r["ZH"]["loss_Huber_1K"] + r["MST"]["loss_Huber_1K"]) / 2
    return r


def pmap(f, items, n=3):
    with ThreadPoolExecutor(n) as ex:
        return list(ex.map(f, items))


if stage == "variants":
    jobs = [(site, s, v) for v in VARIANTS for site in SITES for s in ((10, 100) if site != "CHUR" else (10,))]
    pmap(lambda j: run(j[0], j[1], j[2], dict(E7, **VARIANTS[j[2]])), jobs)
    for v in VARIANTS:
        cfg = dict(E7, **VARIANTS[v])
        res.setdefault("variants", {})[v] = dict(cfg=cfg, train_10m=train_score(v, cfg, 10), train_100m=train_score(v, cfg, 100),
                                                 test_10m=train_score(v, cfg, 10, "test"), test_100m=train_score(v, cfg, 100, "test"))
        r = res["variants"][v]
        print(f"{v:10s} train joint Huber 10m {r['train_10m']['joint_Huber']:.3f} 100m {r['train_100m']['joint_Huber']:.3f} | "
              f"ZH R2 {r['train_10m']['ZH']['R2']:.3f} MST R2 {r['train_10m']['MST']['R2']:.3f}", flush=True)
    save()

elif stage == "select":
    V = res["variants"]
    best = min(V, key=lambda v: V[v]["train_10m"]["joint_Huber"] + V[v]["train_100m"]["joint_Huber"])
    res["best_variant"] = best; save(); print("best variant (training points, 10 m + 100 m):", best)

elif stage == "ens":
    from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor
    best = res["best_variant"]; X, y, w, site_of = [], [], [], []
    for site in ("ZH", "MST"):
        F = dict(np.load(run(site, 10, best, {}).format(s=10)))
        ref = agg_mean(np.load(SITES[site]["base"])["ref_pet"], 4)[: F["pet"].shape[0], : F["pet"].shape[1]]
        p = np.load(Path(SITES[site]["pts"]) / "points_10m.npz"); m = ~p["is_test"]
        rr, cc = p["rr"][m], p["cc"][m]; ok = np.isfinite(ref[rr, cc]) & np.isfinite(F["pet"][rr, cc]); rr, cc = rr[ok], cc[ok]
        X.append(feature_matrix(F, rr, cc)); y.append(ref[rr, cc] - F["pet"][rr, cc]); w.append(np.full(rr.size, 0.5 / rr.size)); site_of += [site] * rr.size
    X, y, w = np.vstack(X), np.concatenate(y), np.concatenate(w) * len(np.concatenate(y))
    rng = np.random.default_rng(0); idx = rng.permutation(y.size); k = int(0.8 * y.size); tr_, va = idx[:k], idx[k:]
    rf = RandomForestRegressor(n_estimators=250, min_samples_leaf=5, max_features=0.33, n_jobs=4, random_state=0).fit(X[tr_], y[tr_], sample_weight=w[tr_])
    gb = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.06, max_leaf_nodes=31, min_samples_leaf=40, l2_regularization=1.0,
                                       random_state=0).fit(X[tr_], y[tr_], sample_weight=w[tr_])
    pr = lambda Z: 0.5 * (rf.predict(Z) + gb.predict(Z))
    base_mse = float(np.mean((y[va] - pr(X[va])) ** 2)); imp = {}
    for g, cols in GROUPS.items():
        j = [FEATS.index(c) for c in cols]; inc = []
        for rep in range(3):
            Z = X[va].copy(); Z[:, j] = Z[rng.permutation(va.size)][:, j]; inc.append(float(np.mean((y[va] - pr(Z)) ** 2)) - base_mse)
        imp[g] = float(np.mean(inc))
    # signed effect of each group = residual explained by the group's features alone (mean residual in its top vs bottom quartile)
    eff = {}
    for g, cols in GROUPS.items():
        j = [FEATS.index(c) for c in cols]; s_ = (X[:, j] - X[:, j].mean(0)) / (X[:, j].std(0) + 1e-9) @ np.ones(len(j))
        q1, q3 = np.quantile(s_, [0.25, 0.75]); eff[g] = float(y[s_ >= q3].mean() - y[s_ <= q1].mean())
    cls = X[:, [FEATS.index(f"cls_{k}") for k in range(1, 7)]].argmax(1) + 1
    by_cls = {int(k): float(y[cls == k].mean()) for k in range(1, 7) if (cls == k).sum() > 20}
    order = sorted(imp, key=imp.get, reverse=True)
    res["ens"] = dict(variant=best, residual_r2=float(1 - np.mean((y[va] - pr(X[va])) ** 2) / np.var(y[va])),
                      importance_mse_increase=imp, effect_top_vs_bottom_quartile=eff, mean_residual_by_class=by_cls, order=order)
    save(); print(json.dumps(res["ens"], indent=1))

elif stage == "grid":
    # feature group -> physics parameter it acts on, with the grid of values around E7 (all within literature ranges)
    LEVER = {"vegetation": ("dmax_large", [2.0, 2.5, 3.0]), "landcover_class": ("lawn_dtg_scale", [1.2, 1.4, 1.6]),
             "sealing_tracks": ("sealed_dtg_scale", [0.8, 0.9, 1.0]), "surface_temp_terrain": ("k_lst", [0.2, 0.3, 0.4]),
             "water": ("dt_water", [1.0, 2.0, 3.0]), "wind": ("wind_scale", [0.85, 1.0, 1.15]),
             "radiation_geometry": ("tau_veg", [0.03, 0.06, 0.10]), "building_form": ("fetch_cut", [1.0, 2.0, 3.0])}
    best = res["best_variant"]; basecfg = res["variants"][best]["cfg"]
    groups = [g for g in res["ens"]["order"] if g in LEVER][:3]; params = [LEVER[g] for g in groups]
    print("tuning", groups, params)
    G = res.setdefault("grid", {}); G["groups"] = groups; G.setdefault("runs", {})
    cfgs = {}
    for vals in itertools.product(*[v for _, v in params]):
        cfg = dict(basecfg, **{p: v for (p, _), v in zip(params, vals)})
        cfgs["g_" + "_".join(f"{p}{v}" for (p, _), v in zip(params, vals))] = cfg

    def ev(kv):
        tag, cfg = kv
        if tag not in G["runs"]:
            G["runs"][tag] = dict(cfg=cfg, train_10m=train_score(tag, cfg, 10))
            for site in ("ZH", "MST"):
                Path(run(site, 10, tag, cfg).format(s=10)).unlink(missing_ok=True)
            print(tag, round(G["runs"][tag]["train_10m"]["joint_Huber"], 3), flush=True)
    pmap(ev, list(cfgs.items())); save()
    top = sorted(G["runs"], key=lambda t: G["runs"][t]["train_10m"]["joint_Huber"])[:3]
    for t in top:
        G["runs"][t]["train_100m"] = train_score(t, G["runs"][t]["cfg"], 100)
    ch = min(top, key=lambda t: G["runs"][t]["train_10m"]["joint_Huber"] + G["runs"][t]["train_100m"]["joint_Huber"])
    G["choice"] = ch; res["E8p_cfg"] = G["runs"][ch]["cfg"]; save()
    print("E8p =", ch, "train joint Huber 10m", G["runs"][ch]["train_10m"]["joint_Huber"], "100m", G["runs"][ch]["train_100m"]["joint_Huber"],
          "| best variant", res["variants"][best]["train_10m"]["joint_Huber"], res["variants"][best]["train_100m"]["joint_Huber"])

elif stage == "nepoints":
    import geopandas as gpd
    from scipy.ndimage import binary_dilation
    from fetch_pet_ne import query_points
    b = np.load(SITES["NE"]["base"]); T = b["transform"]; s = 10
    ref = b["ref_pet"][::4, ::4]; H, W = ref.shape
    AS = pd.read_csv("/home/user/data/areal/arealstatistik_2056.csv", sep=";", usecols=["E_COORD", "N_COORD", "AS_17"])
    x0, y1 = T[2], T[5]; sub = AS[(AS.E_COORD >= x0 - 300) & (AS.E_COORD <= x0 + W * s + 300) & (AS.N_COORD >= y1 - H * s - 300) & (AS.N_COORD <= y1 + 300)]
    settle = np.zeros((H, W), bool)
    for e, n, a17 in sub[["E_COORD", "N_COORD", "AS_17"]].values:   # settlement & urban classes 1-5, hectare cells
        if a17 <= 5:
            c0, r0 = int((e - 50 - x0) / s), int((y1 - (n + 50)) / s)
            settle[max(r0, 0):max(r0 + 10, 0), max(c0, 0):max(c0 + 10, 0)] = True
    mask = binary_dilation(settle, iterations=20) & np.isfinite(ref)       # + 200 m
    rr, cc = spaced_points(mask, s, 50.0, rng=np.random.default_rng(1))
    xs, ys = x0 + (cc + 0.5) * s, y1 - (rr + 0.5) * s
    v = query_points(xs, ys)
    np.savez(D / "ne/points_10m.npz", rr=rr, cc=cc, x=xs, y=ys, ref_cont=v, mask=mask)
    print("NE points", rr.size, "with value", int(np.isfinite(v).sum()), "mask share", round(float(mask.mean()), 3),
          "decoded-class check", float(np.mean((v >= b["ref_lo"][::4, ::4][rr, cc] - 1e-3) & (v <= b["ref_hi"][::4, ::4][rr, cc] + 1e-3))))

elif stage == "final":
    models = {v: dict(E7, **VARIANTS[v]) for v in VARIANTS}; models["E8p"] = res["E8p_cfg"]
    jobs = [(site, s, m) for m in models for site in SITES for s in ((10, 100) if site != "CHUR" else (10,))]
    pmap(lambda j: run(j[0], j[1], j[2], models[j[2]]), jobs)
    out = {}
    p = np.load(D / "ne/points_10m.npz"); b = np.load(SITES["NE"]["base"])
    lo, hi = b["ref_lo"][::4, ::4], b["ref_hi"][::4, ::4]; mask = p["mask"]
    g = lambda v: np.digitize(v, [23, 29, 35, 41])
    for m, cfg in models.items():
        out.setdefault(m, {})["ZH_MST_test_10m"] = train_score(m, cfg, 10, "test")
        out[m]["ZH_MST_test_100m"] = train_score(m, cfg, 100, "test")
        pet = np.load(run("NE", 10, m, cfg).format(s=10))["pet"]
        y = p["ref_cont"]; pr_ = pet[p["rr"], p["cc"]]; ok = np.isfinite(y) & np.isfinite(pr_)
        r = metrics(y[ok], pr_[ok]); r = {k: r[k] for k in ("n", "R2", "MAE", "RMSE", "bias", "C_index", "AUC_stark_35", "AUC_cool_lt23",
                                                          "kappa_quadratic", "class_acc", "class_within1", "loss_Huber_1K", "loss_heatwarning")}
        r["same_heat_group"] = float((g(pr_[ok]) == g(y[ok])).mean())
        h_, w_ = pet.shape; cellok = mask[:h_, :w_] & np.isfinite(pet)
        r["all_cells_in_canton_2K_class"] = float(((pet >= lo[:h_, :w_]) & (pet < hi[:h_, :w_]))[cellok].mean())
        r["all_cells_n"] = int(cellok.sum())
        # 100 m: mean of decoded class midpoints vs mean model PET (settlement mask)
        P100 = np.load(run("NE", 100, m, cfg).format(s=100))["pet"]; R100 = agg_mean(b["ref_pet"], 40)[: P100.shape[0], : P100.shape[1]]
        M100 = agg_mean(mask.astype(np.float32), 10); hh, ww = (min(a.shape[0] for a in (P100, R100, M100)), min(a.shape[1] for a in (P100, R100, M100)))
        P100, R100, M100 = P100[:hh, :ww], R100[:hh, :ww], M100[:hh, :ww]
        k = np.isfinite(R100) & np.isfinite(P100) & (M100 >= 0.5)
        r100 = metrics(R100[k], P100[k]); r["100m"] = {q: r100[q] for q in ("n", "R2", "MAE", "RMSE", "bias", "AUC_stark_35", "loss_Huber_1K")}
        out[m]["NE"] = r
        print(f"{m:10s} NE 10m R2 {r['R2']:.3f} MAE {r['MAE']:.2f} bias {r['bias']:+.2f} AUC35 {r['AUC_stark_35']:.3f} Huber {r['loss_Huber_1K']:.2f} "
              f"group {r['same_heat_group']:.2f} in2K {r['all_cells_in_canton_2K_class']:.2f} | 100m R2 {r['100m']['R2']:.3f} MAE {r['100m']['MAE']:.2f} | "
              f"ZH/MST test 10m R2 {out[m]['ZH_MST_test_10m']['ZH']['R2']:.3f}/{out[m]['ZH_MST_test_10m']['MST']['R2']:.3f}", flush=True)
    res["final"] = out; save()
    json.dump(res, open(REPO / "results/pilot_results.json", "w"), indent=1)
