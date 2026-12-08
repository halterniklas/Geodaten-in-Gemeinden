#!/usr/bin/env bash
# Full PET pipeline for one Swiss municipality (example: Zurich, BFS 261). Run from a data directory.
set -euo pipefail
M=$(dirname "$0"); BND=boundary/swissBOUNDARIES3D_1_5_LV95_LN02.gpkg
TLM=src/tlm/swissTLM3D_2026_LV95_LN02.gdb
# 1 geodata tiles (DSM, DTM, orthophoto) for municipality + 300 m buffer
python3 $M/download_inputs.py 261 $BND . 300
# 2 swissTLM3D (2.9 GB, whole of Switzerland, reusable) and MeteoSwiss station data (Zurich/Fluntern)
curl -o src/tlm.gdb.zip https://data.geo.admin.ch/ch.swisstopo.swisstlm3d/swisstlm3d_2026-02/swisstlm3d_2026-02_2056_5728.gdb.zip && unzip -q src/tlm.gdb.zip -d src/tlm
for f in ogd-smn_sma_t_historical_2020-2029.csv ogd-smn_sma_t_recent.csv; do curl -o src/$f https://data.geo.admin.ch/ch.meteoschweiz.ogd-smn/sma/$f; done
# 3 Sentinel-2 summer NDVI
python3 $M/sentinel2_ndvi.py 2675500 1240800 2690500 1255100 2025-06-15/2025-08-31 ndvi_s2_2025.tif 5 5
# 4 PET v1 (physics only)
python3 $M/pet_model.py --data . --boundary $BND --tlm $TLM --ndvi ndvi_s2_2025.tif \
  --station-csv src/ogd-smn_sma_t_historical_2020-2029.csv src/ogd-smn_sma_t_recent.csv --out run1
# 5 optional: Ta land-cover correction calibrated on a reference Ta map (west half), then PET v2
python3 $M/calibrate_ta.py run1 ../output/airtemp_14h_zuerich_5m.tif $BND 261 2683000 50 ta_calib.json
python3 $M/pet_model.py --data . --boundary $BND --tlm $TLM --ndvi ndvi_s2_2025.tif --ta-calib ta_calib.json \
  --station-csv src/ogd-smn_sma_t_historical_2020-2029.csv src/ogd-smn_sma_t_recent.csv --out run2
# 6 comparison with canton FITNAH-3D PET
for r in 1 2; do python3 $M/compare.py run$r ../output/pet_14h_zuerich_5m.tif ../output/airtemp_14h_zuerich_5m.tif $BND cmp$r; done
