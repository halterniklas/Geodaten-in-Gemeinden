# PET-Landeskarte Schweiz – Landeslauf 2026-12 (Bericht)

Lauf `landeslauf_2026-12`, Modell **E10** (`cfg_E10.json`, unverändert), `run_national.py /home/user/data/nat2`,
autonom nach `AUTONOM_PET.md`. Start 17.12.2026 14:42 UTC, Ende 18.12.2026 02:59 UTC.
Kennzahlen je Kanton: [`results/landeslauf_2026-12/STATUS.md`](results/landeslauf_2026-12/STATUS.md);
Zusammenfassungen und Validierungen: `results/landeslauf_2026-12/summary_<kt>.json`, `validation_{zg,lu,nw}.json`.

## Ergebnis

- **Alle 26 Kantone gerechnet:** 1 653 Kacheln (5 × 5 km), Produktmaske 9 333 km² (Siedlung + 100 m), 42 649 km²
  benötigte 1-km-Blöcke, reine Rechenzeit 11.1 h (rund 12.3 h mit Vorbereitung und Neustarts).
- Produkte je Kanton (Cloud Optimized GeoTIFF): `pet_14h_<kt>_10m.tif` (°C × 10), `heatclass_<kt>_10m.tif`,
  `quality_<kt>_10m.tif`, `pet_14h_<kt>_100m.tif`, zusätzlich 5 m für ZG, LU, ZH, NE, BL, OW. Karten über 6.5 MB sind in
  Teile geteilt (`_partIJ`). Zusammen 146 Dateien, 212 MB.
- **Speicherort:** lokal im Container unter `pet_national/export/<kürzel>/` (von git ausgeschlossen). Auf Wunsch des
  Benutzers während des Laufs **kein Upload nach OneDrive** (kein Ordner angelegt). Achtung: Die Dateien gehen verloren,
  wenn der Container endet; sie lassen sich mit `run_national.py` neu erzeugen.

## Zug-Prüfung (vor allen anderen Kantonen)

| Kriterium | Schwelle | Ergebnis | |
|---|---|---|---|
| R² 10 m | ≥ 0.43 | 0.442 | ok |
| MAE 10 m | ≤ 3.04 K | 2.90 K | ok |
| Nähte (Sprung am Kachelrand minus sonst) | ≤ 0.1 K | +0.035 K (Spalten), −0.09 K (Zeilen) | ok |
| Durchsatz | ≥ 40 km²/min | 40.3 km²/min | ok |

Die Werte stimmen mit dem Testlauf überein (R² 0.45, MAE 2.94 K, Bias −1.8 K).

## Validierung LU und NW (Test-Kantone, ohne Anpassung des Modells)

| Kanton | Massstab | n | R² | MAE | Bias | AUC PET ≥ 35 | Klasse ±1 | R² / MAE ohne mittleren Versatz |
|---|---|---|---|---|---|---|---|---|
| LU (Mittelland, Referenz 10 m) | 10 m | 137 288 | 0.34 | 4.11 K | −3.42 K | 0.90 | 94 % | 0.66 / 2.50 K |
| | 100 m | 56 676 | 0.29 | 3.57 K | −3.48 K | 0.97 | 99 % | |
| NW (alpin, Referenz 5 m) | 10 m | 19 268 | 0.75 | 2.55 K | −0.66 K | 0.90 | 98 % | 0.76 / 2.52 K |
| | 100 m | 5 997 | 0.81 | 2.08 K | −0.74 K | 0.95 | 100 % | |
| ZG (zum Vergleich) | 10 m | 33 250 | 0.44 | 2.90 K | −1.80 K | 0.88 | 98 % | 0.58 / 2.46 K |

- **Rangfolge gut, Niveau je nach Kantonskarte verschoben.** Die Korrelation liegt überall bei 0.80–0.88. Der
  mittlere Versatz reicht von −0.7 K (NW) über −1.8 K (ZG) bis −3.4 K (LU).
- **LU:** Der Versatz ist in allen Klassen ähnlich (versiegelt −3.2, Rasen −3.7, Bäume −2.8, Wasser −2.6 K). Die
  Luzerner Karte ist also insgesamt wärmer, es liegt nicht an einer einzelnen Klasse. Hitzeklassen: Die Klasse ≥ 41 °C
  der Referenz landet meist bei 35–41 °C. In Zug lag der Versatz dagegen vor allem unter Bäumen (−4.7 K).
- **NW** (alpin) passt gut, auch im Niveau.
- Wie im Testlauf: Die Kantonskarten sind untereinander nicht einheitlich; eine Landeskarte trifft nicht alle zugleich.
  Absolute Werte deshalb mit ±2–3 K angeben, für Vergleiche und Hotspots ist die Karte brauchbar.

## Plausibilität der Kantone

PET-Median (10 m) 35–38 °C im Mittelland und Jura (BS 37.7, SO 36.6, AG 36.2, ZH 35.8), 31–34 °C in Voralpen und
Ostschweiz (AR, AI, GL, NE, SG, SZ), 26–29 °C in den alpinen Kantonen (UR 26.3, TI 28.7, GR 29.1, VS 29.4).
Tessin hat den tiefsten Median eines grossen Kantons, aber das höchste 99. Perzentil nach BS (42.8 °C): Talböden um
Lugano, Locarno und Bellinzona sind sehr heiss, die vielen Hangsiedlungen kühl.

## Probleme und Änderungen während des Laufs

1. **Speicher Graubünden (Wasserfelder):** `water_fields.py` wurde für GR (Raster ≈ 200 × 140 km bei 10 m) beim
   Vorbereiten im Hintergrund vom System beendet (SIGKILL). Behoben: Distanztransformation in überlappenden Blöcken
   (4 000 Zellen, 1 000 Überlappung, mit Prüfung). Auf Zug geprüft: Ergebnis **bitgleich** mit dem alten Verfahren.
2. **Speicher Graubünden (Produkte):** `finalize_canton.py` wurde beim Kantonsmosaik GR ebenfalls beendet. Behoben:
   Mosaik in-place, Zwischenarrays freigeben, Stationsdistanzen in Zeilenblöcken. Auf Zug geprüft: alle Produkte
   **bitgleich**. Danach Lauf neu gestartet (setzt bei GR fort, keine Kachel neu gerechnet).
3. **Neustart der Session (17.12. 23:37 UTC)** während SO: Prozesse beendet, Daten blieben erhalten; neu gestartet.
   Eine Kachel (SO 2605_1245) schlug im Moment des Neustarts fehl (Netz weg) und wurde beim Wiederanlauf neu gerechnet.
   Die Rechenzeit von SO in der Tabelle zählt nur den Teil nach dem Neustart.
4. **Upload:** Nach `AUTONOM_PET.md` vorgesehen, vom Benutzer zu Beginn abgelehnt («just save it locally»).
5. Übernommen vom Zweig `claude/friendly-davinci-6fy30m`: `fetch_ref_canton.py` (Dekodierung der Zuger Kantonskarte
   für die Prüfung). Das Modell wurde nicht verändert.

## Grunddaten (in dieser Session neu erzeugt)

swissBOUNDARIES3D 2026-01, Arealstatistik (BFS), MeteoSwiss-Stationsliste, swissTLM3D 2026-02 (nur
BODENBEDECKUNG, EISENBAHN, GEBAEUDE_FOOTPRINT), Landsat-LST JJA 2022–2026 (`uhi/uhi_switzerland.py`, 207 Pfad-Tage),
gemeinsame Hitzetage (133 Tage 2020–2026, wie im Testlauf), Kantonskarte Zug (geodienste.ch, 5 m, 18 Kacheln).
