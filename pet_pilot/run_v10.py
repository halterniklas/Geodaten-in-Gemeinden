"""v10: small grid beyond the edges of the v9 search for E10-nogrid: dmax_large (canopy cooling of large green areas,
v9 edge 3.5 K) x aspect_k (slope/aspect ground heating, v9 edge 1.5), scored on the training points (70 %) of the four
sites (ZH, MST, NE, ENG); the best setting is taken only if it lowers the training loss (Huber 10 m + 100 m) by >= 0.01,
and then checked on the test points (30 %).
Usage: run_v10.py grid          (results: /home/user/data/pilot/v8/v10_results.json, copy in pet_pilot/results)"""
import sys, json, itertools
from pathlib import Path
HERE = Path(__file__).resolve().parent
_stage = sys.argv[1] if len(sys.argv) > 1 else "none"
sys.argv = ["run_v8.py"]; __file__ = str(HERE / "run_v8.py")
exec(open(HERE / "run_v8.py").read())
r9 = json.load(open(V8 / "v9_results.json"))
E10 = r9["extra"]["E10-nogrid"]["cfg"]
SITES4 = ["ZH", "MST", "NE", "ENG"]
R_F = V8 / "v10_results.json"
r10 = json.load(open(R_F)) if R_F.exists() else {}
save = lambda: (json.dump(r10, open(R_F, "w"), indent=1), json.dump(r10, open(REPO / "results/v10_results.json", "w"), indent=1))

if _stage == "grid":
    base = r9["extra"]["E10-nogrid"]["train_10m"]["joint_Huber"] + r9["extra"]["E10-nogrid"]["train_100m"]["joint_Huber"]
    G = r10.setdefault("grid", {"E10_train_loss": base, "runs": {}})
    cfgs = {f"v10_dl{d}_ak{k}": dict(E10, dmax_large=d, aspect_k=k)
            for d, k in itertools.product([3.5, 4.0, 4.5, 5.0], [1.5, 2.0, 2.5]) if not (d == 3.5 and k == 1.5)}

    def ev(kv):
        tag, c = kv
        if tag not in G["runs"]:
            G["runs"][tag] = dict(cfg=c, train_10m=joint(tag, c, SITES4, 10)["joint_Huber"])
            for s_ in SITES4:
                run(s_, 10, tag, c).unlink(missing_ok=True)
            print(tag, round(G["runs"][tag]["train_10m"], 3), flush=True); save()
    pmap(ev, list(cfgs.items()))
    top = sorted(G["runs"], key=lambda t: G["runs"][t]["train_10m"])[:3]
    for t in top:
        G["runs"][t]["train_100m"] = joint(t, G["runs"][t]["cfg"], SITES4, 100)["joint_Huber"]
        G["runs"][t]["train_loss"] = G["runs"][t]["train_10m"] + G["runs"][t]["train_100m"]
    ch = min(top, key=lambda t: G["runs"][t]["train_loss"])
    G["best"] = ch; G["gain"] = base - G["runs"][ch]["train_loss"]
    if G["gain"] >= 0.01:
        c = G["runs"][ch]["cfg"]; G["adopted"] = True
        G["test"] = {f"{sc}m": {s_: short(score(s_, sc, ch, c, "test")) for s_ in SITES4} for sc in (10, 100)}
        G["E10_test"] = {f"{sc}m": r9["extra"]["E10-nogrid"][f"test_{sc}m"] for sc in (10, 100)}
    else:
        G["adopted"] = False
    save()
    print("best", ch, "train loss", round(G["runs"][ch]["train_loss"], 3), "E10", round(base, 3), "adopted", G["adopted"])
