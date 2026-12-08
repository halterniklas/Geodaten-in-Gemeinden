#!/usr/bin/env python3
"""Compare tree layers on the 2.5 m grid (city, outside buildings):
LFI lidar vegetation height model (cover >= 3 m), habitat map 'Lebensraumkarte - Gehoelze' (forest + single
tree crowns; bushes separately), their union, Sentinel-2/nDSM rule (variant A), against the canton's FITNAH land use
(tree classes 24/25/26). Usage: compare_treemaps.py <base_lrk.npz> <out.json>"""
import json, sys
import numpy as np

z = np.load(sys.argv[1]); c = z["city"].astype(bool)
lu = z["ref_lu"]; m = c & np.isin(lu, [7, 9, 14, 15, 16, 22, 23, 24, 25, 26, 28]) & (z["building"] < 0.5)
ref = np.isin(lu, [24, 25, 26])[m]
ndsm = np.nan_to_num(z["dsm"] - z["dtm"])
L = {"A_ndvi_ndsm": ((ndsm >= 2) & (np.nan_to_num(z["ndvi"]) >= 0.3))[m],
     "LFI_vhm": (z["vhm_cover"] >= 0.5)[m],
     "LRK_trees_forest": ((z["lrk_forest"] + z["lrk_tree"]) >= 0.5)[m],
     "LRK_trees_forest_bushes": ((z["lrk_forest"] + z["lrk_tree"] + z["lrk_bush"]) >= 0.5)[m]}
L["union_LFI_LRK"] = L["LFI_vhm"] | L["LRK_trees_forest"]
lu_m = lu[m]
out = {"n_cells": int(m.sum()), "canton_tree_share": float(ref.mean())}
for k, p in L.items():
    tp, fp, fn = (p & ref).sum(), (p & ~ref).sum(), (~p & ref).sum()
    d = dict(share=float(p.mean()), precision=float(tp / (tp + fp)), recall=float(tp / (tp + fn)),
             iou=float(tp / (tp + fp + fn)), f1=float(2 * tp / (2 * tp + fp + fn)), accuracy=float((p == ref).mean()))
    d["recall_tree_over_sealed_24"] = float(p[lu_m == 24].mean())
    d["recall_tree_over_lawn_25"] = float(p[lu_m == 25].mean())
    d["false_tree_on_canton_lawn_9"] = float(p[lu_m == 9].mean())
    d["false_tree_on_canton_sealed_22"] = float(p[lu_m == 22].mean())
    out[k] = d
a, b = L["LFI_vhm"], L["LRK_trees_forest"]
out["LFI_vs_LRK"] = dict(iou=float((a & b).sum() / (a | b).sum()), only_LFI=float((a & ~b).mean()), only_LRK=float((~a & b).mean()),
                         only_LRK_canton_says_tree=float(ref[~a & b].mean()), only_LFI_canton_says_tree=float(ref[a & ~b].mean()))
bush = (z["lrk_bush"] >= 0.5)[m]
out["bushes_canton_class_share"] = {int(k): float((lu_m[bush] == k).mean()) for k in np.unique(lu_m[bush]) if (lu_m[bush] == k).mean() > 0.01}
json.dump(out, open(sys.argv[2], "w"), indent=1)
print(json.dumps(out, indent=1))
