# PET – Physiologisch Äquivalente Temperatur, Schweiz (Stand 10.12.2026, 3. Runde)

Sammlung aller öffentlich beziehbaren Geodaten zur PET (Wärmebelastung im Freien um 14 Uhr an einem
Sommertag) in **`PET_Schweiz.gdb`**, mit Verfügbarkeits-, Methoden- und Vergleichsanalyse.

**Kurzfazit:**

- Es gibt keinen PET-Datensatz des Bundes.
- **23 Kantone** sind jetzt in der GDB, in 19 Datensätzen: Das St. Galler Modell deckt SG, AR, AI,
  GL (86 %) und einen Teil von GR ab.
- Neu gegenüber der 1. Runde: **SG, AR, AI, GL, TG, GE, NE**. In der 3. Runde dazugekommen: **BL** (nur
  14 PET-Klassen) und der **GR-Teil** Chur, Landquart und Prättigau.
- Keine PET-Geodaten gefunden: **VS** (erstellt, noch nicht publiziert), **TI** (ungeklärt), **JU** (keine).
- Die kantonalen Modellierungen sind **nicht nach derselben Methode** erstellt (Modell, PET-Höhe, Auflösung,
  Referenzperiode, meteorologischer Antrieb).
- An den Kantonsgrenzen springen die Werte um bis zu 9 °C.
- Nach der Vorgabe (zusammenführen nur bei identischer Methode, Aussage und Auflösung) wurde deshalb
  **kein schweizweiter PET-Layer** zusammengeführt.
- Die Kantonslayer liegen einheitlich aufbereitet nebeneinander: LV95, °C, NoData 9999, K001-Symbolisierung.

## Download und automatisches Laden (QGIS, R, Python)

Alles in einer Datei, ohne ArcGIS: **GitHub-Release
[`pet-2026-12-10`](https://github.com/halterniklas/Geodaten-in-Gemeinden/releases/tag/pet-2026-12-10)**

| Datei | Inhalt |
|---|---|
| [`PET_Schweiz.gpkg`](https://github.com/halterniklas/Geodaten-in-Gemeinden/releases/download/pet-2026-12-10/PET_Schweiz.gpkg) (0.6 GB) | **alle PET-Raster** (Float32, °C, NoData 9999, mit Übersichtsstufen) **und** alle Vektorlayer/Tabellen in einer GeoPackage-Datei. Öffnet direkt in QGIS, R (terra/sf), Python, ArcGIS |
| [`PET_Schweiz_raster.zip`](https://github.com/halterniklas/Geodaten-in-Gemeinden/releases/download/pet-2026-12-10/PET_Schweiz_raster.zip) (0.5 GB) | alle GeoTIFFs (Werte + K001-Klassen) + `PET_Schweiz.gdb` + QGIS-Stil |
| [`pet_k001.qml`](https://github.com/halterniklas/Geodaten-in-Gemeinden/releases/download/pet-2026-12-10/pet_k001.qml) | QGIS-Stil mit den K001-Klassenfarben |

Warum GeoPackage statt File-GDB für die Raster: Raster in einer File-GDB kann nur Esri-Software schreiben
(GDAL: „only vector datasets supported“, die Esri-FileGDB-API kann ebenfalls keine Raster). Die
GeoPackage-Datei ist das offene Gegenstück: eine Datei, alle Layer und alle Raster, verlustfrei
(zellgenau identisch mit den GeoTIFFs geprüft).

**Automatisch laden** (lädt beim ersten Mal herunter nach `~/PET_Schweiz/`, danach lokal):

- QGIS: Python-Konsole > Editor > [`laden/qgis_pet_laden.py`](laden/qgis_pet_laden.py) öffnen > Ausführen.
  Alle Layer kommen in die Gruppe „PET Schweiz“, die Raster gleich mit K001-Farben.
- R: [`laden/pet_laden.R`](laden/pet_laden.R) (terra, sf)
- Python: [`laden/pet_laden.py`](laden/pet_laden.py) (rasterio, geopandas)

Ohne Download direkt aus dem Netz lesen (GDAL/QGIS, z. B. „Rasterlayer hinzufügen“ > Protokoll HTTP):
`/vsizip//vsicurl/https://github.com/halterniklas/Geodaten-in-Gemeinden/releases/download/pet-2026-12-10/PET_Schweiz_raster.zip/PET/raster/pet_zh_5m.tif`

Neu erzeugen: `bash scripts/build_gpkg.sh` (nach `build_gdb.py`).

![Übersicht](uebersicht_pet_kantone.png)

## 1. Übersicht der Kantone in 5 Kategorien

Diese Einstufung steht auch in der GDB (`PET_Kantone_Status`, Felder `kategorie`, `kategorie_nr`,
`kategorie_beleg`) und als CSV in [`daten/uebersicht_kantone_kategorien.csv`](daten/uebersicht_kantone_kategorien.csv).

### 1 – Geodaten vorhanden, in der GDB (23 Kantone)

| Kanton | Bezugsweg in die GDB | Auflösung | Modell | PET-Höhe |
|---|---|---|---|---|
| AG, BE, BS, FR, LU, NW, OW, SO, SZ, UR, VD, ZG, ZH | geodienste.ch-WMS (K001), Werte per SLD rekonstruiert (0.5 °C) | 5 / 10 m | meist FITNAH-3D (GEO-NET), z. T. unbekannt | 1.1 m bzw. 2 m (BE, BS, ZG) |
| SH | Open Data `data.geo.sh.ch/ogd/klimakarten.zip` (Rohwerte 0.1 °C) | 10 m | FITNAH-3D | unbekannt |
| **SG** | Open Data Kanton SG (Nextcloud-Freigabe `data.geo.sg.ch/s/RMgBWPofwkaCawf`, ZIP „Resultat_Klimaanalyse_StGallen“), Rohwerte, auf 0.1 °C gerundet | 10 m | **PALM-4U, Meteotest**, realer Hitzetag 24.07.2019 | 1.2 m (Attributliste; Bericht 1.1 m) |
| **AR** | im SG-Datensatz. AR ist Projektpartner. Der WMS `geoportal.ch/services/wms/ktar` (Layer `…3151.0.physiologisch_aequivalente_temperatur_pet_kt`, „Klimakarte Tag PET SG00212“) liefert per GetFeatureInfo dieselben Werte wie das SG-Raster (Stichprobe 39.35 / 39.33 °C) | 10 m | PALM-4U, Meteotest | 1.2 m |
| **AI** | im SG-Datensatz: AI liegt vollständig im SG-Modellgebiet. **Aber:** AI ist kein Projektpartner, und es gibt keine eigene AI-Publikation (der AI-WMS auf geoportal.ch hat keinen Klima-Layer) | 10 m | PALM-4U, Meteotest | 1.2 m |
| **GL** | im SG-Datensatz, **nur ca. 86 %** der Kantonsfläche (Süden/Hochgebirge fehlt). GL ist Projektpartner; ein eigener GL-Dienst wurde nicht gefunden (geodienste.ch: ab 01.10.2027) | 10 m | PALM-4U, Meteotest | 1.2 m |
| **TG** | WMS `ows.geo.tg.ch/geofy_access_proxy/klimakarten_tag_pet`, Werte per SLD rekonstruiert (0.5 °C). Der WCS liefert nur ein RGB-Klassenbild, GetFeatureInfo keine Werte | 10 m | unbekannt (Produktset und Legende wie SG/Meteotest; nicht belegt) | 1.2 m (Legende) |
| **GE** | SITG Open Data, Cloud-Optimized GeoTIFF `ge.ch/sitg/geodata/SITG/COG-DATA/CLIMAT_PET_14H00_P0_2020.tif` (Rohwerte, Float32) | 10 m | FITNAH-3D, GEO-NET | 1.1 m |
| **BL** | GeoView BL: Klimaanalyse > Klimaanalysekarten (2020) > Tag (14 Uhr) > „Humanbioklim. Situation PET-Index“. WMS `geowms.bl.ch` (Version 1.1.1), Layer `klima_analysekarten_2020_humanbioklimatische_situation_pet_index_tag_raster`. Auf dem Server liegt nur ein **vorgefärbtes Klassenbild**: nicht abfragbar, kein WCS, eigene SLD wirkt nur auf die Farbkanäle. Zellmittig abgefragt (Zellkanten x = …5 m, y = …0 m) liefert es genau die 14 Legendenfarben, Gebäude schwarz; 0 unbekannte Farben. **Es gibt deshalb nur Klassen** (>14–20, 20–22, 22–23, 23–24, 24–25, 25–27, **27–33**, 33–35, 35–37, 37–38, 38–39, 39–40, 40–41, 41–44 °C). In der GDB stehen die Klassenmitte (`pet_bl_10m.tif`) und das Original-Klassenraster (`pet_bl_10m_klassen.tif`). Stetige Werte allenfalls per GeoShop-Bestellung (`LH_Klimaanalysekarten_SHP`) | 10 m | FITNAH-3D, GEO-NET (sek.) | 2 m (sek.) |
| **GR** (Teil) | im SG-Datensatz: Das Meteotest-Modellgebiet umfasst ca. 486 km² GR (Chur, Trimmis, Untervaz, Landquart, Bündner Herrschaft, Prättigau bis Luzein/Fideris, Tamins–Trin–Flims). GR ist Projektpartner. Der Raum Thusis/Domleschg/Ilanz der GR-Studie ist **nur als PDF** verfügbar. Laut Kanton werden die Karten „vorerst im PDF-Format“ bereitgestellt, die Einbindung ins Geoportal ist „längerfristig“ geplant | 10 m | PALM-4U, Meteotest | 1.2 m |
| **NE** | WMS `sitn.ne.ch/services/wms`, Layer `cl201_p0_jour_pet`, Werte per SLD rekonstruiert (0.5 °C). Gegen GetFeatureInfo geprüft: MAE 0.13 °C, 100 % ≤ 0.5 °C. Rohdaten auch gratis als GeoTIFF im SITN-Geoshop (mit Bestellung) | 10 m | FITNAH-3D, GEO-NET | 1.1 m |

GE und NE bieten auch Zukunftsperioden an (P1 2020–2049, P2 2045–2074, P3 2070–2099). In die GDB wurde
nur P0 (1981–2010) übernommen, als Gegenstück zu „heute“ der anderen Kantone.

### 2 – Kartenbild gefunden, aber kein Geodatenbezug

Nach der 3. Runde gibt es hier keinen Kanton mehr. BL ist neu in Kategorie 1, allerdings nur mit Klassen.
Bei GR liegt nur der Raum Thusis/Ilanz ausschliesslich als PDF vor (klimawandel.gr.ch, 11 Kartenserien).

### 3 – Verfügbarkeit geklärt, aber Daten nicht auffindbar (1 Kanton)

| Kanton | Beleg |
|---|---|
| VS | Die Klimakartografie für 2035 und 2060 ist erstellt (Strategie „Umgang mit Klimarisiken“, Medienmitteilung 05.02.2026). Zitat: „Die Karten (Auflösung 10x10m) und Geodaten werden auf der Website des Staates verfügbar sein.“ Bisher nur Abbildungen im PDF, kein Layer. Geprüft ohne Treffer: Kartenliste geo.vs.ch, alle 35 ArcGIS-Dienste auf sit.vs.ch, Open-Data-Hub open-data-sitvalais (Suche „climat“, „PET“, „chaleur“, „canicule“), die Geodatenliste „Listing_Geodata_Internet“ (05/2026). geodienste.ch: „Im Aufbau (erhältlich ab 01.07.2027)“ |

### 4 – Verfügbarkeit ungeklärt (1 Kanton)

| Kanton | Stand |
|---|---|
| TI | Keine modellierte PET-Karte gefunden: Der Themenkatalog von map.geo.ti.ch und die GetCapabilities aller WMS-Server (GR und TI zusammen 456) haben keinen PET- oder Hitze-Layer. Es gibt nur die Satelliten-Hitzeinselstudie DT/SUPSI 2023. Sie rechnet PET aus der Oberflächentemperatur um (`PET = 10.5 + 0.56·LST`, 70 m, Aufnahmen 12–18 Uhr). Das ist keine Modellierung, und die Karten liegen nur als Abbildungen im PDF vor. geodienste.ch führt TI als „Im Aufbau“ ohne Termin. Ob eine Modellierung läuft, ist offen |

### 5 – laut Quelle nachweislich keine PET-Geodaten (1 Kanton)

| Kanton | Beleg |
|---|---|
| JU | geodienste.ch: „keine Daten / Bereitstellung“ (als einziger Kanton). Der vollständige Themenkatalog des GeoPortail geo.jura.ch hat keinen Klima-, Hitze- oder PET-Layer. geocat.ch und opendata.swiss haben keine Klimaanalyse. Der kantonale Leitfaden „Guide pour lutter contre les îlots de chaleur“ (SDT 2025) nennt keine kantonale Modellierung |

**Bundesebene:** MeteoSchweiz, BAFU und swisstopo bieten keinen PET-Layer an (api3.geo.admin.ch geprüft).
geodienste.ch („Kantonale Klimakarte – PET“, KGK-Modell K001) bietet derzeit für 13 Kantone einen freien
WMS. Der Datenbezug ist für alle Kantone „im Aufbau“, mit angekündigten Terminen:

| Kanton | geodienste.ch angekündigt ab |
|---|---|
| SH, NE | 01.04.2027 |
| BL, VS | 01.07.2027 |
| GL | 01.10.2027 |
| SG, GR | 01.01.2028 |
| GE | 01.07.2028 |
| AI, AR, TG, TI | ohne Termin |

**Erweiterte Suche (3. Runde):** Nachdem der BL-Layer in der 2. Runde übersehen worden war, habe ich für
alle noch fehlenden Kantone die Layerkataloge der Viewer vollständig durchsucht. Gesucht wurde nach klima,
climat, PET, Hitze, chaleur, calore, bioklim und temperatur.

- **GL:** GeoViewer map.geo.gl.ch (QWC2), Suchdienst. GL ist im SG-Modell zu 86 % enthalten; einen eigenen Dienst hat GL nicht.
- **JU:** GeoPortail (GeoMapFish), Themen-JSON.
- **VS:** ArcGIS-REST sit.vs.ch und Open-Data-Hub.
- **GR, TI:** GeoMapFish-Themen und alle WMS-Capabilities.
- **Übergreifend:** geocat.ch, opendata.swiss und api3.geo.admin.ch.

Nicht prüfbar war sitonline.vs.ch: Der Server selbst antwortet mit HTTP 403.

## 2. Wie die Werte gewonnen wurden

### WMS mit eigener SLD (geodienste.ch: 13 Kantone; zusätzlich TG und NE)

Der WMS liefert nur Bilder. Er akzeptiert aber eigene Darstellungsregeln (`SLD_BODY`). Damit lässt sich der
Wert jedes Pixels farblich codieren und zurücklesen:

- Klassen von 0.5 °C zwischen 15 und 50 °C; 1 °C zwischen 0 und 15 °C; 2 °C unter 0 °C; gröber über 50 °C.
- Die Farbe codiert den Klassenindex. Gespeichert wird die Klassenmitte, der maximale Rundungsfehler ist
  ±0.25 °C.
- Abgetastet wird mit 2.5 m in Kacheln von 5 km. Danach wird der Median der Unterpixel auf die native
  Zellgrösse des Kantons gebildet (5 m bzw. 10 m, LV95-Raster). Grund: Die Quellraster auf geodienste.ch
  sind nicht auf ganze LV95-Meter ausgerichtet, und grosse Kacheln werden vom Server ungenauer abgetastet.
- Gebäude sind in allen Kantonsdaten NoData (PET wird im Freiraum berechnet).

Skript: [`scripts/extract_pet_wms.py`](scripts/extract_pet_wms.py)

Die WMS von TG und NE (beide MapServer) werden nach demselben Prinzip ausgelesen, mit
[`scripts/extract_kanton_wms.py`](scripts/extract_kanton_wms.py). Die Abfrage erfolgt zellgleich auf dem
Originalraster (aus WCS DescribeCoverage), also ohne Umtastung. Der TG-Layer ist serverseitig auf 80 %
Deckkraft gestellt; deshalb wird der Klassenindex in groben Farbstufen codiert (je 16 Stufen in R und G)
und die Deckkraft herausgerechnet. Der Rest-Farbfehler betrug höchstens 1 von 8 Stufen, also eindeutig.
Die Plausibilisierung gegen die TG-Legende (14 Klassen) ist widerspruchsfrei.

BL: Der WMS liefert nur ein Klassenbild. [`scripts/extract_bl_wms.py`](scripts/extract_bl_wms.py) liest es zellmittig
aus und ordnet die 14 Farben der Legende zu. Wichtig: Die BL-Werte in der GDB sind **Klassenmitten** mit
Klassenbreiten von 1–6 °C. Sie sind daher mit den stetigen Werten der anderen Kantone nur grob vergleichbar.

SG, SH und GE sind kantonale Rohdaten, SG gerundet auf 0.1 °C (Dateigrösse < 100 MB),
[`scripts/prepare_sg.py`](scripts/prepare_sg.py).

### Validierung gegen Originaldaten

| Prüfung | Bias | MAE | Anteil Abweichung ≤ 0.5 °C | r | Gleiche K001-Klasse |
|---|---|---|---|---|---|
| NE: Rekonstruktion gegen GetFeatureInfo (150 Punkte) | +0.01 °C | 0.13 °C | 100 % | – | – |
| SO: Rekonstruktion gegen Rohdaten (files.geo.so.ch, 0.01 °C) | +0.00 °C | 0.41 °C | 82 % | 0.988 | 85 % (±1 Klasse: 98 %) |
| ZH: Rekonstruktion gegen WCS (wms.zh.ch, ganze °C) | +0.01 °C | 0.49 °C | 84 % | 0.991 | 75 % (±1 Klasse: 97 %) |

Zusätzlich wurde in jedem Kanton an Zufallspunkten mit GetFeatureInfo (Originalwert) geprüft; der MAE liegt
bei 0.2–0.9 °C (Feld `val_mae_vs_gfi` in `PET_Datensaetze`). Die Restabweichung entsteht fast nur an
Zellrändern, durch das Umtasten des nicht ausgerichteten Quellrasters. Mittelwerte und Verteilungen bleiben
erhalten. Bei ganz feiner Abtastung (0.5–2 m) stimmen 99–100 % der Pixel exakt mit den Originalwerten überein.

Für ZH liefert der kantonale WCS nur ganze °C. Die WMS-Rekonstruktion (0.5 °C) ist deshalb genauer und
wurde für die GDB verwendet.

## 3. Sind die Karten mit derselben Methode erstellt?

**Nein.** Gemeinsam ist allen nur: PET um 14 Uhr, wolkenloser und windschwacher Sommertag, kontinuierliches
Raster in °C. Die Unterschiede:

| Kriterium | Unterschiede |
|---|---|
| Modell / Antrieb | FITNAH-3D mit idealisiertem autochthonem Tag (GEO-NET) bei den meisten Kantonen. SG/AR/AI/GL dagegen: PALM-4U mit einem realen Hitzetag (24.07.2019, COSMO-1-Antrieb). TG: Methode nicht dokumentiert, Produkte wie SG. AG, FR, NW, OW, UR: nicht dokumentiert. |
| PET-Höhe über Grund | **2 m**: BE, BS, (ZG, BL sek.). **1.1 m**: LU, SO, SZ, VD, ZH, GE, NE. **1.2 m**: SG/AR/AI/GL (Attributliste), TG (Legende) |
| Auflösung | **5 m**: AG, FR, NW, OW, SZ, UR, ZH. **10 m**: BE, BS, LU, SO, VD, ZG, SH, SG/AR/AI/GL, TG, GE, NE (BL) |
| Starttemperatur 21 Uhr (Kalibrierung) | BS 22 °C, BE 21 °C, VD 20.7 °C, LU 20.1 °C (sek.), NE 19.9 °C; jeweils eigene Referenzstation |
| Simulierter Tag | ZH und NE: 21. Juni; BE: „Juli/August“; sonst unbekannt |
| Referenz „heute“ | BS 2018; BE und SO 2020; LU 2022; ZH 2024; AG 2026 (CH2025, Bezug 1991–2020); VD, GE, NE: 1981–2010 („1995“) |
| Datenstand Landnutzung | von 2017 (BS) bis 2026 (AG, UR) |

### Datentest an den Kantonsgrenzen

Wo sich zwei Kantonsmodelle überlappen, müssten die Werte bei identischer Methode praktisch gleich sein.
Vollständige Tabelle: `PET_Ueberlappung` in der GDB bzw. `daten/validierung/ueberlappung_wms.csv`.

| Überlappung | Fläche | Bias (A − B) | MAE |
|---|---|---|---|
| SH (Rohdaten) – ZH | 293 km² | **−2.6 °C** | 3.0 °C |
| AG – SH | 9 km² | **+3.1 °C** | 3.8 °C |
| LU – SZ | 0.2 km² | **+4.7 °C** | 4.9 °C |
| ZG – ZH | 0.2 km² | **+3.5 °C** | 4.2 °C |
| AG – ZG | 0.1 km² | **−4.5 °C** | 4.5 °C |
| BE – FR | 0.7 km² | +2.3 °C | 4.0 °C |
| NW – OW / NW – UR / OW – UR / SZ – UR | je 0.2–0.5 km² | −0.5 … +0.2 °C | 0.8–0.9 °C |
| **SG (Rohdaten) – TG** | 317 km² | +0.8 °C | 1.3 °C (56 % ≤ 1 °C, r 0.95) |
| SG – ZH | 321 km² | **+6.8 °C** | 6.9 °C |
| SG – SZ | 426 km² | **+9.2 °C** | 9.3 °C |
| SH – TG | 130 km² | **−7.6 °C** | 7.8 °C |
| NE – VD (beide FITNAH-3D, GEO-NET, 1.1 m, P0 1981–2010) | 252 km² | −0.9 °C | 2.0 °C |
| BE – NE | 166 km² | +1.5 °C | 2.3 °C |
| FR – NE | 145 km² | +0.9 °C | 1.6 °C |
| GE – VD | 46 km² | +1.7 °C | 2.9 °C |
| BL – SO | 1.2 km² | −2.8 °C | 3.5 °C (BL Klassenmitte) |
| BL – BS | 0.1 km² | −3.5 °C | 4.2 °C (BL Klassenmitte) |

Am nächsten liegen SG und TG. Auch dort weichen aber 44 % der Zellen um mehr als 1 °C ab, und die TG-Methode
ist nicht dokumentiert. Selbst NE und VD (gleiches Büro, Modell, Höhe und Referenzperiode, aber andere
Starttemperatur und Station) unterscheiden sich um 2 °C MAE.

Die Abweichungen von mehreren Grad bestätigen, dass die Karten nicht dasselbe aussagen. Ein Wert von z. B.
38 °C bedeutet je nach Kanton etwas anderes. Nur NW, OW, UR und SZ passen an ihren (kleinen, überwiegend
alpinen) Grenzflächen gut zusammen. Eine gemeinsame Methode ist für sie aber nicht belegt: SZ hat eine
eigene Analyse (EKP23+), für NW, OW und UR fehlen die Methodenangaben.

### Entscheid

Es gibt **keine** Gruppe von Kantonen, deren Methode, Aussage und Auflösung nachweislich identisch sind.
Daher wurde **kein** zusammengeführter Layer erstellt; alle Kantone bleiben getrennte Layer. Das
Statusfeld `in_ch_layer = "nein"` mit `grund_nicht_ch` dokumentiert das je Kanton.

Ein methodisch sauberer CH-Layer setzt eine einheitliche Neurechnung voraus (gleiches Modell und gleicher
meteorologischer Antrieb für die ganze Schweiz). Auf geodienste.ch (K001) ist nur die Darstellung
harmonisiert, nicht die Modellierung.

## 4. Inhalt

```
PET/
├── PET_Schweiz.gdb               File-GDB (LV95)
│   ├── PET_Kantone_Status        26 Kantone: Kategorie 1–5, Beleg, Status, Quelle, Modell, Auflösung, Höhe, Referenz, Links
│   ├── PET_Datenabdeckung        tatsächliche Datenabdeckung je Datensatz (50 m)
│   ├── PET_Datensaetze           Tabelle: Datei, Quelle, abgedeckte Kantone, Statistik, Validierung
│   ├── PET_Ueberlappung          Tabelle: Grenzvergleich zwischen Kantonen
│   └── PET_K001_Legende          K001-Klassen und Farben (KGK-Darstellungsmodell)
├── raster/
│   ├── pet_<kt>_<res>m.tif       PET in °C (float32, NoData 9999), je Kanton (BL: Klassenmitte)
│   ├── pet_bl_10m_klassen.tif    BL: Original-PET-Klassen 1–14 mit BL-Legendenfarben
│   └── pet_k001_<kt>_<res>m.tif  K001-Klassen 1–16 mit Farbtabelle (sofort darstellbar)
├── scripts/                      reproduzierbare Verarbeitung (siehe unten)
├── daten/uebersicht_kantone_kategorien.csv   Übersicht 5 Kategorien
└── daten/validierung/            Validierungs- und Überlappungsergebnisse
```

**Raster in die GDB übernehmen:** Mit Open-Source-Werkzeugen (GDAL) lassen sich keine Raster in eine File-GDB
schreiben. Die Raster liegen deshalb als GeoTIFF bei. In ArcGIS Pro importiert sie das folgende Skript als
Raster-Datasets in die GDB (`PET_<KT>_<res>m`, `PET_K001_<KT>_<res>m`):

```
scripts/arcpy_raster_in_gdb.py
```

Die GeoTIFFs lassen sich auch direkt in ArcGIS oder QGIS laden.

## 5. Reproduzieren

```bash
pip install geopandas pyogrio rasterio shapely requests
```

```bash
python scripts/extract_pet_wms.py ag be bs fr lu nw ow so sz ur vd zg zh --out daten/raster_kantone --boundaries <swissBOUNDARIES3D.gpkg>
```

```bash
python scripts/extract_kanton_wms.py tg daten/raster_kantone/pet_tg_10m.tif
```

```bash
python scripts/extract_bl_wms.py daten/raster_klassen/pet_bl_10m.tif
```

```bash
python scripts/extract_kanton_wms.py ne daten/raster_kantone/pet_ne_10m.tif
```

```bash
curl -o daten/raster_roh/ge.tif https://ge.ch/sitg/geodata/SITG/COG-DATA/CLIMAT_PET_14H00_P0_2020.tif
```

```bash
python scripts/prepare_sg.py daten/raster_roh/pet_roh_sg_10m.tif <swissBOUNDARIES3D.gpkg> daten/raster_kantone/pet_sg_10m.tif
```

```bash
python scripts/download_zh_wcs.py daten/raster_roh/zh.tif
```

```bash
python scripts/compare_raw_vs_wms.py <original.tif> <rekonstruktion.tif> <out.json>
```

```bash
python scripts/compare_overlaps.py <rasterordner> daten/validierung/ueberlappung_wms.csv
```

```bash
python scripts/build_gdb.py <PET-Ordner> <swissBOUNDARIES3D.gpkg>
```

Die SH-Rohdaten stammen aus `https://data.geo.sh.ch/ogd/klimakarten.zip`
(`raster/uncolored/klimamodell_tag_pet_sw.tif`), die SO-Rohdaten von
`https://files.geo.so.ch/ch.so.afu.klimaanalyse.pet_tag_ist/aktuell/`.
Die SG-Rohdaten liegen in der Nextcloud-Freigabe `https://data.geo.sg.ch/s/RMgBWPofwkaCawf` unter
`Geodaten/2 - Natur und Umwelt/K - Atmosphäre, Luft, Klima/Klimaanalysekarten/Resultat_Klimaanalyse_StGallen_23.05.2024.zip`
(`daten/PET_PHYSIOLOGISCH_AEQUIVALENTE_TEMPERATUR.tif`, 230 MB). Das ZIP (8 GB) muss nicht ganz geladen
werden: Einzelne Dateien lassen sich per WebDAV mit HTTP-Range lesen.

## 6. Quellen

- geodienste.ch – Kantonale Klimakarte PET: https://geodienste.ch/services/klimakarte_physiologisch_aequivalente_temperatur
- KGK-Modelldokumentation K001: https://models.kgk-cgc.ch/pdf/AKDM_K001_Klimakarte_PET_DE.pdf
- BE: https://geofiles.be.ch/geoportal/pub/lpi/KLIMAMODELL_BE_Bericht_DE.pdf
- BS: https://map.geo.bs.ch/file_proxy/KL_Stadtklima_Windstroemungsfeld/Endbericht_Basel_Klimaanalyse_Rev09_ohne_Anhang.pdf
- LU: https://klima.lu.ch/-/media/Klima/Dokumente/Klimakarten/Leseanleitung_Klimakarten_Kt_LU.pdf
- VD: https://www.vd.ch/fileadmin/user_upload/themes/environnement/climat/fichiers_pdf/Analyse_climatique_Vaud.pdf
- ZH: https://www.zh.ch/content/dam/zhweb/bilder-dokumente/themen/umwelt-tiere/klima/klimakarten/abschlussbericht_klimakarten_2024_zh.pdf
- NE: https://sitn.ne.ch/web/neat/Rapport_Analyse_climatique_canton_de_neuchatel.pdf
- SG: https://www.sg.ch/content/dam/sgch/bauen/raumentwicklung/richtplanung/klimakarten-technischer-bericht/Klimamodellierung_Dokumentation_20241128.pdf
- SG-Daten (Open Data): https://data.geo.sg.ch/s/RMgBWPofwkaCawf ; SG-Seite: https://www.sg.ch/bauen/raumentwicklung/kantonaleplanung/klimakarten.html
- AR: https://www.geoportal.ch/services/wms/ktar (Layer 3151 PET)
- TG: https://ows.geo.tg.ch/geofy_access_proxy/klimakarten_tag_pet ; opendata.swiss „Klimaanalysekarte Tag PET“
- GE: https://ge.ch/sitg/geodata/SITG/COG-DATA/CLIMAT_PET_14H00_P0_2020.tif ; https://ge.ch/sitg/carte/climat
- NE: https://sitn.ne.ch/services/wms (cl201_p0_jour_pet) ; https://sitn.ne.ch/theme/climat
- BL: GeoView https://geoview.bl.ch (Klimaanalyse > Tag > Humanbioklim. Situation PET-Index); WMS https://geowms.bl.ch (klima_analysekarten_2020_humanbioklimatische_situation_pet_index_tag_raster); GeoShop BL
- GR: https://klimawandel.gr.ch/de/klimatools/klimakarten/Seiten/20231211_karten.aspx
- GR: https://klimawandel.gr.ch/de/KW_Dokumente/13_Klimaanalyse%20Chur%20und%20Kanton%20Graub%c3%bcnden_20231116.pdf
- VS: https://www.vs.ch/documents/529400/45231692/Strategie+Umgang+mit+Klimarisiken.pdf/1b72feed-eebe-021e-6ecc-311a3ce4474e
- JU: https://www.jura.ch/Htdocs/Files/v/88de1c19946b39ee889defa211a29d21973eafb5071dab6c2e9f6a5906e3a7d8.pdf/V2_Guide_pour_lutter_contre_les_ilots_de_chaleur_SDT.pdf
- geocat.ch-Metadaten: SZ 78a0ea0f, SO 9b7eafbb, ZG c2ab3520, SH 2f81947a, LU 938d693a, ZH f0a3e580, UR ur-2226, TG fbbc7781, BL e37973fa
- Kantonsgrenzen: swisstopo swissBOUNDARIES3D 2026-01

Nutzungsbedingungen: Es gelten die Bedingungen der Kantone, in der Regel „freie Nutzung, Quellenangabe
Pflicht“; bei BS ist die kommerzielle Nutzung bewilligungspflichtig. Die Quellenangabe je Kanton steht im
Feld `quellen`.
