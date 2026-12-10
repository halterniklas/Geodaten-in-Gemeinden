"""
PET Schweiz in QGIS laden – automatisch von GitHub.

Verwendung: QGIS > Erweiterungen > Python-Konsole > Editor anzeigen > diese Datei oeffnen > Ausfuehren (gruenes Dreieck).

Das Skript laedt beim ersten Mal PET_Schweiz.gpkg (alle PET-Raster + Vektorlayer, ca. 0.6 GB) aus dem
GitHub-Release in den Ordner ZIEL herunter und fuegt alle Layer in einer Gruppe "PET Schweiz" ins Projekt ein.
Die Raster werden mit den K001-Klassenfarben (KGK-Darstellungsmodell) eingefaerbt.
Bei weiteren Aufrufen wird die lokale Datei verwendet (UPDATE = True erzwingt neuen Download).
"""
import os, sqlite3, urllib.request
from qgis.core import QgsProject, QgsRasterLayer, QgsVectorLayer
from qgis.PyQt.QtWidgets import QApplication

RELEASE = "https://github.com/halterniklas/Geodaten-in-Gemeinden/releases/download/pet-2026-12-10"
ZIEL = os.path.join(os.path.expanduser("~"), "PET_Schweiz")
UPDATE = False

os.makedirs(ZIEL, exist_ok=True)
gpkg = os.path.join(ZIEL, "PET_Schweiz.gpkg")
qml = os.path.join(ZIEL, "pet_k001.qml")


def hole(url, dst):
    print("Lade", url)
    def fortschritt(n, bs, total):
        if total > 0 and n % 200 == 0:
            print(f"  {min(100, n * bs * 100 // total)} %"); QApplication.processEvents()
    tmp = dst + ".part"
    urllib.request.urlretrieve(url, tmp, fortschritt)
    os.replace(tmp, dst)


if UPDATE or not os.path.exists(gpkg):
    hole(RELEASE + "/PET_Schweiz.gpkg", gpkg)
if UPDATE or not os.path.exists(qml):
    hole(RELEASE + "/pet_k001.qml", qml)

con = sqlite3.connect(gpkg)
inhalt = con.execute("select table_name, data_type from gpkg_contents order by data_type desc, table_name").fetchall()
con.close()

projekt = QgsProject.instance()
gruppe = projekt.layerTreeRoot().insertGroup(0, "PET Schweiz")
g_vek, g_ras = gruppe.addGroup("Status und Tabellen"), gruppe.addGroup("PET-Raster (degC, 14 Uhr)")
for name, typ in inhalt:
    if typ == "2d-gridded-coverage" or typ == "tiles":
        lyr = QgsRasterLayer(f"GPKG:{gpkg}:{name}", name, "gdal")
        if lyr.isValid() and not name.endswith("_klassen"):
            lyr.loadNamedStyle(qml)
        tgt = g_ras
    else:
        lyr = QgsVectorLayer(f"{gpkg}|layername={name}", name, "ogr")
        tgt = g_vek
    if lyr.isValid():
        projekt.addMapLayer(lyr, False)
        tgt.addLayer(lyr)
    else:
        print("Konnte nicht laden:", name)
print("Fertig:", len(inhalt), "Layer aus", gpkg)
