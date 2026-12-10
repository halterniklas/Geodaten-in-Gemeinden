#!/usr/bin/env python3
"""Canton Neuchâtel official PET 14h map (Analyse climatique 2024, GEO-NET FITNAH-3D, 10 m, period P0 = today),
SITN WMS layer cl201_p0_jour_pet (https://sitn.ne.ch/services/wms).

1. Whole area: GetMap at the native 10 m grid (pixel edges x = 5 mod 10, y = 5 mod 10) -> colour classes.
   The map uses 2 K classes (legend in the canton report, Fig. 26: <15, 15-17, ..., 43-45, >45 °C).
   Colour -> class is calibrated with GetFeatureInfo, which returns the continuous value of a cell (value_0).
2. Continuous values for a list of points (the test points) via GetFeatureInfo: query_points().
Usage: fetch_pet_ne.py <xmin> <ymin> <xmax> <ymax> <out dir>     (bbox on the native grid)"""
import sys, io, json, time, urllib.request, re
from pathlib import Path
import numpy as np, rasterio
from rasterio.transform import from_origin
from PIL import Image
from concurrent.futures import ThreadPoolExecutor

WMS = "https://sitn.ne.ch/services/wms?SERVICE=WMS&VERSION=1.3.0"
LAYER = "cl201_p0_jour_pet"


def getmap(x0, y0, x1, y1, w, h):
    u = f"{WMS}&REQUEST=GetMap&LAYERS={LAYER}&STYLES=&CRS=EPSG:2056&BBOX={x0},{y0},{x1},{y1}&WIDTH={w}&HEIGHT={h}&FORMAT=image/png&TRANSPARENT=TRUE"
    for k in range(4):
        try:
            return np.array(Image.open(io.BytesIO(urllib.request.urlopen(u, timeout=120).read())).convert("RGBA"))
        except Exception:
            time.sleep(2 + 3 * k)
    raise RuntimeError(u)


def value_at(x, y):
    """continuous PET of the 10 m cell containing (x, y)"""
    u = (f"{WMS}&REQUEST=GetFeatureInfo&LAYERS={LAYER}&QUERY_LAYERS={LAYER}&CRS=EPSG:2056&BBOX={x-55},{y-45},{x+45},{y+55}"
         f"&WIDTH=10&HEIGHT=10&I=5&J=5&INFO_FORMAT=application/vnd.ogc.gml&STYLES=")
    for k in range(4):
        try:
            m = re.search(r"<value_0>([-0-9.eE]+)</value_0>", urllib.request.urlopen(u, timeout=60).read().decode())
            return float(m.group(1)) if m else np.nan
        except Exception:
            time.sleep(1 + 2 * k)
    return np.nan


def query_points(xs, ys, workers=8):
    with ThreadPoolExecutor(workers) as ex:
        return np.array(list(ex.map(lambda p: value_at(*p), zip(xs, ys))), np.float32)


if __name__ == "__main__":
    xmin, ymin, xmax, ymax = map(float, sys.argv[1:5]); out = Path(sys.argv[5]); out.mkdir(parents=True, exist_ok=True)
    W, H = int((xmax - xmin) / 10), int((ymax - ymin) / 10)
    rgba = np.zeros((H, W, 4), np.uint8); T = 500
    for r0 in range(0, H, T):
        for c0 in range(0, W, T):
            h, w = min(T, H - r0), min(T, W - c0)
            x0, y1 = xmin + c0 * 10, ymax - r0 * 10
            rgba[r0:r0 + h, c0:c0 + w] = getmap(x0, y1 - h * 10, x0 + w * 10, y1, w, h)
    key = rgba[..., 0].astype(np.int32) * 65536 + rgba[..., 1].astype(np.int32) * 256 + rgba[..., 2]
    valid = rgba[..., 3] > 0
    cols, inv, cnt = np.unique(key[valid], return_inverse=True, return_counts=True)
    # calibration: continuous values at random valid cells
    rng = np.random.default_rng(0); rr, cc = np.nonzero(valid)
    k = rng.choice(rr.size, min(600, rr.size), replace=False)
    xs, ys = xmin + (cc[k] + 0.5) * 10, ymax - (rr[k] + 0.5) * 10
    v = query_points(xs, ys)
    kc = key[rr[k], cc[k]]
    cal = {}
    for c in cols:
        vv = v[(kc == c) & np.isfinite(v)]
        if vv.size:
            cal[int(c)] = dict(n=int(vv.size), min=float(vv.min()), max=float(vv.max()), median=float(np.median(vv)))
    # class bounds: 2 K steps; class index from the median value of the calibration cells
    edges = np.arange(15, 46, 2.0)                      # 15,17,...,45
    lut = {}
    for c, d in cal.items():
        i = int(np.searchsorted(edges, d["median"], side="right"))   # 0: <15, 16: >45
        lo = edges[i - 1] if i > 0 else 9.0; hi = edges[i] if i < len(edges) else 50.0
        lut[c] = (lo, hi)
    unc = [int(c) for c in cols if int(c) not in lut]
    for c in unc:                                       # rare colours without a calibration cell: nearest calibrated colour
        rgb = np.array([c >> 16, (c >> 8) & 255, c & 255])
        best = min(lut, key=lambda q: np.abs(np.array([q >> 16, (q >> 8) & 255, q & 255]) - rgb).sum())
        lut[c] = lut[best]
    lo = np.full((H, W), np.nan, np.float32); hi = lo.copy()
    for c, (a, b) in lut.items():
        m = valid & (key == c); lo[m] = a; hi[m] = b
    mid = (lo + hi) / 2
    tr = from_origin(xmin, ymax, 10, 10)
    for name, arr in (("lo", lo), ("hi", hi), ("mid", mid)):
        with rasterio.open(out / f"pet_ne_{name}_10m.tif", "w", driver="GTiff", width=W, height=H, count=1, dtype="float32",
                           crs="EPSG:2056", transform=tr, nodata=-9999, compress="deflate") as o:
            o.write(np.nan_to_num(arr, nan=-9999), 1)
    inside = np.isfinite(v) & np.isfinite(lo[rr[k], cc[k]])
    ok = (v[inside] >= lo[rr[k], cc[k]][inside] - 1e-3) & (v[inside] <= hi[rr[k], cc[k]][inside] + 1e-3)
    stats = dict(grid=[xmin, ymin, xmax, ymax], n_colours=len(cols), uncalibrated_colours=len(unc), calibration=cal,
                 lut={str(c): v_ for c, v_ in lut.items()}, calib_points=int(inside.sum()), calib_in_class=float(ok.mean()),
                 valid_share=float(valid.mean()))
    json.dump(stats, open(out / "decode_stats.json", "w"), indent=1)
    print({k_: v_ for k_, v_ in stats.items() if k_ not in ("calibration", "lut")})
    for c, d in sorted(cal.items(), key=lambda t: t[1]["median"]):
        print(f"#{c:06x}", d, lut[c])
