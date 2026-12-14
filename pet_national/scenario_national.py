#!/usr/bin/env python3
"""Weather scenario for the national PET run: one common set of hot days for all of Switzerland, each station's own
14:00 values on those days, and an inverse-distance blend of the nearest stations for every point.

hotdays : a day counts as a national hot day when at >= 60 % of the lowland reference stations the pilot criterion
          holds (Tmax >= 25 °C, >= 95 % sunshine 06-14 UTC, mean wind 06-16 UTC <= 3 m/s). -> hot_days.csv
stations <canton number> : all SwissMetNet stations within 40 km of the canton (not 'crest' or 'pass' exposure, below
          1500 m, with global radiation); per station the median of the 11:50-12:10 UTC (14:00 CEST) values on the
          common days, plus the station's LST reference (150 m mean of the Landsat JJA mosaic). -> stations_<kt>.json
          and ta0_<kt>.tif: sea-level air temperature (Ta + lapse * station height), IDW of the 3 nearest stations,
          1 km grid over the canton bbox + 10 km (smooth field without tile seams).
blend <stations json> <x> <y> <out json> : scenario for a tile centre (IDW, 3 nearest stations, weights 1/d^2).
Data: MeteoSwiss Open Data, SwissMetNet 10-min values (data.geo.admin.ch, ch.meteoschweiz.ogd-smn).
Usage: scenario_national.py hotdays <dir> | stations <kt> <dir> | blend <stations json> <x> <y> <out json>"""
import sys, json, math, urllib.request
from pathlib import Path
import numpy as np, pandas as pd

URL = "https://data.geo.admin.ch/ch.meteoschweiz.ogd-smn/{s}/ogd-smn_{s}_t_{p}.csv"
META = "/home/user/data/pet2/src/meta_stations.csv"
REF = ["sma", "klo", "bas", "ber", "bus", "luz", "pay", "gve", "neu", "stg", "tae", "wyn"]
LAPSE = 0.0065
COLS = ["tre200s0", "pva200s0", "ure200s0", "fkl010z0", "gre000z0", "ods000z0", "oli000z0", "sre000z0", "prestas0", "dkl010z0"]


def load(stn, d):
    d = Path(d); fs = []
    for p in ("historical_2020-2029", "recent"):
        f = d / f"ogd-smn_{stn}_t_{p}.csv"
        if not f.exists():
            try:
                urllib.request.urlretrieve(URL.format(s=stn, p=p), f)
            except Exception as e:
                print(stn, p, "not available", e); continue
        fs.append(f)
    x = pd.concat([pd.read_csv(f, sep=";", encoding="latin1") for f in fs])
    x["t"] = pd.to_datetime(x.reference_timestamp, format="%d.%m.%Y %H:%M")
    x = x.drop_duplicates("t").set_index("t").sort_index()
    x = x[x.index.month.isin([6, 7, 8])]
    for c in COLS:
        x[c] = pd.to_numeric(x[c], errors="coerce") if c in x else np.nan
    return x[COLS]


def daily(x):
    day = x.groupby(x.index.date)
    morn = x.between_time("06:00", "14:00"); mday = x.between_time("06:00", "16:00")
    return pd.DataFrame({"tmax": day.tre200s0.max(), "sun": morn.groupby(morn.index.date).sre000z0.sum(),
                         "wind": mday.groupby(mday.index.date).fkl010z0.mean()})


def hotdays(d):
    ok = {}
    for s in REF:
        dd = daily(load(s, d)); ok[s] = (dd.tmax >= 25) & (dd.sun >= 0.95 * 480) & (dd.wind <= 3.0)
    t = pd.DataFrame(ok)
    share = t.sum(1) / t.notna().sum(1)
    days = share[share >= 0.6].index
    pd.Series(days, name="date").to_csv(Path(d) / "hot_days.csv", index=False)
    print(f"{len(days)} common hot days {min(days)} .. {max(days)}; per station {t.sum().to_dict()}")


def lst_ref(x, y):
    import rasterio
    from rasterio.windows import from_bounds
    from rasterio.warp import transform as wtr
    with rasterio.open("/home/user/data/output/lst_jja_mean_30m.tif") as s_:
        (ux,), (uy,) = wtr("EPSG:2056", s_.crs, [x], [y])
        w_ = from_bounds(ux - 75, uy - 75, ux + 75, uy + 75, s_.transform).round_offsets().round_lengths()
        v = s_.read(1, window=w_).astype(np.float32); v[v == s_.nodata] = np.nan
    return float(np.nanmean(v))


def stations(kt, d):
    import geopandas as gpd, rasterio
    from rasterio.transform import from_origin
    days = set(pd.to_datetime(pd.read_csv(Path(d) / "hot_days.csv").date).dt.date)
    g = gpd.read_file("/home/user/data/boundary/swissBOUNDARIES3D_1_5_LV95_LN02.gpkg", layer="tlm_kantonsgebiet")
    geom = g[g.kantonsnummer == kt].geometry.union_all()
    m = pd.read_csv(META, sep=";", encoding="latin1")
    m["d"] = [geom.distance(__import__("shapely").Point(e, n)) for e, n in
              zip(m.station_coordinates_lv95_east, m.station_coordinates_lv95_north)]
    m = m[(m.d <= 40000) & ~m.station_exposition_en.isin(["crest", "pass"]) & (m.station_height_masl < 1500)]
    out = []
    for _, r in m.iterrows():
        s = r.station_abbr.lower()
        try:
            x = load(s, d)
        except Exception as e:
            print(s, "skip", e); continue
        w = x.between_time("11:50", "12:10"); w = w[np.isin(w.index.date, list(days))]
        med = w.groupby(w.index.date).mean().median()
        if not all(np.isfinite(med[c]) for c in ["tre200s0", "pva200s0", "gre000z0", "fkl010z0"]):
            print(s, "missing variables, skipped"); continue
        wd = w.dkl010z0.dropna(); rad = np.radians(wd.values)
        out.append(dict(abbr=s, name=r.station_name, x=float(r.station_coordinates_lv95_east),
                        y=float(r.station_coordinates_lv95_north), alt=float(r.station_height_masl),
                        lat=float(r.station_coordinates_wgs84_lat), lon=float(r.station_coordinates_wgs84_lon),
                        n_days=int(w.groupby(w.index.date).ngroups), ta=float(med.tre200s0), ea_hpa=float(med.pva200s0),
                        rh=float(med.ure200s0), u10=float(med.fkl010z0), G=float(med.gre000z0),
                        D_meas=None if not np.isfinite(med.ods000z0) else float(med.ods000z0),
                        Lsky=None if not np.isfinite(med.oli000z0) else float(med.oli000z0),
                        p=None if not np.isfinite(med.prestas0) else float(med.prestas0),
                        wind_dir=float(np.degrees(np.arctan2(np.sin(rad).mean(), np.cos(rad).mean())) % 360) if len(rad) else None,
                        lst_ref=lst_ref(r.station_coordinates_lv95_east, r.station_coordinates_lv95_north)))
        print(s, {k: (round(v, 2) if isinstance(v, float) else v) for k, v in out[-1].items() if k in ("alt", "n_days", "ta", "G", "u10", "lst_ref")})
    # consistent radiation inputs for every station (otherwise the blend mixes measured and missing values and jumps
    # between tiles): longwave sky radiation = Brutsaert (1975) clear-sky value at the station x median ratio
    # measured/Brutsaert of the stations that measure it; diffuse = global x median diffuse fraction of measuring stations
    brut = lambda s_: 1.24 * (s_["ea_hpa"] / (s_["ta"] + 273.15)) ** (1 / 7) * 5.670374e-8 * (s_["ta"] + 273.15) ** 4
    kL = float(np.median([s_["Lsky"] / brut(s_) for s_ in out if s_["Lsky"] is not None]))
    kD = float(np.median([s_["D_meas"] / s_["G"] for s_ in out if s_["D_meas"] is not None]))
    for s_ in out:
        s_["Lsky_source"] = "measured" if s_["Lsky"] is not None else f"Brutsaert x {kL:.3f}"
        s_["D_source"] = "measured" if s_["D_meas"] is not None else f"G x {kD:.3f}"
        if s_["Lsky"] is None: s_["Lsky"] = kL * brut(s_)
        if s_["D_meas"] is None: s_["D_meas"] = kD * s_["G"]
    print("Lsky ratio measured/Brutsaert", round(kL, 3), "diffuse fraction", round(kD, 3))
    doys = [pd.Timestamp(t).dayofyear for t in days]
    res = dict(canton=kt, n_common_days=len(days), doy=int(np.median(doys)), lapse=LAPSE, stations=out)
    json.dump(res, open(Path(d) / f"stations_{kt}.json", "w"), indent=1)
    # sea-level Ta field, 1 km
    x0, y0, x1, y1 = geom.bounds
    x0, y0 = math.floor(x0 / 1000) * 1000 - 10000, math.floor(y0 / 1000) * 1000 - 10000
    x1, y1 = math.ceil(x1 / 1000) * 1000 + 10000, math.ceil(y1 / 1000) * 1000 + 10000
    W, H = int((x1 - x0) / 1000), int((y1 - y0) / 1000)
    a = np.zeros((H, W), np.float32)
    for i in range(H):
        for j in range(W):
            a[i, j] = blend(res, x0 + 500 + j * 1000, y1 - 500 - i * 1000)["ta_sl"]
    with rasterio.open(Path(d) / f"ta0_{kt}.tif", "w", driver="GTiff", width=W, height=H, count=1, dtype="float32",
                       crs="EPSG:2056", transform=from_origin(x0, y1, 1000, 1000)) as o:
        o.write(a, 1)
    print("ta0 field", a.min().round(2), a.max().round(2))


def blend(res, x, y, k=3):
    S = res["stations"]
    d = np.array([math.hypot(s["x"] - x, s["y"] - y) for s in S]); idx = np.argsort(d)[:k]
    w = 1 / np.maximum(d[idx], 1000.0) ** 2; w = w / w.sum()
    sel = [S[i] for i in idx]

    def wm(key, sub=None):
        v = [(wi, s[key]) for wi, s in zip(w, sel) if s[key] is not None]
        if not v:
            return None
        ww = np.array([a for a, _ in v]); return float(np.dot(ww / ww.sum(), [b for _, b in v]))
    ta_sl = float(np.dot(w, [s["ta"] + res["lapse"] * s["alt"] for s in sel]))
    p_sl = [(wi, s["p"] * math.exp(s["alt"] / 8434.0)) for wi, s in zip(w, sel) if s["p"] is not None]
    wdv = [(wi, s["wind_dir"]) for wi, s in zip(w, sel) if s["wind_dir"] is not None]
    wdir = None
    if wdv:
        rad = np.radians([b for _, b in wdv]); ww = np.array([a for a, _ in wdv])
        wdir = float(np.degrees(np.arctan2((ww * np.sin(rad)).sum(), (ww * np.cos(rad)).sum())) % 360)
    lat = float(np.dot(w, [s["lat"] for s in sel])); lon = float(np.dot(w, [s["lon"] for s in sel]))
    sc = dict(n_days=res["n_common_days"], doy=res["doy"], ta=ta_sl, ta_sl=ta_sl, station_alt=0.0,
              ea_hpa=wm("ea_hpa"), rh=wm("rh"), u10=wm("u10"), G=wm("G"), D_meas=wm("D_meas"), Lsky=wm("Lsky"),
              p_sl=float(np.dot(np.array([a for a, _ in p_sl]) / sum(a for a, _ in p_sl), [b for _, b in p_sl])) if p_sl else 1013.0,
              lat=lat, lon=lon, wind_dir=wdir, lst_ref=wm("lst_ref"),
              stations={s["abbr"]: round(float(wi), 3) for s, wi in zip(sel, w)})
    if sc["Lsky"] is None:   # clear-sky Brutsaert (1975), as in pet_model.scenario_from_station
        TK = ta_sl + 273.15
        sc["Lsky"] = 1.24 * (sc["ea_hpa"] / TK) ** (1 / 7) * 5.670374e-8 * TK ** 4
    return sc


if __name__ == "__main__":
    c = sys.argv[1]
    if c == "hotdays":
        hotdays(sys.argv[2])
    elif c == "stations":
        stations(int(sys.argv[2]), sys.argv[3])
    elif c == "blend":
        res = json.load(open(sys.argv[2])); x, y = float(sys.argv[3]), float(sys.argv[4]); zt = float(sys.argv[6]) if len(sys.argv) > 6 else 0.0
        sc = blend(res, x, y)
        sc["p"] = sc["p_sl"] * math.exp(-zt / 8434.0)   # pressure at the tile's mean ground height
        json.dump(sc, open(sys.argv[5], "w"), indent=1); print(sc["stations"], round(sc["ta_sl"], 2))
