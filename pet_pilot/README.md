# PET-Pilot Schweiz (Dezember 2026)

Ziel: prüfen, ob das physikalische PET-Modell aus Zürich (E7) für die ganze Schweiz taugt,
bevor der grosse Lauf startet. Lauf von etwa 2 Stunden in einer Cloud-Session.

## Ablauf

| Schritt | Was | Skript |
|---|---|---|
| 1 | Referenzkarte Neuchâtel (Kanton NE, Analyse climatique 2024, PET 14 Uhr, 10 m) aus dem SITN-WMS decodieren; stetige Werte per GetFeatureInfo | `fetch_pet_ne.py` |
| 2 | Eingangsdaten für Neuchâtel und Chur (swissALTI3D, swissSURFACE3D, SWISSIMAGE, swissTLM3D, Habitat Map, Landsat-LST) | `download_bbox.py`, `prep_area2.py` |
| 3 | Wetter: Stationsszenario (heisser, klarer, ruhiger Sommertag) plus 1-km-Feld aus der MeteoSwiss-Gitteranalyse TmaxD | `make_tgrid.py` |
| 4 | Varianten E7, E7-nolake, E7-grid, E7-lapse auf den Trainingspunkten ZH + MST (70 %) | `run_pilot.py variants`, `select` |
| 5 | Residuen-Ensemble (RF, GB) auf E7, danach 27er-Raster über die 3 wichtigsten Hebel → E8p | `run_pilot.py ens`, `grid` |
| 6 | Test: ZH/MST 30 % und Neuchâtel vollständig zurückgehalten; Chur nur Modell | `run_pilot.py nepoints`, `final`, `pilot_figures.py` |

Ergebnisse: `results/pilot_results.json`, `results/pilot_tests_ne.json`, `results/pilot_neuchatel_chur.png`.
Karten (10 m, GeoTIFF, °C) liegen im OneDrive-Ordner `PET-Modell/pilot_2026-12`, nicht im Repo.

## Wetterdaten: warum TmaxD statt ICON

- Die MeteoSwiss-Wettermodelle (ICON-CH1/CH2, Analysen KENDA) sind als Open Data nur für die **letzten 24 Stunden**
  abrufbar. Für vergangene Sommer sind sie nicht nutzbar.
- Verwendet: MeteoSwiss **räumliche Klimaanalyse TmaxD** (Tagesmaximum, 1 km, 2020–2026), STAC-Sammlung
  `ch.meteoschweiz.ogd-surface-derived-grid`.
- Feld: dT(Zelle) = Median über die Szenariotage von TmaxD(Zelle) − TmaxD(Station). Im Modell:
  Ta = Ta(Station) + dT − lapse · (z − z_1km).
- Wind, Feuchte, Strahlung bleiben von der nächsten SwissMetNet-Station (Neuchâtel NEU, Chur CHU).

## Referenzkarten

| Ort | Referenz | Stand |
|---|---|---|
| Neuchâtel | SITN-WMS `cl201_p0_jour_pet` (GEO-NET FITNAH, 10 m, 2 K-Klassen, stetige Werte per GetFeatureInfo) | **genutzt als Test** |
| Chur | Kanton GR: auf geodienste.ch „im Aufbau“ (geplant Ende 2027); eigener Kartendienst aus der Cloud gesperrt | **keine Referenz**, nur Modellkarte |

## Ergebnisse

Trainingspunkte ZH + MST (Huber-Verlust, tiefer ist besser):

| Variante | 10 m | 100 m |
|---|---|---|
| E7 | **1.945** | 1.242 |
| E7-nolake (ohne Seegradient) | 1.999 | 1.278 |
| E7-grid (TmaxD-Feld) | 1.961 | 1.276 |
| E7-lapse (Höhenkorrektur 3 K/km) | 1.985 | 1.304 |
| E8p (E7 getunt: `tau_veg` 0.1, `dmax_large` 3.0, `wind_scale` 0.85) | 1.940 | **1.145** |

Neuchâtel, vollständig zurückgehalten (5 760 Punkte im Siedlungsgebiet + 200 m):

| Modell | R² 10 m | MAE 10 m | Bias | AUC ≥ 35 °C | Kappa (quadr.) | gleiche Belastungsgruppe | R² 100 m | MAE 100 m |
|---|---|---|---|---|---|---|---|---|
| E7 | 0.790 | 2.36 | +0.26 | 0.911 | 0.83 | 0.62 | 0.806 | 2.18 |
| E7-nolake | 0.725 | 2.74 | +0.65 | 0.910 | 0.77 | 0.58 | 0.763 | 2.37 |
| E7-grid | **0.793** | **2.33** | **+0.05** | 0.912 | 0.83 | 0.62 | 0.802 | 2.22 |
| E7-lapse | 0.787 | 2.49 | +0.57 | 0.908 | 0.80 | 0.55 | 0.807 | 2.23 |
| E8p | 0.785 | 2.36 | +0.77 | **0.914** | **0.83** | 0.62 | **0.831** | **1.94** |

Zum Vergleich ZH/MST-Testpunkte (30 %), R² 10 m: E7 0.744 / 0.683, E8p 0.746 / 0.687.

Tests (Wilcoxon auf dem absoluten Fehler, Neuchâtel, gegen E7):
- ohne Seegradient deutlich schlechter (+0.38 K, p < 1e-40) → der Seeterm aus Zürich überträgt sich auf den Neuenburgersee;
- TmaxD-Feld etwas besser (−0.03 K, p < 1e-14), klein;
- Höhenkorrektur schlechter (+0.13 K);
- E8p nicht verschieden von E7 auf 10 m (p = 0.32), aber besser auf 100 m.

Bias nach Klasse (E7, Neuchâtel): Wasser +2.75 K, Rasen −0.92, Bäume +0.62, versiegelt −0.34.

Chur (keine Referenz): Mittel 26.7–27.1 °C, 5–95 % 20–35 °C. Plausibel, aber ungeprüft.

## Einschätzung

- Das Modell **überträgt sich auf eine dritte Stadt** ohne Neu-Anpassung: in Neuchâtel sogar R² 0.79 auf 10 m,
  so gut wie in Zürich.
- **Für den Landeslauf empfohlen:** E8p-Parameter + TmaxD-Feld (E8p-grid; im Pilot nicht kombiniert gerechnet).
- `tau_veg` und `dmax_large` liegen am Rand des Rasters → im Landeslauf das Raster erweitern.
- Wasser bleibt zu warm (+2.8 K in NE), Rasen zu kühl.
- Chur zeigt den Schwachpunkt: Ohne Referenz in Alpentälern ist das Modell dort nicht geprüft.

## Änderungen am gemeinsamen Code

- `pet_zuerich/model/pet_model.py`: Wenn weniger als 30 Szenariotage gefunden werden, Windgrenze 4.5 statt 3 m/s
  (Chur: Talwind; 7 → 98 Tage). Fehlt die Messung der Gegenstrahlung, Formel nach Brutsaert. Zürich unverändert (173 Tage).
- `pet_zuerich/model/pet_model2.py`: neue Option `ta_grid` (Pfad zum 1-km-dT-GeoTIFF). Leer = altes Verhalten.

## Daten neu erzeugen

Alle Zwischendaten lagen unter `/home/user/data/pilot` und gehen mit dem Container verloren. Neu erzeugen:
siehe `NEXT_SESSION.md`, Abschnitt „Pilot neu erzeugen“.

## v8: Wasser- und Waldterm, alpiner Ort Engelberg (Dezember 2026)

Letzter Integrationsschritt vor dem Landesmodell. Skripte: `run_v8.py`, `v8_figures.py`, `fetch_pet_geodienste.py`.
Ergebnisse: `results/v8_results.json`, `results/v8_tests.json`, `results/v8_engelberg.png`.
Karten im OneDrive-Ordner `PET-Modell/v8_alpin_2026-12`.

**Alpiner Ort:** Engelberg (OW), Talboden etwa 1000 m, Station ENG im Dorf. Die Kantonskarte (geodienste.ch,
gleiche 2 K-Klassen wie NE) liefert keine Werte, nur Farbbilder; decodiert bei 1 m pro Pixel auf das 5-m-Raster des
Kantons (92 % der Zellen eindeutig). Testpunkte: 3 148 (10 m) im Siedlungsgebiet + 200 m.

**Neue Terme** (`pet_zuerich/model/pet_model2.py`, Standardwerte = alte Modelle unverändert):
- *Wasser:* Gradientlänge wächst mit der Grösse des Gewässers, L = 420 m · (Halbbreite / 1 km)^0.75: Flüsse
  erreichen ihren Mittelwert nach wenigen Dutzend Metern, der Neuenburgersee erst nach etwa 1.4 km. Angepasst auf die
  Wasserzellen der Trainingskarten ohne Testpunkte. Wasser-MAE auf diesen Zellen: ZH 2.9 → 1.2 K, NE 2.6 → 0.8 K.
- *Wald:* Ta im Waldinnern + `forest_off` (gewichtet mit dem Abstand vom Waldrand, 100 m). Bester Wert −0.5 K.
  Ein Wald-Höhenterm (zusätzliche Abkühlung mit der Höhe) half Engelberg leicht, schadete aber den anderen drei Orten
  → verworfen.

**Ablauf:** Training ZH, MST, NE (70 %) → beste Variante W-F- (Wasser + Wald −0.5) → Engelberg ganz zurückgehalten
getestet → klar schlechter (R² 0.60, +1.4 K zu warm) → Engelberg-Trainingspunkte ins Tuning, Residuen-Ensemble auf
allen vier Orten, Raster über `tau_veg`, `dmax_large` und die Lapse-Rate → **E9** (`dmax_large` 3.5, sonst wie W-F-;
eine stärkere Lapse-Rate verschlechtert).

Testpunkte (30 %), 10 m:

| Modell | ZH R² / MAE | MST R² / MAE | NE R² / MAE / Bias | ENG R² / MAE / Bias |
|---|---|---|---|---|
| E8g (Pilot + TmaxD) | 0.749 / 2.28 | 0.688 / 2.33 | 0.791 / 2.26 / +0.65 | 0.593 / 3.25 / +1.66 |
| W-F- | 0.748 / 2.28 | 0.685 / 2.34 | 0.815 / 2.00 / +0.30 | 0.599 / 3.21 / +1.62 |
| **E9** | 0.746 / 2.32 | 0.681 / 2.38 | **0.816 / 1.94 / +0.14** | **0.620 / 3.09 / +1.44** |

100 m: E9 ZH 0.857, MST 0.785, NE 0.871, ENG 0.657 (E8g: 0.854, 0.791, 0.843, 0.613).
AUC für PET ≥ 35 °C: 0.84 (ENG) bis 0.90 (Mittelland); 97–98 % der Punkte innerhalb einer Klasse.

Wilcoxon (absoluter Fehler, Testpunkte, gegen E8g): NE −0.32 K (p < 1e-100), ENG −0.17 K (p < 1e-100),
ZH +0.04 K (p 1e-7), MST +0.06 K (nicht signifikant). Wasserbias NE: +2.9 → +0.8 K.

**Einschätzung**
- Der Wasserterm ist der klare Gewinn: Neuchâtel MAE −0.3 K, Wasser fast ohne Bias.
- Zürich und Münchenstein werden minimal schlechter (+0.04–0.06 K), weil die Parameter jetzt für vier Orte gelten.
- Engelberg bleibt der Schwachpunkt. Die Kantonskarte zeigt den Talboden heiss (35–39 °C) und die Hänge kühl;
  das Modell ist im Dorf zu kühl und an den Hängen 2–4 K zu warm (Spannweite gestaucht). Die Ursache liegt
  vermutlich in Kaltluft und Hangwinden, die FITNAH rechnet und ein Punktmodell nicht kennt.
- **Für den Landeslauf:** E9 verwenden; alpine Gemeinden als gröber kennzeichnen.

## Quellen

- [MeteoSwiss TmaxD 1 km, STAC-Sammlung auf data.geo.admin.ch](https://data.geo.admin.ch/api/stac/v1/collections/ch.meteoschweiz.ogd-surface-derived-grid)
- [MeteoSwiss Open-Data-Dokumentation](https://opendatadocs.meteoswiss.ch)
- [geodienste.ch – Klimakarte PET (auch OW Engelberg)](https://www.geodienste.ch/services/klimakarte_physiologisch_aequivalente_temperatur/info)
- [SITN Neuchâtel – Géoportail](https://sitn.ne.ch)
