#!/usr/bin/env bash
# Baut PET_Schweiz.gpkg: alle PET-Raster (float32, degC, NoData 9999) + alle Vektorlayer/Tabellen der GDB
# in EINER GeoPackage-Datei (QGIS, R/terra, Python lesen sie direkt; ArcGIS ebenfalls).
# Dazu PET_Schweiz_raster.zip: alle GeoTIFFs (Werte + K001-Klassen) + GDB + QGIS-Stil.
# Benoetigt GDAL >= 3.4 (gdal_translate, gdaladdo, ogr2ogr).
# Aufruf: bash scripts/build_gpkg.sh   (im Ordner PET)
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=release; mkdir -p "$OUT"
G="$OUT/PET_Schweiz.gpkg"; rm -f "$G"

# 1) Vektorlayer und Tabellen aus der GDB
first=1
for L in PET_Kantone_Status PET_Datenabdeckung PET_Datensaetze PET_Ueberlappung PET_K001_Legende; do
  if [ $first = 1 ]; then ogr2ogr -f GPKG "$G" PET_Schweiz.gdb "$L"; first=0
  else ogr2ogr -f GPKG -update "$G" PET_Schweiz.gdb "$L"; fi
done

# 2) PET-Raster (Werte in degC) als Raster-Tabellen pet_<kt>_<res>m, Float32 mit TIFF-Kacheln
for f in raster/pet_*.tif; do
  n=$(basename "$f" .tif)
  case "$n" in pet_k001_*|*_klassen) continue;; esac
  gdal_translate -q -of GPKG "$f" "$G" -co APPEND_SUBDATASET=YES -co RASTER_TABLE="$n" -co TILE_FORMAT=TIFF \
    -co RASTER_DESCRIPTION="PET 14 Uhr in degC ($n), NoData 9999"
  gdaladdo -q -oo TABLE="$n" "$G" 2 4 8 16 32
done
# BL-Originalklassen (1..14) als eigener Layer
gdal_translate -q -of GPKG raster/pet_bl_10m_klassen.tif "$G" -co APPEND_SUBDATASET=YES -co RASTER_TABLE=pet_bl_10m_klassen \
  -co TILE_FORMAT=PNG -ot Byte -co RASTER_DESCRIPTION="BL PET-Klassen 1-14 (siehe README)"

# 3) ZIP mit allen GeoTIFFs (unkomprimiert gespeichert: TIFFs sind schon komprimiert;
#    so kann GDAL/QGIS auch direkt per /vsizip//vsicurl/ daraus lesen)
Z="$OUT/PET_Schweiz_raster.zip"; rm -f "$Z"
python3 - "$Z" <<'EOF'
import os, sys, zipfile
z = zipfile.ZipFile(sys.argv[1], "w", zipfile.ZIP_STORED, allowZip64=True)
for d in ["raster", "PET_Schweiz.gdb"]:
    for f in sorted(os.listdir(d)):
        z.write(os.path.join(d, f), os.path.join("PET", d, f))
for f in ["README.md", "uebersicht_pet_kantone.png", "qgis/pet_k001.qml", "daten/uebersicht_kantone_kategorien.csv"]:
    if os.path.exists(f):
        z.write(f, os.path.join("PET", f))
z.close()
EOF
ls -la "$OUT"
