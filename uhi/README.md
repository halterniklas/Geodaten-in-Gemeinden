# Surface Urban Heat Island (SUHI) – Switzerland, Landsat 8/9, JJA 2022–2026

![overview](quicklook/uhi_switzerland_overview.png)

## Result

`output/uhi_switzerland_landsat_jja_30m.tif` – UHI in Kelvin (= °C difference), float32, nodata −9999.

* CRS **EPSG:32632 (UTM 32N)**, **30 m**, aligned with the native Landsat Collection 2 pixel grid.
  UTM‑32 scenes (paths 193–195, most of CH) are used **without any resampling**. Path 196/197 scenes
  (western CH, delivered in UTM 31N) are reprojected bilinearly onto the same 30 m grid. Their resolution stays the same.
* Values only for urban pixels inside Switzerland. UHI = JJA‑mean LST(pixel) − mean JJA LST of rural pixels within 5 km.
* **Resolution note:** 30 m is the pixel size of the USGS Level‑2 ST product. The TIRS sensor itself
  measures at **100 m**, and USGS resamples it to 30 m by cubic convolution. No further refinement was applied.
  Read structures below ~100 m as smoothed.

Auxiliary layers on the same grid:

| file | content |
|---|---|
| `output/urban_rural_mask_30m.tif` | 1 = rural reference, 2 = urban (CH: ARE Siedlung; buffer abroad: ESA CCI 190) |
| `output/n_observations_30m.tif` | number of clear daily JJA observations per pixel |
| `output/summary.json` | statistics and parameters |
| `output/scenes.json` | all 400 scenes used, grouped by WRS path and date |

The JJA mean LST (`lst_jja_mean_30m.tif`) and the local rural mean (`rural_mean_lst_30m.tif`) are not
committed because they are too large for git (~200 MB each). Re-run the script to get them.

## Method (`uhi_switzerland.py`)

1. **Scenes:** Planetary Computer STAC `landsat-c2-l2`, Landsat 8 + 9, Tier 1, `L2SP`, June–August 2022–2026,
   footprint intersecting Switzerland + 10 km buffer. This gives 400 scenes on 213 path/dates, of which 207 had clear pixels.
   No scene-level cloud filter: selection is pixel-based (QA), and a scene is skipped only if it
   has fewer than 1000 clear pixels over Switzerland.
2. **LST:** `lwir11` (ST_B10) masked with `qa_pixel` bits 0 fill, 1 dilated cloud, 2 cirrus, 3 cloud,
   4 cloud shadow, 5 snow, 7 water. Then °C = DN × 0.00341802 + 149.0 − 273.15.
3. **One observation per day:** overlapping scenes of the same date (same path, adjacent rows) are averaged per pixel.
4. **JJA mean** per pixel over all clear daily observations from all years (median of 56 observations per urban pixel).
5. **Urban/rural:** ARE *Siedlung* 2024 (`ch.are.siedlung`, 15 m GeoTIFF, data.geo.admin.ch) aggregated
   to the 30 m grid as an area fraction. A cell counts as urban if ≥ 50 % of it is settlement. ARE only covers Switzerland,
   so in the foreign buffer ESA CCI Land Cover 2020 class 190 (urban) excludes towns abroad from the rural reference.
6. **Local rural mean:** circular moving window, radius 5 km (FFT convolution of rural LST sum / rural count).
   At least 1000 rural pixels are needed in the window.
7. **UHI** = LST − local rural mean, for urban pixels in Switzerland.

Run (Python ≥ 3.10, `pip install rasterio pystac-client planetary-computer geopandas scipy`):

```bash
python3 uhi_switzerland.py --data-dir data --out-dir output --workers 8
```

Options: `--kernel-radius-km`, `--buffer-km`, `--urban-frac`, `--are-year`, `--years`, `--min-valid-ch`.
Per-date intermediate results are cached in `data/lst_cache`, so an interrupted run resumes.

## Known limitations

* **Daytime surface UHI** (overpass about 10:30 local time). This is not air temperature and not the night-time UHI.
* **Topography:** the rural reference window in Alpine and pre-Alpine settings contains higher and cooler slopes and forest.
  This inflates UHI in valleys and lakeside towns (e.g. Lausanne, Lugano, Valais).
  The algorithm as specified has no elevation correction.
* The mean is per pixel over all clear days. Neighbouring pixels can therefore be based on slightly different day sets,
  especially at WRS path overlaps and where clouds are frequent.
* One scene (`LC08_L2SP_196028_20220621`) was skipped because its QA_PIXEL asset on Planetary Computer is not a valid GeoTIFF.
