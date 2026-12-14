#!/usr/bin/env python3
"""v9: Swiss-scale physics variants on top of E9, scored on the four sites with a canton map
(ZH, MST, NE, ENG; training = 70 % of points, test = 30 %), plus two lapse-rate checks.
Stages: variants | grid | final | extra       (results: /home/user/data/pilot/v8/v9_results.json, copy in pet_pilot/results)
Usage: run_v9.py <stage>"""
import sys, json, itertools
from pathlib import Path
HERE = Path(__file__).resolve().parent
_stage = sys.argv[1] if len(sys.argv) > 1 else "none"
sys.argv = ["run_v8.py"]; __file__ = str(HERE / "run_v8.py")
exec(open(HERE / "run_v8.py").read())                     # SITES, run(), score(), joint(), pmap(), short(), res (v8)
E9 = res["E9_cfg"]
SITES4 = ["ZH", "MST", "NE", "ENG"]
R9_F = V8 / "v9_results.json"
r9 = json.load(open(R9_F)) if R9_F.exists() else {}
save9 = lambda: json.dump(r9, open(R9_F, "w"), indent=1)
VAR = {
    "E9": {},
    "E9-nogrid": {"ta_grid": ""},                  # station Ta - 0.65 K/100 m * (z - z_station), no MeteoSwiss grid
    "E9-nolapse": {"lapse": 0.0},                  # grid only, no height correction within the 1 km cells
    "A": {"aspect_k": 1.0},                        # slope / aspect ground heating
    "X": {"wind_exp": 0.5},                        # wind exposure by terrain position
    "V": {"valley_amp": 1.5, "valley_H": 100.0},   # valley-floor heat pool
    "U": {"uhi_k": 2.0, "uhi_R": 500.0},           # heat island of the built area (air temperature)
    "AXVU": {"aspect_k": 1.0, "wind_exp": 0.5, "valley_amp": 1.5, "uhi_k": 2.0},
}
cfgv = lambda v: dict(E9, **VAR[v])
stage = _stage

if stage == "variants":
    jobs = [(s_, sc, v) for v in VAR for s_ in SITES4 for sc in (10, 100)]
    pmap(lambda j: run(j[0], j[1], j[2] if j[2] != "E9" else "E9", cfgv(j[2])), jobs)
    for v in VAR:
        c = cfgv(v); o = r9.setdefault("variants", {}).setdefault(v, {"cfg": c})
        for sc in (10, 100):
            o[f"train_{sc}m"] = joint(v, c, SITES4, sc)
            o[f"test_{sc}m"] = {s_: short(score(s_, sc, v, c, "test")) for s_ in SITES4}
        t = o["train_10m"]
        print(f"{v:11s} train Huber 10m {t['joint_Huber']:.3f} 100m {o['train_100m']['joint_Huber']:.3f} | train R2 10m "
              + " ".join(f"{s_} {t[s_]['R2']:.3f}" for s_ in SITES4) + " | ENG bias " + f"{t['ENG']['bias']:+.2f}", flush=True)
    save9()

elif stage == "grid":
    # strengths of the terms that improved the training loss on their own
    base = r9["variants"]["E9"]["train_10m"]["joint_Huber"] + r9["variants"]["E9"]["train_100m"]["joint_Huber"]
    gain = {v: base - (r9["variants"][v]["train_10m"]["joint_Huber"] + r9["variants"][v]["train_100m"]["joint_Huber"]) for v in "AXVU"}
    good = [v for v in "AXVU" if gain[v] > 0]
    STR = {"A": ("aspect_k", [0.5, 1.0, 1.5]), "X": ("wind_exp", [0.25, 0.5, 1.0]), "V": ("valley_amp", [0.75, 1.5, 3.0]),
           "U": ("uhi_k", [1.0, 2.0, 3.0])}
    print("gain per term (train Huber 10 m + 100 m, positive = better):", {k: round(x, 3) for k, x in gain.items()}, "->", good, flush=True)
    G = r9.setdefault("grid", {"gain": gain, "terms": good, "runs": {}})
    cfgs = {}
    for vals in itertools.product(*[STR[g][1] for g in good]):
        c = dict(E9, **{STR[g][0]: x for g, x in zip(good, vals)})
        cfgs["v9_" + "_".join(f"{STR[g][0]}{x}" for g, x in zip(good, vals))] = c

    def ev(kv):
        tag, c = kv
        if tag not in G["runs"]:
            G["runs"][tag] = dict(cfg=c, train_10m=joint(tag, c, SITES4, 10)["joint_Huber"])
            for s_ in SITES4:
                run(s_, 10, tag, c).unlink(missing_ok=True)
            print(tag, round(G["runs"][tag]["train_10m"], 3), flush=True)
    pmap(ev, list(cfgs.items())); save9()
    top = sorted(G["runs"], key=lambda t: G["runs"][t]["train_10m"])[:3]
    for t in top:
        G["runs"][t]["train_100m"] = joint(t, G["runs"][t]["cfg"], SITES4, 100)["joint_Huber"]
    ch = min(top, key=lambda t: G["runs"][t]["train_10m"] + G["runs"][t]["train_100m"])
    G["choice"] = ch; r9["E10_cfg"] = G["runs"][ch]["cfg"]; save9()
    print("E10 =", ch, G["runs"][ch]["train_10m"], G["runs"][ch]["train_100m"], "| E9", r9["variants"]["E9"]["train_10m"]["joint_Huber"],
          r9["variants"]["E9"]["train_100m"]["joint_Huber"])

elif stage == "final":
    c = r9["E10_cfg"]; o = r9["E10"] = {"cfg": c}
    for sc in (10, 100):
        o[f"test_{sc}m"] = {s_: short(score(s_, sc, "E10", c, "test")) for s_ in SITES4}
    run("CHUR", 10, "E10", c)
    for m, d in (("E9", r9["variants"]["E9"]), ("E10", o)):
        print(m, " | ".join(f"{s_} R2 {d['test_10m'][s_]['R2']:.3f} MAE {d['test_10m'][s_]['MAE']:.2f} bias {d['test_10m'][s_]['bias']:+.2f} "
                            f"AUC35 {d['test_10m'][s_]['AUC_stark_35']:.3f}" for s_ in SITES4))
    save9(); json.dump(r9, open(REPO / "results/v9_results.json", "w"), indent=1)

elif stage == "extra":
    # combinations suggested by the variant results: no MeteoSwiss grid (station + lapse was better), centred valley term
    E10 = r9["E10_cfg"]
    EX = {"E10-nogrid": dict(E10, ta_grid=""), "E10-Vc": dict(E10, valley_amp=1.0, valley_center=True),
          "E10-nogrid-Vc": dict(E10, ta_grid="", valley_amp=1.0, valley_center=True)}
    pmap(lambda j: run(j[0], j[1], j[2], EX[j[2]]), [(s_, sc, v) for v in EX for s_ in SITES4 for sc in (10, 100)])
    X_ = r9.setdefault("extra", {})
    for v, c in EX.items():
        o = X_[v] = {"cfg": c}
        for sc in (10, 100):
            o[f"train_{sc}m"] = joint(v, c, SITES4, sc)
            o[f"test_{sc}m"] = {s_: short(score(s_, sc, v, c, "test")) for s_ in SITES4}
        print(f"{v:14s} train Huber 10m {o['train_10m']['joint_Huber']:.3f} 100m {o['train_100m']['joint_Huber']:.3f}", flush=True)
    cand = {"E10": (r9["E10"]["cfg"], None)} | {v: (X_[v]["cfg"], X_[v]) for v in EX}
    g = r9["grid"]["runs"][r9["grid"]["choice"]]
    tot = {"E10": g["train_10m"] + g["train_100m"]} | {v: X_[v]["train_10m"]["joint_Huber"] + X_[v]["train_100m"]["joint_Huber"] for v in EX}
    best = min(tot, key=tot.get); r9["final_choice"] = best; r9["final_choice_train_loss"] = tot
    print("choice on training points:", best, {k: round(x, 3) for k, x in tot.items()})
    if best != "E10":
        run("CHUR", 10, best, cand[best][0])
    save9(); json.dump(r9, open(REPO / "results/v9_results.json", "w"), indent=1)
