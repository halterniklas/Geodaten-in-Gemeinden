# Nächste Session: Landeslauf PET Schweiz

Diese Datei erlaubt es, in einer neuen Cloud-Session dort weiterzumachen, wo der Pilot (Dezember 2026) aufgehört hat.
Ergebnisse des Pilots: `README.md`. Speicher-Regeln: `/CLAUDE.md`.

## Vor dem Start (einmalig, durch den Benutzer)

1. Der **Microsoft-365-Connector** muss in claude.ai verbunden sein (Einstellungen → Connectors). Dann eine **neue**
   Session starten; Connectoren werden nur beim Start geladen.
2. Die Session auf dem Repo `halterniklas/Geodaten-in-Gemeinden` starten. Falls der Zweig
   `claude/clever-bardeen-kx98e1` noch nicht in `main` gemerged ist, im Prompt den Zweig nennen (siehe unten).

## Start-Prompt (zum Einfügen)

```
Wir setzen das PET-Projekt fort. Lies zuerst CLAUDE.md, pet_pilot/README.md und pet_pilot/NEXT_SESSION.md
(Zweig claude/clever-bardeen-kx98e1, falls noch nicht in main).

1. Prüfe den Microsoft-365-Connector: finde den Ordner PET-Modell (sharepoint_folder_search) und lies den
   Unterordner pilot_2026-12. Schreibe keine IDs oder Web-Adressen ins Repo.
2. Erzeuge die Pilot-Daten neu (Abschnitt "Pilot neu erzeugen" in NEXT_SESSION.md), soweit für den Lauf nötig.
3. Plane den Landeslauf nach Abschnitt "Plan Landeslauf". Frag mich vor dem Start nach offenen Punkten,
   rechne zuerst einen Kanton durch und zeig mir das Ergebnis.
4. Lade fertige Karten pro Kanton (GeoTIFF, unter 7 MB je Datei, sonst Kacheln) in PET-Modell/<Lauf-Name> hoch.
   Skripte, Berichte und kleine Tabellen kommen ins Repo.
```

## Pilot neu erzeugen

Alle Zwischendaten liegen unter `/home/user/data` und gehen verloren, wenn der Container endet. Reihenfolge:

1. **Zürich und Münchenstein** (Trainingsorte):
   `pet_zuerich/model/RECREATE_INTERMEDIATES.md` (Zürich: `pet4/base_lrk.npz`, Punkte `pet5/ens`) und
   `pet_muenchenstein/DATA_CATALOG.md` (Münchenstein: `mst/base_lrk.npz`, Punkte `mst/ens`).
2. **Neuchâtel und Chur, Eingangsdaten** (in `/home/user/data/pilot`):
   ```
   python pet_pilot/download_bbox.py 2557000 1201000 2566000 1208000 ne
   python pet_pilot/download_bbox.py 2756000 1188000 2762000 1194500 chur
   python pet_pilot/fetch_pet_ne.py 2557005 1201005 2565995 1207995 /home/user/data/pilot/ne/ref
   python pet_pilot/prep_area2.py ne 6458 2557005 1201005 2565995 1207995 ne/ref pet_ne ne/base
   python pet_pilot/prep_area2.py chur 3901 2756000 1188000 2762000 1194500 none none chur/base
   ```
   Habitat Map (BAFU Lebensraumkarte) pro Kanton von
   `https://data.geo.admin.ch/ch.bafu.lebensraumkarte-schweiz/lebensraumkarte-schweiz_<kt>/lebensraumkarte-schweiz_<kt>_2056.gdb.zip`
   (`<kt>` = `ne`, `gr`, `ow`; ZIP entpacken), dann
   `python pet_zuerich/model/prep_lrk.py <HabitatMap.gdb> <ort>/base.npz <ort>/base_lrk.npz`.
3. **Stationsdaten** (SwissMetNet, Stundenwerte) für NEU und CHU:
   `https://data.geo.admin.ch/ch.meteoschweiz.ogd-smn/<stn>/ogd-smn_<stn>_t_historical_2020-2029.csv` und
   `..._t_recent.csv`.
4. **Wetterfeld TmaxD** (MeteoSwiss Gitteranalyse, 1 km) nach `/home/user/data/metgrid`:
   `https://data.geo.admin.ch/ch.meteoschweiz.ogd-surface-derived-grid/archive-ch/ogd-surface-derived-grid-archive.tmaxd_ch01r.swiss.lv95_<JJJJ>0101000000_<JJJJ>1231000000.nc`
   für 2020–2025, das laufende Jahr monatlich (`ogd-surface-derived-grid-last…`, Liste über die STAC-Sammlung
   `ch.meteoschweiz.ogd-surface-derived-grid`). Dann pro Ort:
   ```
   python pet_pilot/make_tgrid.py <Station E> <Station N> <xmin> <ymin> <xmax> <ymax> <out.tif> <Station-CSVs>
   ```
   (Koordinaten der Orte und Stationen: `SITES` in `run_pilot.py`.)
5. **Engelberg (v8, alpin)**: Kantonskarte OW von geodienste.ch (5 m, aus den Farben decodiert), Station ENG:
   ```
   python pet_pilot/fetch_pet_geodienste.py ow 2671500 1183500 2677500 1188000 5 /home/user/data/pilot/eng/ref pet_ow
   python pet_pilot/download_bbox.py 2671500 1183500 2677500 1188000 eng
   python pet_zuerich/model/sentinel2_ndvi.py 2671500 1183500 2677500 1188000 2025-06-15/2025-08-31 eng/ndvi_s2_2025.tif 5 5
   python pet_pilot/prep_area2.py eng 1402 2671509 1183592 2677409 1187992 eng/ref pet_ow eng/base
   python pet_zuerich/model/prep_lrk.py lrk_ow/HabitatMap_v1_2_20251211_OW.gdb eng/base.npz eng/base_lrk.npz
   python pet_pilot/make_tgrid.py 2674162 1186069 2671500 1183500 2677500 1188000 eng/tgrid_dT.tif ogd-smn_eng_t_*.csv
   ```
   Sentinel-2-NDVI (`sentinel2_ndvi.py`) braucht jeder neue Ort, auch NE und Chur (fehlte oben).
   Dann `python pet_pilot/run_v8.py <stage>` für `points`, `variants`, `select`, `engtest`, `ens`, `grid`, `final`
   und `v8_figures.py` (etwa 2 Stunden).
6. **Pilot rechnen**: `python pet_pilot/run_pilot.py <stage>` für `variants`, `select`, `ens`, `grid`, `nepoints`,
   `final` (nacheinander, nicht parallel: alle Stufen schreiben `pilot_results.json`), dann `pilot_figures.py`.
   Dauer etwa 2 Stunden. Lange Läufe mit `setsid nohup … & disown` starten.

## Neuer Container: Grunddaten und Pakete

Ein neuer Cloud-Container hat weder `/home/user/data` noch die Python-Pakete. Aufbau (getestet am 15.12.2026,
rund 30 Minuten, davon etwa 20 Minuten Landsat-LST; Python 3.13):

```
pip install rasterio geopandas pyogrio shapely pyproj scipy pandas numpy xarray netCDF4 pvlib pythermalcomfort \
            planetary-computer pystac-client pillow matplotlib scikit-learn
mkdir -p /home/user/data/{boundary,areal,pet2/src/tlm,output,dl,logs,nat/smn}
cd /home/user/data/dl
# swissBOUNDARIES3D (Kantone, Gemeinden) -> boundary/swissBOUNDARIES3D_1_5_LV95_LN02.gpkg
curl -LO https://data.geo.admin.ch/ch.swisstopo.swissboundaries3d/swissboundaries3d_2026-01/swissboundaries3d_2026-01_2056_5728.gpkg.zip
unzip swissboundaries3d_2026-01_2056_5728.gpkg.zip -d ../boundary
# Arealstatistik (BFS) -> areal/arealstatistik_2056.csv
curl -LO https://data.geo.admin.ch/ch.bfs.arealstatistik/arealstatistik/arealstatistik_2056.csv.zip
unzip arealstatistik_2056.csv.zip -d ../areal
# MeteoSwiss Stationsliste -> pet2/src/meta_stations.csv
curl -L -o ../pet2/src/meta_stations.csv https://data.geo.admin.ch/ch.meteoschweiz.ogd-smn/ogd-smn_meta_stations.csv
# swissTLM3D 2026 (2.9 GB, entpackt 5.3 GB) -> pet2/src/tlm/swissTLM3D_2026_LV95_LN02.gdb
curl -LO https://data.geo.admin.ch/ch.swisstopo.swisstlm3d/swisstlm3d_2026-02/swisstlm3d_2026-02_2056_5728.gdb.zip
unzip swisstlm3d_2026-02_2056_5728.gdb.zip -d ../pet2/src/tlm   # Warnung "backslashes" ist harmlos
rm *.zip
# Landsat-LST Sommer 2022-2026 -> output/lst_jja_mean_30m.tif (Planetary Computer, ~20 min)
python uhi/uhi_switzerland.py --data-dir /home/user/data/uhi_data --out-dir /home/user/data/output --workers 8
# gemeinsame Hitzetage (lädt die Stationsdaten der 12 Referenzstationen) -> nat/smn/hot_days.csv (133 Tage)
python pet_national/scenario_national.py hotdays /home/user/data/nat/smn
# Kantonskarte Zug (geodienste.ch, 5 m) für den Zug-Check -> nat/zg/ref/zg_{mid,lo,hi}_5m.tif
python pet_national/mask_tiles.py 9 /home/user/data/nat/zg_tmp
python pet_national/fetch_ref_canton.py zg 9 /home/user/data/nat/zg_tmp/tiles.json 5 /home/user/data/nat/zg/ref
```

Alles Weitere (Stationen je Kanton, swissSURFACE3D/swissALTI3D, Sentinel-2, Habitatkarten,
Vegetationshöhenmodell) lädt `run_national.py` selbst. Start:
`setsid nohup python pet_national/run_national.py /home/user/data/nat2 > /home/user/data/logs/national.log 2>&1 &`.

## Landeslauf Dezember 2026: Upload nachholen

Lauf `run_national.py /home/user/data/nat2` (Container ab 15.12.2026). Seit dem 17.12. nimmt der Microsoft-365-Connector
in dieser Session keine Dateiverweise mehr an; die Karten aller Kantone ausser Zug liegen nur im Container unter
`pet_national/export/<kanton>/` (Status je Kanton in `/home/user/data/nat2/status.json`). Hochgeladen sind: Zug
(alle Produkte), sonst nur `summary_<kanton>.json`.

In einer neuen Session (gleicher Container, sonst Kantone neu rechnen: `run_national.py` überspringt nichts, was fehlt):
1. Prüfen, ob `sharepoint_upload_file` Dateiverweise `sha256:<hash>:<Pfad>` annimmt (eine kleine Datei testen).
2. Für jeden Kanton alle Dateien aus `pet_national/export/<kanton>/` nach `PET-Modell/national_2026-12/<kanton>`
   hochladen (`conflictBehavior: replace`), **eine Datei pro Aufruf**: parallele Uploads gingen bei Neustarts verloren.

## Plan Landeslauf

Stand: Testlauf Zug fertig (`pet_national/README.md`). Die Kette ist bereit; Modell **E10** (`pet_national/cfg_E10.json`,
das Raster v10 brachte keine Verbesserung).

Pro Kanton (Kantonsnummer `<kt>`, Arbeitsordner `/home/user/data/nat/<kürzel>`, Stationen in `/home/user/data/nat/smn`):

```
python pet_national/scenario_national.py hotdays /home/user/data/nat/smn          # einmal für alle
python pet_national/scenario_national.py stations <kt> /home/user/data/nat/smn
python pet_national/mask_tiles.py <kt> /home/user/data/nat/<kürzel>
python pet_national/water_fields.py <kt> /home/user/data/nat/<kürzel>/water
python pet_zuerich/model/sentinel2_ndvi.py <bbox der Kacheln + 1 km> 2025-06-15/2025-08-31 <dir>/ndvi_s2_2025.tif 5 5
# Habitatkarten des Kantons und der Nachbarkantone nach <dir>/lrk/ (…/lebensraumkarte-schweiz_<kt>_2056.gdb.zip)
python pet_national/run_canton.py <kt> <dir> /home/user/data/nat/smn pet_national/cfg_E10.json 10
python pet_national/finalize_canton.py <kt> <dir> /home/user/data/nat/smn <kürzel> 10
```

Die bbox für NDVI steht in `tiles.json` (kleinstes x0/y0 − 1000, grösstes x0/y0 + 6000). `run_canton.py` ist
wiederaufnehmbar: fertige Kacheln werden übersprungen. Produkte unter `<dir>/products` → nach
`pet_national/export/` kopieren (von git ausgeschlossen) → mit dem Connector nach `PET-Modell/<Lauf-Name>` hochladen.

- **Umfang:** 6 150 km², 1 429 Kacheln, etwa 60 Stunden. Vorschlag: 4 Sessions parallel mit je einer Kantonsgruppe
  (z. B. West: GE VD NE JU FR; Mitte: BE SO BS BL AG LU; Ost: ZH SH TG SG AR AI GL; Alpen/Süd: VS TI GR UR SZ OW NW ZG).
- **Validierung:** gegen jede Kantonskarte auf geodienste.ch, die lesbar ist (`fetch_pet_geodienste.py`, native
  Auflösung zuerst prüfen; Zug 5 m). Test-Kantone ohne Tuning: LU oder AG (Mittelland), NW oder BE Oberland (alpin).
  Keine weitere Anpassung des Modells nach diesen Tests.
- **Bekannt:** Die Kantonskarten unterscheiden sich untereinander (Zug: Wald 29 °C, Zürich: Wald 24 °C; Zug gesamt
  +1.8 K über dem Modell; Engelberg −1.2 K). Eine Landeskarte kann nicht jede Kantonskarte genau treffen.
- **Speicher:** pro Kanton unter 5 GB Zwischendaten; Dateiverweise für den Upload nur aus dem Repo-Ordner.

Zug neu erzeugen: obige Befehle mit `<kt>` 9, Kürzel `zg`, Referenz
`fetch_pet_geodienste.py zg <x0> <y0> <x0+5000> <y0+5000> 5 ref/t_<x0>_<y0> zg` je Kachel, dann Mosaik nach
`ref/zg_{mid,lo,hi}_5m.tif` und `validate_canton.py 9 <dir> <dir>/ref/zg zg`.

## Offene Punkte für den Benutzer

- Test-Kantone bestätigen (Vorschlag LU oder AG, NW oder BE Oberland) und Kantonsgruppen für parallele Sessions.
- Alpine Lagen: ein eigener Term für Hang und Talboden (Kaltluft, Talwind) wäre nötig; eine Idee dafür muss erst
  an mehreren alpinen Orten geprüft werden.
- Laufzeit: der Landeslauf braucht mehrere Sessions; nach jedem Kanton hochladen und committen.
