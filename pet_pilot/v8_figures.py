#!/usr/bin/env python3
"""v8 outputs: paired tests (Wilcoxon on absolute error) against E8g on every test set, class biases in Engelberg,
GeoTIFF exports (10 m, float32 °C, EPSG:2056) for Engelberg and Chur, figure.
Usage: v8_figures.py"""
import json, sys
from pathlib import Path
import numpy as np, rasterio
from rasterio.transform import from_origin
from rasterio.enums import Resampling
from scipy.stats import wilcoxon
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm

sys.argv = ["run_v8.py"]; __file__ = str(Path(__file__).parent / "run_v8.py")
exec(open(Path(__file__).parent / "run_v8.py").read())          # SITES, points(), run(), res ...
REPO = Path(__file__).parent; OUT = REPO / "export"; OUT.mkdir(exist_ok=True)
best = res["best_variant"]
M = {"E8g": res["variants"]["E8g"]["cfg"], best: res["variants"][best]["cfg"], "E9": res["E9_cfg"]}
tests, bias = {}, {}
CL = {1: "sealed/open", 2: "lawn", 3: "water", 4: "trees", 5: "tracks", 6: "bushes"}
for site in ["ZH", "MST", "NE", "ENG"]:
    rr, cc, y, te = points(site, 10); rr, cc, y = rr[te], cc[te], y[te]
    P = {m: np.load(run(site, 10, m, cfg))["pet"] for m, cfg in M.items()}
    h, w = P["E8g"].shape; inb = (rr < h) & (cc < w); rr, cc, y = rr[inb], cc[inb], y[inb]
    pr = {m: P[m][rr, cc] for m in M}; ok = np.isfinite(y) & np.all([np.isfinite(pr[m]) for m in M], axis=0)
    for m in list(M)[1:]:
        a, b = np.abs(pr[m][ok] - y[ok]), np.abs(pr["E8g"][ok] - y[ok])
        tests[f"{site}: {m} vs E8g"] = dict(n=int(ok.sum()), mean_abs_err_diff=float(np.mean(a - b)), p=float(wilcoxon(a, b).pvalue))
    cls = np.load(run(site, 10, "E8g", M["E8g"]))["cls"][rr, cc][ok]
    bias[site] = {m: {CL[k]: [round(float((pr[m][ok] - y[ok])[cls == k].mean()), 2), int((cls == k).sum())] for k in CL if (cls == k).sum() >= 10} for m in M}
json.dump(dict(wilcoxon_test_points_10m=tests, bias_by_class_test_points_10m=bias), open(REPO / "results/v8_tests.json", "w"), indent=1)
for k, v in tests.items():
    print(f"{k:22s} n {v['n']:5d} mean |err| diff {v['mean_abs_err_diff']:+.3f} K  p {v['p']:.1e}")
for site in bias:
    print(site, {m: bias[site][m] for m in ("E8g", "E9")})


def write(path, a, T, s):
    a = np.where(np.isfinite(a), a, -9999).astype(np.float32)
    with rasterio.open(path, "w", driver="GTiff", width=a.shape[1], height=a.shape[0], count=1, dtype="float32", crs="EPSG:2056",
                       transform=from_origin(T[2], T[5], s, s), nodata=-9999, tiled=True, compress="deflate", predictor=3) as o:
        o.write(a, 1); o.build_overviews([2, 4, 8], Resampling.average); o.update_tags(1, units="degC")


for site, key in (("ENG", "engelberg"), ("CHUR", "chur"), ("NE", "ne")):
    T = np.load(SITES[site]["base"])["transform"]
    for m in ("E8g", "E9"):
        write(OUT / f"pet_14h_{key}_{m}_10m.tif", np.load(run(site, 10, m, M[m]))["pet"], T, 10)
b = np.load(SITES["ENG"]["base"]); ref = reference(b, 10)[0]; T = b["transform"]
write(OUT / "canton_ow_engelberg_pet_class_mid_10m.tif", ref, T, 10)

bounds = [15, 17, 19, 21, 23, 25, 27, 29, 31, 33, 35, 37, 39, 41, 43, 45]
cmap = plt.get_cmap("RdYlBu_r", len(bounds) + 1); norm = BoundaryNorm(bounds, cmap.N, extend="both")
fig = plt.figure(figsize=(18, 10))
P = {m: np.load(run("ENG", 10, m, M[m]))["pet"] for m in ("E8g", "E9")}
for i, (t, a) in enumerate([("Canton OW, Engelberg (official, 2 K classes)", ref), ("E8g (pilot model, not tuned on ENG)", P["E8g"]),
                            ("E9 (tuned incl. ENG training points)", P["E9"])]):
    ax = fig.add_subplot(2, 3, i + 1); h, w = a.shape
    im = ax.imshow(np.ma.masked_invalid(a), cmap=cmap, norm=norm, extent=[T[2], T[2] + w * 10, T[5] - h * 10, T[5]])
    ax.set_title(t, fontsize=11); ax.set_xticks([]); ax.set_yticks([])
fig.colorbar(im, ax=fig.axes[:3], shrink=0.8, label="PET 14 h [°C]")
rr, cc, y, te = points("ENG", 10); rr, cc, y = rr[te], cc[te], y[te]
ax = fig.add_subplot(2, 3, 4); pe = P["E9"][np.minimum(rr, P["E9"].shape[0] - 1), np.minimum(cc, P["E9"].shape[1] - 1)]; ok = np.isfinite(pe) & np.isfinite(y)
ax.hexbin(y[ok], pe[ok], gridsize=30, mincnt=1, cmap="viridis", bins="log"); ax.plot([15, 45], [15, 45], c="#c0392b", lw=1)
ax.set_xlabel("canton PET [°C] (class middle, ENG test points)"); ax.set_ylabel("E9 PET [°C]"); ax.set_title(f"Engelberg test points (n={ok.sum()})", fontsize=11)
ax = fig.add_subplot(2, 3, 5); F = res["final"]; sites = ["ZH", "MST", "NE", "ENG"]; x = np.arange(len(sites))
for j, (m, col) in enumerate(zip(M, ["#95a5a6", "#2980b9", "#c0392b"])):
    ax.bar(x + (j - 1) * 0.27, [F[m][f"{s}_test_10m"]["MAE"] for s in sites], 0.27, color=col, label=m)
ax.set_xticks(x); ax.set_xticklabels(sites); ax.set_ylabel("MAE 10 m, test points [K]"); ax.legend(frameon=False); ax.set_title("Test error by site", fontsize=11)
ax = fig.add_subplot(2, 3, 6); a = np.load(run("CHUR", 10, "E9", M["E9"]))["pet"]; Tc = np.load(SITES["CHUR"]["base"])["transform"]; h, w = a.shape
ax.imshow(np.ma.masked_invalid(a), cmap=cmap, norm=norm, extent=[Tc[2], Tc[2] + w * 10, Tc[5] - h * 10, Tc[5]])
ax.set_title("Chur, E9 (no official map to check against)", fontsize=11); ax.set_xticks([]); ax.set_yticks([])
fig.savefig(REPO / "results/v8_engelberg.png", dpi=110, bbox_inches="tight")
print("figure written")
