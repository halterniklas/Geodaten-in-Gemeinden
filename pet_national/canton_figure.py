#!/usr/bin/env python3
"""Figure: canton map vs national-run map (5 km window), difference, scatter of all validation points (10 m).
Usage: canton_figure.py <dir> <name> <ref prefix> <x0> <y1 (top)> <out png> <canton label>"""
import sys, numpy as np, rasterio, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
from pathlib import Path
from rasterio.warp import reproject, Resampling
D, NAME, REFP = Path(sys.argv[1]), sys.argv[2], sys.argv[3]; x0, y1 = float(sys.argv[4]), float(sys.argv[5]); OUT, LAB = sys.argv[6], sys.argv[7]
with rasterio.open(D / "products" / f"pet_14h_{NAME}_10m.tif") as s:
    P = s.read(1).astype(float); P[P == -32768] = np.nan; P /= 10; ptr = s.transform
R = np.full(P.shape, np.nan, np.float32)
with rasterio.open(f"{REFP}_mid_10m.tif") as s:
    reproject(s.read(1), R, src_transform=s.transform, src_crs=s.crs, dst_transform=ptr, dst_crs="EPSG:2056",
              resampling=Resampling.nearest, src_nodata=np.nan, dst_nodata=np.nan)
R[np.isnan(P)] = np.nan
d = np.load(D / "val_points_10m.npz")
c, r = int((x0 - ptr.c) / 10), int((ptr.f - y1) / 10); sl = (slice(r, r + 500), slice(c, c + 500)); ext = [x0, x0 + 5000, y1 - 5000, y1]
fig, ax = plt.subplots(1, 4, figsize=(21, 5.2))
for i, (A, t) in enumerate([(R[sl], f"{LAB}: canton map (decoded, class middle)"), (P[sl], "National run E10")]):
    im = ax[i].imshow(A, vmin=20, vmax=44, cmap="RdYlBu_r", extent=ext); ax[i].set_title(t, fontsize=10)
plt.colorbar(im, ax=ax[:2], shrink=.8, label="PET 14:00 [°C]")
im = ax[2].imshow((P - R)[sl], vmin=-8, vmax=8, cmap="RdBu_r", extent=ext); ax[2].set_title("Model − canton [K]", fontsize=10)
plt.colorbar(im, ax=ax[2], shrink=.8)
for a in ax[:3]:
    a.set_xticks([]); a.set_yticks([])
ax[3].hexbin(d["y"], d["p"], gridsize=40, mincnt=1, cmap="Greys", bins="log"); ax[3].plot([18, 48], [18, 48], "r-", lw=1)
ax[3].set_xlabel("Canton map PET [°C]"); ax[3].set_ylabel("Model PET [°C]"); ax[3].set_title(f"All points, 10 m (n = {len(d['y'])})", fontsize=10)
plt.savefig(OUT, dpi=110, bbox_inches="tight"); print("ok", OUT)
