#!/usr/bin/env python3
"""Choose the ensemble-informed physics variant E6 using the TRAINING points (70 %) only.

The levers come from the ensemble's effects on the error of physics E (learn_ens.py):
  sun/shade contrast  -> subgrid crown-cover mixing, crown transmissivity tau_veg (0.03 / 0.06, literature 0.02-0.10)
  wind at 1.1 m       -> urban wind attenuation wind_scale (1.0 / 0.7)
  canopy patch size   -> interior maximum cooling dmax_large (1.5 / 2.0 / 3.0 K) and edge length L_in (15 / 30 m)
  distance to water   -> water cooling on
  built share / LST   -> LST anomaly as warming over sealed areas on
  lawn (open land)    -> lawn ground heating factor (1.0 / 1.4; dry lawn in July)
All values stay within literature ranges. Stage "grid": 10 m runs, scored on the 10 m training points.
Stage "verify": the best N configurations at 5 m (training points). Selection = lowest Huber loss (mean rank 5+10 m).
Usage: select_e6.py grid|verify <base_lrk.npz> <points dir> <work dir> [N]
"""
import itertools, json, subprocess, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from eval_points import score_on_points

stage, BASE, PTS, WORK = sys.argv[1], sys.argv[2], sys.argv[3], Path(sys.argv[4]); WORK.mkdir(parents=True, exist_ok=True)
S = ["/home/user/data/pet2/src/ogd-smn_sma_t_historical_2020-2029.csv", "/home/user/data/pet2/src/ogd-smn_sma_t_recent.csv"]
base = np.load(BASE)


def run(res, tag, cfg):
    out = WORK / f"features_{res}m_X_{tag}.npz"
    if not out.exists():
        subprocess.run([sys.executable, str(Path(__file__).parent / "pet_model2.py"), "--base", BASE, "--res", str(res), "--variant", "X",
                        "--tag", f"_{tag}", "--cfg", json.dumps(cfg), "--station-csv", *S, "--out", str(WORK)],
                       check=True, capture_output=True)
    return str(WORK / f"features_{{s}}m_X_{tag}.npz")


configs = {
    "mix": dict(subgrid_mix=True),
    "mix_water": dict(subgrid_mix=True, water=True),
    "mix_lst": dict(subgrid_mix=True, lst_sealed=True),
    "mix_water_lst": dict(subgrid_mix=True, water=True, lst_sealed=True),
}
for dm, li, tau, ws, lawn in itertools.product([1.5, 2.0, 3.0], [15.0, 30.0], [0.03, 0.06], [1.0, 0.7], [1.0, 1.4]):
    configs[f"g_dm{dm}_li{int(li)}_tau{tau}_w{ws}_lawn{lawn}"] = dict(subgrid_mix=True, water=True, lst_sealed=True, dmax_large=dm,
                                                                    L_in=li, tau_veg=tau, wind_scale=ws, lawn_dtg_scale=lawn)
K = ["R2", "RMSE", "bias", "C_index", "AUC_stark_35", "kappa_quadratic", "loss_Huber_1K", "loss_heatwarning", "loss_ordinal_class"]

if stage == "grid":
    res = {}
    for i, (tag, cfg) in enumerate(configs.items()):
        pat = run(10, tag, cfg)
        res[tag] = dict(cfg=cfg, train_10m=score_on_points(base, PTS, "train", {tag: pat}, scales=(10,))["10m"][tag])
        m = res[tag]["train_10m"]
        print(f"{i+1:2d}/{len(configs)} {tag:40s} " + " ".join(f"{k[:7]}={m[k]:.3f}" for k in K), flush=True)
        json.dump(res, open(WORK / "grid_10m.json", "w"), indent=1)
else:
    N = int(sys.argv[5]) if len(sys.argv) > 5 else 4
    res = json.load(open(WORK / "grid_10m.json"))
    best = sorted(res, key=lambda k: res[k]["train_10m"]["loss_Huber_1K"])[:N]
    for tag in best:
        pat = run(5, tag, res[tag]["cfg"])
        res[tag]["train_5m"] = score_on_points(base, PTS, "train", {tag: pat}, scales=(5,))["5m"][tag]
    r10 = {t: i for i, t in enumerate(sorted(best, key=lambda k: res[k]["train_10m"]["loss_Huber_1K"]))}
    r5 = {t: i for i, t in enumerate(sorted(best, key=lambda k: res[k]["train_5m"]["loss_Huber_1K"]))}
    chosen = min(best, key=lambda t: (r10[t] + r5[t], res[t]["train_5m"]["loss_Huber_1K"]))
    for t in best:
        print(f"{t:40s} 10m Huber {res[t]['train_10m']['loss_Huber_1K']:.3f} R2 {res[t]['train_10m']['R2']:.3f} | "
              f"5m Huber {res[t]['train_5m']['loss_Huber_1K']:.3f} R2 {res[t]['train_5m']['R2']:.3f} C {res[t]['train_5m']['C_index']:.3f}")
    print("CHOSEN", chosen, json.dumps(res[chosen]["cfg"]))
    json.dump(dict(chosen=chosen, cfg=res[chosen]["cfg"], candidates={t: res[t] for t in best}), open(WORK / "e6_choice.json", "w"), indent=1)
