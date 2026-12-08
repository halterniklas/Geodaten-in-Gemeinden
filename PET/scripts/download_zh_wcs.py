"""Laedt die PET 14 Uhr (Status quo) des Kantons ZH (Klimamodell 2024) als Rohdaten via WCS 2.0.1.
Hinweis: Der WCS liefert int16 (ganze degC), NoData -32768."""
import sys, io, numpy as np, rasterio, requests
from rasterio.transform import from_origin
URL = "https://wms.zh.ch/AwelLHKlimaanalyse2024ZHWCS"
COV = "waermebelastung-tag-status-quo"
X0, Y1, RES, W, H = 2668147.5, 1284442.5, 5.0, 9970, 12330   # aus DescribeCoverage
out = sys.argv[1]
arr = np.full((H, W), np.nan, np.float32)
T = 500  # Streifen ueber die volle Breite (der Dienst ignoriert den x-Ausschnitt)
for r in range(0, H, T):
    yb, ya = Y1 - r * RES, Y1 - min(r + T, H) * RES
    p = [("SERVICE", "WCS"), ("VERSION", "2.0.1"), ("REQUEST", "GetCoverage"), ("COVERAGEID", COV),
         ("FORMAT", "image/tiff"), ("SUBSET", f"y({ya},{yb})")]
    for k in range(5):
        try:
            rr = requests.get(URL, params=p, timeout=300); rr.raise_for_status(); break
        except Exception as e:
            print("retry", e, flush=True)
    d = rasterio.open(io.BytesIO(rr.content))
    a = d.read(1).astype(np.float32)
    a[a <= -32768] = np.nan          # int16-NoData des Dienstes
    if d.nodata is not None: a[a == d.nodata] = np.nan
    ro = int(round((Y1 - d.transform.f) / RES)); co = int(round((d.transform.c - X0) / RES))
    hh = min(a.shape[0], H - ro); ww = min(a.shape[1], W - co)
    arr[ro:ro + hh, co:co + ww] = a[:hh, :ww]
    print(r, d.transform.c, d.transform.f, a.shape, d.dtypes, flush=True)
arr[np.isnan(arr)] = 9999.0
with rasterio.open(out, "w", driver="GTiff", width=W, height=H, count=1, dtype="float32", crs="EPSG:2056",
                   transform=from_origin(X0, Y1, RES, RES), nodata=9999.0, tiled=True, compress="deflate",
                   predictor=3) as dst:
    dst.write(arr, 1)
