"""
Bereitet das PET-Rohraster der Klimaanalyse St. Gallen (Meteotest, PALM-4U, 10 m, 2024)
fuer die GDB auf.

Quelle (Open Data, Nextcloud-Freigabe des Kantons SG):
  https://data.geo.sg.ch/s/RMgBWPofwkaCawf
  /Geodaten/2 - Natur und Umwelt/K - Atmosphaere, Luft, Klima/Klimaanalysekarten/
  Resultat_Klimaanalyse_StGallen_23.05.2024.zip -> daten/PET_PHYSIOLOGISCH_AEQUIVALENTE_TEMPERATUR.tif

Das Modellgebiet umfasst SG, AR, AI vollstaendig und GL zu ~86 % (plus Randgebiete in TG, ZH,
SZ, GR, FL, A, D). Fuer die GDB wird
  * auf SG+AR+AI+GL+GR (swissBOUNDARIES3D) zugeschnitten (GR: Projektpartner, ca. 486 km2 im Modellgebiet),
  * auf 0.1 degC gerundet (Dateigroesse < 100 MB fuer GitHub; die WMS-Rekonstruktionen der
    anderen Kantone haben 0.5 degC-Stufen),
  * NoData 9999 gesetzt.
Das ungerundete Gesamtraster bleibt in daten/raster_roh/pet_roh_sg_10m.tif (nicht versioniert).

Aufruf: python prepare_sg.py <roh.tif> <swissBOUNDARIES3D.gpkg> <out.tif>
"""
import sys

import numpy as np
import pyogrio
import rasterio
from rasterio.features import rasterize

src, gpkg, dst = sys.argv[1:4]
NR = [17, 15, 16, 8, 18]  # SG, AR, AI, GL, GR (GR: nur Raum Chur/Landquart/Praettigau im Modellgebiet)
with rasterio.open(src) as s:
    a = s.read(1)
    nod = s.nodata
    g = pyogrio.read_dataframe(gpkg, layer="tlm_kantonsgebiet", columns=["kantonsnummer"])
    m = rasterize(g[g.kantonsnummer.isin(NR)].geometry, out_shape=a.shape, transform=s.transform) == 1
    valid = m & (a != nod) & (a < 1e30)
    rows, cols = np.where(valid)
    r0, r1, c0, c1 = rows.min(), rows.max() + 1, cols.min(), cols.max() + 1
    out = np.where(valid, np.round(a, 1), 9999).astype(np.float32)[r0:r1, c0:c1]
    prof = s.profile.copy()
    prof.update(width=c1 - c0, height=r1 - r0, transform=s.window_transform(((r0, r1), (c0, c1))), nodata=9999.0,
                crs="EPSG:2056", tiled=True, blockxsize=512, blockysize=512, compress="deflate", predictor=1)
    tags = s.tags(1)
with rasterio.open(dst, "w", **prof) as d:
    d.write(out, 1)
    tags.update(KANTONE="SG, AR, AI, GL (~86 %), GR (Raum Chur/Landquart/Praettigau)", RUNDUNG="0.1 degC")
    d.update_tags(1, **tags)
print(dst, out.shape, int((out != 9999).sum()) / 1e4, "km2")
