# Own PET map vs. the canton of Zurich's PET map – short statistical comparison

**Compared:**

| | Map |
|---|---|
| Own product | Physics model **E6** (v5), PET at 14:00 on a clear, calm summer day. Built only from national open data: swisstopo, BAFU/WSL habitat map, MeteoSwiss, Sentinel-2/Landsat. |
| Reference | **Kanton Zürich, AWEL, Klimamodell 2024 – Klimaanalysekarte Tag, Status quo, Wärmebelastung PET 14 Uhr** (FITNAH-3D, 5 m). WCS `AwelLHKlimaanalyse2024ZHWCS`, coverage `waermebelastung-tag-status-quo`. |

**Area and cells:** the city of Zurich, about 78–89 km². Every cell where both maps have a value is used:

| Scale | Cells | Note |
|---|---|---|
| 5 m | 3.11 M | native grid of the canton's map |
| 10 m | 0.79 M | canton map averaged to 10 m |
| 100 m | 8 934 | canton map averaged to 100 m |

**Significance tests:** run on random points at least 50 m apart (23 240 at 5 m, 22 497 at 10 m, 8 934 at 100 m). This limits spatial autocorrelation.

**Script and results:** `compare_short.py` → `comparison/v5_short/compare_short.json`, `compare_short_10m.png`.

> Note on independence: E6's parameters (8 values, all within published ranges) were chosen with the help of the canton's map, on 70 % of random points. On the remaining 30 % of held-out points the result is practically the same (R² 0.57 / 0.71 / 0.79; MAE 3.0 / 2.5 / 1.8 K), so the figures below are not inflated by fitting.

## 1 How many cells are correct?

| | 5 m | 10 m | 100 m |
|---|---|---|---|
| Same PET heat-stress class (VDI 3787: < 18, 18–23, 23–29, 29–35, 35–41, ≥ 41 °C) | **58.7 %** | **61.4 %** | **69.4 %** |
| Class correct ± 1 class | 92.7 % | 96.7 % | 98.9 % |
| Within ± 2 K | 53.8 % | 56.2 % | 66.6 % |
| Within ± 4 K | 76.6 % | 79.9 % | 90.1 % |
| Median absolute error | 1.8 K | 1.7 K | 1.2 K |
| 90th percentile of absolute error | 7.3 K | 5.7 K | 4.0 K |

**Per-class hit rate at 10 m** (canton class → share predicted in the same class):

| Canton class | Hit rate |
|---|---|
| 23–29 °C (slight stress) | 75 % |
| 35–41 °C (strong) | 70 % |
| 29–35 °C (moderate) | 44 % |
| 18–23 °C (comfortable) | 34 % |
| ≥ 41 °C (extreme) | 26 % |

Most extreme cells (71 %) end up one class lower, in 35–41 °C. The extreme end is therefore underestimated.

## 2 Error, agreement and loss

| Metric | 5 m | 10 m | 100 m |
|---|---|---|---|
| **Mean absolute error (MAE)** | **2.85 K** | **2.43 K** | **1.74 K** |
| RMSE | 4.17 K | 3.40 K | 2.43 K |
| Bias (own − canton) | −0.28 K | +0.11 K | +0.92 K |
| 95 % limits of agreement (Bland-Altman) | −8.4 … +7.9 K | −6.6 … +6.8 K | −3.5 … +5.3 K |
| **R²** (1 − SSE/SST, against the canton's values) | **0.615** | **0.715** | **0.796** |
| Pearson r / Spearman ρ | 0.80 / 0.80 | 0.86 / 0.84 | 0.92 / 0.87 |
| Lin's concordance (CCC) | 0.80 | 0.86 | 0.90 |
| Weighted kappa (quadratic, VDI classes) | 0.71 | 0.77 | 0.80 |
| **AUC PET ≥ 35 °C** (strong heat stress) | **0.884** | **0.902** | **0.924** |
| AUC PET ≥ 41 °C (extreme) | 0.847 | 0.875 | 0.883 |
| AUC PET ≥ 29 °C | 0.938 | 0.955 | 0.975 |
| AUC cool places (PET < 23 °C) | 0.861 | 0.891 | 0.964 |
| Macro AUC over all class boundaries | 0.882 | 0.906 | 0.954 |
| C-index (share of correctly ordered cell pairs) | 0.820 | 0.826 | 0.851 |
| **Loss: Huber (δ = 1 K)** | **2.41** | **1.99** | **1.33** |
| Loss: MSE | 17.4 | 11.6 | 5.9 |
| Loss: heat-warning (squared error, ×3 where the canton has ≥ 35 °C and we are too cool) | 33.6 | 18.0 | 7.3 |
| Loss: ordinal (mean class distance) | 0.49 | 0.42 | 0.32 |

**Benchmarks to judge the size of the error (10 m):**

| Benchmark | MAE |
|---|---|
| Constant city mean | 5.66 K |
| Lookup table "land-cover class → canton mean PET", **fitted to the canton's own map** | 2.99 K (R² 0.64) |
| **Own E6, not fitted cell by cell** | **2.43 K** (R² 0.72) |

E6 is better than a land-cover lookup that has been tuned on the answer. The same holds at 5 m (MAE 3.28 vs 2.85) and at 100 m (2.05 vs 1.74).

## 3 Statistical tests (spaced points)

| Test | 5 m | 10 m | 100 m | Reading |
|---|---|---|---|---|
| Paired t-test, mean difference = 0 | p < 0.001 (−0.3 K) | p < 0.001 (+0.1 K) | p < 0.001 (+0.9 K) | With 9 000–23 000 points even 0.1 K is "significant". The effect size is what matters. |
| **Equivalence test (TOST), mean difference within ± 1 K** | **p < 0.001** | **p < 0.001** | **p < 0.001** | The **mean levels of the two maps are equivalent within ± 1 K**. |
| Levene (equal spread) | p < 0.001 | p = 0.02 | p < 0.001 | SD 6.7 vs 6.3 K (5 m), 6.4 vs 6.3 K (10 m), 5.4 vs 5.5 K (100 m): practically equal. |
| Kolmogorov-Smirnov (same distribution) | D = 0.09 | D = 0.06 | D = 0.09 | The distributions differ only slightly (D < 0.1). |

**Two-way ANOVA, PET ~ map × land-cover class** (type II, both maps stacked; share of the total variance):

| Source | 5 m | 10 m | 100 m |
|---|---|---|---|
| Map (own vs canton) | 0.06 % | 0.01 % | 0.7 % |
| Land-cover class | 63.5 % | 70.6 % | 77.6 % |
| Map × class (the maps rate classes differently) | 0.4 % | 0.7 % | 0.8 % |
| Residual (within-class differences) | 36.0 % | 28.6 % | 20.9 % |

All terms are significant (p < 0.001, because n is large). But **which map is used explains < 1 % of the PET variance**. Land cover explains 64–78 %. The two maps tell the same story about which surfaces are hot and which are cool.

**One-way ANOVA of the error (own − canton) by land-cover class:** η² = 0.04 (5 m), 0.10 (10 m), 0.19 (100 m). Part of the remaining error is systematic by class (10 m bias):

| Class | Bias at 10 m |
|---|---|
| Sealed / open | +1.3 K |
| Water | +1.7 K |
| Tracks | +1.8 K |
| Lawn | −0.7 K |
| Trees | −0.7 K |

These class biases are the obvious next corrections.

![comparison](comparison/v5_short/compare_short_10m.png)

## 4 Assessment: is the product usable?

Common rating scales:

| Criterion | Result | Rating |
|---|---|---|
| Discrimination of strong heat stress (AUC ≥ 35 °C) | 0.88 / 0.90 / 0.92 | excellent to outstanding (Hosmer & Lemeshow: 0.8–0.9 excellent, > 0.9 outstanding) |
| Class agreement (weighted kappa) | 0.71 / 0.77 / 0.80 | substantial (Landis & Koch: 0.61–0.80) |
| Level (bias, TOST ± 1 K) | equivalent within ± 1 K | good |
| Explained variance (R²) | 0.62 / 0.72 / 0.80 | moderate to good |
| Concordance (Lin's CCC) | 0.80 / 0.86 / 0.90 | below 0.90 = "poor" for method substitution (McBride 2005) at 5 and 10 m; at the border at 100 m |
| Single-cell value | MAE 2.4–2.9 K, 95 % of cells within ± 7–8 K | not good enough for single cells |

**Verdict:**

- **Usable** as a **screening and planning map**:
  - finding heat-stress hotspots and cool places (AUC 0.88–0.96)
  - heat-stress classes at block and quarter scale (10–100 m: 61–69 % of classes identical, 97–99 % within one class)
  - comparing quarters or cities, and before/after scenarios with more trees or less sealing
  - Where no cantonal FITNAH map exists, it is a valid substitute for these uses.
- **Not usable** as a **replacement for the cantonal map at the single 5 m cell**, or for absolute values:
  - 41 % of 5 m cells are in a different class.
  - 1 cell in 10 is off by more than 7 K.
  - Extreme heat (≥ 41 °C) is underestimated (only 26 % hit at 10 m).
  - Water, tracks and sealed areas are systematically 1–2 K too warm.
- **Recommendation:**
  - Compute at 5–10 m, display and interpret at ≥ 25–100 m, and show classes rather than degrees.
  - Do not use it for pixel-exact statements (single squares, single tree rows) or for extreme-heat thresholds without a check against measurements or FITNAH.
