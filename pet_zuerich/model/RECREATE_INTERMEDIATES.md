# Recreating the deleted Zurich intermediates (v2–v4)

On 2026-12-10 the following intermediate files of the Zurich runs were deleted from the working container
(`/home/user/data`, not part of the repo) to free disk space for the national run. All of them can be rebuilt
with the scripts in this folder; inputs are public downloads.

| Deleted | Size | What it was | Rebuild with |
|---|---|---|---|
| `pet2/dsm/`, `pet2/dtm/` | 3.9 GB | swissSURFACE3D raster / swissALTI3D 0.5 m tiles, Zurich + 300 m | step 1 of `run_all.sh` (`download_inputs.py 261 <boundary.gpkg> . 300`) |
| `pet2/run1/`, `pet2/run2/` | 1.0 GB | PET v1 / v2 runs (`pet_model.py`); `run1/` also holds the 2.5 m grid (`run_meta.json`) and `cache_dsm_dtm.npz` that `prep_layers.py` reads | steps 4–5 of `run_all.sh` |
| `pet3/base.npz` | 1.3 GB | 2.5 m base stack v3 | `prep_layers.py /home/user/data/pet2 /home/user/data/pet3/base.npz` (needs `pet2/run1`) |
| `pet3/feat/`, `pet3/eval/` | 2.4 GB | v3/v4 physics features A–F, evaluation | `pet_model2.py --base <base> --res 5/10/100 --variant A..F` (see REPORT.md, "Files", pipelines v3/v4), then `learn_eval.py` |
| `pet4/eval/`, `pet4/sens/` | 0.26 GB | v4 evaluation and sensitivity runs | `learn_eval.py`, `pet_model2.py --evap-scale ...` |
| `pet4/src/lrk/lebensraumkarte-schweiz_zh_2056.gdb.zip` | 0.5 GB | download archive of the habitat map (the unpacked `.gdb` was kept) | `https://data.geo.admin.ch/ch.bafu.lebensraumkarte-schweiz/` (collection ch.bafu.lebensraumkarte-schweiz, canton ZH file geodatabase) |

Kept (still used by v5/E6/E7 and the joint/national work): `pet2/src/` (national swissTLM3D 2026 gdb,
MeteoSwiss SMA station CSVs), `pet2/ndvi_s2_2025.tif`, `pet2/rgb/`, `pet3/base_ref_*.tif`, `pet3/ref/`,
`pet4/base_lrk.npz` (the 2.5 m base stack of every v4–v7 run; rebuild: `prep_lrk.py <HabitatMap_ZH.gdb>
/home/user/data/pet3/base.npz /home/user/data/pet4/base_lrk.npz`), `pet4/src/lrk/*.gdb`, `pet5/`.

Order to rebuild everything from scratch: `run_all.sh` steps 1–4 → `prep_layers.py` → `prep_lrk.py` →
`pet_model2.py` runs. Scripts that read the deleted files directly (only needed to redo the old v3/v4 reports):
`final_eval.py`, `learn_figures_v5.py` (`pet3/feat/features_*_E.npz`).

## 2026-12-17: `pet2/` deleted by mistake, `pet2/src/` rebuilt

During the national run the whole `pet2/` folder was deleted, including `pet2/src/`, which the national
pipeline still reads (`prep_area2.py`, `water_fields.py`, `scenario_national.py`). It was rebuilt like this:

- swissTLM3D: download `https://data.geo.admin.ch/ch.swisstopo.swisstlm3d/swisstlm3d_2026-02/swisstlm3d_2026-02_2056_5728.gdb.zip`
  (2.9 GB) into `pet2/src/` and extract **only** the system tables (a00000001–a00000008) and the three layers
  the pipeline uses, to save disk (1.9 GB instead of 5.7 GB): `TLM_BODENBEDECKUNG` (a00000016),
  `TLM_EISENBAHN` (a00000023), `TLM_GEBAEUDE_FOOTPRINT` (a00000027), into
  `pet2/src/tlm/swissTLM3D_2026_LV95_LN02.gdb/`. Table numbers come from the `GDB_SystemCatalog` layer
  (read via `/vsizip/`). Delete the zip afterwards.
- `pet2/src/meta_stations.csv`: `https://data.geo.admin.ch/ch.meteoschweiz.ogd-smn/ogd-smn_meta_stations.csv`.
- The Zurich station CSVs (`ogd-smn_sma_t_*.csv`) for the old pilot scripts are re-downloaded on demand
  (see `run_all.sh` step 2); the national run keeps its station files in `nat/smn/`.
- `pet2/ndvi_s2_2025.tif` and `pet2/rgb/` (Zurich only) were lost too; rebuild with `sentinel2_ndvi.py`
  (`run_all.sh` step 3) and `download_inputs.py` if the old Zurich scripts are needed again.
