"""PET Schweiz in Python laden - automatisch von GitHub (pip install rasterio geopandas requests).

Laedt alle PET-Raster (GeoTIFF) und die GDB nach ~/PET_Schweiz. Mit GPKG = True wird zusaetzlich lokal
eine GeoPackage-Datei mit allen Werterastern + Vektorlayern geschrieben (eine Datei, wie eine GDB).
"""
import os, zipfile, requests, rasterio, pyogrio, geopandas as gpd
from rasterio.shutil import copy as rio_copy

BASIS = "https://raw.githubusercontent.com/halterniklas/Geodaten-in-Gemeinden/refs/heads/claude/sweet-turing-ohbjti/PET"
ZIEL = os.path.join(os.path.expanduser("~"), "PET_Schweiz")
GPKG = False
os.makedirs(os.path.join(ZIEL, "raster"), exist_ok=True)


def hole(rel):
    dst = os.path.join(ZIEL, *rel.split("/"))
    if not os.path.exists(dst):
        print("Lade", rel)
        with requests.get(BASIS + "/" + rel, stream=True, timeout=600) as r, open(dst + ".part", "wb") as f:
            r.raise_for_status()
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
        os.replace(dst + ".part", dst)
    return dst


dateien = requests.get(BASIS + "/raster/dateien.txt", timeout=60).text.split()
tifs = {os.path.splitext(f)[0]: hole("raster/" + f) for f in dateien}
gdb = os.path.join(ZIEL, "PET_Schweiz.gdb")
if not os.path.isdir(gdb):
    zipfile.ZipFile(hole("PET_Schweiz.gdb.zip")).extractall(ZIEL)

status = gpd.read_file(gdb, layer="PET_Kantone_Status")          # 26 Kantone, Kategorie 1-5
werte = {k: v for k, v in tifs.items() if "k001" not in k and "klassen" not in k}
print(sorted(werte))
with rasterio.open(werte["pet_zh_5m"]) as r:                      # Werte in degC, NoData 9999
    a = r.read(1, masked=True); print(r.res, float(a.mean()))

if GPKG:
    out = os.path.join(ZIEL, "PET_Schweiz.gpkg")
    for lyr in ["PET_Kantone_Status", "PET_Datenabdeckung", "PET_Datensaetze", "PET_Ueberlappung", "PET_K001_Legende"]:
        pyogrio.write_dataframe(pyogrio.read_dataframe(gdb, layer=lyr), out, layer=lyr, driver="GPKG")
    for name, tif in werte.items():
        rio_copy(tif, out, driver="GPKG", RASTER_TABLE=name.upper(), APPEND_SUBDATASET="YES", TILE_FORMAT="TIFF")
    print("GeoPackage:", out, "(Rastertabellen in Grossbuchstaben, z. B. PET_ZH_5M)")
