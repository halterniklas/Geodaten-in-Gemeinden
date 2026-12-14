#!/usr/bin/env python3
"""Cantonal PET 14h map from the geodienste.ch WMS "Kantonale Klimakarte – PET" (harmonised legend, 2 K classes:
<=19, 19-21, ..., 45-47, >47 °C). The service gives no values (GetFeatureInfo is empty), only coloured images that
the server resamples. Decoding:
1. GetMap at 1 m per pixel (tiles of 1000 x 1000 px), legend colours from GetLegendGraphic.
2. The canton's native grid (5 m for OW) is found from the image: the 1 m pixels with blended colours mark the cell edges.
3. Per native cell: the legend colour with most exact-match pixels -> class; cells without an exact colour, or that are
   transparent (buildings), are no data.
Output: <prefix>_{mid,lo,hi}_<res>m.tif (class middle, lower and upper bound, °C) at the native resolution and
aggregated to 10 m (mean of mid/lo/hi; only cells with all native sub-cells valid), plus decode_stats.json.
Usage: fetch_pet_geodienste.py <canton, e.g. ow> <xmin> <ymin> <xmax> <ymax> <native res m> <out dir> <prefix>"""
import sys, io, json, time, urllib.request
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np, rasterio
from rasterio.transform import from_origin
from PIL import Image

WMS = "https://geodienste.ch/db/klimakarte_physiologisch_aequivalente_temperatur/deu?SERVICE=WMS&VERSION=1.3.0"
EDGES = np.array([17.0] + list(np.arange(19, 49, 2)) + [49.0])   # class i spans EDGES[i]..EDGES[i+1] (outer classes 2 K wide)


def get(u, rgba=True):
    for k in range(5):
        try:
            im = Image.open(io.BytesIO(urllib.request.urlopen(u, timeout=120).read()))
            return np.array(im.convert("RGBA" if rgba else "RGB"))
        except Exception:
            time.sleep(2 + 4 * k)
    raise RuntimeError(u)


def legend(layer):
    L = get(f"{WMS}&REQUEST=GetLegendGraphic&LAYER={layer}&FORMAT=image/png&SLD_VERSION=1.1.0", rgba=False)
    return np.array([L[int(18 + i * 34.6), 22] for i in range(16)]).astype(int)


def main():
    kt = sys.argv[1]; xmin, ymin, xmax, ymax = map(float, sys.argv[2:6]); nat = float(sys.argv[6])
    out = Path(sys.argv[7]); out.mkdir(parents=True, exist_ok=True); prefix = sys.argv[8]
    layer = f"klimakarte_physiologisch_aequivalente_temperatur_{kt}"
    cols = legend(layer)
    W, H = int(xmax - xmin), int(ymax - ymin)
    tiles = [(tx, ty) for ty in range(0, H, 1000) for tx in range(0, W, 1000)]

    def tile(t):
        tx, ty = t; w = min(1000, W - tx); h = min(1000, H - ty)
        x0 = xmin + tx; y1 = ymax - ty
        a = get(f"{WMS}&REQUEST=GetMap&LAYERS={layer}&STYLES=&CRS=EPSG:2056&BBOX={x0},{y1-h},{x0+w},{y1}"
                f"&WIDTH={w}&HEIGHT={h}&FORMAT=image/png&TRANSPARENT=TRUE")
        return t, a
    img = np.zeros((H, W, 4), np.uint8)
    with ThreadPoolExecutor(4) as ex:
        for (tx, ty), a in ex.map(tile, tiles):
            img[ty:ty + a.shape[0], tx:tx + a.shape[1]] = a
    rgb = img[..., :3].astype(int); alpha = img[..., 3]
    cls = np.full((H, W), -1, np.int16)
    for i, c in enumerate(cols):
        cls[(np.abs(rgb - c).sum(-1) == 0) & (alpha == 255)] = i
    n = int(nat)
    # native grid offset: the server blends colours only in the 1 m pixel that contains a native cell edge, so the
    # column (row) position mod n with most non-legend pixels marks the edge; cells start one pixel later
    bad = cls < 0
    bx = [bad[:, k::n].mean() for k in range(n)]; by = [bad[k::n].mean() for k in range(n)]
    ox = (int(np.argmax(bx)) + 1) % n; oy = (int(np.argmax(by)) + 1) % n
    pur = float(max(bx) - np.median(bx))
    # snap to whole native cells and to a 10 m-compatible origin
    gx0 = xmin + ox; gy1 = ymax - oy
    ny, nx = (H - oy) // n, (W - ox) // n
    c = cls[oy:oy + ny * n, ox:ox + nx * n].reshape(ny, n, nx, n).transpose(0, 2, 1, 3).reshape(ny, nx, n * n)
    out_cls = np.full((ny, nx), -1, np.int16); share = np.zeros((ny, nx), np.float32)
    for i in range(16):
        k = (c == i).sum(-1)
        m = k > (share * n * n)
        out_cls[m] = i; share[m] = k[m] / (n * n)
    out_cls[share < 0.3] = -1
    lo = np.where(out_cls >= 0, EDGES[np.clip(out_cls, 0, 15)], np.nan).astype(np.float32)
    hi = np.where(out_cls >= 0, EDGES[np.clip(out_cls, 0, 15) + 1], np.nan).astype(np.float32)
    mid = (lo + hi) / 2
    prof = dict(driver="GTiff", dtype="float32", count=1, crs="EPSG:2056", nodata=np.nan, compress="deflate", predictor=3)
    for arr, nm in [(mid, "mid"), (lo, "lo"), (hi, "hi")]:
        with rasterio.open(out / f"{prefix}_{nm}_{n}m.tif", "w", width=nx, height=ny, transform=from_origin(gx0, gy1, nat, nat), **prof) as d:
            d.write(arr, 1)
    # 10 m: aggregate native cells; 10 m edges must be multiples of 10 -> crop to the first full 10 m cell
    f = int(round(10 / nat))
    sx = int(round(((10 - (gx0 % 10)) % 10) / nat)); sy = int(round(((gy1 % 10) % 10) / nat))
    my, mx = (ny - sy) // f, (nx - sx) // f
    for arr, nm in [(mid, "mid"), (lo, "lo"), (hi, "hi")]:
        a = arr[sy:sy + my * f, sx:sx + mx * f].reshape(my, f, mx, f).mean(axis=(1, 3))
        with rasterio.open(out / f"{prefix}_{nm}_10m.tif", "w", width=mx, height=my,
                           transform=from_origin(gx0 + sx * nat, gy1 - sy * nat, 10, 10), **prof) as d:
            d.write(a.astype(np.float32), 1)
    st = dict(layer=layer, bbox=[xmin, ymin, xmax, ymax], native_res=nat, grid_origin=[gx0, gy1], edge_signal=pur,
              valid_native=float((out_cls >= 0).mean()), exact_pixels=float((cls >= 0).mean()),
              transparent_pixels=float((alpha < 255).mean()), mean_share=float(share[out_cls >= 0].mean()),
              class_counts={f"{EDGES[i]:.0f}-{EDGES[i+1]:.0f}": int((out_cls == i).sum()) for i in range(16)})
    json.dump(st, open(out / "decode_stats.json", "w"), indent=1)
    print(st)


if __name__ == "__main__":
    main()
