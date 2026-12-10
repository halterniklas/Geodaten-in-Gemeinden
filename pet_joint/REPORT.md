# Zurich + Münchenstein together: gradients, Arealstatistik and a joint model

Question: does analysing both sites together, with the Arealstatistik (72 base categories) and the within-patch
gradients visible in the canton maps, give a better PET product?

Short answer:
- **Physics: yes.** One parameter set (E7), tuned on the training points of both sites, beats E6 in Zurich
  and equals the Münchenstein-only tuning (E6BL) in Münchenstein. E7 adds two terms for the gradients the user
  saw in the canton maps.
- **Statistics: only a little.** Pooling the two sites helps the small site (Münchenstein), mainly at 100 m.
  Arealstatistik and the gradient features add at most 0.02 R².

All scores below are on the 30 % test points, scored once at the end. All choices were made on the 70 %
training points.

## Does a joint analysis make sense?

Yes, but the two reference maps are not the same product:

| | Zurich (ZH) | Münchenstein (BL) |
|---|---|---|
| Model, year | FITNAH, Klimamodell 2024 | FITNAH, Klimaanalyse 2020 |
| Resolution | 5 m | 10 m |
| Values | continuous | 14 classes (we use the class midpoint) |

So every result is shown for each site separately, and the joint step is tested three ways:
- **per site:** train and test on the same site;
- **pooled:** train on both sites, each site weighted equally, with and without a site indicator;
- **cross-site:** train on one site, test on the other.

## Data added

- **Arealstatistik (BFS, NOAS04).**
  - 72 base categories of the nearest hectare sample point, plus the shares of the 17 classes among the
    3 × 3 hectare points around a cell.
  - Survey years: Zurich 2016 (partly 2021), Münchenstein 2024.
  - Categories present: 56 in Zurich, 42 in Münchenstein.
  - Source: `https://data.geo.admin.ch/ch.bfs.arealstatistik/arealstatistik/arealstatistik_2056.csv.zip`.
- **Gradient features** (distance from the edge into a patch):
  - distance from the shore (water cells);
  - distance to the nearest vegetation or water (street, square and track cells);
  - distance into the track area;
  - distance from the canopy edge (tree cells);
  - shares of sealed and green area within 200 m and 500 m.

## 1. Gradient tests: what the canton maps show, and what E6 misses

The test is a regression of PET on log₂(1 + d / 10 m) within each class, on the spaced training points. The
slope is in K per doubling of the distance, with HC3 standard errors. Full results are in
`comparison/gradient_tests.json`; the profiles over all cells are in `comparison/gradient_profiles.png`.

| Site, class | n | Canton slope | E6 slope | What the canton map shows |
|---|---|---|---|---|
| ZH lake / rivers | 899 | **+1.45** | −0.06 | 25.5 °C at shores and rivers → 32.9 °C in the middle of the lake. E6 is flat at ~30 °C. |
| ZH trees / forest | 5931 | −1.81 | −1.66 | Edge 28.7 → interior 24 °C. **E6 already reproduces this**; its interior is ~0.7 K too cool. |
| ZH streets / squares | 4733 | +2.34 | **+3.26** | Hotter inward, but **E6 is too steep**: 2 K too hot in large sealed areas. |
| ZH tracks | 356 | +1.22 | +1.28 | Same gradient, but E6 is ~2 K too hot overall. |
| MST Birs | 28 | +2.3 (n.s.) | +0.2 | Narrow river, too few points to test. |
| MST trees | 510 | −1.39 | −1.86 | E6 interior too cool. |
| MST streets / squares | 440 | +1.89 | **+2.75** | Same as Zurich: E6 too steep. |

So, compared with what the user saw:
- **Lake:** confirmed. The canton lake gets about 7 K warmer from the shore to the middle, and E6 had no gradient.
- **Streets and tracks:** confirmed as a canton gradient, but E6 already had one, and too strong.
- **Forest:** the canton gets cooler inward and E6 already does too. Only E6's interior level is off.

## 2. Physics E7 = E6 + gradient terms, tuned on both sites

New terms in `pet_zuerich/model/pet_model2.py`:
- **Water:** air temperature over water changes by
  −`wg_shore` + `wg_amp` · (1 − exp(−d_shore / `wg_L`)).
  - The sign was left free. The canton map shows the effect, but we cannot tell its physical cause from the map,
    so this term is **empirical**.
- **Sealed fetch:** air temperature over sealed and track cells is lowered by
  `fetch_cut` · (1 − exp(−d_green / `fetch_L`)).
  - It stands for horizontal mixing of the air, which flattens the gradient in FITNAH but which a point model
    lacks.
- **Track ground heating** (`rail_dtg_scale`): tested, but not chosen.
- With the defaults, E1–E6 are unchanged.

**Tuning:**
- Objective: the mean Huber loss over both sites' 10 m training points (`select_e7.py`).
- Stages: main grid (91 configurations), a grid extension (wherever the best value lay on the grid edge), the
  water grid, combinations, and a check at 100 m.
- Chosen values:
  - `fetch_cut` 2 K, `fetch_L` 20 m
  - interior forest cooling `dmax_large` 2.5 K (E6: 3 K)
  - water: −5 K at the shore, rising to +3 K over open water (`wg_shore` 5, `wg_amp` 8, `wg_L` 400 m)
  - track heating unchanged
- On the training points, the joint Huber loss went from 2.09 to 1.95 at 10 m and from 1.34 to 1.24 at 100 m.
  Training and test scores are the same, so there is no sign of overfitting.

**Test points** (`comparison/final_e7.json`):

| Site, scale | Model | R² | MAE | RMSE | Bias | AUC ≥ 35 | Huber | In canton class | Same heat group |
|---|---|---|---|---|---|---|---|---|---|
| ZH 10 m | E6 | 0.711 | 2.47 | 3.42 | +0.12 | 0.899 | 2.03 | | |
| ZH 10 m | **E7** | **0.744** | **2.33** | **3.22** | −0.14 | 0.900 | **1.89** | | |
| ZH 100 m | E6 | 0.789 | 1.75 | 2.45 | +0.98 | 0.922 | 1.34 | | |
| ZH 100 m | **E7** | **0.840** | **1.66** | **2.13** | **−0.10** | **0.940** | **1.22** | | |
| MST 10 m | E6 (ZH parameters) | 0.657 | 2.48 | 3.51 | −0.02 | 0.887 | 2.05 | 28 % | 65 % |
| MST 10 m | E6BL (MST-tuned) | 0.681 | 2.35 | 3.38 | +0.04 | 0.884 | 1.92 | 31 % | 68 % |
| MST 10 m | **E7** | **0.683** | **2.33** | **3.37** | −0.28 | 0.882 | **1.91** | **32 %** | **69 %** |
| MST 100 m | E6 (ZH parameters) | 0.719 | 1.84 | 2.47 | +0.67 | 0.917 | 1.40 | | |
| MST 100 m | E6BL (MST-tuned) | 0.761 | 1.63 | 2.28 | +0.54 | 0.938 | 1.22 | | |
| MST 100 m | **E7** | **0.779** | 1.69 | **2.19** | −0.30 | **0.948** | 1.26 | | |

**Significance and class biases:**
- **Paired Wilcoxon test on the absolute error:**
  - E7 beats E6 at 10 m in Zurich (p = 3e-32) and in Münchenstein (p = 8e-7).
  - At 100 m the difference is not significant (fewer points: 2646 and 216).
  - E7 vs E6BL in Münchenstein: no difference (p = 0.5 at 10 m, p = 0.23 at 100 m).
- **Bias by class (10 m, model − canton):**
  - Zurich: sealed +1.4 → +0.4 K, water +1.8 → +0.2 K, tracks +1.8 → +0.5 K, trees −0.7 → −0.4 K.
  - Münchenstein: sealed +1.3 → +0.3 K, water +3.4 → −0.7 K, tracks +3.3 → +2.1 K.
- **Gradients E7 still misses** (slope of canton − model):
  - Zurich water: +1.51 → +0.41 K per doubling.
  - Streets: −0.93 → −0.28 (Zurich) and −0.86 → −0.24 (Münchenstein, now not significant).
  - Tracks: E7 now flattens them slightly too much (+0.44, p = 0.02), because the fetch term also acts on tracks.

## 3. Joint statistical models (RF + GB mean, as in v5)

Feature sets:
- **F0:** the 40 physical inputs.
- **F1:** F0 + gradient features.
- **F2:** F1 + Arealstatistik.

Full table: `comparison/joint_stats.json`. R² on the test points:

| Regime | ZH 10 m | MST 10 m | ZH 100 m | MST 100 m |
|---|---|---|---|---|
| Physics E7 (for comparison) | 0.744 | 0.683 | 0.840 | 0.779 |
| Per site F0 | 0.858 | 0.813 | 0.943 | 0.887 |
| Per site F2 | 0.860 | 0.816 | 0.948 | 0.891 |
| Pooled F0 | 0.851 | 0.815 | 0.941 | 0.894 |
| Pooled F2 | 0.855 | **0.821** | 0.945 | **0.908** |
| Cross-site F0 (trained on the other site) | 0.779 | 0.783 | 0.810 | 0.814 |
| Cross-site F2 | 0.787 | 0.782 | 0.815 | 0.831 |
| 1 km block split, per site F2 | 0.858 | 0.792 | 0.943 | 0.804 |
| 1 km block split, pooled F2 + site | 0.854 | 0.803 | 0.943 | **0.873** |

- **Gradient features and Arealstatistik add little:** +0.00 to +0.02 R².
  - Grouped permutation importance, as the Huber increase on the test points (ZH / MST): physics inputs
    4.8 / 4.1 K, gradient features 0.15 / 0.12 K, Arealstatistik 17-class shares 0.06 / 0.11 K, the 72
    categories 0.01 / 0.01 K, site indicator 0.
  - The 40 physical inputs already describe land cover at 10 m more precisely than a 100 m sample grid can.
- **Pooling helps the small site and costs the large one almost nothing.**
  - Münchenstein, 100 m: R² 0.887 → 0.908; on the block split, 0.813 → 0.873.
  - Zurich: −0.003 to −0.007.
  - The site indicator has no importance, so the two cantons' maps follow the same relationships.
- **Cross-site transfer works reasonably well.**
  - A model trained only on Zurich reaches R² 0.78 in Münchenstein at 10 m, better than any physics map
    there (0.68).
  - Its biases are larger (Zurich ← Münchenstein −0.5 to −0.8 K) and its class hits lower (27–29 %).

## Assessment

1. **Combining the sites improves the physics product.** E7 is one parameter set for both sites. It beats E6
   in Zurich and matches a model tuned only on Münchenstein in Münchenstein. That is the best evidence so far
   that the physics transfers without local tuning.
2. **The gradients:**
   - **Lake:** real, now mostly reproduced, but only empirically. The term was fitted on the Lake of Zurich,
     because Münchenstein has only a narrow river. It should be checked on another large lake (Lucerne,
     Geneva, Neuchâtel) before it is applied elsewhere.
   - **Streets:** the gradient was there but too steep; it is now about right.
   - **Forest:** already reproduced by E6; only the interior level was slightly corrected.
3. **Statistics:**
   - Pooling both sites is worth it for small areas.
   - Arealstatistik is not needed when the detailed 10 m inputs are available. It could still be a cheap
     national proxy where they are missing.
   - The statistical models remain more accurate, but they need a canton map to train.
4. **What still limits the result:**
   - Tracks in Münchenstein are still 2 K too hot.
   - Extreme heat (≥ 41 °C) is still underestimated.
   - Both sites lie on the northern Swiss Plateau, so a third city in a different climate (Ticino or an
     alpine valley) remains the most important test.

## Files

| File | Content |
|---|---|
| `build_joint.py`, `gradlib.py` | Joint point table: 40 features + gradient features + Arealstatistik, both sites, 10 m and 100 m |
| `gradient_tests.py` | Gradient profiles and slope tests → `comparison/gradient_profiles.png`, `gradient_tests.json` |
| `joint_stats.py` | Per-site, pooled and cross-site statistical models → `comparison/joint_stats.json` |
| `select_e7.py` | Joint grid for E7 on the training points → `comparison/e7_grid_train.json`, `e7_choice.json` |
| `final_e7.py` | E7 maps and test evaluation → `comparison/final_e7.json` |
| `../pet_zuerich/model/output/pet_14h_v6E7_{5,10}m.tif` | E7 PET, Zurich (float32 °C, EPSG:2056, nodata −9999) |
| `../pet_muenchenstein/output/pet_14h_muenchenstein_E7_{5,10}m.tif` | E7 PET, Münchenstein |
