"""In ArcGIS Pro (Python-Fenster oder propy) ausfuehren.

Importiert die PET-GeoTIFFs aus PET/raster/ als Raster-Datasets in PET_Schweiz.gdb.
(GDAL/Open-Source kann keine Raster in eine File-GDB schreiben; deshalb dieser Schritt.)

  PET_<KT>_<res>m        PET 14 Uhr in degC (float32, NoData 9999)
  PET_K001_<KT>_<res>m   K001-Klassen 1..16 mit Farbtabelle (Darstellung wie geodienste.ch)

Es wird bewusst KEIN schweizweites Mosaik erzeugt: die kantonalen Modelle sind methodisch nicht
identisch (siehe PET/README.md).
"""
import glob
import os

import arcpy

here = os.path.dirname(os.path.abspath(__file__))
base = os.path.dirname(here)
gdb = os.path.join(base, "PET_Schweiz.gdb")
arcpy.env.overwriteOutput = True
arcpy.env.outputCoordinateSystem = arcpy.SpatialReference(2056)

for tif in sorted(glob.glob(os.path.join(base, "raster", "pet_*.tif"))):
    stem = os.path.splitext(os.path.basename(tif))[0]           # pet_zh_5m / pet_k001_zh_5m
    parts = stem.split("_")
    name = "PET_K001_" + "_".join(p.upper() if len(p) == 2 else p for p in parts[2:]) if parts[1] == "k001" \
        else "PET_" + "_".join(p.upper() if len(p) == 2 else p for p in parts[1:])
    out = os.path.join(gdb, name)
    print("Kopiere", tif, "->", out)
    if parts[1] == "k001" or stem.endswith("_klassen"):  # Klassenraster (K001 bzw. Original-BL-Klassen)
        arcpy.management.CopyRaster(tif, out, nodata_value="0", pixel_type="8_BIT_UNSIGNED", colormap_to_RGB="NONE")
    else:
        arcpy.management.CopyRaster(tif, out, nodata_value="9999", pixel_type="32_BIT_FLOAT")
    arcpy.management.CalculateStatistics(out)
    arcpy.management.BuildPyramids(out)
print("fertig")
