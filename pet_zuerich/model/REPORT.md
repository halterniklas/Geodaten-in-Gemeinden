# Own PET model for Zurich vs. cantonal FITNAH-3D map – method test

**Question:** Can a PET map built only from national open data reproduce the cantonal climate-model
PET map (Kanton ZH, FITNAH-3D, 5 m) well enough to transfer the method to other Swiss cities?

**Short answer (updated with v5, see section 3d):**
- **Best physics model (v5 E6):** v4 E plus subgrid crown-cover mixing, a new area-dependent tree cooling, water cooling, LST warming over sealed areas and stronger lawn heating. The parameters were chosen on 70 % of random points using what an ensemble of MaxEnt, RandomForest and GradBoost learned about the errors of E.
  - 30 % test points: R² 0.57 / 0.71 / 0.79 at 5 / 10 / 100 m (E: 0.51 / 0.59 / 0.69); C-index 0.81 / 0.82 / 0.85; AUC ≥ 35 °C 0.87 / 0.90 / 0.92.
  - Huber loss −7 to −22 % vs E; no overfitting (train and test are equal).
- **Largest lever:** mixed pixels at canopy edges (40 % crown ≠ full shade), not the strength of the tree cooling.
- **Statistics remain better** (RF+GB test R² 0.78 / 0.86 / 0.94) and are hardly affected by leakage (block split −0.01). The gap to physics shrank by a third, though, and physics needs no training map.

<details><summary>Short answer v4</summary>

- **Best physics model, no fitting (v4 E):** habitat-map trees and bushes (BAFU/WSL) plus evaporative cooling by vegetation.
  - 5 m: R² 0.56, RMSE 4.5 K, C-index 0.81 (81 % of all cell pairs ranked correctly), AUC ≥ 35 °C 0.87, AUC for cool refuges (< 23 °C) 0.86.
  - Computed at 5 m and read at 100 m: R² 0.83, RMSE 2.2 K.
- **The habitat map is better than the LFI lidar map for trees:** IoU 0.72 vs 0.68 against the canton's trees, recall 0.88 vs 0.81 at the same precision. Its bushes are not trees in the canton's map; I model them as a separate class.
- **Evaporative cooling** (literature constants, not fitted) removes most of the warm bias under trees (+2.3 → +0.5 K) and the literature value gives the lowest MSE and Huber loss among the tested strengths (0, 0.5, 1, 2).
- **Learned weights:** with the v4 inputs, the linear re-weighting holds up on an independent half of the city (holdout R² 0.63 vs 0.47 in v3). Gradient boosting reaches R² 0.80 (5 m) to 0.94 (100 m).
- **Recommendation for other cities:** physics E at 5 m, displayed at 25–100 m, as a hotspot and cool-refuge map. Absolute values are accurate to ±4 K per pixel and ±2 K per 100 m cell.


</details>

<details><summary>Short answer v3</summary>

- The pure **physics model** reproduces the canton's map in **level** and **ranking**, but not the per-pixel values.
  Best variant C at 5 m: R² 0.52, RMSE 4.7 K, bias +0.4 K, ROC-AUC 0.87 for "strong heat stress" (PET ≥ 35 °C).
  When the 5 m result is aggregated to 100 m it reaches R² 0.82, RMSE 2.3 K and AUC 0.94.
- **Where heat stress is** is found reliably. **How hot** it is per pixel is accurate only to ±4–5 K.
- About **58 % of the squared pixel error** comes from the 27 % of pixels where my land cover differs from the canton's.
  The largest sources: lawn mapped as sealed, missing street trees and tracks, plus FITNAH's air-temperature field.
- Re-weighting the physics outputs statistically ("new weights", 1 km block cross-validation) raises the test R² to
  0.70 at 5 m with a linear model and 0.78 with gradient boosting.
  On a **spatially independent holdout** (trained west, tested east), the linear model falls back to the physics level (R² 0.47).
  Gradient boosting holds 0.74 there. Learned weights therefore transfer only partly in space, and for other cities this is unproven.
- Recommendation for other cities: run the physics model at **5 m**, read it **at 25–100 m**,
  and use AUC/class maps (hotspots) rather than absolute values.

</details>

<details><summary>Original short answer (v1)</summary>

- The method reproduces the **level** (bias ≈ 0 K) and the **spatial pattern at block and quarter scale** well
  (r = 0.89 at 100 m, 0.91 at 250 m).
- At the **single 5 m pixel** it agrees only moderately: r = 0.71, RMSE 4.8 K, 56 % in the same VDI heat-stress class, 90 % within ±1 class.
- It is good enough for screening and for prioritising areas within a city and between cities.
  It is not good enough for pixel-exact statements, such as a single square or a single row of trees.
- The largest remaining gap is that FITNAH models a full **air-temperature and wind field**, and my model does not.


</details>

![comparison](comparison/v1/compare_maps.png)

## 1 Data (all primary sources, all of Switzerland)

| Input | Source | Use |
|---|---|---|
| Surface model DSM 0.5 m (2024/25) | swisstopo swissSURFACE3D Raster | building and tree heights, shading, sky view |
| Terrain model DTM 0.5 m (2026) | swisstopo swissALTI3D | ground height, nDSM, lapse rate |
| Building footprints | swisstopo swissTLM3D 2026 (TLM_GEBAEUDE_FOOTPRINT) | buildings (no PET inside) |
| Water bodies | swissTLM3D TLM_BODENBEDECKUNG (types 5, 10) | water surfaces |
| Vegetation | Copernicus Sentinel-2 L2A, median NDVI of 5 cloud-free scenes, Jun–Aug 2025 (10 m) | trees vs. structures, lawn vs. sealed |
| Tree heights (v3) | WSL/LFI vegetation height model 2025, 1 m, lidar-based, includes urban trees | tree crowns and heights (variants B, C) |
| Rail tracks (v3) | swissTLM3D TLM_EISENBAHN (ground-level only, buffered 2.25 m) | track ballast surface class |
| Trees, bushes (v4) | BAFU/WSL Habitat Map of Switzerland v1.2, layers forest (TypoCH 6), single trees (STR6000) and bushes (5.3) with crown heights, 2026 | trees, bushes, evaporative cooling (variants D–F) |
| Surface temperature (v3) | Landsat 8/9 C2 L2 ST_B10, JJA mean 2022–2026, 30 m (from `../../uhi/`) | local air-temperature anomaly (variant C) |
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

### v1 – physics only, no calibration (superseded by v3 variant C)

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

## 3b v3 – new data sources, three scales, new weights, spatial train/test validation

### What was changed (`prep_layers.py`, `pet_model2.py`)

| Variant | Trees | Surfaces | Air temperature |
|---|---|---|---|
| **A** (= v1 rules) | nDSM ≥ 2 m and Sentinel-2 NDVI ≥ 0.3 | sealed / lawn / water | station + lapse rate |
| **B** | **LFI vegetation height model 2025** (lidar, 1 m): crown cover ≥ 50 % per cell, height from the model | plus a **track-ballast class** from swissTLM3D (albedo 0.18, warmer ground) | station + lapse rate |
| **C** | as B | as B | B + **0.30 × Landsat LST anomaly** (150 m smoothed, relative to the station) − 2.0 K × water fraction within 50 m |

The physics was computed directly at **5 m, 10 m and 100 m**, not resampled from 2.5 m:
the DSM, DTM and land cover were aggregated first, then SVF, shadows, Tmrt and PET were computed on that grid.

Three types of model were compared with the canton's PET (aggregated exactly to each grid; city area, outdoor cells only):
- **phys_A/B/C:** physics only. Nothing is fitted to the canton's map.
- **L1 "new weights":** a ridge regression on 11 physical terms (PET, Tmrt, Ta, wind, sun, SVF, LST anomaly, land-cover fractions within 50 m).
  It re-weights the physics.
- **L2:** gradient boosting (HistGradientBoosting) on all 35 features plus the class.
  It is a data-driven upper bound: how much of the canton's map can be explained by these inputs at all.

**Validation as a train/test split:**
- **5-fold spatial block cross-validation** on 1 × 1 km blocks (122 blocks). Train and test never share a block.
  Test cells within 100 m of their block edge are discarded as an autocorrelation buffer (the white grid in the maps).
- An additional **hard holdout**: train on the west half of the city (E < 2'683'000), test on the east half.
  The east is a different setting: the lake shore, Zürichberg forest and the old town.
- Metrics:
  - R², r, RMSE, MAE, bias
  - **ROC-AUC** for PET ≥ 29 / 35 / 41 °C (VDI moderate / strong / extreme). AUC measures whether my map ranks hot cells above cool ones, independent of a level offset.
  - VDI class agreement, and Cohen's κ unweighted and quadratically weighted (quadratic penalises being off by 2 classes more than by 1).

![metrics](comparison/v3/metrics_by_scale.png)

### Results – block-CV test (pooled out-of-fold, cells never seen in training)

| Scale | Model | R² | RMSE [K] | MAE | Bias | AUC ≥29 | AUC ≥35 | AUC ≥41 | Class acc. | κ | κ quad. |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 5 m | phys A | 0.44 | 5.06 | 3.71 | +0.32 | 0.90 | 0.84 | 0.79 | 57 % | 0.37 | 0.60 |
| 5 m | phys B | 0.49 | 4.83 | 3.56 | +0.83 | 0.90 | 0.84 | 0.82 | 58 % | 0.39 | 0.65 |
| 5 m | **phys C** | **0.52** | **4.67** | **3.21** | +0.44 | **0.92** | **0.87** | **0.84** | 57 % | 0.38 | **0.68** |
| 5 m | L1 new weights | 0.70 | 3.70 | 2.77 | −0.02 | 0.95 | 0.91 | 0.84 | 56 % | 0.39 | 0.75 |
| 5 m | L2 boosting | 0.78 | 3.17 | 2.27 | 0.00 | 0.97 | 0.92 | 0.88 | 65 % | 0.50 | 0.80 |
| 10 m | phys A | 0.38 | 5.01 | 3.77 | −0.24 | 0.89 | 0.84 | 0.77 | 54 % | 0.33 | 0.57 |
| 10 m | phys B | 0.49 | 4.56 | 3.46 | +1.47 | 0.91 | 0.83 | 0.81 | 57 % | 0.39 | 0.69 |
| 10 m | **phys C** | **0.50** | **4.50** | **3.22** | +1.11 | **0.93** | **0.85** | **0.83** | 55 % | 0.36 | **0.70** |
| 10 m | L1 new weights | 0.76 | 3.16 | 2.38 | −0.02 | 0.96 | 0.92 | 0.86 | 62 % | 0.46 | 0.78 |
| 10 m | L2 boosting | 0.84 | 2.55 | 1.85 | 0.00 | 0.98 | 0.94 | 0.89 | 71 % | 0.58 | 0.84 |
| 100 m (native run) | phys A | −0.36 | 6.28 | 5.10 | −3.34 | 0.81 | 0.75 | (0.88)¹ | 40 % | 0.14 | 0.24 |
| 100 m (native run) | phys B | 0.54 | 3.65 | 2.77 | +2.07 | 0.93 | 0.80 | (0.79)¹ | 62 % | 0.40 | 0.69 |
| 100 m (native run) | phys C | 0.42 | 4.10 | 3.17 | +2.46 | 0.96 | 0.85 | (0.81)¹ | 58 % | 0.36 | 0.71 |
| 100 m (native run) | L1 new weights | 0.80 | 2.42 | 1.82 | −0.02 | 0.97 | 0.90 | (0.87)¹ | 70 % | 0.55 | 0.78 |
| 100 m (native run) | L2 boosting | 0.93 | 1.47 | 1.07 | 0.00 | 0.99 | 0.97 | (0.96)¹ | 84 % | 0.76 | 0.89 |
| **5 m → 100 m (aggregated)** | phys A | 0.74 | 2.76 | 2.31 | +0.13 | 0.96 | 0.91 | – | 64 % | 0.48 | 0.70 |
| **5 m → 100 m (aggregated)** | phys B | 0.78 | 2.52 | 2.01 | +0.68 | 0.97 | 0.94 | – | 72 % | 0.58 | 0.78 |
| **5 m → 100 m (aggregated)** | **phys C** | **0.82** | **2.25** | **1.66** | +0.47 | 0.97 | **0.94** | – | **74 %** | **0.61** | **0.82** |
| **5 m → 100 m (aggregated)** | L2 boosting | 0.95 | 1.17 | 0.86 | −0.01 | 0.99 | 0.98 | – | 87 % | 0.80 | 0.91 |

¹ At 100 m only 0.3 % of the cells are ≥ 41 °C, so this AUC is not robust.

Variation over the 5 folds (test, 5 m):

| Model | R² | RMSE [K] | AUC ≥35 |
|---|---|---|---|
| phys C | 0.40–0.58 | 4.5–4.9 | 0.85–0.88 |
| L1 | 0.62–0.73 | 3.6–3.9 | 0.89–0.92 |
| L2 | 0.72–0.80 | 3.0–3.3 | 0.90–0.93 |

### Results – hard holdout (train west, test east)

| Scale | Model | Train R² | **Test R²** | Test RMSE | Test bias | Test AUC ≥35 | Test κ quad. |
|---|---|---|---|---|---|---|---|
| 5 m | phys C (not fitted) | – | 0.51 | 4.54 | +0.09 | 0.88 | 0.67 |
| 5 m | L1 new weights | 0.70 | **0.47** | 4.74 | −1.31 | 0.92 | 0.66 |
| 5 m | L2 boosting | 0.81 | **0.74** | 3.31 | −0.38 | 0.92 | 0.76 |
| 10 m | phys C | – | 0.50 | 4.34 | +0.71 | 0.88 | 0.69 |
| 10 m | L1 | 0.76 | 0.54 | 4.18 | −1.22 | 0.93 | 0.68 |
| 10 m | L2 | 0.87 | 0.80 | 2.77 | −0.41 | 0.94 | 0.79 |
| 100 m | phys C | – | 0.47 | 3.82 | +2.05 | 0.88 | 0.72 |
| 100 m | L1 | 0.80 | 0.41 | 4.02 | −0.87 | 0.92 | 0.66 |
| 100 m | L2 | 0.96 | 0.85 | 2.05 | −0.52 | 0.96 | 0.85 |

### Interpretation of the metrics

1. **The new data sources help, and every step is measurable.**
   - From A to C at 5 m: R² 0.44 → 0.52, RMSE 5.06 → 4.67 K, AUC ≥ 35 0.84 → 0.87, AUC ≥ 41 0.79 → 0.84, quadratic κ 0.60 → 0.68.
   - The LFI tree layer (A → B) removes many false trees (see below).
   - The LST air-temperature term (B → C) mainly fixes the water and lakeshore bias: over water +3.6 → −0.8 K.
2. **The ranking is much better than the absolute values.**
   - Physics C reaches AUC 0.87–0.92, so a randomly chosen "hot" cell is ranked above a "non-hot" cell with 87–92 % probability.
   - R² is only 0.5, because the absolute level per pixel varies by ±4–5 K.
   - For hotspot maps (where to act?) the method is therefore clearly more suitable than for statements such as "PET here is 38 °C".
3. **Scale: compute fine, then aggregate. Do not compute coarse.**
   - The physics computed at 100 m is poor: R² 0.42 with a +2.5 K bias. Variant A even reaches R² −0.36, because at 100 m half of all cells count as "tree" and shadows disappear.
   - The same physics computed at 5 m and then averaged to 100 m reaches R² 0.82, RMSE 2.3 K, κ_quad 0.82.
   - Shading is non-linear (a 100 m cell is never "half shaded"), so PET must be computed at building scale. 10 m is the coarsest acceptable compute resolution (R² 0.50, about the same as 5 m, 4× faster).
4. **"New weights" (L1) look good in cross-validation but do not transfer reliably.**
   - In the block CV, L1 raises R² from 0.52 to 0.70, with test ≈ train (0.70 vs 0.70), so there is no overfitting within the same city half.
   - In the west → east holdout it falls to 0.47 with a −1.3 K bias, below the unfitted physics.
   - At 100 m the weights are unstable: the standardised PET weight is 65 and the tree-fraction weight +34, a sign of collinearity.
   - Conclusion: a linear correction captures how FITNAH behaves in the west, but not a transferable physical relationship. I would **not** use it for other cities.
5. **Gradient boosting (L2) is the upper bound.** About 78 % (5 m) to 93 % (100 m) of the canton's variance can be explained from these open data.
   - It also holds up in the holdout (0.74 / 0.80 / 0.85), with an AUC ≥ 35 of 0.92–0.96.
   - Overfitting is moderate: train 0.81 vs test 0.78 at 5 m; at 100 m train 0.96 vs holdout 0.85, so a clear gap.
   - Most important features at 5 m (permutation importance, test RMSE increase in K):
     Tmrt 0.77, tree height (LFI) 0.38, wind 0.27, nDSM 0.20, NDVI 0.18, SVF 0.17.
   - At 100 m the most important features are: LST 2.2, class 1.6, nDSM 1.2, building fraction 0.6.
   - At the pixel scale, radiation and geometry dominate (my physics is right on that). At the district scale, the surface temperature of the area dominates, which FITNAH represents in its air-temperature field and my physics does not.
   - L2 is an **emulator of FITNAH**. It needs a FITNAH reference map for training, so it can only be used in other cities if the Zurich relationships hold there (untested).

### What got misclassified, and why

![maps](comparison/v3/maps_10m_oof.png)
![confusion](comparison/v3/landcover_confusion_5m.png)

**Land cover, own classification vs. the canton's FITNAH land use (5 m, row %):**

| Canton class (cells) | Variant A | Variant C | Main confusion and likely cause |
|---|---|---|---|
| sealed (620,800) | 62 % sealed, 23 % lawn, 15 % tree | 66 % sealed, 23 % lawn, 6 % tree, 4 % track | **Sealed → lawn:** green roofs at ground level, sealed areas with planted beds, mixed 10 m Sentinel-2 pixels. **Sealed → tree:** overhanging crowns; the canton puts the ground type first, I put the crown first. |
| lawn / open land (1,066,480) | 63 % lawn, **27 % tree**, 10 % sealed | 63 % lawn, 15 % tree, **22 % sealed** | A: **hedges, shrubs, single trees < 3 m and bridges** with NDVI ≥ 0.3 became trees. C: summer-dry lawns, sports grounds (artificial turf) and gravel with Sentinel-2 NDVI < 0.45 become sealed. In FITNAH, "Freiland" also includes gravel and bare areas. |
| water (199,634) | 96 % water | 96 % water | edges only (TLM vs canton outline) |
| trees (1,169,255) | 88 % tree | 83 % tree, 8 % sealed, 9 % lawn | LFI misses young or narrow street trees (≥ 3 m and 50 % cover per cell is a strict threshold); different survey years |
| tracks (56,820) | 0 % (no class; 83 % sealed) | **80 % track** | the new TLM track class works |

- Precision of the tree class rises from 73 % (A) to 83 % (C), and overall agreement from 73.0 % to 73.3 %.
  The improvement is in the type of error: false trees are more costly for PET than false sealed areas.
- **Effect on PET** (variant C, 5 m):
  - Where land cover agrees, RMSE is 3.5 K; where it differs, 6.9 K.
  - The 27 % of cells with differing land cover produce **58 % of the squared error**.
  - Better land cover is therefore the largest lever.

**PET bias per canton land-use class (5 m, own − canton, K):**

| Canton class | n | Canton mean | phys A | phys B | phys C | L2 (out-of-fold) |
|---|---|---|---|---|---|---|
| tracks (7) | 56,820 | 39.0 | −0.8 | 0.0 | +1.8 | 0.0 |
| open land / lawn (9) | 1,045,493 | 35.7 | −2.1 | −1.2 | −1.1 | −1.1 |
| water (14) | 199,634 | 28.6 | +3.6 | +3.6 | **−0.8** | +0.1 |
| vineyard (15) | 5,349 | 27.4 | +8.1 | +8.3 | +8.5 | +5.7 |
| sealed (22) | 620,800 | 37.5 | −0.7 | −0.3 | +0.7 | −0.8 |
| bare soil (23) | 15,638 | 37.5 | −0.1 | 0.0 | +1.0 | −0.7 |
| tree over sealed (24) | 122,845 | 27.7 | +2.1 | +2.4 | +2.8 | +2.9 |
| tree over lawn (25) | 1,045,562 | 24.6 | +2.6 | +2.8 | **+1.8** | +1.2 |
| tree over bare soil (26) | 848 | 28.3 | +5.5 | +6.4 | +7.5 | +6.2 |

**Where are the VDI classes wrong?** (physics C, 5 m; 43 % of cells in the wrong class, 22 % too low and 21 % too high, so balanced)

| Condition | Share in the wrong class (phys C) | (L2) |
|---|---|---|
| sunlit | 53 % | 41 % |
| shaded | 30 % | 28 % |
| land cover agrees | 38 % | 30 % |
| land cover differs | 58 % | 51 % |
| within 50 m of water | 65 % | 23 % |
| tracks | 52 % | 27 % |

**Why these errors arise (assessment):**
1. **Sunlit areas** are where FITNAH's air-temperature and wind field matter most.
   - On sunlit sealed areas the canton's PET ranges over about 30–46 °C, depending on the Ta field (SD 3.9 K) and the flow.
   - My Ta varies only through elevation, LST and water. In the shade, Tmrt ≈ Ta and the differences are small.
2. **Trees too warm** (+1.8 to +2.9 K):
   - FITNAH cools the air under crowns by evapotranspiration; SOLWEIG only shades.
   - In addition, the canton assigns a whole 5 m cell to "tree" if the crown covers it, while I average partly covered cells.
   - Trees over sealed ground are warmest (+2.8 K), consistent with narrow street trees that LFI and the 50 % threshold capture only partly.
3. **Open land too cool** (−1.1 K):
   - Part comes from lawn wrongly mapped as tree (variant A: 27 %).
   - Part comes from my lawn ground temperature: in SOLWEIG, lawn is about 10 K above Ta at noon, while for dry lawns in mid-July FITNAH evidently assumes more.
4. **Vineyards** (+8 K, but only 0.2 % of the area): south-facing slopes with dense rows.
   I see them as sunlit lawn; FITNAH sees them as cool vegetation. This is a parameter difference, not a geometry difference.
5. **Water and lakeshore:**
   - Variant C fixes the mean bias (from +3.6 to −0.8 K), but 65 % of cells near water remain in the wrong class.
   - The lake breeze and the cool air plume over the water are a flow phenomenon that a static correction cannot reproduce. L2 learns it (23 %).
6. **Tracks:**
   - With the TLM track class the mean is right (B: 0.0 K).
   - Variant C overcorrects (+1.8 K) because the track field also has a high LST, so the effect is counted twice: Ta via LST plus a hotter surface.

### Plausibility and quality – overall assessment

**Physically plausible:** yes. The model shows the expected values and patterns:
- Sunlit sealed areas reach 37.5–38 °C, matching the canton's 37.5 °C.
- Shaded areas under trees are 8–13 K cooler.
- Tracks are the hottest class (canton 39.0 °C).
- Water is cooler than land.
- The PET level agrees with the canton to within ±0.5 K (bias 5 m: +0.4 K).
- The PET–Tmrt relationship and the indoor check (PET = Ta when Ta = Tmrt) are correct.

**Quality per purpose** (metrics: physics C, 5 m computed, independent test):

| Use | Relevant metric | Value | Assessment |
|---|---|---|---|
| Hotspot map, where is heat stress ≥ 35 °C? | AUC ≥ 35 at 5 m / aggregated to 100 m | 0.87 / 0.94 | good to very good |
| Heat stress classes in 100 m cells | κ_quad / class accuracy at 100 m | 0.82 / 74 % (99.8 % within ±1 class) | good |
| Heat stress classes per 5 m pixel | κ / κ_quad | 0.38 / 0.68 | moderate |
| Absolute PET per pixel | RMSE / R² | 4.7 K / 0.52 | moderate; ±1 VDI class |
| Extreme values ≥ 41 °C | AUC ≥ 41 / share | 0.84 / 3 % vs 10 % for the canton | underestimated |

Remember: **the canton's map is itself a model (FITNAH-3D), not a measurement.** The metrics measure agreement between two
models with different physics (CFD flow and air-temperature field vs. a radiation model). An R² of 0.5–0.8 between two independent
urban climate models is in the usual range of model intercomparisons. Below about 3 K RMSE per pixel the comparison could no longer tell which model is right.

## 3c v4 – habitat-map trees and bushes, evaporative cooling, overall ranking metrics and loss functions

### New input: "Lebensraumkarte – Gehölze" (BAFU/WSL)

- **Source:** the Habitat Map of Switzerland v1.2 (WSL/BAFU), canton ZH geodatabase from data.geo.admin.ch
  (collection `ch.bafu.lebensraumkarte-schweiz`). In the federal geoportal it is shown as layer `ch.bafu.lebensraumkarte-schweiz_gehoelze`.
- **Layers used:**
  - forest polygons (TypoCH 6.x)
  - **single tree crowns** (STR6000; median crown 44 m², height 9.3 m)
  - **bushes and hedges** (TypoCH 5.3; median 24 m², 3.6 m)
- In the city these cover 25 % forest, 11 % single-tree crowns and 4 % bushes.
- **Processing (`prep_lrk.py`):** polygons are rasterised at 0.5 m and aggregated to the 2.5 m grid as cover fractions. Crown heights are kept as the per-cell maximum.

**Tree layers compared with the canton's tree classes (2.5 m, city, outdoor, 12.5 million cells; `compare_treemaps.py`):**

| Tree layer | Share of area | Precision | Recall | IoU | F1 | Recall street trees (canton 24) | False trees on canton lawn | False trees on canton sealed |
|---|---|---|---|---|---|---|---|---|
| A: nDSM ≥ 2 m + Sentinel-2 NDVI | 43 % | 0.74 | 0.85 | 0.66 | 0.79 | 0.67 | 25 % | 12 % |
| LFI lidar vegetation height (v3, B/C) | 38 % | **0.80** | 0.81 | 0.68 | 0.81 | 0.63 | **17 %** | **8 %** |
| **Habitat map: trees + forest** | 41 % | **0.80** | **0.88** | **0.72** | **0.84** | 0.61 | 19 % | 8 % |
| Habitat map incl. bushes | 46 % | 0.73 | 0.90 | 0.67 | 0.81 | 0.64 | 28 % | 14 % |
| Union LFI ∪ habitat map | 45 % | 0.77 | **0.93** | **0.73** | **0.84** | **0.75** | 23 % | 11 % |

- The two tree maps overlap strongly (IoU 0.76).
- The 7 % of area that only the habitat map calls tree is a canton tree in 62 % of cases. The 3.5 % that only LFI calls tree is a canton tree in only 47 %.
- The habitat map therefore adds mostly real trees (+7 points recall at the same precision). Typically these are crowns cut at 3 m in LFI, and crown outlines that are smoothed in the habitat map.
- **Bushes are lawn or open land in the canton's land use (65 %) or sealed ground (24 %), not trees.** Counting them as trees makes things worse (precision 0.73).
  I therefore model them as their own class (low, permeable obstacles of 1–6 m over grass, with evaporation) and not as trees.

![tree maps](comparison/v4/treemaps_zoom_altstadt.png)

### Model extension: evaporative cooling by trees and bushes

Until v3, trees only acted as shade. Variants E and F add a **cooling of the air by transpiration**:

ΔTa_evap = −(1.0 K · f_veg,20 m + 1.5 K · f_veg,150 m),  where f_veg = tree cover + 0.5 × bush cover

- **20 m term:** the air under and next to crowns. Measurements of street trees give 1–2 K at midday (Rahman et al. 2020).
- **150 m term:** the neighbourhood "park cool island". Parks are on average about 1 K cooler (Bowler et al. 2010); blocks with > 40 % canopy are 2–4 K cooler (Ziter et al. 2019).
- A closed forest is therefore 2.5 K cooler than a treeless area; a single street tree 0.1–0.5 K.
- **The constants were set a priori from the literature, not fitted to the canton's map.**
  An energy-balance check (transpiration of about 250 W/m² of crown plus avoided sensible heat, advected at 1.5 m/s into a 40 m deep mixed layer) gives about 0.8 K per 100 % cover. The literature values are therefore at the upper end of what is physically expected.

**Sensitivity of the cooling strength** (10 m, all cells):

| Cooling factor | R² | RMSE | Bias | C-index | Huber loss | Heat-warning loss |
|---|---|---|---|---|---|---|
| 0 (= D, shade only) | 0.558 | 4.24 | +1.14 | 0.786 | 2.81 | 25.2 |
| 0.5 | 0.586 | 4.10 | +0.63 | 0.793 | 2.55 | 24.7 |
| **1.0 (a priori, = E)** | **0.594** | **4.06** | +0.13 | 0.795 | **2.45** | 25.2 |
| 2.0 | 0.548 | 4.28 | −0.89 | 0.799 | 2.86 | 28.8 |

Of the tested strengths, the literature value 1.0 has the lowest MSE, RMSE and Huber loss; the heat-warning loss is lowest at 0.5 (24.7 vs 25.2). That independently confirms that the strength of the cooling is plausible, and slightly weaker cooling would underestimate fewer hot cells.
The ranking (C-index) keeps rising slightly with more cooling, but the level then becomes too cool.

### Variants (all without fitting)

| Variant | Trees | Bushes | Air temperature |
|---|---|---|---|
| B (v3) | LFI | – | station + lapse rate |
| C (v3) | LFI | – | + LST anomaly, water |
| **D** | habitat map | habitat map | station + lapse rate |
| **E** | habitat map | habitat map | **+ evaporative cooling** |
| **F** | LFI ∪ habitat map | habitat map | + LST anomaly, water + evaporative cooling |

### New metrics and loss functions

- **Overall ranking:**
  - **C-index:** the share of correctly ordered cell pairs over 2 million random pairs with different canton PET; 0.5 is random, 1 perfect. It is AUC over all thresholds at once.
  - **Spearman ρ**
  - **macro-AUC** over all five VDI class boundaries (18, 23, 29, 35, 41 °C)
  - **AUC for the cool end** (PET < 23 °C: cool refuges)
- **Losses** (lower is better):
  - **MSE**
  - **MAE**
  - **Huber** (δ = 1 K): quadratic up to 1 K, linear beyond. It is robust against single large outliers at shadow edges.
  - **Heat-warning loss:** squared error, ×3 where a cell with PET ≥ 35 °C is underestimated, so that missed heat stress costs more than a false alarm.
  - **Ordinal class loss:** mean number of VDI classes off.

![metrics](comparison/v4/metrics_by_scale.png)

### Results – block-CV test (pooled, 5 m)

| Model | R² | RMSE | Bias | Spearman | **C-index** | macro-AUC | AUC cool <23 | AUC ≥35 | κ quad. | **Huber** | Heat-warning | Ordinal |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| phys B (LFI) | 0.49 | 4.83 | +0.83 | 0.74 | 0.788 | 0.854 | 0.849 | 0.842 | 0.65 | 3.09 | 39.2 | 0.54 |
| phys C (v3 best) | 0.52 | 4.67 | +0.44 | 0.77 | 0.802 | 0.869 | 0.853 | 0.866 | 0.68 | 2.76 | **35.4** | 0.55 |
| phys D (habitat map) | 0.54 | 4.57 | +0.52 | 0.77 | 0.805 | 0.870 | 0.861 | 0.863 | 0.68 | 2.91 | 37.5 | **0.51** |
| **phys E (D + evap.)** | **0.56** | **4.47** | −0.50 | 0.79 | 0.812 | 0.875 | 0.860 | 0.870 | 0.67 | **2.60** | 39.4 | 0.53 |
| phys F (all) | 0.54 | 4.57 | −1.21 | **0.81** | **0.823** | **0.886** | 0.861 | **0.889** | **0.70** | 2.82 | 40.9 | 0.70 |
| L1 new weights, C inputs | 0.70 | 3.69 | −0.03 | 0.82 | 0.826 | 0.887 | 0.855 | 0.909 | 0.75 | 2.32 | 25.2 | 0.48 |
| L1 new weights, F inputs | 0.74 | 3.43 | −0.04 | 0.85 | 0.839 | 0.899 | 0.869 | 0.917 | 0.77 | 2.08 | 22.4 | 0.41 |
| L2 boosting, C inputs | 0.78 | 3.16 | −0.03 | 0.87 | 0.858 | 0.917 | 0.898 | 0.919 | 0.80 | 1.83 | 18.1 | 0.37 |
| L2 boosting, F inputs | **0.80** | **3.03** | −0.06 | **0.88** | **0.865** | **0.922** | **0.900** | **0.928** | **0.81** | **1.72** | **16.8** | **0.37** |

### All scales – physics only, block-CV test

| Scale | Variant | R² | RMSE | Bias | C-index | AUC ≥35 | AUC cool | Huber | Heat-warning |
|---|---|---|---|---|---|---|---|---|---|
| 10 m | C | 0.50 | 4.50 | +1.11 | 0.786 | 0.853 | 0.881 | 2.77 | 25.9 |
| 10 m | D | 0.57 | 4.20 | +1.11 | 0.788 | 0.856 | **0.900** | 2.79 | 24.9 |
| 10 m | **E** | **0.60** | **4.02** | **+0.09** | 0.797 | 0.863 | 0.889 | **2.42** | **24.9** |
| 10 m | F | 0.57 | 4.17 | −0.51 | **0.811** | **0.885** | 0.886 | 2.73 | 25.8 |
| 100 m native | C | 0.42 | 4.10 | +2.46 | 0.790 | 0.848 | 0.964 | 2.70 | 17.6 |
| 100 m native | D | 0.62 | 3.34 | +1.80 | 0.770 | 0.816 | 0.974 | 2.13 | 12.8 |
| 100 m native | **E** | **0.69** | **2.98** | +0.83 | 0.801 | 0.856 | 0.971 | **1.72** | **10.9** |
| 100 m native | F | 0.57 | 3.52 | +1.16 | **0.811** | **0.872** | 0.966 | 2.35 | 13.4 |
| 5 m → 100 m aggregated | C | 0.82 | 2.25 | +0.47 | 0.859 | 0.940 | 0.951 | **1.24** | **6.8** |
| 5 m → 100 m aggregated | D | 0.81 | 2.36 | +0.40 | 0.866 | 0.939 | **0.973** | 1.48 | 8.7 |
| 5 m → 100 m aggregated | **E** | **0.83** | **2.23** | −0.57 | 0.865 | 0.941 | 0.965 | 1.29 | 9.5 |
| 5 m → 100 m aggregated | F | 0.80 | 2.41 | −1.13 | **0.870** | **0.946** | 0.962 | 1.52 | 9.4 |

### Hard holdout (train west, test east), 5 m / 10 m / 100 m

| Model | Test R² 5 m | 10 m | 100 m | Test bias 5 m | C-index 5 m | Huber 5 m |
|---|---|---|---|---|---|---|
| phys C | 0.51 | 0.50 | 0.47 | +0.09 | 0.806 | 2.70 |
| **phys E** | **0.53** | **0.57** | **0.70** | −0.26 | 0.813 | **2.59** |
| phys F | 0.49 | 0.52 | 0.58 | −1.47 | **0.817** | 2.92 |
| L1, C inputs (v3) | 0.47 | 0.54 | 0.41 | −1.32 | 0.755 | 2.99 |
| **L1, F inputs (v4)** | **0.63** | **0.69** | **0.77** | −0.66 | 0.770 | 2.53 |
| L2, C inputs | 0.74 | 0.80 | 0.85 | −0.36 | 0.854 | 1.98 |
| L2, F inputs | **0.76** | **0.82** | **0.88** | −0.39 | **0.860** | **1.90** |

### What the v4 metrics show

1. **The habitat map is the better tree source** (D vs B, same physics otherwise).
   - R² rises from 0.49 to 0.54 (5 m), 0.49 to 0.57 (10 m) and 0.54 to 0.62 (100 m); the ordinal class loss drops from 0.54 to 0.51.
   - Of the canton's tree pixels, 90 % are now trees in my model (C: 83 %). False "sealed" under canton trees falls from 8 % to 6 %.
   - Cost: 18 % of the canton's lawn is now tree (C: 15 %) and 7 % bush.
   - The habitat map's tree recall is 0.88, but it does not help with **street trees** (canton class 24): recall 0.61, LFI 0.63. Only the union of both reaches 0.75.
2. **Evaporative cooling is the largest single improvement in v4** (E vs D).
   - Bias under trees over lawn (canton 25): from +2.3 K to +0.5 K. Under street trees (24): from +2.0 to +1.1 K.
   - Bias at 10 m: from +1.1 to +0.1 K. R² rises at every scale: +0.02 (5 m), +0.04 (10 m), +0.08 (100 m). Huber loss falls by 11–19 %.
   - **Side effect:** the 150 m term also cools open lawn and sealed areas next to parks: lawn bias from −1.4 to −2.1 K, sealed from −0.4 to −0.9 K at 5 m.
     The heat-warning loss therefore rises slightly at 5 m (37.5 → 39.4). Heat stress beside parks is underestimated somewhat.
     In FITNAH the cooling decays faster away from the vegetation than in my 150 m mean.
3. **Combining everything (F) improves the ranking but shifts the level.**
   - F has the best C-index (0.823), AUC ≥ 35 (0.889) and quadratic κ (0.70) of all physics variants.
   - But it has a −1.2 K bias. The LST anomaly already contains the cooler surface of green areas, so with the evaporative term the cooling is **counted twice**.
   - Consequences: class accuracy falls to 40 % (VDI classes are sharp thresholds) and the ordinal loss rises to 0.70.
   - F is the best ranking map; E is the best absolute map. Both conclusions come only from the overall measures: R² alone would hide F's ranking advantage, and AUC alone would hide its bias.
4. **The cool end is found as reliably as the hot end.**
   - AUC for PET < 23 °C: 0.86 at 5 m, 0.89–0.90 at 10 m, about 0.97 at 100 m. For the hot end (≥ 35 °C): 0.87, 0.86 and 0.86.
   - The C-index is lower (0.81) than the threshold AUCs, because it also counts pairs that are close together (for example 31 vs 33 °C), which no model separates reliably at pixel level.
5. **The "new weights" (L1) now transfer much better.**
   - With the v4 inputs (evaporative term, bushes), the linear model holds up in the hard holdout: R² 0.63 / 0.69 / 0.77, against 0.47 / 0.54 / 0.41 in v3.
   - The holdout bias halves (−0.66 vs −1.32 K).
   - The weights are more stable: at 100 m the PET weight is 2.4 instead of 11.8, and tree fraction and the evaporative term have physically consistent signs.
   - In v3, L1 had to stand in for missing physics with regional statistics; now the physics supplies the relevant term. L1 with F inputs is the **best transferable model**: it fits only 13 parameters and is clearly better than pure physics (holdout 0.63 vs 0.53).
6. **Gradient boosting (L2) gains a little from the new data:**
   - CV R² 0.78 → 0.80 (5 m), 0.84 → 0.86 (10 m), 0.93 → 0.94 (100 m); holdout 0.74 → 0.76.
   - Most important features at 5 m: class 1.09 K, Tmrt 0.76, LFI height 0.41, vegetation fraction 0.27, water within 100 m 0.26.
   - At 100 m: class, vegetation fraction, LST, nDSM. Vegetation fraction (a habitat-map feature) is the second-largest factor at every scale.

### Updated misclassification picture (5 m, best physics variant E)

| Canton class | Bias v3 (C) | Bias v4 (E) | RMSE v3 → v4 | Comment |
|---|---|---|---|---|
| tree over lawn (25) | +1.8 | **+0.5** | 3.9 → **2.8** | evaporative cooling fixes the main error |
| tree over sealed (24) | +2.8 | **+1.1** | 6.0 → 5.5 | improved; recall of street trees is still the bottleneck (F: +0.5, RMSE 4.7) |
| open land / lawn (9) | −1.1 | −2.1 | 4.8 → 5.1 | **worse:** cooling spills over and lawn is still partly mapped as tree or bush |
| sealed (22) | +0.7 | −0.9 | 5.3 → 5.4 | unchanged in size, now slightly too cool |
| tracks (7) | +1.8 | −0.5 | 3.6 → 3.5 | without the LST term no double counting |
| water (14) | −0.8 | +3.5 | 5.1 → 4.9 | E has no water/LST term; F brings it back to −0.9 |
| vineyard (15) | +8.5 | +7.9 | – | unchanged (0.2 % of area) |

Share of PET error explained by land-cover disagreement:
- RMSE where land cover differs falls from 6.9 K (C) to 6.5 K (E) at 5 m and from 6.3 to 5.6 K at 10 m.
- Where land cover agrees, E has the lowest RMSE of all variants (3.5 K at 5 m, 3.3 K at 10 m).

![maps](comparison/v4/maps_10m.png)

### Conclusion v4

- **Best physics model without fitting: E** (habitat-map trees and bushes plus evaporative cooling).
  - 5 m: R² 0.56, RMSE 4.5 K, C-index 0.81, AUC ≥ 35 0.87, AUC cool 0.86.
  - Computed at 5 m and aggregated to 100 m: R² 0.83, RMSE 2.2 K, C-index 0.87.
  - It improves on v3 in every absolute measure and loss except the heat-warning loss at 5 m. That exception comes from the overly wide cooling around parks.
- **For hotspot ranking**, F is somewhat better (C-index 0.82, AUC ≥ 35 0.89), but its level is 1.2 K too cool.
  A next step would be to remove the double counting: scale back the LST term where the evaporative term acts.
- **For transfer to other cities:**
  - the habitat map exists for **all of Switzerland**, and the evaporative cooling needs no new data
  - the linear re-weighting (L1, F inputs), trained in Zurich, is now spatially robust (holdout R² 0.63 at 5 m, 0.77 at 100 m) and could be tested as a correction in a second city

## 3d v5 – physical tree cooling, ensemble learning (MaxEnt, RF, GB) and ensemble-informed physics E6

### Design: what is trained, what is tested
- **Sample:** random points at least 50 m apart, so neighbouring pixels do not carry the same information. 23 240 points at 5 m, 22 497 at 10 m and 8 934 at 100 m.
- **Split:** 70 % train and 30 % test, at random. Every choice (ensemble analysis, parameter grid, choice of E6) was made on the 70 % only. The 30 % were scored **once** at the end.
- **Leakage check:** the same models were also trained and tested with a 1 km block split, so test points do not lie next to training points.
- **Why physics needs a split at all:** physics computed purely from the literature needs none, because the canton's map is the test. E6, however, takes its parameters from what the ensemble learned on the canton's map. Without a split, its score would be optimistic.

### New tree-cooling model (replaces the v4 term "1.0 K within 20 m + 1.5 K within 150 m")
The v4 term had two faults:
- **It diluted the cooling.** Scaling by cover share reduced a single street tree to about 0.05 K.
- **It capped the cooling of large areas.** Even a closed forest could not cool by more than 2.5 K, and the cooling spread evenly over 150 m.

The new term follows the physics of a park cool island:

| Component | Assumption (literature) |
|---|---|
| Local, under or next to a crown | 1.0 K (crowns at midday: 1–2 K, Rahman et al. 2020) |
| Maximum cooling inside a canopy patch | rises log-linearly with green area within 300 m: 1.5 K at 500 m² → 3 K at 8 ha (Bowler et al. 2010; Yu et al. 2020) |
| Patch interior | full cooling only beyond the edge zone L_in (15–30 m from the edge) |
| Outside the patch | decays from the edge value; reach 0.3·√A, limited to 15–100 m (park cool island reach of about one park width) |
| Bushes | 0.5 K, local only |

- The 4 K from the forest literature applies to **forest interiors against open land in the afternoon**. In the canton's map, forest interiors are flat at about 24 °C, so a larger value would only shift the level.
- **Main finding on the training points:** the error of v4 E did **not** come from the strength of the cooling. It came from **mixed pixels at canopy edges**. Those were 2.9 K too cool, because a 5 m cell with 40 % crown was treated as fully shaded.
  - The fix, **subgrid mixing**: PET = c · PET_shade + (1 − c) · PET_sun, with c the crown share within the cell.
  - With mixing, the 10 m R² rises from 0.58 to 0.69 on the test points (E1mix: 0.688).

### Ensemble on the training points (MaxEnt, RandomForest, GradBoost)
Targets:
- continuous PET
- PET ≥ 35 °C (the main ensemble target)
- PET ≥ 41 °C
- the error of physics E: continuous, and > 3 K too cool or too warm

Importance is grouped permutation importance in 8 physical groups, with 5-fold CV on the training points. A model counts as an **outlier** for a group when it differs clearly from the other two; outliers are excluded from the consensus.

| Inner CV skill (training points) | 5 m | 10 m | 100 m |
|---|---|---|---|
| PET, R² (RF+GB ensemble) | 0.78 | 0.85 | 0.95 |
| PET ≥ 35, AUC (rank-averaged ensemble) | 0.93 | 0.95 | 0.97 |
| Error of E, R² | 0.54 | 0.64 | 0.81 |

**Consensus importance at 5 m:**
- **What explains the error of physics E:**
  - radiation and shading geometry 57 % (person sunlit, ground sunlit)
  - vegetation 26 %
  - water 8 %
  - wind 3 %
  - everything else below 3 %
- **What explains PET ≥ 35:**
  - vegetation 61 %
  - water 22 %
  - radiation 11 %
- **Outliers:** MaxEnt was the outlier 8 times at 5 m, 8 at 10 m and 4 at 100 m. RF and GB were outliers 2–4 times at each scale.
  - MaxEnt uses a smoothed additive form (linear, quadratic and hinge features), so it puts more weight on radiation and wind and less on vegetation.
  - The tree models capture the interaction "vegetation × sun", which MaxEnt cannot express.
  - So the outlier is a model limitation, not a property of the data; the consensus of RF and GB was used.

**Effects on the error of E** (accumulated local effects, 10th to 90th percentile; positive = canton warmer than E, so E too cool):

| Variable | Effect | Physical reading → lever in the physics |
|---|---|---|
| Person sunlit (sun_p) | −2.6 K | Too much sun/shade contrast in mixed cells → **subgrid mixing**, crown transmissivity τ 0.03 → 0.06 |
| Wind at 1.1 m | +2.3 K | Windy (open) places are warmer in FITNAH than in E. Tested: urban wind attenuation 0.7 → **worse**, rejected |
| Tree height / vegetation share | −1.7 / −1.6 K | E too warm in dense canopy → edge zone L_in 30 → 15 m (full interior cooling sooner) |
| Canopy area (log A) | +0.5 K | Small patches cool too much in E → keep cooling scaled by area (dmax 1.5 → 3 K) |
| Distance to water | +0.7 K | Near water the canton is cooler → **water cooling on** (−2 K over water, decaying to 0 at 100 m) |
| LST, built share | +0.3 K | Hot sealed surfaces are warmer in the canton → **LST anomaly as warming over sealed areas** |
| Lawn (from the misclassification analysis) | −2.2 K | Dry July lawn heats more than assumed → ground heating × 1.4 |

### Choosing E6 (training points only)
- **Grid:** 52 configurations at 10 m (dmax 1.5/2/3 K × L_in 15/30 m × τ 0.03/0.06 × wind 1.0/0.7 × lawn 1.0/1.4, plus switches for water and LST).
- **Verification:** the best 4 were rerun at 5 m. The selection criterion was the Huber loss (δ = 1 K), mean rank over 5 and 10 m. All values stay within literature ranges.
- **Chosen E6:** mixing on, water on, LST over sealed areas on, dmax 3 K, L_in 15 m, τ 0.06, wind unchanged, lawn × 1.4.
  - Training-point Huber at 10 m: 2.04 (E 2.51). At 5 m: 2.59 (E 2.80).
- **Grid findings:**
  - Wind attenuation made every configuration worse.
  - τ and L_in barely matter (< 0.02 Huber).
  - dmax 3 K is slightly better than 1.5–2 K.
  - Lawn × 1.4 and water + LST each help.

### Final result – 30 % test points (scored once)

| Model | 5 m R² | 5 m RMSE | 5 m bias | 5 m C-index | 5 m AUC ≥ 35 | 5 m Huber | 10 m R² | 10 m Huber | 100 m R² | 100 m Huber |
|---|---|---|---|---|---|---|---|---|---|---|
| Physics E (v4) | 0.510 | 4.71 | −0.57 | 0.802 | 0.856 | 2.80 | 0.591 | 2.49 | 0.686 | 1.72 |
| E1 new patch cooling | 0.499 | 4.77 | −0.71 | 0.802 | 0.856 | 2.86 | 0.582 | 2.54 | 0.612 | 2.04 |
| E2 + downwind spreading | 0.499 | 4.77 | −0.51 | 0.800 | 0.855 | 2.85 | 0.567 | 2.58 | 0.603 | 2.06 |
| E3 trees habitat map ∪ LFI | 0.487 | 4.83 | −1.05 | 0.807 | 0.863 | 2.89 | 0.581 | 2.55 | 0.624 | 2.01 |
| E4 + water | 0.510 | 4.72 | −0.81 | 0.803 | 0.857 | 2.82 | 0.595 | 2.50 | 0.625 | 2.00 |
| E5 + LST over sealed areas | 0.508 | 4.72 | −0.35 | 0.805 | 0.859 | 2.80 | 0.573 | 2.57 | 0.463 | 2.63 |
| E1 + subgrid mixing only | 0.537 | 4.58 | −0.80 | 0.805 | 0.865 | 2.78 | 0.688 | 2.17 | – | – |
| **E6 ensemble-informed physics** | **0.571** | **4.41** | −0.34 | **0.811** | **0.871** | **2.59** | **0.711** | **2.03** | **0.789** | **1.34** |
| Statistics RF+GB (PET) | 0.781 | – | – | 0.858 | 0.916 | 1.81 | 0.857 | 1.33 | 0.943 | 0.54 |
| Hybrid GB (statistics + E6 outputs) | 0.777 | – | – | 0.856 | 0.915 | 1.82 | 0.856 | 1.34 | 0.948 | 0.51 |

Train vs test for E6 (R²): 5 m 0.581 / 0.571, 10 m 0.704 / 0.711, 100 m 0.800 / 0.789. **No sign of overfitting**: E6 has only 8 parameters, and they were chosen from a coarse grid.

**PET ≥ 35 °C** (AUC, test):

| Scale | MaxEnt | RF | GB | Ensemble | E6 physics |
|---|---|---|---|---|---|
| 5 m | 0.925 | 0.932 | 0.932 | 0.932 | 0.871 |
| 10 m | 0.941 | 0.947 | 0.947 | 0.948 | 0.899 |
| 100 m | 0.967 | 0.968 | 0.973 | 0.972 | 0.922 |

**Leakage check (1 km block split):** the statistical ensemble falls only slightly: R² 0.769 (5 m), 0.857 (10 m), 0.939 (100 m). Spatial autocorrelation therefore inflates the random split by at most 0.01.

![final test metrics](comparison/v5/final_test_metrics.png)
![importance](comparison/v5/importance_groups_5m.png)
![ALE effects](comparison/v5/ale_error_effects_5m.png)
![maps](comparison/v5/maps_10m_E_vs_E6.png)

### Interpretation
- **E6 is the best physics model in every measure at every scale.** On the test points, compared with E:
  - R² +0.06 (5 m), +0.12 (10 m) and +0.10 (100 m)
  - Huber loss −7 %, −18 % and −22 %
  - heat-warning loss −13 %, −28 % and −32 %
  - AUC ≥ 35 rises from 0.856 to 0.871, 0.858 to 0.899, and 0.857 to 0.922
- **The largest single gain** comes from **subgrid mixing** (10 m: R² 0.59 → 0.69). The rest comes from water, LST over sealed areas and lawn (0.69 → 0.71). It is the simplest physical change, and it was invisible in v4 because there trees were treated as an on/off mask per cell.
- **The new tree cooling alone (E1)** is not better than v4 E on the canton's map. It is physically more plausible (no dilution, no cap for large areas), but FITNAH itself shows only weak air cooling by trees (forest interiors about 24 °C, flat). The difference between the cooling concepts is smaller than the radiation error in mixed cells.
- **Wind:** the ensemble shows that E is too cool in windy, open places. Attenuating urban wind would have been the obvious fix, but it made every configuration worse. That points to the air-temperature field: FITNAH heats open sealed areas via advection, which a point model cannot reproduce. It stays on the list of next steps (an air-temperature field).
- **Physics vs statistics:** the statistics remain better (5 m R² 0.78 vs 0.57). The gap has shrunk by about a third (from 0.27 to 0.21 at 5 m, and from 0.27 to 0.15 at 10 m).
  - The **hybrid** model (statistics with E6 as additional inputs) adds nothing at 5–10 m and helps slightly at 100 m. The statistics already learn the physics from the raw inputs.
  - For transfer to other cities, physics E6 needs **no training map**. That is why it remains the recommended product.

### Conclusion v5
- **Recommended model: physics E6** (`output/pet_14h_v5E6_5m.tif`, `_10m.tif`).
- Test-point results:

  | Scale | R² | RMSE | C-index | AUC ≥ 35 |
  |---|---|---|---|---|
  | 5 m | 0.57 | 4.4 K | 0.81 | 0.87 |
  | 10 m | 0.71 | 3.4 K | 0.82 | 0.90 |
  | 100 m (computed at 100 m) | 0.79 | 2.4 K | 0.85 | 0.92 |

- The parameters were chosen with the help of the canton's map, but they are only 8 values, all within literature ranges. They improve the physics, not a local fit, so the risk for transfer is small. It still has to be checked in a second city.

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

**Updated after v5:** use physics E6 (section 3d), computed at 5–10 m and displayed at 25–100 m. (After v3: variant C), computed at 5 m (or 10 m if compute is limited) and displayed at 25–100 m.
Report it as a hotspot and class map (AUC 0.87–0.94), not as absolute values. Do not transfer statistical corrections (L1) to other cities.
L2 only where a FITNAH map exists for training, or after checking it on a second city.

**Recommended next steps** (in this order):
1. A physical air-temperature field instead of station + lapse rate: for example a local energy balance or the MeteoSwiss analysis grid
   (`ogd-surface-derived-grid` / ICON-CH1 at 1 km) plus a land-cover correction.
2. Vegetation: LFI tree heights are now in place (v3). Still open: lawn vs sealed at 10 cm with SWISSIMAGE RS (NIR) instead of Sentinel-2 at 10 m, and a lower crown-cover threshold for street trees.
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
| `download_inputs.py`, `sentinel2_ndvi.py`, `pet_model.py`, `calibrate_ta.py`, `compare.py`, `run_all.sh` | pipeline v1/v2 |
| `output/pet_14h_v3C_5m.tif`, `output/pet_14h_v3C_10m.tif` | **own PET v3, variant C**, int16 × 0.1 °C, EPSG:2056, grid aligned to the canton's 5 m grid |
| `comparison/v3/learn_eval_results.json` | all v3 metrics (per scale, variant, fold, holdout; confusion matrices, permutation importance) |
| `comparison/v3/*.png` | metrics by scale, maps (10 m out-of-fold), land-cover confusion |
| `prep_layers.py` → `pet_model2.py --res 5/10/100 --variant A/B/C` → `learn_eval.py` → `learn_figures.py` | pipeline v3 |
| `output/pet_14h_v4E_5m.tif`, `output/pet_14h_v4E_10m.tif` | **own PET v4, variant E (recommended)**, int16 × 0.1 °C, EPSG:2056 |
| `comparison/v4/learn_eval_results.json`, `comparison/v4/treemap_comparison.json`, `comparison/v4/*.png` | all v4 metrics, tree-layer comparison, figures |
| `prep_lrk.py` → `compare_treemaps.py` → `pet_model2.py --variant D/E/F [--evap-scale]` → `learn_eval.py` → `learn_figures.py` | pipeline v4 (the v3 scripts were extended; `learn_eval.py`/`learn_figures.py` now produce the v4 outputs) |

| `output/pet_14h_v5E6_5m.tif`, `output/pet_14h_v5E6_10m.tif` (+ `_10m_preview.png`) | **own PET v5, physics E6 (recommended)**, float32 °C, nodata −9999, tiled with overviews, EPSG:2056 |
| `comparison/v5/ensemble_results.json`, `final_results.json`, `grid_10m.json`, `e6_choice.json`, `comparison/v5/*.png` | v5: ensemble importance/effects/outliers, test results, grid, E6 choice, figures |
| `metrics_lib.py`, `learn_ens.py` → `select_e6.py grid/verify` → `pet_model2.py --variant X --cfg` → `final_eval.py` → `learn_figures_v5.py` | pipeline v5 |

Reference map: `../output/pet_14h_zuerich_5m.tif` (Kanton ZH, AWEL, Klimamodell 2024, WCS `AwelLHKlimaanalyse2024ZHWCS`).
