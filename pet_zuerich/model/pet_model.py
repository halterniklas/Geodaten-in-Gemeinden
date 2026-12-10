#!/usr/bin/env python3
"""
PET (Physiological Equivalent Temperature) map at 14:00 local time from primary open data.

A simplified SOLWEIG-type radiation model (Lindberg et al. 2008, 2016) plus the MEMI/PET
model (Hoeppe 1999, corrected by Walther & Goestchel 2018, via pythermalcomfort).
Only federal open data are used, so the method can be run for any Swiss municipality:

  geometry   swissSURFACE3D raster (DSM 0.5 m), swissALTI3D (DTM 0.5 m)
  buildings  swissTLM3D TLM_GEBAEUDE_FOOTPRINT
  water      swissTLM3D TLM_BODENBEDECKUNG (Objektart 5 Fliessgewaesser, 10 Stehende Gewaesser)
  vegetation Sentinel-2 L2A summer median NDVI (10 m, Copernicus) + nDSM
  weather    MeteoSwiss SMN 10-min data (Ta, RH/vapour pressure, wind, global radiation,
             incoming longwave, pressure) of a reference station; median of all clear, calm
             summer days (Tmax >= 25 degC) = "autochthonous summer day"

Steps
  1. grid (default 2.5 m, nested in the 5 m grid of the Kanton ZH FITNAH model)
  2. land cover: building / tree / grass / paved / water
  3. sky view factor (buildings+terrain opaque, vegetation with transmissivity tau)
  4. sun position, shadows for ground and for a standing person
  5. radiation fluxes from 6 directions -> mean radiant temperature Tmrt
  6. Ta (station + lapse rate), vapour pressure constant, wind at 1.1 m from station wind
  7. PET for the VDI 3787 standard person (35 y, male, 1.75 m, 75 kg, 0.9 clo, 80 W)
"""
import argparse, glob, json, math, time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pvlib
import rasterio
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.merge import merge
from rasterio.transform import Affine
from scipy.interpolate import RegularGridInterpolator
from scipy.ndimage import uniform_filter
from pythermalcomfort.models import pet_steady

SIGMA = 5.67e-8
# SOLWEIG ground cover scheme (Lindberg et al. 2016, landcoverclasses_2016a):
#            albedo, emissivity, TgK, Tstart, TmaxLST (h)
GROUND = {"paved": (0.20, 0.95, 0.37, -3.41, 15.0),
          "grass": (0.16, 0.94, 0.21, -3.38, 14.0),
          "water": (0.05, 0.98, 0.00, 0.00, 12.0)}
WALL = dict(albedo=0.20, emis=0.90, TgK=0.37, Tstart=-3.41, TmaxLST=15.0)
TAU_VEG = 0.03          # shortwave transmissivity of tree crowns (SOLWEIG default)
AK, EP = 0.70, 0.97     # absorption shortwave / emissivity of the human body
PERSON = dict(met=1.37, clo=0.9, position="standing", age=35, sex="male", weight=75, height=1.75)
CLASSES = {1: "paved", 2: "grass", 3: "water", 4: "tree", 9: "building"}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# ----------------------------------------------------------------------------------- inputs
def make_grid(area, res, edge_x, edge_y):
    xmin, ymin, xmax, ymax = area.bounds
    x0 = edge_x + math.floor((xmin - edge_x) / 5.0) * 5.0
    x1 = edge_x + math.ceil((xmax - edge_x) / 5.0) * 5.0
    y0 = edge_y + math.floor((ymin - edge_y) / 5.0) * 5.0
    y1 = edge_y + math.ceil((ymax - edge_y) / 5.0) * 5.0
    w, h = int(round((x1 - x0) / res)), int(round((y1 - y0) / res))
    return Affine(res, 0, x0, 0, -res, y1), h, w


def mosaic(files, tr, h, w, resampling, nodata=None):
    srcs = [rasterio.open(f) for f in files]
    bounds = (tr.c, tr.f - h * tr.a, tr.c + w * tr.a, tr.f)
    arr, mtr = merge(srcs, bounds=bounds, nodata=nodata)
    for s in srcs:
        s.close()
    out = np.zeros((arr.shape[0], h, w), np.float32)
    from rasterio.warp import reproject
    for b in range(arr.shape[0]):
        reproject(arr[b].astype(np.float32), out[b], src_transform=mtr, src_crs="EPSG:2056",
                  dst_transform=tr, dst_crs="EPSG:2056", resampling=resampling,
                  src_nodata=nodata, dst_nodata=np.nan)
    return out


def scenario_from_station(csv_files, lat, lon, station_alt):
    d = pd.concat([pd.read_csv(f, sep=";", encoding="latin1") for f in csv_files])
    d["t"] = pd.to_datetime(d.reference_timestamp, format="%d.%m.%Y %H:%M")
    d = d.drop_duplicates("t").set_index("t").sort_index()
    d = d[d.index.month.isin([6, 7, 8])]
    cols = ["tre200s0", "pva200s0", "ure200s0", "fkl010z0", "gre000z0", "ods000z0", "oli000z0", "sre000z0", "prestas0"]
    wd = pd.to_numeric(d["dkl010z0"], errors="coerce") if "dkl010z0" in d else None
    d = d[cols].apply(pd.to_numeric, errors="coerce")
    day = d.groupby(d.index.date)
    morn = d.between_time("06:00", "14:00"); mday = d.between_time("06:00", "16:00")
    s = pd.DataFrame({"tmax": day.tre200s0.max(),
                      "sun": morn.groupby(morn.index.date).sre000z0.sum(),
                      "wind": mday.groupby(mday.index.date).fkl010z0.mean()})
    # 14:00 CEST = 12:00 UTC (MeteoSwiss timestamps are UTC)
    w = d.between_time("11:50", "12:10"); s = s.join(w.groupby(w.index.date).mean())
    sel = s[(s.tmax >= 25) & (s.sun >= 0.95 * 480) & (s.wind <= 3.0)]
    wind_max = 3.0
    if len(sel) < 30:   # Alpine valley stations (e.g. Chur): regular afternoon valley wind; the calm-day criterion would
        wind_max = 4.5   # keep only a few foehn days, so it is relaxed (ZH, BL, NE stations have > 150 days and are unchanged)
        sel = s[(s.tmax >= 25) & (s.sun >= 0.95 * 480) & (s.wind <= wind_max)]
    med = sel.median(numeric_only=True)
    if np.isnan(med.oli000z0):   # station without longwave measurement: clear-sky Brutsaert (1975) emissivity
        TK = med.tre200s0 + 273.15
        med["oli000z0"] = 1.24 * (med.pva200s0 / TK) ** (1 / 7) * 5.670374e-8 * TK ** 4
    doy = int(np.median([pd.Timestamp(x).dayofyear for x in sel.index]))
    wdir = None
    if wd is not None:   # circular mean wind direction (from) at 11:50-12:10 UTC on the selected days
        ww = wd.between_time("11:50", "12:10"); ww = ww[np.isin(ww.index.date, sel.index)].dropna()
        rad = np.radians(ww.values); wdir = float(np.degrees(np.arctan2(np.sin(rad).mean(), np.cos(rad).mean())) % 360)
    return dict(n_days=int(len(sel)), wind_max_criterion=wind_max, first=str(sel.index.min()), last=str(sel.index.max()), doy=doy,
                ta=float(med.tre200s0), ea_hpa=float(med.pva200s0), rh=float(med.ure200s0),
                u10=float(med.fkl010z0), G=float(med.gre000z0),
                D_meas=None if np.isnan(med.ods000z0) else float(med.ods000z0),
                Lsky=float(med.oli000z0), p=float(med.prestas0), lat=lat, lon=lon,
                station_alt=station_alt, wind_dir=wdir)


def sun_and_partition(sc):
    t = pd.Timestamp("2025-01-01 12:00", tz="UTC") + pd.Timedelta(days=sc["doy"] - 1)
    sp = pvlib.solarposition.get_solarposition(t, sc["lat"], sc["lon"], altitude=sc["station_alt"])
    elev = float(sp.apparent_elevation.iloc[0]); azi = float(sp.azimuth.iloc[0])
    day = pd.date_range(t.normalize(), periods=24 * 60, freq="1min", tz="UTC")
    spd = pvlib.solarposition.get_solarposition(day, sc["lat"], sc["lon"])
    up = spd.index[spd.apparent_elevation > 0]
    sunrise_local = (up[0].hour + up[0].minute / 60) + 2.0        # CEST
    altmax = float(spd.apparent_elevation.max())
    i0 = 1361.0 * (1 + 0.033 * math.cos(2 * math.pi * sc["doy"] / 365))
    sinb = math.sin(math.radians(elev))
    kt = sc["G"] / (i0 * sinb)
    if sc["D_meas"] is not None:
        D = sc["D_meas"]; src = "measured"
    else:  # Erbs et al. (1982) diffuse fraction
        kd = 0.165 if kt > 0.8 else 0.9511 - 0.1604 * kt + 4.388 * kt**2 - 16.638 * kt**3 + 12.336 * kt**4
        D = kd * sc["G"]; src = f"Erbs (kt={kt:.2f})"
    I = (sc["G"] - D) / sinb
    return dict(elev=elev, azi=azi, altmax=altmax, sunrise_local=sunrise_local, kt=kt, D=D, I=I,
                diffuse_source=src)


# ----------------------------------------------------------------------------- geometry
def shift(a, dr, dc, fill):
    """b[r, c] = a[r + dr, c + dc]"""
    h, w = a.shape
    b = np.full_like(a, fill)
    rs, re_ = max(0, -dr), min(h, h - dr)
    cs, ce = max(0, -dc), min(w, w - dc)
    if rs < re_ and cs < ce:
        b[rs:re_, cs:ce] = a[rs + dr:re_ + dr, cs + dc:ce + dc]
    return b


def distances(res, rmax):
    d = list(np.arange(res, 50 + 1e-6, res)) + list(np.arange(50 + 2 * res, rmax + 1e-6, 2 * res))
    return np.array(d)


def horizon_max_tan(Hb, Hv, z0, azi_deg, dist, res):
    """max tan(elevation angle) of obstacles along azimuth for opaque (Hb) and vegetation (Hv)."""
    a = math.radians(azi_deg)
    tb = np.zeros_like(z0); tv = np.zeros_like(z0)
    for d in dist:
        dr = int(round(-math.cos(a) * d / res)); dc = int(round(math.sin(a) * d / res))
        dd = math.hypot(dr, dc) * res
        if dd == 0:
            continue
        np.maximum(tb, (shift(Hb, dr, dc, -1e4) - z0) / dd, out=tb)
        np.maximum(tv, (shift(Hv, dr, dc, -1e4) - z0) / dd, out=tv)
    return tb, tv


def sky_view_factors(Hb, Hv, z0, n_az, rmax, res):
    dist = distances(res, rmax)
    svf_b = np.zeros_like(z0); svf_bv = np.zeros_like(z0)
    for k in range(n_az):
        az = 360.0 * k / n_az
        tb, tv = horizon_max_tan(Hb, Hv, z0, az, dist, res)
        tbv = np.maximum(tb, tv)
        svf_b += 1.0 / (1.0 + tb**2)          # cos^2(h) = 1 - sin^2(h)
        svf_bv += 1.0 / (1.0 + tbv**2)
        if k % 8 == 7:
            log(f"  svf azimuth {k + 1}/{n_az}")
    return svf_b / n_az, svf_bv / n_az


def sun_shadow(Hb, Hv, z0, azi, elev, res, rmax=400):
    """1 = sunlit, 0 = shaded by buildings/terrain; vegetation shadow returned separately."""
    tanb = math.tan(math.radians(elev))
    a = math.radians(azi)
    sb = np.ones_like(z0, dtype=bool); sv = np.ones_like(z0, dtype=bool)
    hmax = float(np.nanmax(Hb) - np.nanmin(z0))
    for d in distances(res, min(rmax, hmax / tanb + res)):
        dr = int(round(-math.cos(a) * d / res)); dc = int(round(math.sin(a) * d / res))
        dd = math.hypot(dr, dc) * res
        sb &= ~((shift(Hb, dr, dc, -1e4) - z0) > dd * tanb)
        sv &= ~((shift(Hv, dr, dc, -1e4) - z0) > dd * tanb)
    return sb, sv


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--bfs", type=int, default=261)
    ap.add_argument("--boundary", required=True)
    ap.add_argument("--tlm", required=True)
    ap.add_argument("--station-csv", nargs="+", required=True)
    ap.add_argument("--station", default="47.381003,8.567194,604")  # Zuerich/Fluntern lat,lon,alt (MeteoSwiss meta)
    ap.add_argument("--ndvi", required=True, help="NDVI GeoTIFF (EPSG:2056), see sentinel2_ndvi.py")
    ap.add_argument("--res", type=float, default=2.5)
    ap.add_argument("--buffer", type=float, default=300)
    ap.add_argument("--edge", default="2668147.5,1284442.5", help="pixel edge of 5 m reference grid")
    ap.add_argument("--n-azimuth", type=int, default=32)
    ap.add_argument("--svf-radius", type=float, default=200)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--ta-calib", type=Path, help="JSON from calibrate_ta.py: land-cover Ta correction")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    lat, lon, alt = map(float, a.station.split(","))
    ex, ey = map(float, a.edge.split(","))

    # ---- 1 grid
    g = gpd.read_file(a.boundary, layer="tlm_hoheitsgebiet")
    city = g[g.bfs_nummer == a.bfs].geometry.force_2d().union_all()
    tr, h, w = make_grid(city.buffer(a.buffer), a.res, ex, ey)
    log(f"grid {w} x {h} @ {a.res} m")
    prof = dict(driver="GTiff", height=h, width=w, count=1, crs="EPSG:2056", transform=tr,
                compress="deflate", tiled=True, blockxsize=512, blockysize=512)

    def save(name, arr, dtype="float32", nodata=-9999):
        p = prof | dict(dtype=dtype, nodata=nodata, predictor=3 if dtype.startswith("float") else 2)
        with rasterio.open(a.out / f"{name}.tif", "w", **p) as dst:
            dst.write(np.where(np.isfinite(arr), arr, nodata).astype(dtype) if dtype.startswith("float") else arr.astype(dtype), 1)

    # ---- 2 inputs & land cover
    cache = a.out / "cache_dsm_dtm.npz"
    if cache.exists():
        z = np.load(cache); dsm, dtm = z["dsm"], z["dtm"]
    else:
        dsm = mosaic(sorted(glob.glob(str(a.data / "dsm/*.tif"))), tr, h, w, Resampling.average, -9999)[0]
        dtm = mosaic(sorted(glob.glob(str(a.data / "dtm/*.tif"))), tr, h, w, Resampling.average, -9999)[0]
        np.savez(cache, dsm=dsm, dtm=dtm)
    ndvi = np.full((h, w), np.nan, np.float32)
    with rasterio.open(a.ndvi) as src:
        from rasterio.warp import reproject
        reproject(rasterio.band(src, 1), ndvi, dst_transform=tr, dst_crs="EPSG:2056",
                  resampling=Resampling.bilinear, dst_nodata=np.nan)
    log("rasters loaded")
    ndsm = np.clip(np.nan_to_num(dsm - dtm), 0, None)
    bbox = city.buffer(a.buffer).bounds
    bld = gpd.read_file(a.tlm, layer="TLM_GEBAEUDE_FOOTPRINT", bbox=bbox)
    bc = gpd.read_file(a.tlm, layer="TLM_BODENBEDECKUNG", bbox=bbox)
    building = rasterize(((geom, 1) for geom in bld.geometry), (h, w), transform=tr, fill=0, dtype="uint8").astype(bool)
    water = rasterize(((geom, 1) for geom in bc[bc.OBJEKTART.isin([5, 10])].geometry), (h, w),
                      transform=tr, fill=0, dtype="uint8").astype(bool)
    ndvi = np.nan_to_num(ndvi, nan=0.0)
    green_tree = ndvi >= 0.30      # 10 m pixels: crowns over streets are mixed with asphalt
    green_low = ndvi >= 0.45
    elevated = ndsm >= 2.0
    tree = elevated & ~building & green_tree & ~water
    obstacle = building | (elevated & ~green_tree & ~water)     # roofs + non-green structures
    cls = np.full((h, w), 1, np.uint8)                           # paved / sealed / bare
    cls[green_low & ~elevated] = 2
    cls[water & ~elevated] = 3
    cls[tree] = 4
    cls[building] = 9
    save("landcover", cls, "uint8", 0)
    log("land cover:", {CLASSES[k]: round(float((cls == k).mean()) * 100, 1) for k in CLASSES})

    # heights for ray casting
    z0 = dtm.astype(np.float32)
    Hb = np.where(obstacle, dsm, dtm).astype(np.float32)     # terrain + buildings/structures
    Hv = np.where(tree, dsm, -1e4).astype(np.float32)        # vegetation crowns

    # ---- 3 sky view factors
    t0 = time.time()
    svf_b, svf_bv = sky_view_factors(Hb, Hv, z0, a.n_azimuth, a.svf_radius, a.res)
    svf_bv[tree] = 0.0                                       # standing under the crown
    svf = svf_bv + TAU_VEG * (svf_b - svf_bv)                 # vegetation partly transparent
    save("svf_buildings", svf_b); save("svf_total", svf)
    log(f"svf done ({time.time() - t0:.0f} s)")

    # ---- 4 meteorology, sun, shadows
    sc = scenario_from_station(a.station_csv, lat, lon, alt)
    sun = sun_and_partition(sc)
    log("scenario", json.dumps(sc), json.dumps(sun))
    sb, sv = sun_shadow(Hb, Hv, z0, sun["azi"], sun["elev"], a.res)          # ground
    sbp, svp = sun_shadow(Hb, Hv, z0 + 1.1, sun["azi"], sun["elev"], a.res)  # person (1.1 m)
    sv &= ~tree; svp &= ~tree
    sun_g = sb * np.where(sv, 1.0, TAU_VEG)                  # beam fraction reaching ground
    sun_p = sbp * np.where(svp, 1.0, TAU_VEG)                # beam fraction reaching person
    save("sunlit_person", sun_p)

    # ---- 5 radiation -> Tmrt
    beta = math.radians(sun["elev"]); I, D = sun["I"], sun["D"]
    lapse = -0.0065
    Ta = (sc["ta"] + lapse * (z0 - alt)).astype(np.float32)
    if a.ta_calib:
        cal = json.load(open(a.ta_calib)); sz = int(2 * cal["radius_m"] / a.res) + 1
        frac = lambda m: uniform_filter(m.astype(np.float32), sz)
        dTa = cal["c0"] + cal["sealed"] * frac((cls == 1) | (cls == 9)) + cal["tree"] * frac(cls == 4) \
            + cal["water"] * frac(cls == 3)
        Ta = (Ta + dTa).astype(np.float32)
        log("Ta land-cover correction applied", {k: round(v, 2) for k, v in cal.items() if isinstance(v, float)})
    TaK = Ta + 273.15
    hour_local = 14.0
    alb = np.full((h, w), GROUND["paved"][0], np.float32); emi = np.full((h, w), GROUND["paved"][1], np.float32)
    dTg = np.zeros((h, w), np.float32)
    for k, name in [(1, "paved"), (2, "grass"), (3, "water"), (4, "grass")]:
        al, em, tgk, tst, tmax = GROUND[name]
        m = cls == k
        phase = math.sin(math.pi / 2 * (hour_local - sun["sunrise_local"]) / (tmax - sun["sunrise_local"]))
        amp = max(tgk * sun["altmax"] + tst, 0.0) * max(phase, 0.0)
        alb[m] = al; emi[m] = em; dTg[m] = amp
    Tg = TaK + dTg * sun_g                                   # shaded ground ~ air temperature
    phase_w = math.sin(math.pi / 2 * (hour_local - sun["sunrise_local"]) / (WALL["TmaxLST"] - sun["sunrise_local"]))
    dTw = max(WALL["TgK"] * sun["altmax"] + WALL["Tstart"], 0) * phase_w
    TwK = TaK + 0.5 * dTw                                     # ~half of the visible wall area sunlit
    f_bld = 1.0 - svf_b                                       # sky hidden by buildings/terrain
    f_veg = np.clip(svf_b - svf, 0, 1)                        # sky hidden by vegetation

    K_wall = f_bld * WALL["albedo"] * (D * 0.5 + 0.25 * I * math.cos(beta))
    Kdown = D * svf + K_wall
    Kup = alb * (I * math.sin(beta) * sun_g + D * svf + K_wall)
    Klat = 0.5 * (D * svf + K_wall) + 0.5 * Kup
    Ldown = svf * sc["Lsky"] + f_bld * WALL["emis"] * SIGMA * TwK**4 + f_veg * 0.98 * SIGMA * TaK**4
    Lup = emi * SIGMA * Tg**4 + (1 - emi) * Ldown
    Llat = 0.5 * Ldown + 0.5 * Lup
    fp = 0.308 * math.cos(beta * (1 - sun["elev"] ** 2 / 48402.0))
    Sstr = AK * (0.06 * (Kdown + Kup) + 0.88 * Klat) + EP * (0.06 * (Ldown + Lup) + 0.88 * Llat) \
        + AK * fp * I * sun_p
    Tmrt = (Sstr / (EP * SIGMA)) ** 0.25 - 273.15
    Tmrt[cls == 9] = np.nan
    save("tmrt", Tmrt); save("ta", Ta)
    log("Tmrt percentiles", np.nanpercentile(Tmrt, [1, 25, 50, 75, 99]).round(1))

    # ---- 6 wind at 1.1 m: log profile in the open, reduced by surrounding obstacles
    z0_open = 0.03
    u_open = sc["u10"] * math.log(1.1 / z0_open) / math.log(10 / z0_open)
    obst_h = uniform_filter(np.where(obstacle | tree, ndsm, 0).astype(np.float32), size=int(100 / a.res))
    shelter = np.sqrt(np.clip(svf_b, 0, 1))                   # canyon / courtyard sheltering
    v = u_open * shelter / (1 + obst_h / 10.0)
    v[tree] *= 0.7
    v = np.clip(v, 0.5, None).astype(np.float32)
    save("wind_1p1m", v)

    # ---- 7 PET via lookup table (exact pythermalcomfort values at grid nodes)
    ea = sc["ea_hpa"]
    ta_n = np.linspace(np.nanmin(Ta) - 0.1, np.nanmax(Ta) + 0.1, 6)
    tm_n = np.arange(math.floor(np.nanmin(Tmrt)) - 1, math.ceil(np.nanmax(Tmrt)) + 2, 1.0)
    v_n = np.array([0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0])
    TA, TM, V = np.meshgrid(ta_n, tm_n, v_n, indexing="ij")
    es = 6.1078 * 10 ** (7.5 * TA / (237.3 + TA))
    RH = np.clip(100 * ea / es, 1, 100)
    pet_lut = pet_steady(tdb=TA.ravel(), tr=TM.ravel(), v=V.ravel(), rh=RH.ravel(), p_atm=sc["p"], **PERSON).pet
    interp = RegularGridInterpolator((ta_n, tm_n, v_n), np.asarray(pet_lut).reshape(TA.shape))
    ok = np.isfinite(Tmrt)
    PET = np.full((h, w), np.nan, np.float32)
    PET[ok] = interp(np.column_stack([Ta[ok], Tmrt[ok], np.clip(v[ok], 0.5, 4.0)]))
    save("pet", PET)
    meta = dict(scenario=sc, sun=sun, person=PERSON, tau_veg=TAU_VEG, ground=GROUND, wall=WALL,
                res=a.res, n_azimuth=a.n_azimuth, svf_radius=a.svf_radius, u_open_1p1m=u_open,
                grid=dict(width=w, height=h, transform=list(tr)[:6]))
    json.dump(meta, open(a.out / "run_meta.json", "w"), indent=1)
    log("PET percentiles", np.nanpercentile(PET, [1, 25, 50, 75, 99]).round(1))


if __name__ == "__main__":
    main()
