# PET map – City of Zurich (test)

![quicklook](pet_zuerich_quicklook.png)

`output/pet_14h_zuerich_5m.tif` holds the **Physiological Equivalent Temperature (PET) at 14:00, 2 m above ground**, for the present climate (status quo).
It is clipped to the municipality of Zurich (BFS 261).

* Source: Canton of Zurich (AWEL), *Klimamodell 2024 – Analysekarten (Raster)*, FITNAH‑3D model run for a
  cloud-free summer day with weak wind ("autochthoner Sommertag"). Delivered by the official WCS
  `https://wms.zh.ch/AwelLHKlimaanalyse2024ZHWCS`, coverage `waermebelastung-tag-status-quo`. Fees and access constraints: none.
* Native grid: **5 m, EPSG:2056 (LV95)**. It is clipped only, with no resampling. Values are in whole °C (int16), nodata −32768.
* No data (12.7 % of the city area): building footprints. The model computes PET only outdoors.
* `output/airtemp_14h_zuerich_5m.tif`: 2 m air temperature at 14:00 on the same grid, for comparison.
* Share of the city's outdoor area per PET class (VDI 3787 sheet 2): 18–23 none 3.9 %, 23–29 slight 35.4 %,
  29–35 moderate 19.4 %, 35–41 strong 30.4 %, ≥41 extreme 10.9 %.

This is **model output from the canton**. It was not computed in this repository. PET is a scenario for one
typical hot summer day. It is not a climatology like the Landsat UHI map in `../uhi`.

Reproduce: `python3 fetch_pet_zuerich.py <path to swissBOUNDARIES3D gpkg>`

## Own PET model and comparison

`model/` holds an independent PET map built only from national primary data (swisstopo, MeteoSwiss, Sentinel-2),
compared with this cantonal map. Method, results and an assessment of transfer to other cities are in [`model/REPORT.md`](model/REPORT.md).
