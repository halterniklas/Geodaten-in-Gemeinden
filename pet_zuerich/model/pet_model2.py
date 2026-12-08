#!/usr/bin/env python3
"""PET physics at an arbitrary resolution (5, 10, 100 m ...) from the 2.5 m base stack (prep_layers.py),
with interchangeable data sources / weights ("variants"). Re-uses the radiation code of pet_model.py.

Variant A  vegetation = nDSM >= 2 m & Sentinel-2 NDVI >= 0.30 ; Ta = station + lapse      (= v1 of the report)
Variant B  trees = LFI lidar vegetation height model (>= 3 m) ; tracks (swissTLM3D) as own class
           with ballast parameters ; Ta = station + lapse
Variant C  as B, plus air temperature anomaly from Landsat 8/9 LST (JJA 2022-26):
           Ta += K_LST * (LST_150m - LST_station) ; water: Ta -= DT_WATER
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
    ap.add_argument("--variant", choices=["A", "B", "C"], required=True)
    ap.add_argument("--station-csv", nargs="+", required=True)
    ap.add_argument("--station", default="47.381003,8.567194,604,2685223,1248410")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(); a.out.mkdir(parents=True, exist_ok=True)
    lat, lon, alt, sx, sy = map(float, a.station.split(","))
    z = np.load(a.base); tr = z["transform"]
    f = int(round(a.res / 2.5)); res = 2.5 * f
    g = lambda k, how="mean": agg(z[k].astype(np.float32), f, how)

    dsm, dtm = g("dsm"), g("dtm")
    nodata = ~(np.isfinite(dsm) & np.isfinite(dtm))           # outside the downloaded tiles
    fill = float(np.nanmedian(dtm)); dtm = np.where(nodata, fill, dtm); dsm = np.where(nodata, dtm, dsm)
    ndsm = np.clip(dsm - dtm, 0, None)
    bfrac, wfrac, rfrac = g("building"), g("water"), g("rail")
    ndvi = np.nan_to_num(g("ndvi")); lst = g("lst")
    vcov = g("vhm_cover"); vmax = g("vhm_max", "max")
    building = bfrac >= 0.5
    water = (wfrac >= 0.5) & ~building
    if a.variant == "A":
        tree = (ndsm >= 2.0) & ~building & ~water & (ndvi >= 0.30)
        tree_h = np.where(tree, dsm, -1e4)
        rail = np.zeros_like(building)
    else:
        tree = (vcov >= 0.5) & ~building & ~water
        tree_h = np.where(tree, dtm + vmax, -1e4)
        rail = (rfrac >= 0.5) & ~building & ~tree & ~water
    elevated_struct = (ndsm >= 2.0) & ~building & ~tree & ~water & (ndvi < 0.30)
    obstacle = building | elevated_struct
    cls = np.ones(building.shape, np.uint8)                      # 1 sealed/open
    cls[(ndvi >= 0.45) & (ndsm < 2)] = 2                         # 2 lawn
    cls[rail] = 5                                                # 5 tracks
    cls[water] = 3; cls[tree] = 4; cls[building] = 9
    z0 = dtm.astype(np.float32)
    Hb = np.where(obstacle, dsm, dtm).astype(np.float32)
    Hv = tree_h.astype(np.float32)
    h, w = z0.shape
    log(f"res {res} m, grid {w}x{h}, variant {a.variant}",
        {k: round(float((cls == v).mean()) * 100, 1) for k, v in dict(sealed=1, lawn=2, water=3, tree=4, rail=5, bld=9).items()})

    n_az = 32 if res <= 10 else 16
    svf_b, svf_bv = sky_view_factors(Hb, Hv, z0, n_az, 200 if res <= 10 else 1000, res)
    svf_bv[tree] = 0.0
    svf = svf_bv + TAU_VEG * (svf_b - svf_bv)

    sc = scenario_from_station(a.station_csv, lat, lon, alt); sun = sun_and_partition(sc)
    sb, sv = sun_shadow(Hb, Hv, z0, sun["azi"], sun["elev"], res)
    sbp, svp = sun_shadow(Hb, Hv, z0 + 1.1, sun["azi"], sun["elev"], res)
    sv &= ~tree; svp &= ~tree
    sun_g = sb * np.where(sv, 1.0, TAU_VEG); sun_p = sbp * np.where(svp, 1.0, TAU_VEG)

    # air temperature
    Ta = (sc["ta"] - 0.0065 * (z0 - alt)).astype(np.float32)
    lst_anom = np.zeros_like(Ta)
    if a.variant == "C":
        k = max(1, int(round(150 / res)))
        lst_f = np.where(np.isfinite(lst), lst, 0); m = np.isfinite(lst).astype(np.float32)
        lst_s = uniform_filter(lst_f, k) / np.maximum(uniform_filter(m, k), 1e-3)
        lst_s[uniform_filter(m, k) < 0.2] = np.nan
        c, r = int((sx - tr[2]) / res), int((tr[5] - sy) / res)
        ref = np.nanmean(lst_s[max(r - 2, 0):r + 3, max(c - 2, 0):c + 3])
        lst_anom = np.nan_to_num(lst_s - ref)
        Ta = Ta + K_LST * lst_anom - DT_WATER * uniform_filter(water.astype(np.float32), max(1, int(round(50 / res))))
    TaK = Ta + 273.15

    # radiation -> Tmrt  (same scheme as pet_model.py)
    beta = math.radians(sun["elev"]); I, D = sun["I"], sun["D"]
    params = GROUND if a.variant == "A" else GROUND_B
    alb = np.full((h, w), params["paved"][0], np.float32); emi = np.full((h, w), params["paved"][1], np.float32)
    dTg = np.zeros((h, w), np.float32)
    for kcls, name in [(1, "paved"), (2, "grass"), (3, "water"), (4, "grass"), (5, "rail")]:
        if name not in params:
            continue
        al, em, tgk, tst, tmax = params[name]
        ph = math.sin(math.pi / 2 * (14.0 - sun["sunrise_local"]) / (tmax - sun["sunrise_local"]))
        m = cls == kcls; alb[m] = al; emi[m] = em; dTg[m] = max(tgk * sun["altmax"] + tst, 0) * max(ph, 0)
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

    # wind 1.1 m
    u_open = sc["u10"] * math.log(1.1 / 0.03) / math.log(10 / 0.03)
    oh = uniform_filter(np.where(obstacle | tree, np.where(tree, np.nan_to_num(Hv - z0), ndsm), 0).astype(np.float32),
                        max(1, int(round(100 / res))))
    v = u_open * np.sqrt(np.clip(svf_b, 0, 1)) / (1 + oh / 10.0)
    v[tree] *= 0.7; v = np.clip(v, 0.5, 4.0).astype(np.float32)

    # PET (LUT, exact MEMI values at nodes)
    ea = sc["ea_hpa"]; out_ok = ~building & ~nodata & np.isfinite(Ta) & np.isfinite(Tmrt) & np.isfinite(v)
    ta_n = np.linspace(np.nanmin(Ta[out_ok]) - 0.1, np.nanmax(Ta[out_ok]) + 0.1, 8)
    tm_n = np.arange(math.floor(np.nanmin(Tmrt[out_ok])) - 1, math.ceil(np.nanmax(Tmrt[out_ok])) + 2, 1.0)
    v_n = np.array([0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0])
    TA, TM, V = np.meshgrid(ta_n, tm_n, v_n, indexing="ij")
    RH = np.clip(100 * ea / (6.1078 * 10 ** (7.5 * TA / (237.3 + TA))), 1, 100)
    lut = np.asarray(pet_steady(tdb=TA.ravel(), tr=TM.ravel(), v=V.ravel(), rh=RH.ravel(), p_atm=sc["p"], **PERSON).pet)
    ip = RegularGridInterpolator((ta_n, tm_n, v_n), lut.reshape(TA.shape))
    PET = np.full((h, w), np.nan, np.float32)
    PET[out_ok] = ip(np.column_stack([Ta[out_ok], Tmrt[out_ok], v[out_ok]]))

    # neighbourhood fractions (features for the learning step)
    F = {}
    for rad in (25, 50, 100):
        kk = max(1, int(round(2 * rad / res)) | 1)
        for name, m in [("sealed", (cls == 1) | (cls == 9)), ("tree", cls == 4), ("lawn", cls == 2),
                        ("water", cls == 3), ("rail", cls == 5), ("bld", cls == 9)]:
            F[f"f_{name}_{rad}"] = uniform_filter(m.astype(np.float32), kk)
    np.savez_compressed(a.out / f"features_{int(res)}m_{a.variant}.npz",
                        pet=PET, tmrt=Tmrt.astype(np.float32), ta=Ta.astype(np.float32), wind=v, svf_b=svf_b, svf=svf,
                        sun_p=sun_p.astype(np.float32), sun_g=sun_g.astype(np.float32), cls=cls, ndvi=ndvi, ndsm=ndsm,
                        vhm=vmax, lst=np.nan_to_num(lst, nan=np.nanmedian(lst)), lst_anom=lst_anom, elev=dtm,
                        bfrac=bfrac, **F)
    json.dump(dict(res=res, variant=a.variant, scenario=sc, sun=sun, K_LST=K_LST, DT_WATER=DT_WATER),
              open(a.out / f"meta_{int(res)}m_{a.variant}.json", "w"), indent=1)
    log("PET pct", np.nanpercentile(PET, [1, 25, 50, 75, 99]).round(1))


if __name__ == "__main__":
    main()
