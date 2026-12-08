"""Vergleicht PET-Raster benachbarter Kantone in ihren Ueberlappungszonen.

Wenn zwei kantonale Modelle denselben Ort abdecken (Modellgebiete reichen oft ueber die
Kantonsgrenze hinaus), muessten bei identischer Methode (gleiches Modell, gleiche
meteorologische Randbedingungen, gleiche Eingangsdaten) auch die Werte praktisch gleich sein.
Beide Raster werden per Mittelwert auf ein gemeinsames 10-m-LV95-Raster gebracht.
Aufruf: python compare_overlaps.py <rasterdir> <out.csv>
"""
import csv, glob, itertools, os, sys
import numpy as np, rasterio
from rasterio.warp import reproject, Resampling
from rasterio.transform import from_origin
from shapely.geometry import box

d, out = sys.argv[1:3]
files = sorted(glob.glob(os.path.join(d, "pet_*.tif")))
info = {}
for f in files:
    r = rasterio.open(f)
    info[f] = (r, box(*r.bounds))


def load(f, bb, res=10.0):
    r = info[f][0]
    x0, y0, x1, y1 = bb
    W = int(round((x1 - x0) / res)); H = int(round((y1 - y0) / res))
    dst = np.full((H, W), np.nan, np.float32)
    a = r.read(1).astype(np.float32); a[a == r.nodata] = np.nan
    reproject(a, dst, src_transform=r.transform, src_crs=r.crs, dst_transform=from_origin(x0, y1, res, res),
              dst_crs=r.crs, src_nodata=np.nan, dst_nodata=np.nan, resampling=Resampling.average)
    return dst


rows = []
for fa, fb in itertools.combinations(files, 2):
    inter = info[fa][1].intersection(info[fb][1])
    if inter.is_empty or inter.area < 1e4:
        continue
    x0, y0, x1, y1 = inter.bounds
    x0 = np.floor(x0 / 10) * 10; y0 = np.floor(y0 / 10) * 10; x1 = np.ceil(x1 / 10) * 10; y1 = np.ceil(y1 / 10) * 10
    A = load(fa, (x0, y0, x1, y1)); B = load(fb, (x0, y0, x1, y1))
    m = np.isfinite(A) & np.isfinite(B)
    n = int(m.sum())
    if n < 500:
        continue
    dd = (A - B)[m]
    rows.append(dict(a=os.path.basename(fa), b=os.path.basename(fb), n_zellen_10m=n, flaeche_km2=round(n / 1e4, 2),
                     mittel_a=round(float(A[m].mean()), 2), mittel_b=round(float(B[m].mean()), 2),
                     bias_a_minus_b=round(float(dd.mean()), 2), mae=round(float(np.abs(dd).mean()), 2),
                     anteil_abs_le_1=round(float((np.abs(dd) <= 1).mean()), 3),
                     r=round(float(np.corrcoef(A[m], B[m])[0, 1]), 3)))
    print(rows[-1], flush=True)
with open(out, "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else ["a"])
    w.writeheader(); w.writerows(rows)
