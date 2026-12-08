# Own PET model for Zurich vs. cantonal FITNAH-3D map – method test

**Question:** Can a PET map built only from national open data reproduce the cantonal climate-model
PET map (Kanton ZH, FITNAH-3D, 5 m) well enough to transfer the method to other Swiss cities?

**Short answer (updated with v3, see section 3b):**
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

**Updated after v3:** use variant C, computed at 5 m (or 10 m if compute is limited) and displayed at 25–100 m.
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

Reference map: `../output/pet_14h_zuerich_5m.tif` (Kanton ZH, AWEL, Klimamodell 2024, WCS `AwelLHKlimaanalyse2024ZHWCS`).
