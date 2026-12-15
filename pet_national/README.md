# PET Landeslauf – Testlauf Kanton Zug (Dezember 2026)

Ziel: die ganze Kette für den Landeslauf (alle Siedlungen der Schweiz, Modell E10) an einem kleinen Kanton von Anfang
bis Ende prüfen: Kacheln, Downloads, Wetter aus mehreren Stationen, Seen, Produkte, Qualitätsebene, Upload, Validierung.
Zug wurde **nicht** zum Tunen verwendet; alle Punkte sind Testpunkte.

## Ablauf (Skripte in diesem Ordner)

| Schritt | Skript | Ergebnis |
|---|---|---|
| Siedlungsmaske, Kacheln | `mask_tiles.py <kt> <dir>` | Arealstatistik AS_17 ≤ 5, Cluster < 3 ha weg, 100 m Puffer, nur im Kanton; Kacheln 5 × 5 km |
| Seen | `water_fields.py <kt> <prefix>` | Uferabstand und Halbbreite aus den **ganzen** swissTLM3D-Gewässern (Kanton + 20 km) |
| Hitzetage, Stationen | `scenario_national.py hotdays / stations` | ein gemeinsamer Satz Hitzetage für die ganze Schweiz; je Station ihre 14-Uhr-Werte an diesen Tagen |
| Kanton rechnen | `run_canton.py <kt> <dir> <smn> cfg_E10.json 10 5` | je Kachel mit 1 km Rand: DSM 0.5 m, DTM 2 m, Habitatkarte, Modell E10 |
| Produkte | `finalize_canton.py <kt> <dir> <smn> <name> 10 5` | COG-Karten, Hitzeklassen, Qualitätsebene, 100-m-Übersicht |
| Validierung | `validate_canton.py <kt> <dir> <ref> <name>` | gleiche Kennzahlen wie bisher gegen die Kantonskarte |
| Abbildung | `canton_figure.py …` | `results/zg_test.png` |

Kantonskarte Zug: geodienste.ch (GEO-NET, Klimaanalyse 2022), nativ **5 m**, aus den Farben decodiert
(`pet_pilot/fetch_pet_geodienste.py zg …`, je 5-km-Kachel).

### Wetter: gemeinsame Hitzetage und Mischung mehrerer Stationen

- **Hitzetage:** ein Tag zählt, wenn an ≥ 60 % von 12 Mittelland-Stationen (SMA, KLO, BAS, BER, BUS, LUZ, PAY, GVE,
  NEU, STG, TAE, WYN) gilt: Tmax ≥ 25 °C, ≥ 95 % Sonne 06–14 UTC, Wind ≤ 3 m/s. Ergebnis: **133 Tage 2020–2026**
  (`results/hot_days.csv`).
- **Stationen:** alle SwissMetNet-Stationen im Umkreis von 40 km, ohne Gipfel- und Passlagen, unter 1500 m, mit
  Globalstrahlung (Zug: 21 Stationen, `results/stations_9.json`). Je Station der Median der 14-Uhr-Werte an den
  gemeinsamen Tagen.
- **Lufttemperatur:** Ta auf Meereshöhe (Ta + 0.65 K/100 m × Stationshöhe), 3 nächste Stationen, Gewicht 1/d²,
  als glattes 1-km-Feld; im Modell wieder 0.65 K/100 m nach Geländehöhe.
- **Strahlung, Wind, Feuchte:** gleiche Mischung je Kachelmitte. Fehlende Werte einer Station werden einheitlich
  ergänzt: langwellige Himmelsstrahlung = Brutsaert × 0.986 (Median gemessen/Brutsaert), diffuse Strahlung = 14.4 %
  der Globalstrahlung (Median der messenden Stationen).

### Nähte zwischen Kacheln

Der erste Lauf zeigte Sprünge an den Kachelrändern (PET-Unterschied zwischen Nachbarzellen 1.08 K statt 0.71 K):
die Himmelsstrahlung kam je nach Kachel von anderen Stationen (357 bis 399 W/m²). Behoben mit (1) der einheitlichen
Ergänzung oben und (2) einer **überblendeten Mosaikbildung**: jede Kachel wird mit Rand gerechnet und mit einem
linearen Gewicht (0 bei 250 m innerhalb des Randes, 1 bei 1250 m) mit den Nachbarn gemischt. Danach: 0.73 K an den
Rändern, 0.72 K sonst – **keine sichtbaren Nähte** mehr.

## Ergebnisse Zug (zweiter Lauf, alle Punkte = Test)

| Massstab | n | R² | MAE | Bias | AUC PET ≥ 35 | C-Index | Klasse ±1 | Huber 1 K |
|---|---|---|---|---|---|---|---|---|
| 5 m | 32 796 | 0.35 | 3.10 K | −1.91 K | 0.87 | 0.81 | 96 % | 2.64 |
| **10 m** | 35 619 | **0.45** | **2.94 K** | **−1.84 K** | **0.89** | 0.82 | 98 % | 2.48 |
| 100 m | 11 862 | 0.58 | 2.40 K | −1.79 K | 0.94 | 0.85 | 100 % | 1.94 |

Zum Vergleich (Testpunkte v9, 10 m): Zürich R² 0.74 / MAE 2.31, Münchenstein 0.68 / 2.37, Neuchâtel 0.81 / 1.95,
Engelberg 0.64 / 2.96.

- **Rangfolge gut, Niveau verschoben.** Korrelation r = 0.81; ohne den mittleren Versatz wären es R² 0.59 und
  MAE 2.49 K (10 m), also etwa wie in Münchenstein. Heisse und kühle Orte werden erkannt (AUC 0.89 / 0.97).
- **Das Modell ist 1.8 K kühler als die Zuger Karte**, vor allem unter Bäumen:

  | Klasse | Kantonskarte | Modell | Bias |
  |---|---|---|---|
  | versiegelt/offen | 37.5 °C | 36.4 °C | −1.1 K |
  | Rasen | 36.2 °C | 35.0 °C | −1.2 K |
  | Wasser | 26.8 °C | 25.4 °C | −1.4 K |
  | **Bäume/Wald** | **29.3 °C** | **24.5 °C** | **−4.8 K** |

  In der Zürcher Karte liegt Wald bei etwa 24 °C, in der Zuger bei 29 °C. Die Zuger Karte (GEO-NET 2022) behandelt
  Bäume also deutlich wärmer; das ist eine Eigenschaft der Referenz, kein Fehler der Kette. Der übrige Versatz von
  gut 1 K passt zu einem heisseren Bezugstag der Zuger Studie (den Bericht konnte ich von hier nicht lesen).
- **Nicht durch die Stationsmischung:** die gemischten Werte bei Cham (Ta 28.2 °C auf 443 m) liegen nur 0.4 K unter
  dem bisherigen Verfahren mit eigener Tagesauswahl der Station (28.6 °C).
- **Hitzeklassen:** 57 % exakt, 98 % innerhalb einer Klasse. Extreme Hitze (≥ 41 °C) wird wie in Zürich unterschätzt.
- **Qualitätsebene:** in Zug trennen die Flags den Fehler nicht (MAE 2.9 K ohne Flag, 2.8 K starkes Relief,
  2.7 K Station fern). Sie bleiben als Hinweis, die erwarteten Fehler (2.3 / 3.0 K) sind aus den Trainingsorten.

**Einschätzung:** Die Kette funktioniert: nahtlos, reproduzierbar, rund 2.5 Minuten je Kachel, kleine Dateien. Das
Modell gibt in Zug die räumliche Verteilung gut wieder, liegt aber im Niveau 1.8 K unter der Kantonskarte. Die
Kantonskarten sind untereinander nicht einheitlich (Zürich: Wald kühl, Zug: Wald warm; Engelberg +1.2 K); eine
einzige Landeskarte kann nicht alle zugleich treffen. Für Hitze-Hotspots und Vergleiche ist sie brauchbar; absolute
Werte sollten mit dem Hinweis auf ±2–3 K und die Unterschiede zwischen den Kantonsstudien gezeigt werden.

## Kleines Parameter-Raster (v10)

`dmax_large` 3.5–5.0 × `aspect_k` 1.5–2.5 auf den Trainingspunkten der vier Orte (`pet_pilot/run_v10.py`,
`pet_pilot/results/v10_results.json`). Bester Wert (3.5 / 2.0) senkt den Trainingsverlust nur um 0.005
(Schwelle 0.01); grössere `dmax_large` sind schlechter. **E10 bleibt unverändert.**

## Produkte (OneDrive `PET-Modell/national_zg_test_2026-12`)

| Datei | Inhalt | Grösse |
|---|---|---|
| `pet_14h_zg_10m.tif` | PET 14 Uhr, °C × 10 (int16, COG), Siedlung + 100 m | 1.0 MB |
| `pet_14h_zg_5m.tif` | dasselbe in 5 m | 3.2 MB |
| `heatclass_zg_10m.tif`, `_5m` | Hitzeklassen 1 < 23, 2 23–29, 3 29–35, 4 35–41, 5 ≥ 41 °C | 0.2 / 0.7 MB |
| `quality_zg_10m.tif` | Band 1 Flags (1 Relief > 300 m in 1 km, 2 Station > 20 km oder > 300 m Höhenunterschied, 4 Datenlücke), Band 2 erwarteter Fehler (K × 10) | 0.4 MB |
| `pet_14h_zg_100m.tif` | 100-m-Übersicht | 0.02 MB |
| `zg_test.png` | Vergleich mit der Kantonskarte | 0.5 MB |

Jede Karte trägt als Metadaten die Modellkonfiguration, die Code-Version, die Hitzetage und die Stationen.
Ergebnisse im Repo: `results/validation_zg.json` (erster Lauf: `validation_zg_run1.json`), `results/summary_zg.json`.

## Hochrechnung Landeslauf

- Fläche: 3 312 km² Siedlung, ohne Cluster < 3 ha 2 727 km², mit 100 m Puffer **6 150 km²** in **1 429 Kacheln**
  (kantonsweise etwas mehr, weil Grenzkacheln doppelt gerechnet werden).
- Zeit: etwa 2.5 Minuten je Kachel → rund **60 Stunden** in einem Container; mit 4 Sessions parallel rund 15 Stunden.
- Speicher: Produkte in 10 m für die ganze Schweiz rund 150 MB; Zwischendaten je Kanton unter 5 GB (DSM wird nach
  jeder Kachel gelöscht).

## Quellen

- [geodienste.ch – Kantonale Klimakarte PET](https://www.geodienste.ch/services/klimakarte_physiologisch_aequivalente_temperatur)
- [Kanton Zug – Klimaanalyse (GEO-NET, 2022)](https://zg.ch/de/natur-umwelt-tiere/energie-und-klima/klima) (Bericht von hier aus nicht lesbar)
- MeteoSwiss Open Data, SwissMetNet; swisstopo swissSURFACE3D, swissALTI3D, swissTLM3D; BAFU/WSL Habitatkarte und
  Vegetationshöhenmodell; Copernicus Sentinel-2; Landsat 8/9 (siehe `pet_pilot/README.md`)
