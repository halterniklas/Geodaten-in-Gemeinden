"""
Rekonstruiert die PET-Rasterwerte (Physiologisch Aequivalente Temperatur, 14 Uhr)
aus dem harmonisierten WMS von geodienste.ch (KGK-Modell K001).

geodienste.ch bietet fuer K001 derzeit nur einen WMS an (Datenbezug "im Aufbau").
Der WMS akzeptiert SLD_BODY. Wir senden eine eigene SLD mit einer ColorMap
(type="intervals") in 0.5-degC-Stufen, deren Farbe den Klassenindex codiert
(R = Index, G = 255 - Index, B = 128). Aus dem PNG wird der Index zurueckgelesen
und als Klassenmitte in degC gespeichert. Gebaeude/ NoData bleiben transparent.

Eigenschaften:
  * Werteaufloesung 0.5 degC (15-50 degC), 1 degC ausserhalb; max. Fehler +-0.25 degC
  * Ausgabe im LV95-Raster (Ursprung auf ganze Meter), native Zellgroesse je Kanton
    (5 m oder 10 m). Der Server tastet nearest-neighbour ab; da das Quellraster auf
    geodienste.ch nicht exakt auf das LV95-Raster ausgerichtet ist, entspricht das
    einer Nearest-Neighbour-Umtastung (Lageversatz < 1/2 Zelle).
  * Validierung gegen GetFeatureInfo (Originalwert) an Zufallspunkten.

Aufruf:  python extract_pet_wms.py <kanton> [<kanton> ...] --out <dir> --boundaries <gpkg>
"""
import argparse, io, json, math, random, re, sys, time, warnings
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pyogrio
import rasterio
import requests
from rasterio.transform import from_origin
from shapely.geometry import box

warnings.filterwarnings("ignore", category=rasterio.errors.NotGeoreferencedWarning)

WMS = "https://geodienste.ch/db/klimakarte_physiologisch_aequivalente_temperatur/deu"
LAYER = "klimakarte_physiologisch_aequivalente_temperatur_{}"
NODATA = 9999.0

# Klassengrenzen (untere Grenzen): <-30 / 2-degC-Stufen -30..0 / 1-degC bis 15 / 0.5-degC bis 50 /
# 2..5-degC bis 60 / >=60. Laenge der SLD ist durch die max. URL-Laenge (~8 kB) begrenzt.
QS = [-100.0] + [float(v) for v in range(-30, 0, 2)] + [float(v) for v in range(0, 15)] \
     + [v / 10 for v in range(150, 500, 5)] + [50.0, 52.0, 55.0, 60.0, 100.0]
CENTERS = np.array([(QS[i] + QS[i + 1]) / 2 if i + 1 < len(QS) else np.nan for i in range(len(QS))])
CENTERS[0] = np.nan  # < -30 degC: nicht erwartet -> NoData (gezaehlt als below0)

KANTONSNUMMER = dict(zh=1, be=2, lu=3, ur=4, sz=5, ow=6, nw=7, gl=8, zg=9, fr=10, so=11, bs=12, bl=13,
                     sh=14, ar=15, ai=16, sg=17, gr=18, ag=19, tg=20, ti=21, vd=22, vs=23, ne=24, ge=25, ju=26)
# native Zellgroesse, empirisch aus Lauflaengen im WMS bestimmt (siehe Methodenvergleich)
RES = dict(ag=5, fr=5, nw=5, ow=5, sz=5, ur=5, zh=5, be=10, bs=10, lu=10, so=10, vd=10, zg=10)

SESSION = requests.Session()


def sld(layer):
    e = "".join(f'<ColorMapEntry color="#{i:02x}{255 - i:02x}80" quantity="{q:g}"/>' for i, q in enumerate(QS))
    return ('<StyledLayerDescriptor version="1.0.0" xmlns="http://www.opengis.net/sld"><NamedLayer>'
            f'<Name>{layer}</Name><UserStyle><FeatureTypeStyle><Rule><RasterSymbolizer>'
            f'<ColorMap type="intervals">{e}</ColorMap></RasterSymbolizer></Rule></FeatureTypeStyle>'
            '</UserStyle></NamedLayer></StyledLayerDescriptor>')


def get(params, tries=5):
    for t in range(tries):
        try:
            r = SESSION.get(WMS, params=params, timeout=300)
            if r.status_code == 200:
                return r
            err = f"HTTP {r.status_code}"
        except requests.RequestException as e:  # noqa
            err = str(e)
        time.sleep(2 ** t)
    raise RuntimeError(err)


def getmap(layer, bb, w, h):
    p = dict(SERVICE="WMS", VERSION="1.3.0", REQUEST="GetMap", LAYERS=layer, STYLES="", CRS="EPSG:2056",
             BBOX=",".join(f"{v:.3f}" for v in bb), WIDTH=w, HEIGHT=h, FORMAT="image/png", TRANSPARENT="TRUE",
             SLD_BODY=sld(layer))
    r = get(p)
    if not r.headers.get("content-type", "").startswith("image/png"):
        raise RuntimeError(r.text[:300])
    a = rasterio.open(io.BytesIO(r.content)).read()
    if a.shape[0] == 3:  # kein Alpha -> nichts sichtbar
        a = np.concatenate([a, np.full((1,) + a.shape[1:], 255, a.dtype)])
    return a


def decode(a):
    r, g, b, al = (a[i].astype(np.int16) for i in range(4))
    pure = (r + g == 255) & (b == 128) & (r < len(QS))
    ok = pure & (al >= 128)
    out = np.full(r.shape, NODATA, np.float32)
    out[ok] = CENTERS[r[ok]]
    out[np.isnan(out)] = NODATA
    stats = dict(opaque=int((al >= 128).sum()), impure=int(((al >= 128) & ~pure).sum()),
                 below0=int((ok & (r == 0)).sum()))  # below0: < -30 degC
    return out, stats


def gfi(layer, x, y, res):
    bb = (x - res * 5, y - res * 5, x + res * 5, y + res * 5)
    p = dict(SERVICE="WMS", VERSION="1.3.0", REQUEST="GetFeatureInfo", LAYERS=layer, QUERY_LAYERS=layer,
             CRS="EPSG:2056", BBOX=",".join(map(str, bb)), WIDTH=10, HEIGHT=10, I=5, J=5,
             INFO_FORMAT="text/html", FEATURE_COUNT=1)
    t = get(p).text
    v = re.findall(r"\(PET\)[^<]*:</b>\s*([-\d.]+)", t)
    xy = re.findall(r"(?:Latitude|Longtitude): </b>([\d.]+)", t)
    return (float(v[0]) if v else None), [float(q) for q in xy[:2]]


SAMPLE = 2.5     # Abtastweite in m (feiner als jede native Zellgroesse)
TILE_M = 5000    # Kachelgroesse in m (kleine Kacheln -> exaktere Abtastung durch den Server)


def aggregate(sub, f):
    """Median der f x f Unterpixel je Zielzelle; NoData, wenn weniger als die Haelfte gueltig."""
    h, w = sub.shape[0] // f, sub.shape[1] // f
    s = sub[:h * f, :w * f].reshape(h, f, w, f).transpose(0, 2, 1, 3).reshape(h, w, f * f)
    s = np.where(s == NODATA, np.nan, s)
    nvalid = np.sum(~np.isnan(s), axis=2)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        med = np.nanmedian(s, axis=2)
    med[nvalid * 2 < f * f] = np.nan
    return np.where(np.isnan(med), NODATA, med).astype(np.float32)


def run(kt, out, boundaries, workers=4, nval=60):
    layer = LAYER.format(kt)
    res = RES[kt]
    f = int(round(res / SAMPLE))
    cant = pyogrio.read_dataframe(boundaries, layer="tlm_kantonsgebiet",
                                  where=f"kantonsnummer = {KANTONSNUMMER[kt]}")
    geom = cant.geometry.union_all().buffer(1000)
    x0, y0, x1, y1 = geom.bounds
    x0 = math.floor(x0 / TILE_M) * TILE_M; y0 = math.floor(y0 / TILE_M) * TILE_M
    x1 = math.ceil(x1 / TILE_M) * TILE_M; y1 = math.ceil(y1 / TILE_M) * TILE_M
    W = int((x1 - x0) / res); H = int((y1 - y0) / res)
    tiles = [(tx, ty) for ty in np.arange(y0, y1, TILE_M) for tx in np.arange(x0, x1, TILE_M)
             if box(tx, ty, tx + TILE_M, ty + TILE_M).intersects(geom)]
    print(f"{kt}: {res} m (Abtastung {SAMPLE} m, Median {f}x{f}), raster {W}x{H}, {len(tiles)} Kacheln", flush=True)
    arr = np.full((H, W), NODATA, np.float32)
    agg = dict(opaque=0, impure=0, below0=0)
    npx = int(TILE_M / SAMPLE)

    def job(t):
        tx, ty = t
        v, st = decode(getmap(layer, (tx, ty, tx + TILE_M, ty + TILE_M), npx, npx))
        return t, aggregate(v, f), st

    done = 0
    with ThreadPoolExecutor(workers) as ex:
        for (tx, ty), v, st in ex.map(job, tiles):
            c = int(round((tx - x0) / res)); r = int(round((y1 - ty - TILE_M) / res))
            arr[r:r + v.shape[0], c:c + v.shape[1]] = v
            for k in agg: agg[k] += st[k]
            done += 1
            if done % 25 == 0:
                print(f"  {kt}: {done}/{len(tiles)}", flush=True)

    valid = arr != NODATA
    if not valid.any():
        print(f"{kt}: keine Daten"); return None
    rows = np.nonzero(valid.any(1))[0]; cols = np.nonzero(valid.any(0))[0]
    r0, r1, c0, c1 = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
    arr = arr[r0:r1, c0:c1]
    tr = from_origin(x0 + c0 * res, y1 - r0 * res, res, res)
    fn = f"{out}/pet_{kt}_{res}m.tif"
    with rasterio.open(fn, "w", driver="GTiff", width=arr.shape[1], height=arr.shape[0], count=1,
                       dtype="float32", crs="EPSG:2056", transform=tr, nodata=NODATA, tiled=True,
                       blockxsize=512, blockysize=512, compress="deflate", predictor=3, zlevel=6,
                       BIGTIFF="IF_SAFER") as dst:
        dst.write(arr, 1)
        dst.update_tags(1, UNITS="degC", PARAMETER="PET 14 Uhr (aktuelles Klima)",
                        SOURCE=WMS + " layer " + layer,
                        METHOD=f"SLD-Rekonstruktion 0.5 degC (Klassenmitte), Abtastung {SAMPLE} m, Median {f}x{f}")
        dst.build_overviews([2, 4, 8, 16, 32], rasterio.enums.Resampling.nearest)

    # Validierung 1: 2.5-m-Abtastung (Klassenmitte) vs. GetFeatureInfo-Originalwert an Zufallspunkten
    rnd = random.Random(42)
    vr, vc = np.nonzero(arr != NODATA)
    gd, ad = [], []
    for _ in range(nval):
        i = rnd.randrange(len(vr))
        x = tr.c + (vc[i] + 0.5) * res; y = tr.f - (vr[i] + 0.5) * res
        try:
            g, _ = gfi(layer, x, y, 0.5)
        except Exception:  # noqa
            continue
        if g is None:
            continue
        ad.append(float(arr[vr[i], vc[i]] - g))   # Validierung 2: aggregierte Zelle vs. Original
    d2 = np.abs(np.array(ad)) if ad else np.array([np.nan])
    v = arr[arr != NODATA]
    meta = dict(kanton=kt.upper(), layer=layer, file=fn, res=res, sample=SAMPLE, width=int(arr.shape[1]),
                height=int(arr.shape[0]), bounds=[tr.c, tr.f - arr.shape[0] * res, tr.c + arr.shape[1] * res, tr.f],
                n_valid=int(v.size), area_km2=float(v.size * res * res / 1e6),
                pet_min=float(v.min()), pet_p01=float(np.percentile(v, 1)), pet_p05=float(np.percentile(v, 5)),
                pet_median=float(np.median(v)), pet_mean=float(v.mean()), pet_p95=float(np.percentile(v, 95)),
                pet_p99=float(np.percentile(v, 99)), pet_max=float(v.max()),
                share_gt35=float((v > 35).mean()), share_gt41=float((v > 41).mean()),
                decode_stats=agg, val_n=int(len(ad)), val_mae=float(d2.mean()),
                val_share_le_0_5=float((d2 <= 0.5).mean()), val_share_le_1=float((d2 <= 1.0).mean()),
                val_abs_max=float(d2.max()))
    json.dump(meta, open(f"{out}/pet_{kt}_{res}m.json", "w"), indent=1)
    print(json.dumps(meta), flush=True)
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("kantone", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--boundaries", required=True)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    for k in a.kantone:
        run(k.lower(), a.out, a.boundaries, workers=a.workers)
