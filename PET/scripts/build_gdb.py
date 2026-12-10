"""Baut PET_Schweiz.gdb (Esri File Geodatabase) und die zugehoerigen Raster.

Inhalt der GDB (via GDAL/OpenFileGDB, Vektor + Tabellen):
  PET_Kantone_Status     Kantonsflaechen (swissBOUNDARIES3D) mit Verfuegbarkeit und Methodenangaben
  PET_Datenabdeckung     Abdeckung (gueltige Zellen, 50-m-Raster) je PET-Datensatz in der GDB
  PET_Datensaetze        Tabelle: Rasterdatei, Quelle, Aufloesung, Statistik, Validierung
  PET_Ueberlappung       Tabelle: Werteabweichungen zwischen Nachbarkantonen in Ueberlappungszonen
  PET_K001_Legende       Tabelle: K001-Klassen und RGB
Raster (GeoTIFF, LV95): GDAL kann keine Raster in eine File-GDB schreiben. Die Raster liegen
daher als GeoTIFF unter PET/raster/ und werden mit arcpy_raster_in_gdb.py (ArcGIS Pro) in die
GDB importiert (Raster-Datasets je Kanton).

Aufruf: python build_gdb.py <pet_ordner> <swissboundaries.gpkg>
"""
import csv, glob, json, os, shutil, sys

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import rasterio
from rasterio.features import shapes
from shapely.geometry import shape
from shapely.ops import unary_union

sys.path.insert(0, os.path.dirname(__file__))
from pet_metadaten import KANTONE, K001  # noqa

base, sb3d = sys.argv[1:3]
gdb = os.path.join(base, "PET_Schweiz.gdb")
rdir = os.path.join(base, "raster")
os.makedirs(rdir, exist_ok=True)
if os.path.exists(gdb):
    shutil.rmtree(gdb)

# ------------------------------------------------------------------ Raster (GeoTIFF + K001-Klassen)
datasets = []
src_files = sorted(glob.glob(os.path.join(base, "daten/raster_kantone/pet_*.tif")))
src_files += [os.path.join(base, "daten/raster_roh/pet_roh_sh_10m.tif")]
uppers = np.array([u for _, u, _ in K001[:-1]], dtype=np.float32)
for f in src_files:
    name = os.path.basename(f).replace("pet_roh_", "pet_")
    kt = name.split("_")[1].upper()
    jf = f.replace(".tif", ".json")
    meta = json.load(open(jf)) if os.path.exists(jf) else {}
    with rasterio.open(f) as r:
        a = r.read(1); prof = r.profile.copy(); tags = r.tags(1)
        valid = a != r.nodata
        out_f = os.path.join(rdir, name)
        prof.update(tiled=True, blockxsize=512, blockysize=512, compress="deflate", predictor=1, zlevel=9, BIGTIFF="IF_SAFER")
        with rasterio.open(out_f, "w", **prof) as o:
            o.write(a, 1); o.update_tags(1, **tags)
            o.build_overviews([2, 4, 8, 16, 32], rasterio.enums.Resampling.nearest)
        # K001-Klassenraster (uint8, 1..16, 0 = NoData) mit Farbtabelle
        cls = np.where(valid, np.digitize(a, uppers, right=True) + 1, 0).astype(np.uint8)
        p2 = r.profile.copy()
        p2.update(dtype="uint8", nodata=0, tiled=True, blockxsize=512, blockysize=512, compress="deflate", predictor=1)
        k_f = os.path.join(rdir, name.replace("pet_", "pet_k001_"))
        with rasterio.open(k_f, "w", **p2) as o:
            o.write(cls, 1)
            o.write_colormap(1, {i + 1: K001[i][2] + (255,) for i in range(len(K001))} | {0: (0, 0, 0, 0)})
            o.build_overviews([2, 4, 8, 16, 32], rasterio.enums.Resampling.mode)
        # Abdeckung (50 m)
        f50 = int(round(50 / r.res[0]))
        h, w = (a.shape[0] // f50) * f50, (a.shape[1] // f50) * f50
        v50 = valid[:h, :w].reshape(h // f50, f50, w // f50, f50).any(axis=(1, 3)).astype(np.uint8)
        tr50 = r.transform * rasterio.Affine.scale(f50)
        geom = unary_union([shape(g) for g, v in shapes(v50, mask=v50 == 1, transform=tr50)])
        v = a[valid]
        src = tags.get("SOURCE", "")
        datasets.append(dict(
            kanton=kt, raster_datei=f"raster/{name}", k001_datei=f"raster/{os.path.basename(k_f)}",
            kantone_abgedeckt=tags.get("KANTONE", kt),
            quelle=("geodienste.ch WMS K001, SLD-Rekonstruktion (0.5 degC-Klassenmitte)" if "geodienste" in src
                    else src if ("SLD" in src or "Klassenbild" in src) else "kantonale Rohdaten: " + src),
            aufloesung_m=float(r.res[0]), zellen=int(v.size), flaeche_km2=round(v.size * r.res[0] ** 2 / 1e6, 2),
            pet_min=round(float(v.min()), 2), pet_median=round(float(np.median(v)), 2), pet_mittel=round(float(v.mean()), 2),
            pet_p95=round(float(np.percentile(v, 95)), 2), pet_max=round(float(v.max()), 2),
            anteil_gt35=round(float((v > 35).mean()), 4), anteil_gt41=round(float((v > 41).mean()), 4),
            val_mae_vs_gfi=meta.get("val_mae"), val_anteil_le_0_5=meta.get("val_share_le_0_5"),
            geometry=geom))
        print(name, datasets[-1]["flaeche_km2"], flush=True)

# Original-Klassenraster (BL: nur Klassen verfuegbar) unveraendert mitliefern
for f in glob.glob(os.path.join(base, "daten/raster_klassen/*_klassen.tif")):
    shutil.copy(f, os.path.join(rdir, os.path.basename(f)))

# Validierung gegen Rohdaten
val = {}
for jf in glob.glob(os.path.join(base, "daten/validierung/*_rohdaten_vs_wms.json")):
    kt = os.path.basename(jf)[:2].upper(); val[kt] = json.load(open(jf))
for d in datasets:
    v = val.get(d["kanton"]) if "geodienste" in d["quelle"] else None
    d["val_roh_bias"] = round(v["bias"], 3) if v else None
    d["val_roh_mae"] = round(v["mae"], 3) if v else None
    d["val_roh_r"] = round(v["r"], 4) if v else None

# ------------------------------------------------------------------ GDB schreiben
_w = pyogrio.write_dataframe


def write(df, *a, **k):
    df = df.copy()
    for c in df.columns:
        if str(df[c].dtype) in ("int64", "Int64"):
            df[c] = df[c].astype("int32")
    return _w(df, *a, **k)


pyogrio.write_dataframe = write
kt_gdf = pyogrio.read_dataframe(sb3d, layer="tlm_kantonsgebiet", columns=["kantonsnummer", "name"])
kt_gdf = kt_gdf.dissolve("kantonsnummer", as_index=False)
kt_gdf["geometry"] = kt_gdf.geometry.force_2d()
attr = pd.DataFrame(KANTONE)
in_gdb = {d["kanton"] for d in datasets}
for d in datasets:  # ein Datensatz kann mehrere Kantone abdecken (z.B. SG: SG, AR, AI, GL)
    in_gdb |= {t.strip()[:2] for t in d["kantone_abgedeckt"].split(",")}
attr["in_gdb"] = attr["kt"].map(lambda k: "ja" if k in in_gdb else "nein")
attr["in_ch_layer"] = "nein"
attr["kategorie_nr"] = attr["kategorie"].str[0].astype("int32")
attr["grund_nicht_ch"] = np.where(
    attr["in_gdb"] == "ja",
    "Methode nicht nachweislich identisch mit anderen Kantonen (Modell/Hoehe/Aufloesung/Referenz/Starttemperatur); "
    "Grenzvergleich zeigt Niveauspruenge. Siehe PET/README.md",
    "keine Rasterdaten in der GDB")
attr["aufloesung_m"] = attr["aufloesung_m"].astype("float")
st = kt_gdf.merge(attr, left_on="kantonsnummer", right_on="nr", how="left").drop(columns=["nr"])
st = gpd.GeoDataFrame(st, geometry="geometry", crs="EPSG:2056")
st["geometry"] = st.geometry.apply(lambda g: g if g.geom_type == "MultiPolygon" else gpd.GeoSeries([g]).union_all())
pyogrio.write_dataframe(st, gdb, layer="PET_Kantone_Status", driver="OpenFileGDB", promote_to_multi=True,
                        layer_options={"TARGET_ARCGIS_VERSION": "ARCGIS_PRO_3_2_OR_LATER"})

ds = gpd.GeoDataFrame(datasets, geometry="geometry", crs="EPSG:2056")
pyogrio.write_dataframe(ds, gdb, layer="PET_Datenabdeckung", driver="OpenFileGDB", promote_to_multi=True)
pyogrio.write_dataframe(pd.DataFrame(ds.drop(columns="geometry")), gdb, layer="PET_Datensaetze", driver="OpenFileGDB")

ovl = os.path.join(base, "daten/validierung/ueberlappung_wms.csv")
if os.path.exists(ovl):
    pyogrio.write_dataframe(pd.read_csv(ovl), gdb, layer="PET_Ueberlappung", driver="OpenFileGDB")
leg = pd.DataFrame([dict(klasse=i + 1, bezeichnung=k[0] + " degC", obergrenze=(k[1] if k[1] < 999 else None),
                         r=k[2][0], g=k[2][1], b=k[2][2]) for i, k in enumerate(K001)])
pyogrio.write_dataframe(leg, gdb, layer="PET_K001_Legende", driver="OpenFileGDB")
print("GDB:", gdb, pyogrio.list_layers(gdb))

# GDB zusaetzlich als einzelne ZIP-Datei (einzeln von GitHub herunterladbar)
import zipfile
with zipfile.ZipFile(gdb + ".zip", "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted(os.listdir(gdb)):
        z.write(os.path.join(gdb, f), os.path.join(os.path.basename(gdb), f))
print("ZIP:", gdb + ".zip")
