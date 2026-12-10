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
   `https://data.geo.admin.ch/ch.bafu.lebensraumkarte-schweiz/lebensraumkarte-schweiz_<kt>/lebensraumkarte-schweiz_<kt>_2056.gdb`
   (`<kt>` = `ne`, `gr`; Datei ist ein ZIP, entpacken), dann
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
5. **Pilot rechnen**: `python pet_pilot/run_pilot.py <stage>` für `variants`, `select`, `ens`, `grid`, `nepoints`,
   `final` (nacheinander, nicht parallel: alle Stufen schreiben `pilot_results.json`), dann `pilot_figures.py`.
   Dauer etwa 2 Stunden. Lange Läufe mit `setsid nohup … & disown` starten.

## Plan Landeslauf

- **Gebiet:** Siedlungsgebiet (Arealstatistik) plus Puffer, 10 m, kantonsweise in Kacheln von etwa 5 × 5 km.
  Höhenmodelle pro Kachel laden, verarbeiten, wieder löschen (nur reduzierte Stapel behalten).
- **Modell:** E8p-Parameter (`tau_veg` 0.1, `dmax_large` 3.0, `wind_scale` 0.85) plus TmaxD-Feld (`ta_grid`),
  Wetter jeweils von der nächsten SwissMetNet-Station mit Strahlungsmessung.
- **Tuning:** Raster für `tau_veg` und `dmax_large` erweitern (beide lagen im Pilot am Rand), Training auf 70 %
  der Punkte in Kantonen mit Referenzkarte, Test auf 30 % und auf ganz zurückgehaltenen Kantonen.
- **Referenzkarten:** frei per WMS auf geodienste.ch für AG, BE, BS, FR, LU, NW, OW, SO, SZ, UR, VD, ZG, ZH;
  Neuchâtel über SITN; BL über den Kanton; GR erst Ende 2027. Nur Karten mit klar lesbaren Klassen oder Werten
  nutzen (UR ohne Werte, ausgelassen).
- **Speicher:** Karten pro Kanton in `PET-Modell/<Lauf-Name>` (Connector, unter 7 MB je Datei; sonst Kacheln).
  Dateiverweise funktionieren nur für Dateien **im Repo-Ordner** (z. B. `pet_pilot/export/`, durch `.gitignore` von
  git ausgeschlossen), nicht aus `/home/user/data`.

## Offene Punkte für den Benutzer

- Welche Kantone als Test ganz zurückhalten? (Vorschlag: NE und ein alpiner Kanton mit Karte, z. B. OW oder NW.)
- Wassertemperatur: Wasser bleibt in NE 2.8 K zu warm. Eigener Term pro See oder belassen?
- Laufzeit: der Landeslauf braucht mehrere Sessions; nach jedem Kanton hochladen und committen.
