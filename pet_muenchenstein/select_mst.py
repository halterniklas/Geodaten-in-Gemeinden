#!/usr/bin/env python3
"""Tune the physics (variant X, starting from E6 with the Zurich parameters) for Münchenstein on the TRAINING
points (70 %) only. Levers derived from the ensemble effects on the error of E6ZH (learn_ens_mst.py), all within
literature ranges:
  vegetation share +2.4 K (E6 too cool in vegetated cells) -> local crown cooling 1.0 / 0.5 K, crown transmissivity 0.06 / 0.10
  trees within 50 m -1.0 K (neighbourhood cooling too weak)  -> reach outside canopy Lout_k 0.3 / 0.5 (max 100 / 200 m)
  sealed share -0.7 K (E6 too hot over sealed)               -> LST warming over sealed areas k_lst 0.30 / 0.15
  distance to water +0.7 K                                   -> water cooling 2 / 3 K
  elevation +1.5 K at 100 m (higher = warmer in the canton)  -> lapse 0.0065 / 0.003 / 0 K/m
  wind +2.4 K (windy = E6 too cool)                          -> wind attenuation 1.0 / 0.7 (rejected in Zurich, re-tested)
Stage "grid": 10 m runs scored on the 10 m training points. Stage "verify": best N at 100 m (training points);
choice = best mean rank of the Huber loss at 10 and 100 m.
Usage: select_mst.py grid|verify <base_lrk.npz> <points dir> <work dir> [N]"""
import itertools, json, subprocess, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, "/home/user/Geodaten-in-Gemeinden/pet_zuerich/model")
from eval_points import score_on_points

stage, BASE, PTS, WORK = sys.argv[1], sys.argv[2], sys.argv[3], Path(sys.argv[4]); WORK.mkdir(parents=True, exist_ok=True)
S = ["/home/user/data/mst/src/ogd-smn_bas_t_historical_2020-2029.csv", "/home/user/data/mst/src/ogd-smn_bas_t_recent.csv"]
STATION = "47.541142,7.583525,316,2610909,1265612"
E6 = dict(subgrid_mix=True, water=True, lst_sealed=True, dmax_large=3.0, L_in=15.0, tau_veg=0.06, wind_scale=1.0, lawn_dtg_scale=1.4)
base = np.load(BASE)


def run(res, tag, cfg):
    out = WORK / f"features_{res}m_X_{tag}.npz"
    if not out.exists():
        subprocess.run([sys.executable, "/home/user/Geodaten-in-Gemeinden/pet_zuerich/model/pet_model2.py", "--base", BASE,
                        "--res", str(res), "--variant", "X", "--tag", f"_{tag}", "--cfg", json.dumps(cfg),
                        "--station-csv", *S, "--station", STATION, "--out", str(WORK)], check=True, capture_output=True)
    return str(WORK / f"features_{{s}}m_X_{tag}.npz")


configs = {"E6ZH": dict(E6)}
for lap, loc, tau, lk, kl, dw, ws in itertools.product([0.0065, 0.003, 0.0], [1.0, 0.5], [0.06, 0.10], [0.3, 0.5],
                                                       [0.30, 0.15], [2.0, 3.0], [1.0, 0.7]):
    configs[f"g_lap{lap}_loc{loc}_tau{tau}_lk{lk}_klst{kl}_dw{dw}_w{ws}"] = dict(
        E6, lapse=lap, local=loc, tau_veg=tau, Lout_k=lk, Lout_max=100.0 if lk == 0.3 else 200.0, k_lst=kl, dt_water=dw, wind_scale=ws)
# stage 2 (diagnosis on the training points after stage 1: sealed cells +1.6 K, water +3.4 K, tracks +2.4 K too warm,
# forest interiors too warm and small tree patches too cool = too little contrast inside the canopy): around the best
# stage-1 configuration vary ground heating of sealed surfaces (0.8 / 1.0), interior forest cooling dmax (3 / 4 K),
# water cooling (3 / 4 K), scenario air temperature (0 / -0.5 / -1.0 K) and mild wind attenuation (1.0 / 0.85)
if stage in ("grid2", "verify"):
    r1 = json.load(open(WORK / "grid_10m.json"))
    b1 = min((k for k in r1 if not k.startswith("g2_")), key=lambda k: r1[k]["train_10m"]["loss_Huber_1K"])
    for sd, dm, dw, to, ws in itertools.product([1.0, 0.8], [3.0, 4.0], [3.0, 4.0], [0.0, -0.5, -1.0], [1.0, 0.85]):
        configs[f"g2_sd{sd}_dm{dm}_dw{dw}_ta{to}_w{ws}"] = dict(r1[b1]["cfg"], sealed_dtg_scale=sd, dmax_large=dm, dt_water=dw,
                                                                ta_offset=to, wind_scale=ws)
K = ["R2", "MAE", "bias", "C_index", "AUC_stark_35", "kappa_quadratic", "loss_Huber_1K", "loss_heatwarning"]

if stage in ("grid", "grid2"):
    res = json.load(open(WORK / "grid_10m.json")) if (WORK / "grid_10m.json").exists() else {}
    for i, (tag, cfg) in enumerate(configs.items()):
        if tag in res:
            continue
        pat = run(10, tag, cfg)
        res[tag] = dict(cfg=cfg, train_10m=score_on_points(base, PTS, "train", {tag: pat}, scales=(10,))["10m"][tag])
        Path(pat.format(s=10)).unlink()                       # keep disk use small; rerun the chosen ones later
        m = res[tag]["train_10m"]
        print(f"{i+1:3d}/{len(configs)} {tag:60s} " + " ".join(f"{k[:7]}={m[k]:.3f}" for k in K), flush=True)
        json.dump(res, open(WORK / "grid_10m.json", "w"), indent=1)
else:
    N = int(sys.argv[5]) if len(sys.argv) > 5 else 4
    res = json.load(open(WORK / "grid_10m.json"))
    best = sorted(res, key=lambda k: res[k]["train_10m"]["loss_Huber_1K"])[:N]
    for tag in best:
        res[tag]["train_100m"] = score_on_points(base, PTS, "train", {tag: run(100, tag, res[tag]["cfg"])}, scales=(100,))["100m"][tag]
    r10 = {t: i for i, t in enumerate(sorted(best, key=lambda k: res[k]["train_10m"]["loss_Huber_1K"]))}
    r100 = {t: i for i, t in enumerate(sorted(best, key=lambda k: res[k]["train_100m"]["loss_Huber_1K"]))}
    chosen = min(best, key=lambda t: (r10[t] + r100[t], res[t]["train_10m"]["loss_Huber_1K"]))
    for t in best:
        print(f"{t:60s} 10m Huber {res[t]['train_10m']['loss_Huber_1K']:.3f} R2 {res[t]['train_10m']['R2']:.3f} | "
              f"100m Huber {res[t]['train_100m']['loss_Huber_1K']:.3f} R2 {res[t]['train_100m']['R2']:.3f}")
    print("CHOSEN", chosen, json.dumps(res[chosen]["cfg"]))
    json.dump(dict(chosen=chosen, cfg=res[chosen]["cfg"], candidates={t: res[t] for t in best},
                   e6zh_train=res["E6ZH"]), open(WORK / "choice.json", "w"), indent=1)
