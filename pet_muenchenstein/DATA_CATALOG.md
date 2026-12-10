# Data catalog – PET model Münchenstein (BL, BFS 2769)

**Model area:** Münchenstein, 7.2 km², plus a 300 m buffer.
- Model grid: E 2 611 225 – 2 616 025, N 1 260 600 – 1 265 900 (LV95).
- Grid: 2.5 m base, nested in the canton's native 10 m grid (pixel edges at E = 5 mod 10, N = 0 mod 10).

All model inputs are federal or European open data, the same products as for Zurich. Only the reference map comes from the canton.

## Model inputs

| Input | Product, source | Version / date | Access | Use in the model |
|---|---|---|---|---|
| Surface model, 0.5 m | swisstopo swissSURFACE3D Raster | flight 2023 (22 tiles) | data.geo.admin.ch STAC `ch.swisstopo.swisssurface3d-raster` | buildings, tree heights, shade, sky view factor |
| Terrain model, 0.5 m | swisstopo swissALTI3D | 2025 (22 tiles) | STAC `ch.swisstopo.swissalti3d` | ground height, nDSM, height correction of air temperature |
| Buildings, water, rail tracks | swisstopo swissTLM3D (TLM_GEBAEUDE_FOOTPRINT, TLM_BODENBEDECKUNG types 5/10, TLM_EISENBAHN at ground level) | 2026 | national file geodatabase | buildings (no PET inside), water surfaces, track ballast class |
| Trees, bushes, forest with crown heights | BAFU/WSL Habitat Map of Switzerland v1.2: forest (TypoCH 6), single trees (STR6000), bushes/hedges (5.3) | 2025-12 / 2026-06, file `lebensraumkarte-schweiz_bl_2056.gdb.zip` | STAC `ch.bafu.lebensraumkarte-schweiz`, item `…_bl` | tree and bush cover, crown heights, evaporative cooling, subgrid crown mixing |
| Vegetation height, lidar | WSL/LFI vegetation height model | flight year 2023 (the per-year files cover different regions; the script takes the newest year per pixel) | STAC `ch.bafu.landesforstinventar-vegetationshoehenmodell_lidar` | statistical features (vhm) |
| Vegetation index | Copernicus Sentinel-2 L2A, median NDVI of 5 cloud-free scenes, Jun–Aug 2025 (10 m) | 2025-06-09 … 2025-08-11 | Microsoft Planetary Computer | lawn vs. sealed |
| Surface temperature | Landsat 8/9 C2 L2 ST, JJA mean 2022–2026, 30 m | national mosaic from the UHI project | Planetary Computer | air-temperature warming over hot sealed surfaces (relative to the station) |
| Weather | MeteoSwiss SMN **Basel-Binningen (BAS)**, 10-min data 2020–2026; 316 m a.s.l., 2–5 km from Münchenstein | 2020-06 … 2026-08 | data.geo.admin.ch `ch.meteoschweiz.ogd-smn/bas` | scenario (below) |
| Municipality boundary | swissBOUNDARIES3D (BFS 2769) | 1.5 | national geopackage | study area |

**Weather scenario:** median at 14:00 CEST over all **204 clear, calm summer days** at Basel-Binningen, 2020–2026. The selection rule is the same as for Zurich: Tmax ≥ 25 °C, ≥ 95 % sunshine 06–14 UTC, mean wind ≤ 3 m/s.

| Quantity | Value |
|---|---|
| Air temperature | 28.5 °C |
| Vapour pressure (RH) | 14.6 hPa (38 %) |
| Wind at 10 m | 1.7 m/s, from N |
| Global radiation | 880 W/m² (direct 830, measured diffuse 137) |
| Incoming longwave | 370 W/m² |
| Median day | 15 July |
| Sun | 63.4° elevation, 193° azimuth |

## Reference (evaluation only, never a model input)

| | |
|---|---|
| Product | Kanton Basel-Landschaft, Lufthygieneamt beider Basel, **Klimaanalysekarten 2020 – Humanbioklimatische Situation (PET-Index), Tag (14 Uhr)**, status quo |
| Model | GEO-NET, FITNAH-3D, 10 m, 2 m above ground; autochthonous (clear, calm) summer day |
| Access | WMS `geowms.bl.ch`, layer `klima_analysekarten_2020_humanbioklimatische_situation_pet_index_tag_raster` |
| Raw data? | None. The canton offers no WCS or download. The harmonised geodienste.ch data set "Kantonale Klimakarte – PET" for BL is announced for 1 July 2027. The baselland.ch pages block automated access, so the project report could not be read. |
| Legend | 14 classes, from GeoView BL (`Klima_Ist_PET.jpg`): > 14–20, 20–22, 22–23, 23–24, 24–25, 25–27, 27–33, 33–35, 35–37, 37–38, 38–39, 39–40, 40–41, 41–44 °C. Heat-stress groups: none ≤ 23, slight 23–27, moderate 27–35, strong 35–41, extreme > 41. |

**Decoding** (`fetch_pet_bl.py`):
- The WMS draws the legend colours at 70 % opacity over white.
- The map was requested at the exact native 10 m grid. The grid alignment was found by maximising the share of pure legend colours: 90 % at the right offset vs. 16–41 % at the wrong ones.
- Every coloured pixel was matched to exactly one legend colour: 196 475 cells, 0 unmatched.
- Buildings (dark grey, 19 051 cells) and areas outside the canton (white, 38 874 cells; Basel-Stadt and Solothurn) are left empty.
- The 25–27 °C swatch in the JPEG legend is distorted by compression. Its colour was taken from the map (`#74ffe7`); it is the only colour between the 24–25 and 27–33 classes on the ramp.
- **Consequence:** the reference is a class map. The 27–33 class is 6 K wide and 14–20 and 41–44 are 3–6 K wide; most others are 1–2 K. Continuous metrics use class midpoints, and the report gives the error floor this causes.

## Differences to Zurich

| | Zurich | Münchenstein |
|---|---|---|
| Reference | FITNAH-3D 2024, **continuous** PET at 5 m (WCS) | FITNAH-3D 2020, **14 classes** at 10 m (WMS colours) |
| Weather station | Zurich-Fluntern, inside the model area | Basel-Binningen, 2–5 km outside (its surface temperature is read from the national Landsat mosaic) |
| Lidar year | 2024/25 | 2023 |
| Comparison scales | 5, 10, 100 m | 10 m (native) and 100 m |

## Files (in `/home/user/data/mst`, not in the repository)

- `dsm/`, `dtm/`, `rgb/`: swisstopo tiles
- `src/`: habitat map BL, Basel-Binningen station data
- `ndvi_s2_2025.tif`
- `ref/`: decoded canton map — `pet_bl_class_10m.tif`, `pet_bl_lo_10m.tif`, `pet_bl_hi_10m.tif`, `pet_bl_mid_10m.tif`, `decode_stats.json`
- `base.npz`, `base_lrk.npz`: 2.5 m stack
- `feat/`: physics outputs
- `ens/`: ensemble and point sample
- `grid/`: parameter grid
