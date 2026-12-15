#!/usr/bin/env python3
"""PET physics at an arbitrary resolution (5, 10, 100 m ...) from the 2.5 m base stack (prep_layers.py),
with interchangeable data sources / weights ("variants"). Re-uses the radiation code of pet_model.py.

Variant A  vegetation = nDSM >= 2 m & Sentinel-2 NDVI >= 0.30 ; Ta = station + lapse      (= v1 of the report)
Variant B  trees = LFI lidar vegetation height model (>= 3 m) ; tracks (swissTLM3D) as own class
           with ballast parameters ; Ta = station + lapse
Variant C  as B, plus air temperature anomaly from Landsat 8/9 LST (JJA 2022-26):
           Ta += K_LST * (LST_150m - LST_station) ; water: Ta -= DT_WATER
Variant D  trees + bushes from the BAFU/WSL habitat map 'Lebensraumkarte - Gehoelze' (forest polygons, single tree
           crowns, bushes/hedges with crown heights) instead of LFI ; tracks as B ; Ta = station + lapse
Variant E  as D, plus evaporative (transpiration) cooling of the air by trees and bushes (see EVAP_* below)
Variant F  trees = union of LFI and habitat map, bushes from the habitat map, LST term as C, plus evaporative cooling
Variant X  configurable successor of E (--cfg JSON, see DEFAULT_CFG / patch_cooling): evaporative cooling by
           canopy PATCHES - saturating with distance from the patch edge inside, maximum growing with patch size,
           decaying exponentially outside with a reach that grows with patch size, a local term under every
           crown, bushes local only; optional downwind-only spreading, water cooling, LST warming over sealed
           areas only, ground-temperature scaling of lawn / sealed surfaces
Writes features + physical PET for every cell of the scale to <out>/features_<res>m_<variant>.npz
"""
import argparse, json, math, sys, time, warnings
warnings.filterwarnings("ignore", category=RuntimeWarning)
from pathlib import Path
import numpy as np
from scipy.ndimage import uniform_filter
from scipy.interpolate import RegularGridInterpolator
sys.path.insert(0, str(Path(__file__).parent))
from pet_model import (sky_view_factors, sun_shadow, scenario_from_station, sun_and_partition,
                       SIGMA, GROUND, WALL, TAU_VEG, AK, EP, PERSON)
from pythermalcomfort.models import pet_steady

GROUND_B = dict(GROUND, rail=(0.18, 0.92, 0.45, -3.41, 15.0))  # ballast: dark, porous, dry -> hotter
K_LST = 0.30       # Ta anomaly per K of LST anomaly (daytime, literature range ~0.2-0.5)
DT_WATER = 2.0     # air over large water bodies cooler than over land at 14:00 [K]
# Evaporative cooling by woody vegetation (fixed a priori from literature, NOT fitted to the canton map):
#   dTa = -(EVAP_LOCAL * fv_20m + EVAP_NBH * fv_150m),   fv = tree cover + 0.5 * bush cover
#   EVAP_LOCAL 1.0 K: air under/next to crowns, midday, 1-2 K in street-tree measurements (review Rahman et al. 2020)
#   EVAP_NBH   1.5 K: neighbourhood park/canopy cool island, ~1 K for parks (Bowler et al. 2010 meta-analysis),
#                     up to 2-4 K for blocks with >40 % canopy (Ziter et al. 2019, PNAS)
#   -> a closed forest is 2.5 K cooler than a treeless neighbourhood, a single street tree ~0.1-0.5 K.
#   Energy-balance check: transpiration LE ~250 W/m2 crown + avoided sensible heat ~150 W/m2, advected over 150 m at
#   1.5 m/s into a 40 m deep mixed layer gives ~0.8 K per 100 % cover -> the empirical constants are at the upper end;
#   a sensitivity run (--evap-scale 0.5 / 2) is reported.
EVAP_LOCAL, EVAP_NBH, BUSH_W = 1.0, 1.5, 0.5
# Variant X defaults (= E1). Literature anchors: street-tree / small green 1-2 K under crowns at midday
# (Rahman et al. 2020); parks ~1 K mean, larger parks 1.5-3 K, cooling distance growing with park size and
# decaying with distance (Bowler et al. 2010; Aram et al. 2019); forest-edge microclimate gradients of a few
# tens of metres. Bushes: lower transpiration per ground area -> half the local term, no reach.
DEFAULT_CFG = dict(trees="lrk", local=1.0, dmax_small=1.5, dmax_large=3.0, A_small=500.0, A_large=8e4, L_in=30.0,
                   Lout_k=0.3, Lout_min=15.0, Lout_max=100.0, bush_w=0.5, downwind=False, upwind_factor=0.3,
                   water=False, dt_water=2.0, lst_sealed=False, k_lst=0.30, lawn_dtg_scale=1.0, sealed_dtg_scale=1.0,
                   subgrid_mix=False, tau_veg=0.03, wind_scale=1.0, ta_offset=0.0, lapse=0.0065,
                   wg_shore=0.0, wg_amp=0.0, wg_L=300.0, fetch_cut=0.0, fetch_L=30.0, rail_dtg_scale=1.0,
                   ta_grid="", wg_p=0.0, forest_off=0.0, forest_L=100.0, forest_lapse=0.0,
                   aspect_k=0.0, ta0_tif="", water_tif="", wind_exp=0.0, valley_amp=0.0, valley_H=100.0, valley_center=False, uhi_k=0.0, uhi_R=500.0)
# ta_grid: optional GeoTIFF (LV95, ~1 km) of the air-temperature difference to the station on the scenario days from
#          a gridded MeteoSwiss analysis (pet_pilot/make_tgrid.py). If set, Ta = station Ta + dT_grid (bilinear) and the
#          lapse rate only corrects the height difference between the cell and its 1 km neighbourhood mean (the grid
#          already contains the large-scale terrain); otherwise Ta = station Ta - lapse * (z - z_station).
# E7 gradient terms (all 0 / 1 by default, so E1-E6 are unchanged), motivated by the within-patch gradients of the
# canton maps (pet_joint/gradient_tests.py):
#   water:  Ta += -wg_shore + wg_amp * (1 - exp(-d_shore / wg_L))  on water cells (d_shore = distance from the shore).
#           The canton map is ~5 K cooler than E6 at shores and narrow rivers and ~3 K warmer in the middle of the lake;
#           the mechanism is not identifiable from the map, so the term is empirical with a free sign.
#   fetch:  Ta -= fetch_cut * (1 - exp(-d_green / fetch_L))  on sealed/open and track cells (d_green = distance to the
#           nearest vegetation/water). E6 heats the interior of large sealed areas more steeply than the canton map
#           (horizontal mixing of the air, which a point model lacks, flattens the gradient).
#   rail_dtg_scale: ground heating of track ballast relative to the default (E6 tracks ~2 K warmer than the canton).
#   wg_p:   the gradient length grows with the size of the water body: L = wg_L * (half-width / 1 km) ** wg_p
#           (half-width = largest distance to the shore within the water body, limited to 20 m - 5 km); 0 = fixed L.
#           Fitted on the water cells of the training maps (ZH, MST, NE): narrow rivers reach their mid value within a
#           few tens of metres, Lake Neuchatel only after ~1.5 km (pet_pilot/run_v8.py).
# forest terms (v8): inside closed canopy, weighted by w = 1 - exp(-d_in / forest_L) (0 at the edge, 1 deep inside):
#   Ta += w * (forest_off - forest_lapse * max(z - z_station, 0)). forest_off: level of the forest interior; forest_lapse:
#   extra cooling of forests above the station (canton maps on slopes, e.g. NE, cool faster with height than open land).
#   Applied before the canopy cooling, so both add up.
# v9 Swiss-scale terms (all 0 by default):
#   aspect_k:   ground heating follows the sun's incidence on the sloped terrain (DTM smoothed over 30 m):
#               dTg *= 1 + aspect_k * (f - 1), f = max(cos(incidence), 0) / sin(sun elevation), limited to [0, 2].
#               Sun-facing slopes heat more, slopes facing away less; flat ground unchanged.
#   wind_exp:   wind exposure from the topographic position (TPI = z - mean z within 500 m):
#               u *= clip(1 + wind_exp * TPI / 100 m, 0.5, 2). Ridges and upper slopes windier, valley floors calmer.
#   valley_amp: heat pool of valley floors and basins: Ta += valley_amp * exp(-(z - zmin_2km) / valley_H), zmin_2km =
#               lowest terrain within 2 km. Daytime valley air heats more than air at the same height over the plain
#               (smaller air volume per heated ground area, "valley volume effect"); slopes far above the floor get 0.
#               valley_center: subtract the scene mean (only the floor/slope contrast, no level shift).
#   uhi_k:      air-temperature heat island of the built area: Ta += uhi_k * (f_built(uhi_R) - mean f_built of the area),
#               f_built = buildings + sealed fraction within radius uhi_R. Centred so the scene mean is unchanged.
# ta_offset: shift of the scenario air temperature [K] (the reference model's "typical clear calm summer day" need not
#            equal the station median of the selected days); 0 for every Zurich variant.
# lapse: vertical air-temperature gradient used to move the station Ta to the cell height [K/m] (standard 0.0065; at
#        14 h on calm sunny days 2 m air over sunlit slopes is warmed by the ground, so the effective gradient along
#        the terrain is often smaller).
# tau_veg: shortwave transmissivity of tree crowns (SOLWEIG default 0.03; measured 0.02-0.10 for urban broadleaf
#          crowns in full leaf). wind_scale: attenuation of the open-field (station) wind at 1.1 m by urban
#          roughness beyond the sky-view/obstacle reduction (pedestrian/rural wind ratios 0.2-0.6 are typical).
# subgrid_mix: PET of a cell = c * PET(fully under crown) + (1-c) * PET(open part), c = crown cover fraction of the
# cell from the 0.5 m habitat-map polygons. Physically this is the area mean the comparison uses; without it a cell
# with 55 % crown is treated as 100 % shaded and one with 45 % as 0 % shaded.


def patch_cooling(tree, bush, res, c, wind_dir=None):
    """Air-temperature reduction [K, positive = cooler] from canopy; returns (dT, d_in, d_out, logA).
    Effective patch size = canopy area within a 300 m window (robust against tree rows that connect parks into
    city-wide networks). Inside canopy the cooling saturates with distance from the edge towards a maximum that
    grows with log(area); outside it decays exponentially from the edge value of the nearest canopy with a reach
    0.3*sqrt(area), limited to [Lout_min, Lout_max]."""
    from scipy.ndimage import distance_transform_edt
    t = tree.astype(np.float32)
    k = max(1, int(round(300 / res)) | 1)
    A = uniform_filter(t, k) * (k * res) ** 2
    frac = np.clip(np.log10(np.maximum(A, 1) / c["A_small"]) / math.log10(c["A_large"] / c["A_small"]), 0, 1)
    dmax = c["dmax_small"] + (c["dmax_large"] - c["dmax_small"]) * frac
    d_in = distance_transform_edt(tree) * res
    dT_in = c["local"] + (dmax - c["local"]) * (1 - np.exp(-np.maximum(d_in - 0.5 * res, 0) / c["L_in"]))
    kb = max(1, int(round(100 / res)) | 1)
    edge_val = uniform_filter(np.where(tree, dT_in, 0).astype(np.float32), kb) / np.maximum(uniform_filter(t, kb), 1e-6)
    dist, (ir, ic) = distance_transform_edt(~tree, return_indices=True)
    d_out = dist * res
    Lout = np.clip(c["Lout_k"] * np.sqrt(A[ir, ic]), c["Lout_min"], c["Lout_max"])
    out = edge_val[ir, ic] * np.exp(-d_out / Lout)
    if c["downwind"] and wind_dir is not None:
        rr, cc = np.indices(tree.shape)
        ve, vn = (ic - cc).astype(np.float32), -(ir - rr).astype(np.float32)      # vector cell -> nearest canopy
        th = math.radians(wind_dir)                                             # direction the wind comes FROM
        cosang = (ve * math.sin(th) + vn * math.cos(th)) / np.maximum(np.hypot(ve, vn), 1e-6)
        out *= c["upwind_factor"] + (1 - c["upwind_factor"]) * np.clip(cosang, 0, 1)   # canopy upwind -> full
    dT = np.where(tree, dT_in, out).astype(np.float32)
    dT[bush] = np.maximum(dT[bush], c["bush_w"] * c["local"])
    if not tree.any():
        dT[:] = 0; dT[bush] = c["bush_w"] * c["local"]
    return dT, d_in.astype(np.float32), np.minimum(d_out, 2000).astype(np.float32), np.log10(np.maximum(A, 1)).astype(np.float32)


def _tr_affine(tr, res):
    from rasterio.transform import Affine
    return Affine(res, 0, tr[2], 0, -res, tr[5])


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def agg(a, f, how="mean"):
    if f == 1:
        return a
    h, w = a.shape[0] // f, a.shape[1] // f
    b = a[: h * f, : w * f].reshape(h, f, w, f)
    if how == "mean":
        with np.errstate(invalid="ignore"):
            return np.nanmean(b, axis=(1, 3))
    if how == "max":
        return np.nanmax(b, axis=(1, 3))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True); ap.add_argument("--res", type=float, required=True)
    ap.add_argument("--variant", choices=list("ABCDEFX"), required=True)
    ap.add_argument("--cfg", default="{}", help="JSON overrides of DEFAULT_CFG (variant X)")
    ap.add_argument("--evap-scale", type=float, default=1.0)
    ap.add_argument("--tag", default="")
    ap.add_argument("--station-csv", nargs="+", default=[])
    ap.add_argument("--scenario-json", default="", help="precomputed (e.g. station-blended) scenario instead of --station-csv")
    ap.add_argument("--station", default="47.381003,8.567194,604,2685223,1248410")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(); a.out.mkdir(parents=True, exist_ok=True)
    lat, lon, alt, sx, sy = map(float, a.station.split(","))
    cfg = dict(DEFAULT_CFG, **json.loads(a.cfg))
    z = np.load(a.base); tr = z["transform"]
    f = int(round(a.res / 2.5)); res = 2.5 * f
    g = lambda k, how="mean": agg(z[k].astype(np.float32), f, how)

    dsm, dtm = g("dsm"), g("dtm")
    nodata = ~(np.isfinite(dsm) & np.isfinite(dtm))           # outside the downloaded tiles
    # no terrain model -> flat fill; no surface model only (blocks skipped in the national run) -> bare terrain, so that
    # skipped blocks do not create artificial walls; both cases get no PET
    fill = float(np.nanmedian(dtm)); dtm = np.where(np.isfinite(dtm), dtm, fill); dsm = np.where(np.isfinite(dsm), dsm, dtm)
    ndsm = np.clip(dsm - dtm, 0, None)
    bfrac, wfrac, rfrac = g("building"), g("water"), g("rail")
    ndvi = np.nan_to_num(g("ndvi")); lst = g("lst")
    vcov = g("vhm_cover"); vmax = g("vhm_max", "max")
    building = bfrac >= 0.5
    water = (wfrac >= 0.5) & ~building
    bush = np.zeros_like(building); bush_h = np.zeros(building.shape, np.float32)
    if a.variant in "DEFX":
        lcov = np.clip(g("lrk_forest") + g("lrk_tree"), 0, 1); bcov = g("lrk_bush")
        lh = g("lrk_tree_h", "max")
        if a.variant == "F" or (a.variant == "X" and cfg["trees"] == "union"):
            lcov = np.maximum(lcov, vcov)
        tree = (lcov >= 0.5) & ~building & ~water
        th = np.maximum(vmax, lh); th[th < 2.5] = 15.0          # forest polygon without lidar height -> 15 m
        tree_h = np.where(tree, dtm + th, -1e4)
        bush = (bcov >= 0.5) & ~tree & ~building & ~water
        bush_h = np.clip(np.maximum(g("lrk_bush_h", "max"), 1.0), 1.0, 6.0)
        tree_h = np.where(bush, dtm + bush_h, tree_h)            # bushes: low vegetation obstacles
        rail = (rfrac >= 0.5) & ~building & ~tree & ~bush & ~water
        fv = np.clip(lcov + BUSH_W * bcov, 0, 1)
    elif a.variant == "A":
        tree = (ndsm >= 2.0) & ~building & ~water & (ndvi >= 0.30)
        tree_h = np.where(tree, dsm, -1e4)
        rail = np.zeros_like(building)
    else:
        tree = (vcov >= 0.5) & ~building & ~water
        tree_h = np.where(tree, dtm + vmax, -1e4)
        rail = (rfrac >= 0.5) & ~building & ~tree & ~water
    if a.variant not in "DEFX":
        fv = tree.astype(np.float32)
    elevated_struct = (ndsm >= 2.0) & ~building & ~tree & ~bush & ~water & (ndvi < 0.30)
    obstacle = building | elevated_struct
    cls = np.ones(building.shape, np.uint8)                      # 1 sealed/open
    cls[(ndvi >= 0.45) & (ndsm < 2)] = 2                         # 2 lawn
    cls[rail] = 5                                                # 5 tracks
    cls[water] = 3; cls[bush] = 6; cls[tree] = 4; cls[building] = 9
    z0 = dtm.astype(np.float32)
    Hb = np.where(obstacle, dsm, dtm).astype(np.float32)
    Hv = tree_h.astype(np.float32)
    h, w = z0.shape
    log(f"res {res} m, grid {w}x{h}, variant {a.variant}",
        {k: round(float((cls == v).mean()) * 100, 1) for k, v in dict(sealed=1, lawn=2, water=3, tree=4, rail=5, bush=6, bld=9).items()})

    n_az = 32 if res <= 10 else 16
    svf_b, svf_bv = sky_view_factors(Hb, Hv, z0, n_az, 200 if res <= 10 else 1000, res)
    svf_bv0 = svf_bv.copy()
    svf_bv[tree] = 0.0      # inside crown: sky only through foliage (bushes are below 1.1 m person height only partly)
    TAU = cfg["tau_veg"] if a.variant == "X" else TAU_VEG
    svf = svf_bv + TAU * (svf_b - svf_bv)

    if a.scenario_json:     # national run: scenario blended from the nearest stations (pet_national/scenario_national.py)
        sc = json.load(open(a.scenario_json)); alt = float(sc["station_alt"])
    else:
        sc = scenario_from_station(a.station_csv, lat, lon, alt)
    sun = sun_and_partition(sc)
    sb, sv = sun_shadow(Hb, Hv, z0, sun["azi"], sun["elev"], res)
    sbp, svp = sun_shadow(Hb, Hv, z0 + 1.1, sun["azi"], sun["elev"], res)
    sv0, svp0 = sv.copy(), svp.copy()      # own cell is not part of the ray -> open-part sun flags
    sv &= ~tree; svp &= ~tree
    sun_g = sb * np.where(sv, 1.0, TAU); sun_p = sbp * np.where(svp, 1.0, TAU)

    # air temperature
    Ta = (sc["ta"] + (cfg["ta_offset"] if a.variant == "X" else 0.0) - (cfg["lapse"] if a.variant == "X" else 0.0065) * (z0 - alt)).astype(np.float32)
    if a.variant == "X" and cfg["ta0_tif"]:   # smooth field of sea-level air temperature (station IDW) -> no tile seams
        import rasterio
        from rasterio.warp import reproject as _rep, Resampling as _RS
        ta0 = np.full((h, w), np.nan, np.float32)
        with rasterio.open(cfg["ta0_tif"]) as s_:
            _rep(rasterio.band(s_, 1), ta0, dst_transform=_tr_affine(tr, res), dst_crs="EPSG:2056", resampling=_RS.bilinear,
                 dst_nodata=np.nan)
        Ta = (ta0 + cfg["ta_offset"] - cfg["lapse"] * z0).astype(np.float32)
        log("ta0 field pct", np.nanpercentile(ta0, [1, 50, 99]).round(2))
    if a.variant == "X" and cfg["ta_grid"]:
        import rasterio
        from rasterio.warp import reproject as _rep, Resampling as _RS
        dTg_ = np.full((h, w), np.nan, np.float32)
        with rasterio.open(cfg["ta_grid"]) as s_:
            _rep(rasterio.band(s_, 1), dTg_, dst_transform=rasterio.Affine(res, 0, tr[2], 0, -res, tr[5]), dst_crs="EPSG:2056",
                 resampling=_RS.bilinear, dst_nodata=np.nan)
        z1k = uniform_filter(z0, max(1, int(round(1000 / res)) | 1))
        Ta = (sc["ta"] + cfg["ta_offset"] + np.nan_to_num(dTg_) - cfg["lapse"] * (z0 - z1k)).astype(np.float32)
        log("ta_grid dT pct", np.nanpercentile(dTg_, [1, 50, 99]).round(2))
    lst_anom = np.zeros_like(Ta)
    if a.variant in "CF" or (a.variant == "X" and cfg["lst_sealed"]):
        k = max(1, int(round(150 / res)))
        lst_f = np.where(np.isfinite(lst), lst, 0); m = np.isfinite(lst).astype(np.float32)
        lst_s = uniform_filter(lst_f, k) / np.maximum(uniform_filter(m, k), 1e-3)
        lst_s[uniform_filter(m, k) < 0.2] = np.nan
        c, r = int((sx - tr[2]) / res), int((tr[5] - sy) / res)
        if sc.get("lst_ref") is not None:   # blended scenario: IDW mean of the stations' LST references
            ref = float(sc["lst_ref"])
        elif 0 <= r < lst_s.shape[0] and 0 <= c < lst_s.shape[1]:
            ref = np.nanmean(lst_s[max(r - 2, 0):r + 3, max(c - 2, 0):c + 3])
        else:   # station outside the model grid: 150 m mean of the national Landsat LST mosaic around the station
            import rasterio
            from rasterio.windows import from_bounds
            from rasterio.warp import transform as wtr
            with rasterio.open("/home/user/data/output/lst_jja_mean_30m.tif") as s_:
                (ux,), (uy,) = wtr("EPSG:2056", s_.crs, [sx], [sy])
                w_ = from_bounds(ux - 75, uy - 75, ux + 75, uy + 75, s_.transform).round_offsets().round_lengths()
                v_ = s_.read(1, window=w_).astype(np.float32); v_[v_ == s_.nodata] = np.nan
            ref = float(np.nanmean(v_))
        log(f"LST at station {ref:.2f}")
        lst_anom = np.nan_to_num(lst_s - ref)
        if a.variant in "CF":
            Ta = Ta + K_LST * lst_anom - DT_WATER * uniform_filter(water.astype(np.float32), max(1, int(round(50 / res))))
        else:   # X: LST anomaly only as warming, weighted with the sealed/built share within 50 m
            ks = max(1, int(round(100 / res)) | 1)
            fseal = uniform_filter(((cls == 1) | (cls == 5) | (cls == 9)).astype(np.float32), ks)
            Ta = Ta + cfg["k_lst"] * np.maximum(lst_anom, 0) * fseal
    if a.variant == "X" and cfg["water"]:
        Ta = Ta - cfg["dt_water"] * uniform_filter(water.astype(np.float32), max(1, int(round(50 / res))))
    if a.variant == "X" and (cfg["wg_shore"] or cfg["wg_amp"]):
        from scipy.ndimage import distance_transform_edt as _edt
        dsh = _edt(water) * res
        wL = cfg["wg_L"]
        if cfg["water_tif"]:   # distance to shore and half-width from the whole lake outlines (pet_national/water_fields.py)
            import rasterio
            from rasterio.warp import reproject as _rep, Resampling as _RS
            fld = {}
            for k_ in ("dsh", "wh"):
                fld[k_] = np.full((h, w), np.nan, np.float32)
                with rasterio.open(f"{cfg['water_tif']}_{k_}.tif") as s_:
                    _rep(rasterio.band(s_, 1), fld[k_], dst_transform=_tr_affine(tr, res), dst_crs="EPSG:2056",
                         resampling=_RS.nearest, dst_nodata=np.nan)
            okf = water & np.isfinite(fld["dsh"]) & (fld["dsh"] > 0)
            dsh = np.where(okf, fld["dsh"], dsh)
            Wh = np.where(okf, fld["wh"], np.nan)
            if cfg["wg_p"]:
                from scipy.ndimage import label as _lab, maximum as _max
                lab_, n_ = _lab(water)
                Wl = np.asarray(_max(dsh, lab_, index=np.arange(n_ + 1)))[lab_]
                Wh = np.where(okf, Wh, Wl)
                wL = cfg["wg_L"] * np.clip(Wh / 1000.0, 0.02, 5.0) ** cfg["wg_p"]
        elif cfg["wg_p"]:
            from scipy.ndimage import label as _lab, maximum as _max
            lab_, n_ = _lab(water)
            Wh = np.asarray(_max(dsh, lab_, index=np.arange(n_ + 1)))[lab_]      # half-width of each water body
            wL = cfg["wg_L"] * np.clip(Wh / 1000.0, 0.02, 5.0) ** cfg["wg_p"]
        Ta = np.where(water, Ta - cfg["wg_shore"] + cfg["wg_amp"] * (1 - np.exp(-dsh / wL)), Ta).astype(np.float32)
    if a.variant == "X" and cfg["fetch_cut"]:
        from scipy.ndimage import distance_transform_edt as _edt
        sealed_ = (cls == 1) | (cls == 5)
        dgr = _edt(~(np.isin(cls, [2, 3, 4, 6]))) * res
        Ta = np.where(sealed_, Ta - cfg["fetch_cut"] * (1 - np.exp(-dgr / cfg["fetch_L"])), Ta).astype(np.float32)
    if a.variant == "X" and (cfg["forest_off"] or cfg["forest_lapse"]):
        from scipy.ndimage import distance_transform_edt as _edt
        w_in = 1 - np.exp(-_edt(tree) * res / cfg["forest_L"])                 # 0 at the forest edge -> 1 deep inside
        Ta = (Ta + w_in * (cfg["forest_off"] - cfg["forest_lapse"] * np.maximum(z0 - alt, 0))).astype(np.float32)
    if a.variant == "X" and cfg["valley_amp"]:
        from scipy.ndimage import minimum_filter as _minf
        k2 = max(1, int(round(4000 / res)) | 1)
        zmin = uniform_filter(_minf(z0, k2), max(1, int(round(500 / res)) | 1))       # smoothed valley floor
        vp = np.exp(-np.maximum(z0 - zmin, 0) / cfg["valley_H"])
        if cfg["valley_center"]:
            vp = vp - float(np.nanmean(vp))       # only the contrast floor vs slopes, scene mean unchanged
        Ta = (Ta + cfg["valley_amp"] * vp).astype(np.float32)
    if a.variant == "X" and cfg["uhi_k"]:
        fb = uniform_filter(((cls == 1) | (cls == 9)).astype(np.float32), max(1, int(round(2 * cfg["uhi_R"] / res)) | 1))
        Ta = (Ta + cfg["uhi_k"] * (fb - float(np.nanmean(fb)))).astype(np.float32)
    dTa_evap = np.zeros_like(Ta)
    if a.variant in "EF":
        k20, k150 = max(1, int(round(40 / res)) | 1), max(1, int(round(300 / res)) | 1)
        dTa_evap = -a.evap_scale * (EVAP_LOCAL * uniform_filter(fv, k20) + EVAP_NBH * uniform_filter(fv, k150))
        Ta = Ta + dTa_evap
    d_in = d_out = logA = np.zeros_like(Ta)
    if a.variant == "X":
        cool, d_in, d_out, logA = patch_cooling(tree, bush, res, cfg, sc.get("wind_dir"))
        dTa_evap = -cool; Ta = Ta + dTa_evap
    TaK = Ta + 273.15

    # radiation -> Tmrt  (same scheme as pet_model.py)
    beta = math.radians(sun["elev"]); I, D = sun["I"], sun["D"]
    params = GROUND if a.variant == "A" else GROUND_B

    f_asp = None
    if a.variant == "X" and cfg["aspect_k"]:
        zs = uniform_filter(z0, max(1, int(round(30 / res)) | 1))
        gy, gx = np.gradient(zs, res)                          # rows go south -> gy = dz/d(south)
        slope = np.arctan(np.hypot(gx, gy)); asp = np.arctan2(-gx, gy)     # downslope azimuth, 0 = north, clockwise
        az = math.radians(sun["azi"])
        cosi = np.cos(slope) * math.sin(beta) + np.sin(slope) * math.cos(beta) * np.cos(az - asp)
        f = np.clip(np.maximum(cosi, 0) / max(math.sin(beta), 0.05), 0, 2)
        f_asp = (1 + cfg["aspect_k"] * (f - 1)).astype(np.float32)

    def tmrt_state(cls, sun_g, sun_p, svf):
        alb = np.full((h, w), params["paved"][0], np.float32); emi = np.full((h, w), params["paved"][1], np.float32)
        dTg = np.zeros((h, w), np.float32)
        for kcls, name in [(1, "paved"), (2, "grass"), (3, "water"), (4, "grass"), (5, "rail"), (6, "grass")]:
            if name not in params:
                continue
            al, em, tgk, tst, tmax = params[name]
            ph = math.sin(math.pi / 2 * (14.0 - sun["sunrise_local"]) / (tmax - sun["sunrise_local"]))
            m = cls == kcls; alb[m] = al; emi[m] = em; dTg[m] = max(tgk * sun["altmax"] + tst, 0) * max(ph, 0)
            if a.variant == "X":
                dTg[m] *= cfg["lawn_dtg_scale"] if kcls in (2, 6) else cfg["sealed_dtg_scale"] if kcls == 1 else cfg["rail_dtg_scale"] if kcls == 5 else 1.0
        if a.variant == "X" and cfg["aspect_k"]:
            dTg = dTg * f_asp
        Tg = TaK + dTg * sun_g
        phw = math.sin(math.pi / 2 * (14.0 - sun["sunrise_local"]) / (WALL["TmaxLST"] - sun["sunrise_local"]))
        TwK = TaK + 0.5 * max(WALL["TgK"] * sun["altmax"] + WALL["Tstart"], 0) * phw
        f_bld = 1 - svf_b; f_veg = np.clip(svf_b - svf, 0, 1)
        K_wall = f_bld * WALL["albedo"] * (D * 0.5 + 0.25 * I * math.cos(beta))
        Kdown = D * svf + K_wall
        Kup = alb * (I * math.sin(beta) * sun_g + D * svf + K_wall)
        Klat = 0.5 * (D * svf + K_wall) + 0.5 * Kup
        Ldown = svf * sc["Lsky"] + f_bld * WALL["emis"] * SIGMA * TwK**4 + f_veg * 0.98 * SIGMA * TaK**4
        Lup = emi * SIGMA * Tg**4 + (1 - emi) * Ldown
        Llat = 0.5 * Ldown + 0.5 * Lup
        fp = 0.308 * math.cos(beta * (1 - sun["elev"] ** 2 / 48402.0))
        Sstr = AK * (0.06 * (Kdown + Kup) + 0.88 * Klat) + EP * (0.06 * (Ldown + Lup) + 0.88 * Llat) + AK * fp * I * sun_p
        Tmrt = (Sstr / (EP * SIGMA)) ** 0.25 - 273.15
        return Tmrt, dTg

    Tmrt, dTg = tmrt_state(cls, sun_g, sun_p, svf)
    mix = a.variant == "X" and cfg["subgrid_mix"]
    if mix:
        ccov = np.where(building | water, 0.0, np.clip(lcov, 0, 1)).astype(np.float32)
        under = np.where((ndvi >= 0.45) & (ndsm < 2), 2, 1).astype(np.uint8)
        cls_g = cls.copy(); cls_g[tree] = under[tree]
        Tmrt_g, _ = tmrt_state(cls_g, sb * np.where(sv0, 1.0, TAU), sbp * np.where(svp0, 1.0, TAU),
                               svf_bv0 + TAU * (svf_b - svf_bv0))
        cls_s = cls.copy(); cls_s[~building & ~water] = 4
        Tmrt_s, _ = tmrt_state(cls_s, sb * TAU, sbp * TAU, TAU * svf_b)

    # wind 1.1 m
    u_open = sc["u10"] * math.log(1.1 / 0.03) / math.log(10 / 0.03) * (cfg["wind_scale"] if a.variant == "X" else 1.0)
    oh = uniform_filter(np.where(obstacle | tree, np.where(tree, np.nan_to_num(Hv - z0), ndsm), 0).astype(np.float32),
                        max(1, int(round(100 / res))))
    v = u_open * np.sqrt(np.clip(svf_b, 0, 1)) / (1 + oh / 10.0)
    if a.variant == "X" and cfg["wind_exp"]:
        tpi = z0 - uniform_filter(z0, max(1, int(round(1000 / res)) | 1))
        v = v * np.clip(1 + cfg["wind_exp"] * tpi / 100.0, 0.5, 2.0)
    v_open = np.clip(np.where(bush, v * 0.6, v), 0.5, 4.0).astype(np.float32)
    v[tree] *= 0.7; v[bush] *= 0.6; v = np.clip(v, 0.5, 4.0).astype(np.float32)

    # PET (LUT, exact MEMI values at nodes)
    ea = sc["ea_hpa"]; out_ok = ~building & ~nodata & np.isfinite(Ta) & np.isfinite(Tmrt) & np.isfinite(v)
    ta_n = np.linspace(np.nanmin(Ta[out_ok]) - 0.1, np.nanmax(Ta[out_ok]) + 0.1, 8)
    tm_all = np.concatenate([Tmrt[out_ok]] + ([Tmrt_g[out_ok], Tmrt_s[out_ok]] if mix else []))
    tm_n = np.arange(math.floor(np.nanmin(tm_all)) - 1, math.ceil(np.nanmax(tm_all)) + 2, 1.0)
    v_n = np.array([0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0])
    TA, TM, V = np.meshgrid(ta_n, tm_n, v_n, indexing="ij")
    RH = np.clip(100 * ea / (6.1078 * 10 ** (7.5 * TA / (237.3 + TA))), 1, 100)
    lut = np.asarray(pet_steady(tdb=TA.ravel(), tr=TM.ravel(), v=V.ravel(), rh=RH.ravel(), p_atm=sc["p"], **PERSON).pet)
    ip = RegularGridInterpolator((ta_n, tm_n, v_n), lut.reshape(TA.shape))
    PET = np.full((h, w), np.nan, np.float32)
    PET[out_ok] = ip(np.column_stack([Ta[out_ok], Tmrt[out_ok], v[out_ok]]))
    if mix:
        v_s = np.clip(v_open * 0.7, 0.5, 4.0)
        P_g = ip(np.column_stack([Ta[out_ok], Tmrt_g[out_ok], v_open[out_ok]]))
        P_s = ip(np.column_stack([Ta[out_ok], Tmrt_s[out_ok], v_s[out_ok]]))
        cc_ = ccov[out_ok]
        PET[out_ok] = cc_ * P_s + (1 - cc_) * P_g
        Tmrt = np.where(out_ok, ccov * Tmrt_s + (1 - ccov) * Tmrt_g, Tmrt).astype(np.float32)

    # neighbourhood fractions (features for the learning step)
    F = {}
    for rad in (25, 50, 100):
        kk = max(1, int(round(2 * rad / res)) | 1)
        for name, m in [("sealed", (cls == 1) | (cls == 9)), ("tree", cls == 4), ("lawn", cls == 2),
                        ("water", cls == 3), ("rail", cls == 5), ("bld", cls == 9), ("bush", cls == 6)]:
            F[f"f_{name}_{rad}"] = uniform_filter(m.astype(np.float32), kk)
    np.savez_compressed(a.out / f"features_{int(res)}m_{a.variant}{a.tag}.npz",
                        pet=PET, tmrt=Tmrt.astype(np.float32), ta=Ta.astype(np.float32), wind=v, svf_b=svf_b, svf=svf,
                        sun_p=sun_p.astype(np.float32), sun_g=sun_g.astype(np.float32), cls=cls, ndvi=ndvi, ndsm=ndsm,
                        vhm=vmax, lst=np.nan_to_num(lst, nan=np.nanmedian(lst)), lst_anom=lst_anom, elev=dtm,
                        bfrac=bfrac, fv=fv.astype(np.float32), dta_evap=dTa_evap.astype(np.float32),
                        d_in=d_in, d_out=d_out, logA=logA, dTg=dTg.astype(np.float32),
                        d_water=np.minimum(__import__("scipy.ndimage", fromlist=["x"]).distance_transform_edt(~water) * res, 2000).astype(np.float32),
                        **F)
    json.dump(dict(res=res, variant=a.variant, scenario=sc, sun=sun, K_LST=K_LST, DT_WATER=DT_WATER,
                   EVAP_LOCAL=EVAP_LOCAL, EVAP_NBH=EVAP_NBH, BUSH_W=BUSH_W, evap_scale=a.evap_scale, cfg=cfg if a.variant == "X" else None,
                   dTa_evap_pct=np.nanpercentile(dTa_evap, [1, 50, 99]).round(2).tolist()),
              open(a.out / f"meta_{int(res)}m_{a.variant}{a.tag}.json", "w"), indent=1)
    log("PET pct", np.nanpercentile(PET, [1, 25, 50, 75, 99]).round(1))


if __name__ == "__main__":
    main()
