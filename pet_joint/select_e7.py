#!/usr/bin/env python3
"""Joint tuning of physics E7 = E6 + gradient terms on the TRAINING points (70 %) of BOTH sites.
Score = mean of the Huber loss (delta 1 K) on the Zurich and the Münchenstein 10 m training points (each site counts
equally). Grid (all values within physically reasonable ranges; E6 = first row of each block):
  stage "main":  fetch_cut {0, 1, 2} K x fetch_L {20, 50} m  x rail_dtg_scale {1, 0.6, 0.3}
                 x interior forest cooling dmax_large {3, 2.5, 4} K x L_in {15, 30} m
  stage "ext": best main values were on the grid edge -> fetch_cut {2,3,4} x fetch_L {10,20} x dmax {2,2.5}
  stage "water": around the best main config: (wg_shore, wg_amp) {(0,0) (2,3) (3,5) (4,5) (4,7) (5,8)} x wg_L {200, 400} m
                 (the water term only changes water cells, so it is tuned after the rest)
  stage "combine": best 3 main/ext configs x best 2 water settings
  stage "verify": best 5 configs at 100 m (training points); choice = best mean rank of the joint Huber at 10 and 100 m.
Usage: select_e7.py main|ext|water|combine|verify <work dir> [workers]"""
import itertools, json, subprocess, sys, glob
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
sys.path.insert(0, "/home/user/Geodaten-in-Gemeinden/pet_zuerich/model")
from eval_points import score_on_points

stage, WORK = sys.argv[1], Path(sys.argv[2]); WORK.mkdir(parents=True, exist_ok=True)
NW = int(sys.argv[3]) if len(sys.argv) > 3 else 3
SITES = {"ZH": dict(base="/home/user/data/pet4/base_lrk.npz", pts="/home/user/data/pet5/ens",
                    csv=sorted(glob.glob("/home/user/data/pet2/src/ogd-smn_sma_t_*.csv")), station=None),
         "MST": dict(base="/home/user/data/mst/base_lrk.npz", pts="/home/user/data/mst/ens",
                     csv=["/home/user/data/mst/src/ogd-smn_bas_t_historical_2020-2029.csv", "/home/user/data/mst/src/ogd-smn_bas_t_recent.csv"],
                     station="47.541142,7.583525,316,2610909,1265612")}
BASES = {k: np.load(v["base"]) for k, v in SITES.items()}
E6 = dict(subgrid_mix=True, water=True, lst_sealed=True, dmax_large=3.0, L_in=15.0, tau_veg=0.06, wind_scale=1.0, lawn_dtg_scale=1.4)
RES_F = WORK / "grid_results.json"
res = json.load(open(RES_F)) if RES_F.exists() else {}


def run(site, s, tag, cfg):
    c = SITES[site]; d = WORK / site; d.mkdir(exist_ok=True)
    out = d / f"features_{s}m_X_{tag}.npz"
    if not out.exists():
        cmd = [sys.executable, "/home/user/Geodaten-in-Gemeinden/pet_zuerich/model/pet_model2.py", "--base", c["base"], "--res", str(s),
               "--variant", "X", "--tag", f"_{tag}", "--cfg", json.dumps(cfg), "--station-csv", *c["csv"], "--out", str(d)]
        if c["station"]: cmd += ["--station", c["station"]]
        subprocess.run(cmd, check=True, capture_output=True)
    return str(d / f"features_{{s}}m_X_{tag}.npz")


def evaluate(tag, cfg, s, keep=False):
    key = f"train_{s}m"
    if tag in res and key in res[tag]:
        return
    r = {}
    for site in SITES:
        pat = run(site, s, tag, cfg)
        r[site] = score_on_points(BASES[site], SITES[site]["pts"], "train", {tag: pat}, scales=(s,))[f"{s}m"][tag]
        if not keep: Path(pat.format(s=s)).unlink()
    r["joint_Huber"] = (r["ZH"]["loss_Huber_1K"] + r["MST"]["loss_Huber_1K"]) / 2
    res.setdefault(tag, {"cfg": cfg})[key] = r
    print(f"{tag:42s} {s:3d}m joint Huber {r['joint_Huber']:.3f}  ZH R2 {r['ZH']['R2']:.3f} H {r['ZH']['loss_Huber_1K']:.3f}  "
          f"MST R2 {r['MST']['R2']:.3f} H {r['MST']['loss_Huber_1K']:.3f}", flush=True)


def best(key="train_10m", prefix=None):
    c = [k for k in res if key in res[k] and (prefix is None or k.startswith(prefix))]
    return sorted(c, key=lambda k: res[k][key]["joint_Huber"])


configs = {}
if stage == "main":
    configs["E6"] = dict(E6)
    for fc, fl, rd, dm, li in itertools.product([0.0, 1.0, 2.0], [20.0, 50.0], [1.0, 0.6, 0.3], [3.0, 2.5, 4.0], [15.0, 30.0]):
        if fc == 0 and fl == 50: continue
        configs[f"m_fc{fc}_fl{fl:.0f}_rd{rd}_dm{dm}_li{li:.0f}"] = dict(E6, fetch_cut=fc, fetch_L=fl, rail_dtg_scale=rd, dmax_large=dm, L_in=li)
elif stage == "ext":       # the best main values lay on the grid edge (fetch_cut 2, dmax 2.5) -> extend outward
    for fc, fl, dm in itertools.product([2.0, 3.0, 4.0], [10.0, 20.0], [2.0, 2.5]):
        configs[f"m_fc{fc}_fl{fl:.0f}_rd1.0_dm{dm}_li15"] = dict(E6, fetch_cut=fc, fetch_L=fl, rail_dtg_scale=1.0, dmax_large=dm, L_in=15.0)
elif stage == "combine":   # best 3 non-water configs (main + ext) x best 2 water settings (water acts on water cells only)
    wb = [res[k]["cfg"] for k in best(prefix="w")[:2]]
    for b in best(prefix="m_")[:3]:
        for w in wb:
            configs[f"c_w{w['wg_shore']:.0f}_{w['wg_amp']:.0f}_L{w['wg_L']:.0f}__{b}"] = dict(res[b]["cfg"], wg_shore=w["wg_shore"], wg_amp=w["wg_amp"], wg_L=w["wg_L"])
elif stage == "water":
    b = best(prefix="m_")[0] if best(prefix="m_") else "E6"
    for (ws, wa), wl in itertools.product([(0, 0), (2, 3), (3, 5), (4, 5), (4, 7), (5, 8)], [200.0, 400.0]):
        if ws == 0 and wl == 400: continue
        configs[f"w{ws}_{wa}_L{wl:.0f}__{b}"] = dict(res[b]["cfg"], wg_shore=float(ws), wg_amp=float(wa), wg_L=wl)
if stage in ("main", "ext", "water", "combine"):
    with ThreadPoolExecutor(NW) as ex:
        list(ex.map(lambda kv: evaluate(kv[0], kv[1], 10), configs.items()))
        json.dump(res, open(RES_F, "w"), indent=1)
elif stage == "verify":
    top = best()[:5]
    for t in ("E6",):
        if t not in top: top.append(t)
    with ThreadPoolExecutor(NW) as ex:
        list(ex.map(lambda t: evaluate(t, res[t]["cfg"], 100), top))
    rk10 = {t: i for i, t in enumerate(sorted(top, key=lambda t: res[t]["train_10m"]["joint_Huber"]))}
    rk100 = {t: i for i, t in enumerate(sorted(top, key=lambda t: res[t]["train_100m"]["joint_Huber"]))}
    choice = min([t for t in top if t != "E6"], key=lambda t: (rk10[t] + rk100[t], res[t]["train_10m"]["joint_Huber"]))
    json.dump(dict(choice=choice, cfg=res[choice]["cfg"], ranks={t: [rk10[t], rk100[t]] for t in top}), open(WORK / "choice.json", "w"), indent=1)
    print("CHOICE", choice, res[choice]["cfg"])
json.dump(res, open(RES_F, "w"), indent=1)
