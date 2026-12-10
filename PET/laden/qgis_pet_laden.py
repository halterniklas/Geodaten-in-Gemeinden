"""
PET Schweiz in QGIS laden - automatisch von GitHub.

Verwendung: QGIS > Erweiterungen > Python-Konsole > "Editor anzeigen" > diese Datei oeffnen > Ausfuehren (gruenes Dreieck).

Beim ersten Lauf werden alle PET-Raster (GeoTIFF, ca. 0.5 GB) und die GDB (Status, Abdeckung, Tabellen)
direkt aus dem GitHub-Repository nach ZIEL heruntergeladen; danach wird nur noch lokal geladen.
Alle Layer kommen in die Gruppe "PET Schweiz", die Werteraster mit den K001-Klassenfarben.
UPDATE = True erzwingt einen neuen Download. NUR_WERTE = False laedt zusaetzlich die K001-Klassenraster.
"""
import os, zipfile, urllib.request
from qgis.core import QgsProject, QgsRasterLayer, QgsVectorLayer
from qgis.PyQt.QtWidgets import QApplication

BASIS = "https://raw.githubusercontent.com/halterniklas/Geodaten-in-Gemeinden/refs/heads/claude/sweet-turing-ohbjti/PET"
ZIEL = os.path.join(os.path.expanduser("~"), "PET_Schweiz")
UPDATE = False
NUR_WERTE = True

os.makedirs(os.path.join(ZIEL, "raster"), exist_ok=True)


def hole(rel, dst=None):
    dst = dst or os.path.join(ZIEL, rel.replace("/", os.sep))
    if UPDATE or not os.path.exists(dst):
        print("Lade", rel); QApplication.processEvents()
        urllib.request.urlretrieve(BASIS + "/" + rel, dst + ".part")
        os.replace(dst + ".part", dst)
    return dst


liste = urllib.request.urlopen(BASIS + "/raster/dateien.txt").read().decode().split()
tifs = [hole("raster/" + f) for f in liste]
qml = hole("qgis/pet_k001.qml", os.path.join(ZIEL, "pet_k001.qml"))
gdbzip = hole("PET_Schweiz.gdb.zip")
gdb = os.path.join(ZIEL, "PET_Schweiz.gdb")
if UPDATE or not os.path.isdir(gdb):
    zipfile.ZipFile(gdbzip).extractall(ZIEL)

projekt = QgsProject.instance()
gruppe = projekt.layerTreeRoot().insertGroup(0, "PET Schweiz")
g_vek = gruppe.addGroup("Status und Tabellen")
g_ras = gruppe.addGroup("PET-Raster (degC, 14 Uhr)")
g_kla = None if NUR_WERTE else gruppe.addGroup("K001-Klassen")

for name in ["PET_Kantone_Status", "PET_Datenabdeckung", "PET_Datensaetze", "PET_Ueberlappung", "PET_K001_Legende"]:
    lyr = QgsVectorLayer(f"{gdb}|layername={name}", name, "ogr")
    if lyr.isValid():
        projekt.addMapLayer(lyr, False); g_vek.addLayer(lyr)

for tif in tifs:
    name = os.path.splitext(os.path.basename(tif))[0]
    klasse = name.startswith("pet_k001_") or name.endswith("_klassen")
    if klasse and NUR_WERTE and not name.endswith("_klassen"):
        continue
    lyr = QgsRasterLayer(tif, name, "gdal")
    if not lyr.isValid():
        print("Konnte nicht laden:", name); continue
    if not klasse:
        lyr.loadNamedStyle(qml)
    projekt.addMapLayer(lyr, False)
    (g_kla if (klasse and g_kla) else g_ras).addLayer(lyr)
print("Fertig. Daten in", ZIEL)
