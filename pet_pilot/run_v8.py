#!/usr/bin/env python3
"""Last integration step before the Swiss model (v8): water and forest terms, alpine test site Engelberg (OW).

Sites
  training (70 % of points) / test (30 %): Zurich (ZH), Münchenstein (MST), Neuchâtel (NE, continuous canton values)
  alpine site Engelberg (ENG, ~1000 m, canton OW map decoded from geodienste.ch, 2 K classes): first fully held out;
  if the model is clearly worse there than in the lowland test sets, ENG's 70 % training points join the tuning and
  its 30 % test points are kept for the final check.
Stages (run in this order, one at a time: all write v8_results.json)
  points    point sets for NE and ENG (settlement area + 200 m, spaced >= 50 m; 100 m cells with >= 50 % settlement)
  variants  E8g (= pilot E8p + TmaxD weather field) and water / forest variants on all sites, 10 m + 100 m
  select    best variant on the training points of ZH + MST + NE (mean Huber loss over sites, 10 m + 100 m)
  engtest   ENG fully held out + test points of ZH/MST/NE -> decision "worse?"
  ens       residual ensemble (RF + GB) on the training points of all used sites -> 3 most important feature groups
  grid      grid over the parameters of those groups (+ alpine levers) on the training points of all used sites -> E9
  final     E9 vs E8g vs best variant on all test sets, maps for ENG and Chur
Usage: run_v8.py <stage>"""
import sys, json, subprocess, itertools, glob
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, "/home/user/Geodaten-in-Gemeinden/pet_zuerich/model"); sys.path.insert(0, str(Path(__file__).parent))
from metrics_lib import metrics, feature_matrix, FEATS, GROUPS, agg_mean, spaced_points, reference

stage = sys.argv[1] if len(sys.argv) > 1 else "none"
D = Path("/home/user/data/pilot"); V8 = D / "v8"; RUNS = V8 / "runs"; RES_F = V8 / "v8_results.json"; V8.mkdir(exist_ok=True)
REPO = Path("/home/user/Geodaten-in-Gemeinden/pet_pilot"); (REPO / "results").mkdir(exist_ok=True)
SITES = {
    "ZH": dict(base="/home/user/data/pet4/base_lrk.npz", pts="/home/user/data/pet5/ens", tgrid=str(D / "zh_tgrid_dT.tif"),
               csv=sorted(glob.glob("/home/user/data/pet2/src/ogd-smn_sma_t_*.csv")), station="47.381003,8.567194,604,2685223,1248410"),
    "MST": dict(base="/home/user/data/mst/base_lrk.npz", pts="/home/user/data/mst/ens", tgrid=str(D / "mst_tgrid_dT.tif"),
                csv=sorted(glob.glob("/home/user/data/mst/src/ogd-smn_bas_t_*.csv")), station="47.541142,7.583525,316,2610909,1265612"),
    "NE": dict(base=str(D / "ne/base_lrk.npz"), tgrid=str(D / "ne/tgrid_dT.tif"),
               csv=sorted(glob.glob(str(D / "ogd-smn_neu_t_*.csv"))), station="47.000067,6.953297,485,2563087,1205560"),
    "ENG": dict(base=str(D / "eng/base_lrk.npz"), tgrid=str(D / "eng/tgrid_dT.tif"),
                csv=sorted(glob.glob(str(D / "ogd-smn_eng_t_*.csv"))), station="46.821639,8.410514,1036,2674162,1186069"),
    "CHUR": dict(base=str(D / "chur/base_lrk.npz"), tgrid=str(D / "chur/tgrid_dT.tif"),
                 csv=sorted(glob.glob(str(D / "ogd-smn_chu_t_*.csv"))), station="46.870572,9.530761,556,2759485,1193176"),
}
E8P = {"subgrid_mix": True, "water": True, "lst_sealed": True, "dmax_large": 3.0, "L_in": 15.0, "tau_veg": 0.1, "wind_scale": 0.85,
       "lawn_dtg_scale": 1.4, "fetch_cut": 2.0, "fetch_L": 20.0, "rail_dtg_scale": 1.0, "wg_shore": 5.0, "wg_amp": 8.0, "wg_L": 400.0}
E8G = dict(E8P, ta_grid="__SITE__")
# water term fitted on the water cells of the training maps without their test points (see README, "v8")
WATER = {"wg_shore": 6.7, "wg_amp": 10.4, "wg_L": 420.0, "wg_p": 0.75}
VARIANTS = {"E8g": {}, "W": WATER, "W-F-": dict(WATER, forest_off=-0.5), "W-F+": dict(WATER, forest_off=0.5),
            "W-Fl": dict(WATER, forest_lapse=0.004)}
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
    return out


def points(site, s):
    """rr, cc, y, is_test at scale s"""
    if site in ("ZH", "MST"):
        p = np.load(Path(SITES[site]["pts"]) / f"points_{s}m.npz"); ref, _ = reference(np.load(SITES[site]["base"]), s)
        return p["rr"], p["cc"], ref[p["rr"], p["cc"]], p["is_test"]
    p = np.load(V8 / f"pts_{site}_{s}m.npz")
    return p["rr"], p["cc"], p["y"], p["is_test"]


def score(site, s, tag, cfg, part):
    rr, cc, y, te = points(site, s)
    sel = {"train": ~te, "test": te, "all": np.ones(te.size, bool)}[part]
    pet = np.load(run(site, s, tag, cfg))["pet"]
    rr, cc, y = rr[sel], cc[sel], y[sel]; inb = (rr < pet.shape[0]) & (cc < pet.shape[1])
    pr = np.full(y.size, np.nan, np.float32); pr[inb] = pet[rr[inb], cc[inb]]
    ok = np.isfinite(pr) & np.isfinite(y)
    return metrics(y[ok], pr[ok])


def joint(tag, cfg, sites, s, part="train"):
    r = {site: score(site, s, tag, cfg, part) for site in sites}
    r["joint_Huber"] = float(np.mean([r[x]["loss_Huber_1K"] for x in sites]))
    return r


def pmap(f, items, n=3):
    with ThreadPoolExecutor(n) as ex:
        return list(ex.map(f, items))


KEYS = ("n", "R2", "MAE", "RMSE", "bias", "C_index", "AUC_stark_35", "AUC_cool_lt23", "kappa_quadratic", "class_acc", "class_within1",
        "loss_Huber_1K", "loss_heatwarning")
short = lambda m: {k: m[k] for k in KEYS if k in m}
TRAIN = ["ZH", "MST", "NE"]

if stage == "points":
    from scipy.ndimage import binary_dilation
    AS = pd.read_csv("/home/user/data/areal/arealstatistik_2056.csv", sep=";", usecols=["E_COORD", "N_COORD", "AS_17"])
    for site, seed in (("NE", 2), ("ENG", 3)):
        b = np.load(SITES[site]["base"]); T = b["transform"]; s = 10
        ref10, _ = reference(b, 10); H, W = ref10.shape; x0, y1 = T[2], T[5]
        sub = AS[(AS.E_COORD >= x0 - 300) & (AS.E_COORD <= x0 + W * s + 300) & (AS.N_COORD >= y1 - H * s - 300) & (AS.N_COORD <= y1 + 300)]
        settle = np.zeros((H, W), bool)
        for e, n, a17 in sub[["E_COORD", "N_COORD", "AS_17"]].values:     # settlement & urban classes 1-5, hectare cells
            if a17 <= 5:
                c0, r0 = int(round((e - 50 - x0) / s)), int(round((y1 - (n + 50)) / s))
                settle[max(r0, 0):max(r0 + 10, 0), max(c0, 0):max(c0 + 10, 0)] = True
        mask = binary_dilation(settle, iterations=20) & np.isfinite(ref10)
        rng = np.random.default_rng(seed)
        if site == "NE":      # the pilot's spaced points with continuous canton values (GetFeatureInfo)
            p = np.load(D / "ne/points_10m.npz"); rr, cc, y = p["rr"], p["cc"], p["ref_cont"]
        else:
            rr, cc = spaced_points(mask, s, 50.0, rng=rng); y = ref10[rr, cc]
        te = rng.random(rr.size) < 0.3
        np.savez(V8 / f"pts_{site}_10m.npz", rr=rr, cc=cc, y=y, is_test=te, mask=mask)
        ref100, _ = reference(b, 100); m100 = agg_mean(mask.astype(np.float32), 10)
        hh, ww = min(ref100.shape[0], m100.shape[0]), min(ref100.shape[1], m100.shape[1])
        r1, c1 = np.nonzero((m100[:hh, :ww] >= 0.5) & np.isfinite(ref100[:hh, :ww]))
        te1 = rng.random(r1.size) < 0.3
        np.savez(V8 / f"pts_{site}_100m.npz", rr=r1, cc=c1, y=ref100[r1, c1], is_test=te1)
        print(site, "10 m points", rr.size, "valid", int(np.isfinite(y).sum()), "| 100 m cells", r1.size, "| mask share", round(float(mask.mean()), 3))

elif stage == "variants":
    jobs = [(site, s, v) for v in VARIANTS for site in TRAIN + ["ENG"] for s in (10, 100)]
    pmap(lambda j: run(j[0], j[1], j[2], dict(E8G, **VARIANTS[j[2]])), jobs)
    for v in VARIANTS:
        cfg = dict(E8G, **VARIANTS[v])
        res.setdefault("variants", {})[v] = dict(cfg=cfg, train_10m=joint(v, cfg, TRAIN, 10), train_100m=joint(v, cfg, TRAIN, 100))
        r = res["variants"][v]
        print(f"{v:6s} train joint Huber 10m {r['train_10m']['joint_Huber']:.3f} 100m {r['train_100m']['joint_Huber']:.3f} | R2 10m "
              + " ".join(f"{x} {r['train_10m'][x]['R2']:.3f}" for x in TRAIN), flush=True)
    save()

elif stage == "select":
    V = res["variants"]
    best = min(V, key=lambda v: V[v]["train_10m"]["joint_Huber"] + V[v]["train_100m"]["joint_Huber"])
    res["best_variant"] = best; save(); print("best variant (training points ZH + MST + NE, 10 m + 100 m):", best)

elif stage == "engtest":
    out = {}
    for v in ["E8g", res["best_variant"]]:
        cfg = res["variants"][v]["cfg"]; o = out[v] = {}
        for s in (10, 100):
            o[f"ENG_all_{s}m"] = short(score("ENG", s, v, cfg, "all"))
            for site in TRAIN:
                o[f"{site}_test_{s}m"] = short(score(site, s, v, cfg, "test"))
    b = res["best_variant"]; o = out[b]
    low = [o[f"{x}_test_10m"] for x in TRAIN]; eng = o["ENG_all_10m"]
    worse = bool(eng["R2"] < min(m["R2"] for m in low) - 0.05 or eng["MAE"] > max(m["MAE"] for m in low) + 0.3 or abs(eng["bias"]) > 1.0)
    out["decision"] = dict(rule="ENG worse if R2 < min(lowland test R2) - 0.05, or MAE > max(lowland test MAE) + 0.3 K, or |bias| > 1 K (10 m)",
                           worse=worse, ENG=eng, lowland=dict(zip(TRAIN, low)))
    res["engtest"] = out; save()
    for v in out:
        if v == "decision": continue
        print(v, " | ".join(f"{k}: R2 {m['R2']:.3f} MAE {m['MAE']:.2f} bias {m['bias']:+.2f}" for k, m in out[v].items()))
    print("ENG worse:", worse)

elif stage == "ens":
    from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor
    best = res["best_variant"]; cfg = res["variants"][best]["cfg"]
    used = TRAIN + (["ENG"] if res["engtest"]["decision"]["worse"] else [])
    X, y, w, site_of = [], [], [], []
    for site in used:
        F = dict(np.load(run(site, 10, best, cfg)))
        rr, cc, yy, te = points(site, 10); m = ~te & (rr < F["pet"].shape[0]) & (cc < F["pet"].shape[1])
        rr, cc, yy = rr[m], cc[m], yy[m]; ok = np.isfinite(yy) & np.isfinite(F["pet"][rr, cc]); rr, cc, yy = rr[ok], cc[ok], yy[ok]
        X.append(feature_matrix(F, rr, cc)); y.append(yy - F["pet"][rr, cc]); w.append(np.full(rr.size, 1.0 / (len(used) * rr.size)))
        site_of += [site] * rr.size
    X, y, w = np.vstack(X), np.concatenate(y), np.concatenate(w) * len(np.concatenate(y)); site_of = np.array(site_of)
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
    eff = {}
    for g, cols in GROUPS.items():
        j = [FEATS.index(c) for c in cols]; s_ = (X[:, j] - X[:, j].mean(0)) / (X[:, j].std(0) + 1e-9) @ np.ones(len(j))
        q1, q3 = np.quantile(s_, [0.25, 0.75]); eff[g] = float(y[s_ >= q3].mean() - y[s_ <= q1].mean())
    cls = X[:, [FEATS.index(f"cls_{k}") for k in range(1, 7)]].argmax(1) + 1
    by_cls = {st: {int(k): float(y[(cls == k) & (site_of == st)].mean()) for k in range(1, 7) if ((cls == k) & (site_of == st)).sum() > 20} for st in used}
    order = sorted(imp, key=imp.get, reverse=True)
    res["ens"] = dict(variant=best, sites=used, residual_r2=float(1 - np.mean((y[va] - pr(X[va])) ** 2) / np.var(y[va])),
                      importance_mse_increase=imp, effect_top_vs_bottom_quartile=eff, mean_residual_by_class_and_site=by_cls,
                      mean_residual_by_site={st: float(y[site_of == st].mean()) for st in used}, order=order)
    save(); print(json.dumps(res["ens"], indent=1))

elif stage == "grid":
    LEVER = {"vegetation": ("dmax_large", [2.5, 3.0, 3.5]), "landcover_class": ("lawn_dtg_scale", [1.2, 1.4, 1.6]),
             "sealing_tracks": ("sealed_dtg_scale", [0.8, 0.9, 1.0]), "surface_temp_terrain": ("lapse", [0.0065, 0.0095, 0.0125]),
             "water": ("wg_amp", [8.4, 10.4, 12.4]), "wind": ("wind_scale", [0.7, 0.85, 1.0]),
             "radiation_geometry": ("tau_veg", [0.07, 0.1, 0.14]), "building_form": ("fetch_cut", [1.0, 2.0, 3.0])}
    best = res["best_variant"]; basecfg = res["variants"][best]["cfg"]; used = res["ens"]["sites"]
    groups = [g for g in res["ens"]["order"] if g in LEVER][:3]
    if "ENG" in used and "surface_temp_terrain" not in groups:
        # the alpine site joined the tuning because its error grows with elevation (2-4 K too warm on the slopes):
        # the elevation lever replaces the third group
        groups = groups[:2] + ["surface_temp_terrain"]
    params = [LEVER[g] for g in groups]
    print("tuning on", used, groups, params, flush=True)
    G = res.setdefault("grid", {}); G["groups"] = groups; G["sites"] = used; G.setdefault("runs", {})
    cfgs = {}
    for vals in itertools.product(*[v for _, v in params]):
        cfg = dict(basecfg, **{p: v for (p, _), v in zip(params, vals)})
        cfgs["g_" + "_".join(f"{p}{v}" for (p, _), v in zip(params, vals))] = cfg

    def ev(kv):
        tag, cfg = kv
        if tag not in G["runs"]:
            G["runs"][tag] = dict(cfg=cfg, train_10m=joint(tag, cfg, used, 10))
            for site in used:
                run(site, 10, tag, cfg).unlink(missing_ok=True)
            print(tag, round(G["runs"][tag]["train_10m"]["joint_Huber"], 3), flush=True)
    pmap(ev, list(cfgs.items())); save()
    top = sorted(G["runs"], key=lambda t: G["runs"][t]["train_10m"]["joint_Huber"])[:3]
    for t in top:
        G["runs"][t]["train_100m"] = joint(t, G["runs"][t]["cfg"], used, 100)
    ch = min(top, key=lambda t: G["runs"][t]["train_10m"]["joint_Huber"] + G["runs"][t]["train_100m"]["joint_Huber"])
    ref_b = dict(train_10m=joint(best, basecfg, used, 10), train_100m=joint(best, basecfg, used, 100))
    G["choice"] = ch; G["best_variant_on_same_sites"] = {k: v["joint_Huber"] for k, v in ref_b.items()}
    res["E9_cfg"] = G["runs"][ch]["cfg"]; save()
    print("E9 =", ch, "train joint Huber 10m", G["runs"][ch]["train_10m"]["joint_Huber"], "100m", G["runs"][ch]["train_100m"]["joint_Huber"],
          "| best variant on the same sites", G["best_variant_on_same_sites"])

elif stage == "final":
    models = {"E8g": res["variants"]["E8g"]["cfg"], res["best_variant"]: res["variants"][res["best_variant"]]["cfg"], "E9": res["E9_cfg"]}
    eng_in_training = res["engtest"]["decision"]["worse"]
    out = {}
    for m, cfg in models.items():
        o = out[m] = {}
        for s in (10, 100):
            for site in TRAIN:
                o[f"{site}_test_{s}m"] = short(score(site, s, m, cfg, "test"))
            o[f"ENG_test_{s}m"] = short(score("ENG", s, m, cfg, "test"))
            o[f"ENG_all_{s}m"] = short(score("ENG", s, m, cfg, "all"))
        run("CHUR", 10, m, cfg)
        print(m, " | ".join(f"{k}: R2 {v['R2']:.3f} MAE {v['MAE']:.2f} bias {v['bias']:+.2f}" for k, v in o.items() if k.endswith("10m")), flush=True)
    out["note"] = ("ENG test = 30 % of ENG points; ENG training points were used for E9" if eng_in_training
                   else "ENG fully held out for every model")
    res["final"] = out; save()
    json.dump(res, open(REPO / "results/v8_results.json", "w"), indent=1)
