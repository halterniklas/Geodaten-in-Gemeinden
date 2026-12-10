"""PET Schweiz in Python laden – automatisch von GitHub (pip install rasterio geopandas requests)."""
import os, sqlite3, requests, rasterio, geopandas as gpd

RELEASE = "https://github.com/halterniklas/Geodaten-in-Gemeinden/releases/download/pet-2026-12-10"
ziel = os.path.join(os.path.expanduser("~"), "PET_Schweiz"); os.makedirs(ziel, exist_ok=True)
gpkg = os.path.join(ziel, "PET_Schweiz.gpkg")
if not os.path.exists(gpkg):
    with requests.get(RELEASE + "/PET_Schweiz.gpkg", stream=True, timeout=600) as r, open(gpkg + ".part", "wb") as f:
        r.raise_for_status()
        for chunk in r.iter_content(1 << 20):
            f.write(chunk)
    os.replace(gpkg + ".part", gpkg)

status = gpd.read_file(gpkg, layer="PET_Kantone_Status")          # 26 Kantone, Kategorie 1-5
con = sqlite3.connect(gpkg)
raster = [t for (t,) in con.execute("select table_name from gpkg_contents where data_type in ('2d-gridded-coverage','tiles')")]
print(raster)
with rasterio.open(f"GPKG:{gpkg}:pet_zh_5m") as r:                 # Beispiel: Werte in degC, NoData 9999
    a = r.read(1, masked=True); print(r.res, a.mean())
