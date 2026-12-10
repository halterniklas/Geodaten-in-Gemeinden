#!/usr/bin/env python3
"""Canton Basel-Landschaft, Klimaanalysekarten 2020 (GEO-NET, FITNAH-3D, 10 m):
'Humanbioklimatische Situation (PET-Index)', Tag (14 Uhr), status quo 2020.
Only published as a rendered WMS (geowms.bl.ch, no WCS/raw download; the harmonised geodienste.ch data set for BL
is announced for 2027). The map is drawn at 70 % opacity over white with the 14 legend classes of GeoView BL
(legend image Klima_Ist_PET.jpg; the 25-27 swatch colour is taken from the map itself, 0x74ffe7, because the
JPEG legend swatch is distorted by compression). Decoding: request the WMS at exactly the native 10 m grid (pixel edges at
x = 5 mod 10, y = 0 mod 10, found by maximising the share of pure legend colours), then assign every pixel to the
nearest legend colour. Pixels blended with the dark-grey building overlay are decoded by un-mixing
(a = t*grey + (1-t)*class colour) and kept if the building share t < 0.5; buildings and unmatched colours -> nodata.
Output: class index (1-14), class lower/upper bound and class midpoint [degC] as GeoTIFFs (EPSG:2056, 10 m).
Usage: fetch_pet_bl.py xmin ymin xmax ymax out_dir"""
import io, json, sys, urllib.request
from pathlib import Path
import numpy as np, rasterio
from rasterio.transform import from_origin

L = "klima_analysekarten_2020_humanbioklimatische_situation_pet_index_tag_raster"
# legend of GeoView BL (Klima_Ist_PET.jpg): (lower, upper] in degC and the swatch colour (RGB, opaque)
LEGEND = [(14, 20, (0, 0, 254)), (20, 22, (46, 70, 255)), (22, 23, (59, 124, 254)), (23, 24, (56, 179, 255)),
          (24, 25, (31, 236, 255)), (25, 27, (56, 255, 221)), (27, 33, (157, 255, 168)), (33, 35, (201, 254, 120)),
          (35, 37, (236, 255, 65)), (37, 38, (255, 238, 0)), (38, 39, (255, 190, 0)), (39, 40, (255, 139, 0)),
          (40, 41, (255, 85, 0)), (41, 44, (254, 0, 0))]
PAL = 0.7 * np.array([c for *_, c in LEGEND], float) + 0.3 * 255           # 70 % opacity over white
GREY = np.array([76.5, 76.5, 76.5])

xmin, ymin, xmax, ymax = map(float, sys.argv[1:5]); out = Path(sys.argv[5]); out.mkdir(parents=True, exist_ok=True)
assert xmin % 10 == 5 and ymax % 10 == 0, "grid must be aligned to the native 10 m grid (x=5 mod 10, y=0 mod 10)"
W, H = int((xmax - xmin) / 10), int((ymax - ymin) / 10)
u = (f"https://geowms.bl.ch/?SERVICE=WMS&VERSION=1.1.1&REQUEST=GetMap&LAYERS={L}&STYLES=&SRS=EPSG:2056"
     f"&BBOX={xmin},{ymin},{xmax},{ymax}&WIDTH={W}&HEIGHT={H}&FORMAT=image/tiff")
raw = urllib.request.urlopen(u, timeout=300).read(); (out / "pet_bl_wms_rgb_10m.tif").write_bytes(raw)
a = rasterio.open(io.BytesIO(raw)).read().reshape(3, -1).T.astype(float)
d_pure = np.sqrt(((a[:, None] - PAL[None]) ** 2).sum(-1))
k_pure, r_pure = d_pure.argmin(1), d_pure.min(1)
# un-mixing with the building overlay: a = t*GREY + (1-t)*PAL_k
v = PAL - GREY                                                    # (14,3)
t = 1 - ((a - GREY) @ v.T) / (v ** 2).sum(1)                      # (n,14)
t = np.clip(t, 0, 1)
fit = t[..., None] * GREY + (1 - t[..., None]) * PAL[None]
r_mix = np.sqrt(((a[:, None] - fit) ** 2).sum(-1)); k_mix = r_mix.argmin(1)
t_k = t[np.arange(len(a)), k_mix]
white = a.sum(1) > 760; grey = np.abs(a - GREY).sum(1) < 9
cls = np.zeros(len(a), np.int16)
pure = (r_pure < 4) & ~grey
cls[pure] = k_pure[pure] + 1
mix = ~pure & ~grey & ~white & (r_mix.min(1) < 4) & (t_k < 0.5)
cls[mix] = k_mix[mix] + 1
cls = cls.reshape(H, W)
lo = np.array([np.nan] + [l for l, _, _ in LEGEND])[cls]; hi = np.array([np.nan] + [h for _, h, _ in LEGEND])[cls]
mid = (lo + hi) / 2
tr = from_origin(xmin, ymax, 10, 10)
prof = dict(driver="GTiff", height=H, width=W, count=1, crs="EPSG:2056", transform=tr, compress="deflate")
for name, arr, dt, nd in [("pet_bl_class_10m", cls, "int16", 0), ("pet_bl_lo_10m", lo, "float32", -9999),
                          ("pet_bl_hi_10m", hi, "float32", -9999), ("pet_bl_mid_10m", mid, "float32", -9999)]:
    with rasterio.open(out / f"{name}.tif", "w", **prof, dtype=dt, nodata=nd) as dst:
        dst.write(np.where(np.isfinite(arr), arr, nd).astype(dt) if dt == "float32" else arr.astype(dt), 1)
        dst.update_tags(source="Kanton Basel-Landschaft, Klimaanalysekarten 2020, Humanbioklimatische Situation (PET-Index) "
                               "Tag 14 Uhr, GEO-NET/FITNAH-3D 10 m; WMS geowms.bl.ch layer " + L)
n = cls.size; s = dict(cells=n, pure=int(pure.sum()), unmixed_from_building_edge=int(mix.sum()), building_grey=int(grey.sum()),
                       white=int(white.sum()), unmatched=int((~pure & ~mix & ~grey & ~white).sum()),
                       class_counts={f"{LEGEND[k][0]}-{LEGEND[k][1]}": int((cls == k + 1).sum()) for k in range(14)})
json.dump(s, open(out / "decode_stats.json", "w"), indent=1); print(json.dumps(s, indent=1))
