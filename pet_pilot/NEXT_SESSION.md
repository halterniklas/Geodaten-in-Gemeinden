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

## Plan Landeslauf

- **Gebiet:** Siedlungsgebiet (Arealstatistik) plus Puffer, 10 m, kantonsweise in Kacheln von etwa 5 × 5 km.
  Höhenmodelle pro Kachel laden, verarbeiten, wieder löschen (nur reduzierte Stapel behalten).
- **Modell: E10-nogrid** (Konfiguration in `results/v9_results.json`, `extra` → `E10-nogrid` → `cfg`): E9 mit
  Hangexposition (`aspect_k` 1.5) und Station + 0.65 K/100 m statt TmaxD-Feld. Zur Herkunft: E9: E8p plus TmaxD-Feld (`ta_grid`),
  grössenabhängiger Wasserterm (`wg_shore` 6.7, `wg_amp` 10.4, `wg_L` 420, `wg_p` 0.75), Waldterm `forest_off` −0.5,
  `dmax_large` 3.5. Wetter jeweils von der nächsten SwissMetNet-Station mit Strahlungsmessung.
- **Wasserterm im Landeslauf:** die Halbbreite eines Gewässers wird heute aus der Kachel berechnet. In Kacheln werden
  grosse Seen abgeschnitten → Halbbreite aus den ganzen swissTLM3D-Seeflächen vorab berechnen.
- **Alpine Lagen:** in Engelberg ist E9 klar schlechter (R² 0.62, +1.4 K) als im Mittelland (0.68–0.82). Das Modell
  ist im Talboden zu kühl und an den Hängen zu warm; weder Lapse-Rate noch Wald-Höhenterm helfen. Alpine Karten
  vorerst als „ungeprüft/gröber“ kennzeichnen.
- **Tuning:** `dmax_large` lag wieder am Rand (3.5) → Raster erweitern. Training auf 70 % der Punkte in Kantonen
  mit Referenzkarte, Test auf 30 % und auf ganz zurückgehaltenen Kantonen.
- **Referenzkarten:** frei per WMS auf geodienste.ch für AG, BE, BS, FR, LU, NW, OW, SO, SZ, UR, VD, ZG, ZH;
  Neuchâtel über SITN; BL über den Kanton; GR erst Ende 2027. Nur Karten mit klar lesbaren Klassen oder Werten
  nutzen (UR ohne Werte, ausgelassen).
- **Speicher:** Karten pro Kanton in `PET-Modell/<Lauf-Name>` (Connector, unter 7 MB je Datei; sonst Kacheln).
  Dateiverweise funktionieren nur für Dateien **im Repo-Ordner** (z. B. `pet_pilot/export/`, durch `.gitignore` von
  git ausgeschlossen), nicht aus `/home/user/data`.

## Offene Punkte für den Benutzer

- Welche Kantone als Test ganz zurückhalten? NE, ZH, BL und OW (Engelberg) sind schon im Training.
  Vorschlag: einen Kanton im Mittelland (z. B. LU oder AG) und einen alpinen (z. B. NW oder BE Oberland).
- Alpine Lagen: ein eigener Term für Hang und Talboden (Kaltluft, Talwind) wäre nötig; eine Idee dafür muss erst
  an mehreren alpinen Orten geprüft werden.
- Laufzeit: der Landeslauf braucht mehrere Sessions; nach jedem Kanton hochladen und committen.
