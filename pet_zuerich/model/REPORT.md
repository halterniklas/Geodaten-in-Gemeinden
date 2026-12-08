# Own PET model for Zurich vs. cantonal FITNAH-3D map – method test

**Question:** Can a PET map built only from national open data reproduce the cantonal climate-model
PET map (Kanton ZH, FITNAH-3D, 5 m) well enough to transfer the method to other Swiss cities?

**Short answer:**
- The method reproduces the **level** (bias ≈ 0 K) and the **spatial pattern at block and quarter scale** well
  (r = 0.89 at 100 m, 0.91 at 250 m).
- At the **single 5 m pixel** it agrees only moderately: r = 0.71, RMSE 4.8 K, 56 % in the same VDI heat-stress class, 90 % within ±1 class.
- It is good enough for screening and for prioritising areas within a city and between cities.
  It is not good enough for pixel-exact statements, such as a single square or a single row of trees.
- The largest remaining gap is that FITNAH models a full **air-temperature and wind field**, and my model does not.

![comparison](comparison/v1/compare_maps.png)

## 1 Data (all primary sources, all of Switzerland)

| Input | Source | Use |
|---|---|---|
| Surface model DSM 0.5 m (2024/25) | swisstopo swissSURFACE3D Raster | building and tree heights, shading, sky view |
| Terrain model DTM 0.5 m (2026) | swisstopo swissALTI3D | ground height, nDSM, lapse rate |
| Building footprints | swisstopo swissTLM3D 2026 (TLM_GEBAEUDE_FOOTPRINT) | buildings (no PET inside) |
| Water bodies | swissTLM3D TLM_BODENBEDECKUNG (types 5, 10) | water surfaces |
| Vegetation | Copernicus Sentinel-2 L2A, median NDVI of 5 cloud-free scenes, Jun–Aug 2025 (10 m) | trees vs. structures, lawn vs. sealed |
| Weather | MeteoSwiss SMN Zurich/Fluntern, 10-min data 2020–2026 | Ta, vapour pressure, wind, global radiation, incoming longwave, pressure |
| Boundary | swissBOUNDARIES3D (BFS 261) | study area |

SWISSIMAGE (RGB) was tested for vegetation but discarded. The 2025 flight over Zurich shows almost no green (probably flown before leaf-out),
and the RGB image has no near-infrared band.

**Weather scenario** (to match the canton's "autochthonous summer day"): the median at 14:00 CEST over all
**173 clear, calm summer days** 2020–2026 at Fluntern (Tmax ≥ 25 °C, ≥ 95 % sunshine 08–16 h, mean wind ≤ 3 m/s):
Ta 27.3 °C, vapour pressure 15.2 hPa (RH 43 %), wind 2.0 m/s at 10 m, global radiation 894 W/m²,
measured incoming longwave 370 W/m², median day 19 July. The sun is at 62.8° elevation and 194° azimuth.
Direct and diffuse radiation are split with Erbs et al. (1982): 830 W/m² direct normal, 156 W/m² diffuse.

## 2 Model (`pet_model.py`, 2.5 m grid nested in the canton's 5 m grid)

1. **Land cover:** building (TLM footprint), tree (nDSM ≥ 2 m, NDVI ≥ 0.30), lawn (NDVI ≥ 0.45), water (TLM), otherwise sealed or open.
   Elevated objects that are not green (bridges, canopies) count as opaque obstacles.
2. **Sky view factor:** 32 azimuths, 200 m search radius. Buildings and terrain are opaque; tree crowns let 3 % through.
3. **Shading:** rays towards the sun at ground level (ground temperature) and at 1.1 m (person).
4. **Mean radiant temperature Tmrt:** SOLWEIG-type scheme (Lindberg et al. 2008/2016) with short- and longwave fluxes from
   6 directions. Ground temperature follows the SOLWEIG land-cover scheme (sunlit sealed ground about +20 K above air, lawn about +10 K, shade = air temperature).
   Walls are half sunlit. Sky longwave is the station measurement.
5. **Air temperature:** station value + lapse rate −0.65 K/100 m (v1). v2 adds a land-cover correction, see below.
6. **Wind at 1.1 m:** log profile from the 10 m station wind, damped by sky view and obstacle height within 100 m, minimum 0.5 m/s.
7. **PET:** MEMI model (Höppe 1999, corrected by Walther & Goestchel 2018, `pythermalcomfort`) for the VDI 3787 standard person
   (35 years, 1.75 m, 75 kg, 0.9 clo, 80 W). Reference check: indoors with Ta = Tmrt, PET = Ta ± 0.01 K.

Runtime for the whole city (5618 × 5330 cells): about 7 minutes on 4 CPU cores. Downloads: about 5 GB (of which 2.9 GB is swissTLM3D for all of Switzerland, reusable).

## 3 Comparison with the canton (`compare.py`)

My 2.5 m values are averaged exactly onto the canton's 5 m cells. The comparison covers outdoor pixels inside the city where both maps have a value
(3.17 million cells). The canton's values are whole °C.

### v1 – physics only, no calibration (recommended)

| Scale | r | RMSE [K] | Bias [K] |
|---|---|---|---|
| 5 m pixel | 0.71 | 4.8 | +0.2 |
| 25 m | 0.83 | 3.4 | +0.1 |
| 50 m | 0.86 | 3.1 | 0.0 |
| 100 m | 0.89 | 2.8 | 0.0 |
| 250 m | 0.91 | 2.4 | 0.0 |

| Land cover (5 m) | own model | canton | Bias | RMSE | r |
|---|---|---|---|---|---|
| sealed / open | 37.9 | 37.6 | +0.3 | 5.0 | 0.23 |
| lawn / meadow | 34.5 | 34.7 | −0.2 | 5.0 | 0.38 |
| under trees | 26.7 | 26.5 | +0.2 | 4.3 | 0.61 |
| water | 32.1 | 28.7 | +3.4 | 4.7 | −0.28 |

VDI heat-stress classes:

| | Value |
|---|---|
| Same class | 56 % |
| Within ±1 class | 90 % |
| Cohen's κ | 0.37 |

| VDI class | Canton | Own model |
|---|---|---|
| none (18–23) | 4 % | 0 % |
| slight | 36 % | 40 % |
| moderate | 19 % | 24 % |
| strong | 30 % | 33 % |
| extreme (≥ 41) | 11 % | 3 % |

**Interpretation:**
- Shading by buildings and trees and the cool forests are reproduced well, and the overall level is correct.
- My PET range is narrower (SD 5.1 vs. 6.7 K). The canton has more **extreme** values over large open sealed areas
  (Oerlikon, track field, Hardbrücke) and cooler values over water and directly beside it. Both come from FITNAH's
  **air-temperature field**: in the canton map, Ta varies across the city between about 22 and 34 °C (1st–99th percentile, SD 3.9 K).
  In my map it varies only by elevation (SD 0.5 K); correlation of the Ta fields r = 0.48.
- Within each land-cover class the pixel correlations are weak (r 0.2–0.6). The fine-scale differences come from
  different geometry (5 m vs. 0.5 m DSM, bridges, small trees at 10 m NDVI), shadow edges and the wind field.

### v2 – air temperature corrected for land cover (calibrated, test)

`calibrate_ta.py` fits ΔTa = 3.0 + 2.1·sealed − 7.3·trees − 13.7·water (fractions within 50 m) to the canton's Ta,
**only on the western half of the city**. On the eastern half used for validation, it reproduces the FITNAH Ta with r = 0.90 and RMSE 2.1 K.

| | v1 | v2 (whole city) | v2 east (independent) |
|---|---|---|---|
| r (5 m) | 0.71 | 0.78 | 0.77 |
| RMSE (5 m) | 4.8 | 4.8 | 4.9 |
| r (100 m) | 0.89 | 0.90 | – |
| Same VDI class | 56 % | 44 % | – |
| κ | 0.37 | 0.29 | – |

v2 improves the **pattern** (correlation), but not the absolute error. It becomes too cool under trees (−1.5 K) and over water (−4.9 K),
and too warm on sealed areas (+3.4 K). FITNAH's cool forest air therefore does not show up in its PET to the same degree.
In FITNAH the radiation or wind under the canopy evidently differs from the SOLWEIG scheme.
A purely statistical PET correction (also fitted on the west) did not improve the independent east either (RMSE 4.61 vs. 4.62 K).
That suggests an error floor of about 4.5 K at pixel level, which a simple post-correction cannot remove.

## 4 Transfer to other cities – assessment

**Works without changes:**
- All inputs exist for the whole of Switzerland: swisstopo, MeteoSwiss SMN (about 160 stations), and Sentinel-2.
- Only the municipality number and the nearest weather station need to change.
- The time needed per city is minutes.

**Suitable for:**
- heat-stress hotspots at block and quarter scale (≥ 25–50 m)
- comparing cities with each other
- before/after scenarios (adding trees or unsealing areas changes shading and Tmrt correctly)

**Not suitable without further development:**
- pixel-exact statements
- absolute extremes over large open areas
- areas near water
- night situations (no cold-air dynamics)

**Recommended next steps** (in this order):
1. A physical air-temperature field instead of station + lapse rate: for example a local energy balance or the MeteoSwiss analysis grid
   (`ogd-surface-derived-grid` / ICON-CH1 at 1 km) plus a land-cover correction.
2. A better vegetation layer: SWISSIMAGE RS (NIR, 10 cm) or tree-height data from the LFI vegetation height model instead of Sentinel-2 at 10 m.
3. Model bridges as walkable surfaces.
4. Validate a second city with a FITNAH or measured PET (for example Basel or Bern, if cantonal climate maps are available) before applying it across the country.

## 5 Files

| File | Content |
|---|---|
| `output/pet_14h_v1_physik_2p5m.tif` | **own PET v1**, 2.5 m, int16 × 0.1 °C, EPSG:2056 |
| `output/pet_14h_v2_ta_kalibriert_2p5m.tif` | PET v2 (with Ta correction) |
| `output/tmrt_14h_2p5m.tif`, `ta_14h_v2_2p5m.tif` | mean radiant temperature, air temperature v2 |
| `output/landbedeckung_2p5m.tif`, `skyviewfactor_2p5m.tif` | intermediate products (SVF × 0.001) |
| `comparison/v1/*`, `comparison/v2/*` | maps, zooms, statistics figures, `comparison_stats.json` |
| `comparison/run_meta.json`, `ta_calib.json` | scenario, sun, parameters, calibration |
| `download_inputs.py`, `sentinel2_ndvi.py`, `pet_model.py`, `calibrate_ta.py`, `compare.py`, `run_all.sh` | pipeline |

Reference map: `../output/pet_14h_zuerich_5m.tif` (Kanton ZH, AWEL, Klimamodell 2024, WCS `AwelLHKlimaanalyse2024ZHWCS`).
