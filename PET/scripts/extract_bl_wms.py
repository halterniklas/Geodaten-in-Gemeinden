"""
PET Basel-Landschaft (Klimaanalyse 2020, Tag 14 Uhr) aus dem WMS geowms.bl.ch.

Layer: klima_analysekarten_2020_humanbioklimatische_situation_pet_index_tag_raster
(GeoView BL: Klimaanalyse > Klimaanalysekarten (2020) > Tag (14 Uhr) > Humanbioklim. Situation PET-Index)

Der Dienst ist nicht abfragbar (queryable=0, kein WCS). Auf dem Server liegt ein bereits
eingefaerbtes 10-m-Raster mit 14 PET-Klassen (eigene SLD wirkt nur auf die RGB-Baender).
Fragt man es zellmittig ab (Zellkanten x = ...5, y = ...0 m), liefert der WMS genau 14 reine
Klassenfarben + Schwarz (Gebaeude) + transparent. Die Farbe wird der Legendenklasse zugeordnet.

Ausgabe:
  * <out>                   float32: Klassenmitte in degC (NoData 9999) - nur Naeherung!
  * <out ohne .tif>_klassen.tif  uint8: Klasse 1..14 (0 = NoData) mit Farbtabelle der BL-Legende
  * <out ohne .tif>.json    Klassengrenzen, Statistik

Aufruf: python extract_bl_wms.py <out.tif>
"""
import io, json, sys, time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import rasterio
import requests
from rasterio.transform import from_origin

URL = "https://geowms.bl.ch/"
LAYER = "klima_analysekarten_2020_humanbioklimatische_situation_pet_index_tag_raster"
X0, Y1, RES, NX, NY = 2589995.0, 1275000.0, 10.0, 5501, 3500
TILE = 2000
NODATA = 9999.0
# Legende Klima_Ist_PET (GeoView BL): (unter, ober, WMS-Farbe)
KLASSEN = [(14, 20, (0, 0, 253)), (20, 22, (45, 68, 253)), (22, 23, (58, 122, 253)), (23, 24, (55, 178, 253)),
           (24, 25, (29, 235, 253)), (25, 27, (55, 253, 219)), (27, 33, (156, 253, 168)), (33, 35, (199, 253, 118)),
           (35, 37, (235, 253, 62)), (37, 38, (253, 236, 0)), (38, 39, (253, 189, 0)), (39, 40, (253, 138, 0)),
           (40, 41, (253, 84, 0)), (41, 44, (253, 0, 0))]
S = requests.Session()


def tile(ix, iy):
    w, h = min(TILE, NX - ix), min(TILE, NY - iy)
    xa, yb = X0 + ix * RES, Y1 - iy * RES
    p = dict(SERVICE="WMS", VERSION="1.1.1", REQUEST="GetMap", LAYERS=LAYER, STYLES="", SRS="EPSG:2056",
             BBOX=f"{xa},{yb - h * RES},{xa + w * RES},{yb}", WIDTH=w, HEIGHT=h, FORMAT="image/png", TRANSPARENT="TRUE")
    for t in range(6):
        try:
            r = S.get(URL, params=p, timeout=300)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image/png"):
                return ix, iy, rasterio.open(io.BytesIO(r.content)).read()
        except requests.RequestException:
            pass
        time.sleep(2 ** t)
    raise RuntimeError(f"Kachel {ix},{iy}")


def main(dst):
    jobs = [(ix, iy) for iy in range(0, NY, TILE) for ix in range(0, NX, TILE)]
    with ThreadPoolExecutor(4) as ex:
        tiles = list(ex.map(lambda j: tile(*j), jobs))
    cls = np.zeros((NY, NX), np.uint8)
    unknown = 0
    for ix, iy, a in tiles:
        rgb = a[:3].astype(int)
        key = (rgb[0] << 16) | (rgb[1] << 8) | rgb[2]
        op = a[3] >= 128
        c = np.zeros(key.shape, np.uint8)
        for k, (_, _, col) in enumerate(KLASSEN, 1):
            c[op & (key == ((col[0] << 16) | (col[1] << 8) | col[2]))] = k
        unknown += int((op & (c == 0) & (key != 0)).sum())  # schwarz = Gebaeude
        cls[iy:iy + c.shape[0], ix:ix + c.shape[1]] = c
    mids = np.array([NODATA] + [(u + o) / 2 for u, o, _ in KLASSEN], np.float32)
    val = mids[cls]
    prof = dict(driver="GTiff", width=NX, height=NY, count=1, crs="EPSG:2056", transform=from_origin(X0, Y1, RES, RES),
                compress="deflate", tiled=True)
    tags = dict(SOURCE=f"WMS {URL} {LAYER} (Klassenbild, 14 Klassen; Wert = Klassenmitte)", UNITS="degC",
                KANTONE="BL (+ Umland)", KLASSEN="; ".join(f"{k}: >{u}-{o}" for k, (u, o, _) in enumerate(KLASSEN, 1)))
    with rasterio.open(dst, "w", dtype="float32", nodata=NODATA, predictor=3, **prof) as d:
        d.write(val, 1); d.update_tags(1, **tags)
    kf = dst.replace(".tif", "_klassen.tif")
    with rasterio.open(kf, "w", dtype="uint8", nodata=0, **prof) as d:
        d.write(cls, 1); d.update_tags(1, **tags)
        d.write_colormap(1, {0: (0, 0, 0, 0)} | {k: col + (255,) for k, (_, _, col) in enumerate(KLASSEN, 1)})
    n = np.bincount(cls.ravel(), minlength=15)
    st = dict(quelle=URL, layer=LAYER, aufloesung_m=RES, unbekannte_farben=unknown,
              flaeche_km2=float(n[1:].sum() * RES * RES / 1e6),
              klassen=[dict(klasse=k, von=u, bis=o, flaeche_km2=float(n[k] * RES * RES / 1e6)) for k, (u, o, _) in enumerate(KLASSEN, 1)])
    json.dump(st, open(dst.replace(".tif", ".json"), "w"), indent=1)
    print(json.dumps(st, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
