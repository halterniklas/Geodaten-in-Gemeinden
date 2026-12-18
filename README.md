# PET-Landeskarte Schweiz – Ergebnisse Landeslauf 2026-12

Nur Ergebnisse, kein Code (Code: Zweig `claude/pet-landeslauf-auto`). Bericht: `REPORT_landeslauf.md`,
Kennzahlen je Kanton: `STATUS_landeslauf.md`.

## Herunterladen
Auf GitHub diesen Zweig wählen → «Code» → «Download ZIP» → entpacken (z. B. in den OneDrive-Ordner).

## Inhalt von `karten/` (je Kanton, Kürzel `<kt>`, LV95 / EPSG:2056)
- `pet_14h_<kt>_10m.tif` bzw. `pet_14h_<kt>_10m_partIJ.tif` (grosse Kantone in Teilen; Bern Teil 00 nochmals in
  `_part00_IJ`): PET 14 Uhr, °C × 10, int16
- `heatclass_<kt>_10m.tif`: Hitzeklassen 1 < 23, 2 23–29, 3 29–35, 4 35–41, 5 ≥ 41 °C
- `quality_<kt>_10m.tif`: Band 1 Flags, Band 2 erwarteter Fehler (K × 10)
- `pet_14h_<kt>_100m.tif`: 100-m-Übersicht; `*_5m.tif` nur für ZG, LU, ZH, NE, BL, OW
- `summary_<kt>.json`: Kennzahlen

## Zu je einer Schweizer Karte zusammenfügen (R)
```r
install.packages("terra")
source("merge_landeslauf.R")
merge_landeslauf("C:/.../karten")   # schreibt karten/schweiz/pet_14h_schweiz_10m.tif usw.
```
