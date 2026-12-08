"""Vergleicht ein Original-PET-Raster (Kanton, Rohdaten) mit der WMS-Rekonstruktion von geodienste.ch.

Das Original wird per Mittelwert (average) auf das Raster der Rekonstruktion umgetastet.
Ausgabe: JSON mit Bias, MAE, Anteil |d|<=0.5/1 degC, Korrelation, Uebereinstimmung der K001-Klassen
und Flaechenvergleich der gueltigen Zellen.
Aufruf: python compare_raw_vs_wms.py <original.tif> <rekonstruktion.tif> <out.json>
"""
import json, sys
import numpy as np, rasterio
from rasterio.warp import reproject, Resampling

K001 = [19, 21, 23, 25, 27, 29, 31, 33, 35, 37, 39, 41, 43, 45, 47]


def k001(v):
    return np.digitize(v, K001, right=True)  # "> a - b" -> rechts geschlossen


raw_fn, rec_fn, out = sys.argv[1:4]
rec = rasterio.open(rec_fn); b = rec.read(1)
src = rasterio.open(raw_fn)
a = np.full(b.shape, np.nan, np.float32)
raw = src.read(1).astype(np.float32)
nod = src.nodata
m = ~np.isfinite(raw) | (np.abs(raw) > 1e30) | ((raw == nod) if nod is not None else False)
raw[m] = np.nan
reproject(raw, a, src_transform=src.transform, src_crs=src.crs, dst_transform=rec.transform, dst_crs=rec.crs,
          src_nodata=np.nan, dst_nodata=np.nan, resampling=Resampling.average)
bv = (b != rec.nodata)
av = np.isfinite(a)
both = av & bv
d = (b - a)[both]
res = dict(original=raw_fn, rekonstruktion=rec_fn,
           zellen_original=int(av.sum()), zellen_rekonstruktion=int(bv.sum()), zellen_beide=int(both.sum()),
           nur_original=int((av & ~bv).sum()), nur_rekonstruktion=int((bv & ~av).sum()),
           bias=float(d.mean()), mae=float(np.abs(d).mean()), rmse=float(np.sqrt((d ** 2).mean())),
           anteil_le_0_5=float((np.abs(d) <= 0.5).mean()), anteil_le_1=float((np.abs(d) <= 1).mean()),
           anteil_gt_2=float((np.abs(d) > 2).mean()),
           r=float(np.corrcoef(a[both], b[both])[0, 1]),
           k001_klassen_gleich=float((k001(a[both]) == k001(b[both])).mean()),
           k001_klassen_pm1=float((np.abs(k001(a[both]) - k001(b[both])) <= 1).mean()),
           original_mean=float(a[both].mean()), rekonstruktion_mean=float(b[both].mean()))
json.dump(res, open(out, "w"), indent=1)
print(json.dumps(res, indent=1))
