"""
Rekonstruiert PET-Werte (14 Uhr) aus kantonalen WMS (MapServer) mit SLD_BODY:
  tg: Thurgau,   ows.geo.tg.ch, Layer klimakarten_tag_pet (WCS nur RGB, GFI ohne Werte)
  ne: Neuenburg, sitn.ne.ch,    Layer cl201_p0_jour_pet (P0 1981-2010; WCS nur RGB)

Beispiel TG: Der WCS liefert nur das eingefaerbte RGB-Bild (14 Klassenfarben), keine
Zahlenwerte; GetFeatureInfo liefert keine Attribute. Der WMS (MapServer) akzeptiert
aber SLD_BODY mit ColorMap type="intervals". Der Layer ist serverseitig mit 80 %
Deckkraft konfiguriert (nicht per SLD abschaltbar), daher wird jeder Klassenindex k
robust in grossen Farbstufen codiert:  R = 16*(k//16)+8,  G = 16*(k%16)+8,  B = 0.
Ausgabe als TIFF ohne Transparenz (weisser Hintergrund): out = a*c + (1-a)*255.
a wird aus dem B-Kanal geschaetzt, c zurueckgerechnet, k gerundet.
Gebaeude/NoData bleiben weiss (B = 255) und werden NoData.

Die Klassengrenzen sind dieselben wie in extract_pet_wms.py (0.5 degC zwischen
15 und 50 degC). Das Quellraster (10 m, Ursprung 2692310/1283510) wird exakt
zellgleich abgefragt, d.h. ohne Umtastung.

Aufruf: python extract_kanton_wms.py <tg|ne> <out.tif>
"""
import io, json, sys, time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import rasterio
import requests
from rasterio.transform import from_origin

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from extract_pet_wms import QS, CENTERS, NODATA  # noqa: E402

# Raster je Quelle: Ursprung (Zellkante oben links), Zellgroesse, Spalten, Zeilen (aus WCS DescribeCoverage)
SOURCES = dict(
    tg=dict(url="https://ows.geo.tg.ch/geofy_access_proxy/klimakarten_tag_pet", layer="klimakarten_tag_pet",
            grid=(2692310.0, 1283510.0, 10.0, 6337, 3519), fmt="image/tiff"),
    ne=dict(url="https://sitn.ne.ch/services/wms", layer="cl201_p0_jour_pet",
            grid=(2522395.0, 1225025.0, 10.0, 5194, 3720), fmt="image/png",
            gfi=r"<value_0>([-\d.]+)</value_0>"),
)
KT = sys.argv[1] if len(sys.argv) > 2 else "tg"
URL, LAYER = SOURCES[KT]["url"], SOURCES[KT]["layer"]
X0, Y1, RES, NX, NY = SOURCES[KT]["grid"]
TILE = 1000  # Pixel je Kachel


def sld():
    e = "".join(f'<ColorMapEntry color="#{16 * (k // 16) + 8:02x}{16 * (k % 16) + 8:02x}00" quantity="{q:g}"/>'
                for k, q in enumerate(QS))
    return ('<StyledLayerDescriptor version="1.0.0" xmlns="http://www.opengis.net/sld"><NamedLayer>'
            f'<Name>{LAYER}</Name><UserStyle><FeatureTypeStyle><Rule><RasterSymbolizer>'
            f'<ColorMap type="intervals">{e}</ColorMap></RasterSymbolizer></Rule></FeatureTypeStyle>'
            '</UserStyle></NamedLayer></StyledLayerDescriptor>')


S = requests.Session()
SLD = sld()


def tile(ix, iy):
    w, h = min(TILE, NX - ix), min(TILE, NY - iy)
    xa, yb = X0 + ix * RES, Y1 - iy * RES
    bb = (xa, yb - h * RES, xa + w * RES, yb)
    p = dict(SERVICE="WMS", VERSION="1.3.0", REQUEST="GetMap", LAYERS=LAYER, STYLES="", CRS="EPSG:2056",
             BBOX=",".join(f"{v:.1f}" for v in bb), WIDTH=w, HEIGHT=h, FORMAT=SOURCES[KT]["fmt"], TRANSPARENT="TRUE", SLD_BODY=SLD)
    for t in range(6):
        try:
            r = S.get(URL, params=p, timeout=300)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image/"):
                break
        except requests.RequestException:
            pass
        time.sleep(2 ** t)
    else:
        raise RuntimeError(f"Kachel {ix},{iy} fehlgeschlagen")
    a = rasterio.open(io.BytesIO(r.content)).read().astype(float)
    if a.shape[0] == 4:  # RGBA: transparente Pixel als NoData markieren (B = 255)
        a[2][a[3] < 128] = 255
        a = a[:3]
    return ix, iy, a


def decode(a, alpha):
    r, g, b = a
    bg = 255 * (1 - alpha)
    valid = b < 128
    cr, cg = (r - bg) / alpha, (g - bg) / alpha
    k = np.round((cr - 8) / 16) * 16 + np.round((cg - 8) / 16)
    resid = np.maximum(np.abs(cr - (16 * np.round((cr - 8) / 16) + 8)), np.abs(cg - (16 * np.round((cg - 8) / 16) + 8)))
    ok = valid & (k >= 0) & (k < len(QS))
    out = np.full(r.shape, NODATA, np.float32)
    kk = k[ok].astype(int)
    out[ok] = np.where(np.isnan(CENTERS[kk]), NODATA, CENTERS[kk])
    return out, dict(valid=int(valid.sum()), ok=int(ok.sum()), max_resid=float(resid[ok].max()) if ok.any() else 0)


def validate(out, n=150):
    """Vergleich mit GetFeatureInfo (Originalwert) an Zufallszellen."""
    import random, re
    random.seed(1)
    cells = np.argwhere(out != NODATA)
    d = []
    for i, j in (cells[random.randrange(len(cells))] for _ in range(n)):
        x, y = X0 + (j + 0.5) * RES, Y1 - (i + 0.5) * RES
        p = dict(SERVICE="WMS", VERSION="1.3.0", REQUEST="GetFeatureInfo", LAYERS=LAYER, QUERY_LAYERS=LAYER, STYLES="",
                 CRS="EPSG:2056", BBOX=f"{x - 1},{y - 1},{x + 1},{y + 1}", WIDTH=3, HEIGHT=3, I=1, J=1,
                 INFO_FORMAT="application/vnd.ogc.gml", FORMAT="image/png")
        m = re.search(SOURCES[KT]["gfi"], S.get(URL, params=p, timeout=60).text)
        if m:
            d.append(out[i, j] - float(m.group(1)))
    d = np.array(d)
    return dict(val_n=int(d.size), val_mae=float(np.abs(d).mean()), val_bias=float(d.mean()),
                val_share_le_0_5=float((np.abs(d) <= 0.5).mean()))


def main(dst):
    jobs = [(ix, iy) for iy in range(0, NY, TILE) for ix in range(0, NX, TILE)]
    with ThreadPoolExecutor(4) as ex:
        tiles = list(ex.map(lambda j: tile(*j), jobs))
    bvals = np.concatenate([t[2][2][t[2][2] < 128].ravel() for t in tiles])
    alpha = 1 - float(np.median(bvals)) / 255
    out = np.full((NY, NX), NODATA, np.float32)
    stats = dict(alpha=alpha, valid=0, ok=0, max_resid=0.0)
    for ix, iy, a in tiles:
        v, s = decode(a, alpha)
        out[iy:iy + v.shape[0], ix:ix + v.shape[1]] = v
        stats["valid"] += s["valid"]; stats["ok"] += s["ok"]; stats["max_resid"] = max(stats["max_resid"], s["max_resid"])
    prof = dict(driver="GTiff", width=NX, height=NY, count=1, dtype="float32", crs="EPSG:2056", nodata=NODATA,
                transform=from_origin(X0, Y1, RES, RES), compress="deflate", tiled=True, predictor=3)
    with rasterio.open(dst, "w", **prof) as d:
        d.write(out, 1)
    m = out != NODATA
    stats.update(quelle=URL, layer=LAYER, aufloesung_m=RES, flaeche_km2=float(m.sum() * RES * RES / 1e6),
                 min=float(out[m].min()), max=float(out[m].max()), mittel=float(out[m].mean()))
    if "gfi" in SOURCES[KT]:
        stats.update(validate(out))
    json.dump(stats, open(dst.replace(".tif", ".json"), "w"), indent=1)
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main(sys.argv[-1])
