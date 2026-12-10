# PET 14 h in Münchenstein (BL): our physics model vs. the canton's map

**Question:** Does the physics model built for Zurich (E6) work in another canton, and how much does local tuning help?

**Three maps compared:**

| Map | What it is |
|---|---|
| **Canton BL** | Klimaanalysekarten 2020, "Humanbioklimatische Situation (PET-Index)", Tag 14 Uhr (GEO-NET, FITNAH-3D, 10 m). Published only as a coloured WMS with 14 classes; decoded back to classes, see `DATA_CATALOG.md`. |
| **E6ZH** | Our physics model E6 with **the parameters chosen in Zurich, unchanged**. Nothing was fitted to the BL map. |
| **E6BL** | The same physics with parameters **tuned on 70 % of random points in Münchenstein**. Uses the same method as in Zurich: statistical ensemble (MaxEnt, RandomForest, GradBoost), its effects turned into physical levers, then a parameter grid. |

**Data:** all model inputs are national open data. See `DATA_CATALOG.md` for every source, version and the weather scenario (Basel-Binningen, 204 clear calm days, Ta 28.5 °C at 14 h).

## 1 Method (identical to Zurich, section 3d)

**Points and split:**
- Random points at least 50 m apart: 2 080 at 10 m (the canton's native grid). At 100 m, all 701 cells.
- Random 70/30 split. Everything was chosen and learned on the 70 %; the 30 % was scored **once** at the end.
- In addition, a 1 km block split as a leakage check.

**Ensemble on the 70 %** (5-fold CV inside; importance and effects as consensus of the models; outliers flagged as in Zurich). Inner-CV skill at 10 m:

| Target | Skill |
|---|---|
| Canton PET | R² 0.82 |
| PET > 35 °C | AUC 0.96 |
| Error of E6ZH | R² 0.44 |

**What drives the error of E6ZH** (10 m, consensus):
- Importance: vegetation 33 %, radiation/shading 22 %, water 12 %, wind 11 %, sealing 8 %.
- Effects, 10th → 90th percentile (positive = canton warmer than E6ZH):

| Variable | Effect | Physical reading |
|---|---|---|
| Vegetation share in the cell | +2.4 K | E6ZH too cool in vegetated cells |
| Trees within 50 m | −1.0 K | cooling from nearby trees too weak |
| Wind | +2.4 K | windy places too cool (same as Zurich) |
| Person in the sun | −1.3 K | sunny spots too hot (same as Zurich) |
| Distance to water | +0.7 K | not enough water cooling |
| Sealed share | −0.7 K | sealed areas too hot |
| Elevation (100 m only) | +1.5 K | see note below |

**Outliers:** MaxEnt was again the outlier, flagged 2–3 times for the heat target. As in Zurich, its additive form cannot express "vegetation × sun".

**Parameter grid (training points only):**
- **Stage 1:** 193 configurations from the ensemble's levers: height correction of air temperature, local crown cooling, crown transmissivity, reach of tree cooling, LST warming over sealed areas, water cooling, wind.
- **Stage 2:** 48 configurations around the best one, after a diagnosis of the error by surface type: sealed +1.6 K, water +3.4 K, tracks +2.4 K too warm; forest interiors too warm.
- **Verification:** the best 4 checked at 100 m; selection by Huber loss (mean rank over 10 and 100 m).

**Chosen E6BL vs. E6ZH** (all values within published ranges):

| Parameter | E6ZH | E6BL |
|---|---|---|
| Crown shortwave transmissivity τ | 0.06 | 0.10 |
| Reach of tree cooling outside the canopy | 0.3·√A, max 100 m | 0.5·√A, max 200 m |
| Air warming over hot sealed surfaces (k_LST) | 0.30 | 0.15 |
| Ground heating of sealed surfaces | × 1.0 | × 0.8 |
| Water cooling | 2 K | 4 K |
| Wind at pedestrian level | × 1.0 | × 0.85 |
| Height correction, interior forest cooling, local crown cooling, scenario Ta | unchanged | unchanged |

**Notes on the grid:**
- The ensemble suggested a weaker height correction (elevation +1.5 K at 100 m). The grid rejected it (0.0065 K/m stays best). In Münchenstein, elevation is confounded with forest: the hills are forested.
- Mild wind attenuation (0.85) helps here, while 0.7 makes things clearly worse, as in Zurich.

**Training-point Huber loss:** 2.13 → 2.01 (10 m) and 1.36 → 1.22 (100 m).

## 2 How the canton's classes enter the metrics

- The canton's value of a cell is a class, for example "> 35 to 37 °C".
- **"Correct"** means our value lies inside the canton's class. The **interval error** is our distance to that class (0 if inside).
- R², MAE and the losses use the class midpoint. Class quantization alone would cap R² at 0.987 and set an MAE floor of 0.48 K, so the effect is small.
- **Heat-stress groups** of the canton legend: none ≤ 23, slight 23–27, moderate 27–35, strong 35–41, extreme > 41 °C.
- The thresholds 35, 41 and 23 °C are class boundaries, so the AUC values are exact.

## 3 Results – 30 % test points (scored once)

| Metric | E6ZH 10 m | **E6BL 10 m** | E6ZH 100 m | **E6BL 100 m** | Statistics RF+GB 10 m / 100 m |
|---|---|---|---|---|---|
| Points | 625 | 625 | 216 | 216 | 625 / 216 |
| **Inside the canton's class** | 28.0 % | **31.2 %** | 33.3 % | **41.7 %** | 41.3 % / 50.0 % |
| Within 1 K of the class | 55.5 % | 58.4 % | 65.3 % | 67.6 % | 68.0 % / 84.7 % |
| Within 2 K of the class | 70.1 % | 70.7 % | 81.5 % | 83.3 % | 83.2 % / 96.8 % |
| **Same heat-stress group** | 65.0 % | **68.5 %** | 77.8 % | **82.9 %** | 76.0 % / 85.6 % |
| Within ± 1 group | 97.4 % | 98.4 % | 99.5 % | 99.5 % | 99.4 % / 100 % |
| **MAE** (to class midpoint) | 2.48 K | **2.35 K** | 1.84 K | **1.63 K** | 1.74 K / 1.14 K |
| MAE to the class interval | 1.69 K | 1.57 K | 1.04 K | 0.89 K | 1.03 K / 0.46 K |
| RMSE | 3.51 K | 3.38 K | 2.47 K | 2.28 K | 2.59 K / 1.57 K |
| Bias (own − canton) | −0.02 K | +0.04 K | +0.67 K | +0.54 K | −0.39 K / −0.09 K |
| **R²** | 0.657 | **0.681** | 0.719 | **0.761** | 0.813 / 0.887 |
| Lin's CCC | 0.83 | 0.83 | 0.86 | 0.87 | 0.90 / 0.94 |
| C-index | 0.822 | 0.819 | 0.840 | 0.855 | 0.900 / 0.892 |
| **AUC PET > 35 °C** | **0.887** | 0.884 | 0.917 | **0.938** | 0.961 / 0.968 |
| AUC PET > 41 °C | 0.835 | 0.824 | – | – | 0.942 / – |
| AUC cool (≤ 23 °C) | 0.930 | 0.934 | – | – | 0.923 / – |
| Weighted kappa (groups) | 0.776 | 0.789 | 0.768 | 0.813 | 0.840 / 0.848 |
| **Loss: Huber (δ = 1 K)** | 2.05 | **1.92** | 1.40 | **1.22** | 1.34 / 0.74 |
| Loss: MSE | 12.3 | 11.4 | 6.1 | 5.2 | 6.7 / 2.5 |
| Loss: heat-warning | 21.5 | 20.2 | 7.9 | 6.9 | 11.7 / 3.9 |
| Loss: ordinal (groups) | 0.38 | 0.33 | 0.23 | 0.18 | 0.25 / 0.14 |

**PET > 35 °C, AUC on the test points:**

| Scale | MaxEnt | RF | GB | Ensemble | E6ZH | E6BL |
|---|---|---|---|---|---|---|
| 10 m | 0.949 | 0.959 | 0.963 | 0.964 | 0.887 | 0.884 |
| 100 m | 0.938 | 0.954 | 0.959 | 0.955 | 0.917 | 0.938 |

**Every cell (E6ZH is fully independent here, since nothing was fitted in BL):**

| Map | Scale | R² | MAE | Same heat group | Inside class | AUC > 35 | Huber |
|---|---|---|---|---|---|---|---|
| E6ZH | 10 m (62 916 cells) | 0.645 | 2.50 K | 64.8 % | 27.2 % | 0.887 | 2.06 |
| E6BL | 10 m (62 916 cells) | 0.667 | 2.38 K | 67.4 % | 30.2 % | 0.886 | 1.95 |
| E6ZH | 100 m (701 cells) | 0.767 | 1.81 K | 76.5 % | 33.1 % | 0.927 | 1.37 |
| E6BL | 100 m (701 cells) | 0.799 | 1.64 K | 82.5 % | 39.8 % | 0.942 | 1.22 |

**Train vs. test** (R², overfitting check):

| Map | 10 m train | 10 m test | 100 m train | 100 m test |
|---|---|---|---|---|
| E6BL | 0.667 | 0.681 | 0.813 | 0.761 |
| E6ZH | 0.638 | 0.657 | 0.784 | 0.719 |

At 10 m the test is even slightly better. At 100 m both maps lose about 0.05 on the test cells, so the drop is a property of the test cells, not overfitting.

**Block split (1 km blocks)** gives slightly lower values: E6ZH / E6BL R² 0.643 / 0.657 at 10 m, 0.646 / 0.676 at 100 m.

## 4 Statistical comparison (spaced points: 2 080 at 10 m, 701 at 100 m)

| Test | E6ZH | E6BL | Reading |
|---|---|---|---|
| Equivalence of the means within ± 1 K (TOST) | p < 0.001 (10 and 100 m) | p < 0.001 | Mean levels are equivalent within ± 1 K. |
| Paired t-test | p = 0.02 (10 m) | p = 0.003 | "Significant" only because n is large; the difference is < 0.3 K at 10 m and +0.5–0.7 K at 100 m. |
| Spread (SD) vs. canton 6.08 K (10 m) | 6.08 K, Levene p = 0.51 | 5.75 K, p = 0.006 | E6ZH has exactly the canton's spread. E6BL is a little more compressed. |
| Distribution (Kolmogorov-Smirnov D) | 0.09 | 0.12 | small differences |
| **E6BL vs. E6ZH, absolute error on the test points (Wilcoxon)** | – | p < 10⁻⁸ (10 and 100 m) | The improvement from tuning is significant. |

**Two-way ANOVA**, PET ~ map (canton, E6ZH, E6BL) × land cover (share of the total variance):

| Source | 10 m | 100 m |
|---|---|---|
| Map | 0.03 % | 0.3 % |
| Land cover | 75.0 % | 71.4 % |
| Map × land cover | 0.7 % | 0.6 % |
| Residual | 24.3 % | 27.7 % |

The three maps tell the same story about which surfaces are hot. The choice of map explains less than 1 % of the variance.

**One-way ANOVA of the error by land cover:** η² falls from 0.10 (E6ZH) to 0.05 (E6BL) at 10 m, and from 0.15 to 0.05 at 100 m. Tuning removes half of the systematic error by surface type.

| Bias at 10 m, own − canton | Sealed / open | Lawn | Water | Trees | Tracks | Bushes |
|---|---|---|---|---|---|---|
| E6ZH | +1.5 K | −0.2 K | +3.4 K | −0.9 K | +2.7 K | +0.6 K |
| E6BL | +0.8 K | +0.2 K | +2.6 K | −0.6 K | +2.6 K | +0.3 K |

**Remaining weak points:**
- Water and track ballast are still 2.6 K too warm.
- At 10 m, the canton's "moderate" cells (27–35 °C) are rated "strong" in half of the cases.
- The extreme class (> 41 °C) is rare (2 % of the test points) and mostly underestimated.

![three maps](comparison/muenchenstein_three_maps.png)

## 5 Assessment

1. **The Zurich model transfers.** Without any fitting in Basel-Landschaft, E6ZH reaches nearly the same quality as in Zurich, against a different FITNAH run by the same modelling firm.

   | 10 m | Münchenstein | Zurich |
   |---|---|---|
   | R² | 0.65 | 0.71 |
   | MAE | 2.5 K | 2.4 K |
   | AUC > 35 °C | 0.89 | 0.90 |
   | Same heat-stress group | 65 % | 61 % (VDI classes) |

   Bias and spread match the canton (equivalent within ± 1 K, SD identical). This is the most important result for using the method across Switzerland.

2. **Local tuning helps, but only modestly at 10 m.** It helps more at 100 m. Test points (all differences significant, Wilcoxon p < 10⁻⁸):

   | | Huber loss | R² | Same heat group |
   |---|---|---|---|
   | 10 m | −6 % | 0.66 → 0.68 | 65 → 69 % |
   | 100 m | −13 % | 0.72 → 0.76 | 78 → 83 % |

   - The tuned parameters differ from Zurich in a physically consistent way: cooler water, less heating of sealed areas, wider tree cooling, slightly calmer pedestrian wind.
   - The ranking of hot cells does not improve at 10 m (AUC 0.887 vs. 0.884); at 100 m it does (0.917 → 0.938).
   - **Practical consequence:** a model tuned on one reference transfers, and local tuning adds a few percent. It is worthwhile only where a reference exists.

3. **Statistics remain better** (test R² 0.81 / 0.89, AUC > 35 0.96). But they need the canton's map to train, so they cannot replace the physics where no map exists.

4. **Usability** (as in Zurich):
   - **Usable** as a screening map for heat hotspots and cool refuges: AUC 0.88–0.94, 97–99 % within one heat-stress group, two-thirds to four-fifths in the same group.
   - **Not usable** for single-cell values: about a third of the cells are more than 2 K outside the canton's class.

**Limits of this test:**
- The canton map is a 2020 status quo; our inputs are from 2023–2026.
- The reference is a class map decoded from WMS colours.
- Münchenstein is small: 625 test points at 10 m, 216 at 100 m.
- The weather station is outside the municipality.

## Files

| File | Content |
|---|---|
| `DATA_CATALOG.md` | all inputs and the reference, versions, access, decoding |
| `fetch_pet_bl.py` | download and decoding of the canton's WMS |
| `prep_area.py` | 2.5 m base stack for any municipality (LFI lidar year chosen per pixel) |
| `learn_ens_mst.py` | statistical ensemble (MaxEnt, RF, GB) on the 70 % |
| `select_mst.py` | parameter grid, stages 1 and 2, plus verification |
| `compare_mst.py` | comparison of the three maps, tests, figure |
| `output/pet_14h_muenchenstein_E6ZH_{5,10}m.tif`, `output/pet_14h_muenchenstein_E6BL_{5,10}m.tif` | own PET, float32 °C, EPSG:2056 |
| `output/canton_pet_bl_class_10m.tif`, `output/canton_pet_bl_mid_10m.tif` | decoded canton map (class 1–14, class midpoint) |
| `comparison/*.json`, `comparison/muenchenstein_three_maps.png` | all metrics, ensemble, grid, choice, figure |

The physics code is shared with Zurich: `../pet_zuerich/model/pet_model2.py`. Two parameters were added there, `ta_offset` and `lapse`. Their defaults leave every Zurich result unchanged.
