#!/usr/bin/env python3
"""Weather-model forcing for variant 'E7-grid': spatial field of the 2 m air-temperature maximum relative to the
reference station on the scenario days, from the MeteoSwiss spatial climate analysis TmaxD (1 km, daily,
open data: STAC collection ch.meteoschweiz.ogd-surface-derived-grid, files tmaxd_ch01r.swiss.lv95_*.nc).
(The MeteoSwiss NWP analyses KENDA-CH1 / ICON-CH1 are open data only for the last 24 h, so they cannot describe past
summer days; TmaxD is the official gridded analysis of station data with terrain/land-use predictors, Frei 2014.)

Scenario days = the same clear, calm, hot days (Tmax >= 25 °C, sunshine >= 95 %, wind <= 3 m/s, JJA 2020-2026) that
pet_model.scenario_from_station selects from the station. Output: dT(cell) = median over these days of
TmaxD(cell) - TmaxD(station), GeoTIFF in LV95 at 1 km, cropped to the bbox + 10 km.
Usage: make_tgrid.py <station E> <station N> <xmin> <ymin> <xmax> <ymax> <out.tif> <station csv> [<station csv> ...]"""
import sys, glob
import numpy as np, pandas as pd, xarray as xr, rasterio
from rasterio.transform import from_origin
from scipy.interpolate import RegularGridInterpolator

sE, sN = float(sys.argv[1]), float(sys.argv[2]); xmin, ymin, xmax, ymax = map(float, sys.argv[3:7]); out = sys.argv[7]
d = pd.concat([pd.read_csv(f, sep=";", encoding="latin1") for f in sys.argv[8:]])
d["t"] = pd.to_datetime(d.reference_timestamp, format="%d.%m.%Y %H:%M")
d = d.drop_duplicates("t").set_index("t").sort_index(); d = d[d.index.month.isin([6, 7, 8])]
d = d[["tre200s0", "fkl010z0", "sre000z0"]].apply(pd.to_numeric, errors="coerce")
day = d.groupby(d.index.date); morn = d.between_time("06:00", "14:00"); mday = d.between_time("06:00", "16:00")
s = pd.DataFrame({"tmax": day.tre200s0.max(), "sun": morn.groupby(morn.index.date).sre000z0.sum(),
                  "wind": mday.groupby(mday.index.date).fkl010z0.mean()})
sel = s[(s.tmax >= 25) & (s.sun >= 0.95 * 480) & (s.wind <= 3.0)]
if len(sel) < 30:                                   # same relaxation as pet_model.scenario_from_station (valley wind)
    sel = s[(s.tmax >= 25) & (s.sun >= 0.95 * 480) & (s.wind <= 4.5)]
days = pd.to_datetime(sel.index)
print("scenario days", len(days), days.min().date(), days.max().date())
parts = []
for f in sorted(glob.glob("/home/user/data/metgrid/*tmaxd*.nc")):
    x = xr.open_dataset(f)[["TmaxD"]]
    x = x.sel(time=x.time.isin(days.values))
    if x.sizes["time"]: parts.append(x.load())
ds = xr.concat(parts, "time")
sub = ds.TmaxD.sel(E=slice(xmin - 10000, xmax + 10000), N=slice(ymin - 10000, ymax + 10000)).load()
full = ds.TmaxD.sel(E=slice(sE - 3000, sE + 3000), N=slice(sN - 3000, sN + 3000)).load()
print("days found in grid", sub.sizes["time"])
st = np.array([RegularGridInterpolator((full.N.values, full.E.values), full.values[k])((sN, sE)) for k in range(full.sizes["time"])])
dT = np.nanmedian(sub.values - st[:, None, None], axis=0).astype(np.float32)
E, N = sub.E.values, sub.N.values                           # cell centres, N ascending
res = float(E[1] - E[0])
a = dT[::-1]                                                 # north up
with rasterio.open(out, "w", driver="GTiff", width=a.shape[1], height=a.shape[0], count=1, dtype="float32", crs="EPSG:2056",
                   transform=from_origin(E[0] - res / 2, N[-1] + res / 2, res, res), nodata=np.nan) as o:
    o.write(a, 1)
print("dT percentiles", np.nanpercentile(dT, [1, 25, 50, 75, 99]).round(2), "station TmaxD median", float(np.median(st)))
