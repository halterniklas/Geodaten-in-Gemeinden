# PET – Physiologisch Äquivalente Temperatur, Schweiz (Stand 08.12.2026)

Sammlung aller öffentlich und automatisiert beziehbaren Geodaten zur PET (Wärmebelastung im Freien um
14 Uhr an einem Sommertag) in **`PET_Schweiz.gdb`**, mit Verfügbarkeits-, Methoden- und Vergleichsanalyse.

**Kurzfazit:** Es gibt keinen PET-Datensatz des Bundes. 14 Kantone liefern PET-Raster, die jetzt in der GDB
liegen. Die kantonalen Modellierungen sind **nicht nach derselben Methode** erstellt (Modell, PET-Höhe,
Auflösung, Referenzperiode und Starttemperatur unterscheiden sich). An den Kantonsgrenzen zeigen die Daten
Niveausprünge von bis zu 4–5 °C. Nach der Vorgabe (zusammenführen nur bei identischer Methode, Aussage und
Auflösung) wurde deshalb **kein schweizweiter PET-Layer** zusammengeführt. Die Kantonslayer liegen
einheitlich aufbereitet nebeneinander (gleiches Koordinatensystem LV95, Einheit °C, NoData, K001-Symbolisierung).

## 1. Welche Kantone haben PET-Daten?

| Kanton | Status | Quelle in der GDB | Auflösung | Modell | PET-Höhe |
|---|---|---|---|---|---|
| AG | in GDB | geodienste.ch WMS | 5 m | unbekannt (Neumodellierung 2026) | unbekannt |
| BE | in GDB | geodienste.ch WMS | 10 m | FITNAH-3D, GEO-NET | **2 m** |
| BS | in GDB | geodienste.ch WMS | 10 m | FITNAH-3D, GEO-NET | **2 m** |
| FR | in GDB | geodienste.ch WMS | 5 m | unbekannt | unbekannt |
| LU | in GDB | geodienste.ch WMS | 10 m | FITNAH-3D, GEO-NET | 1.1 m |
| NW | in GDB | geodienste.ch WMS | 5 m | unbekannt | unbekannt |
| OW | in GDB | geodienste.ch WMS | 5 m | unbekannt | unbekannt |
| SO | in GDB | geodienste.ch WMS (+ Rohdaten zur Kontrolle) | 10 m | FITNAH, GEO-NET | 1.1 m |
| SZ | in GDB | geodienste.ch WMS | 5 m | FITNAH-3D | 1.1 m |
| UR | in GDB | geodienste.ch WMS | 5 m | unbekannt | unbekannt |
| VD | in GDB | geodienste.ch WMS | 10 m | FITNAH-3D, GEO-NET | 1.1 m |
| ZG | in GDB | geodienste.ch WMS | 10 m | FITNAH-3D, GEO-NET (sek.) | 2 m (sek.) |
| ZH | in GDB | geodienste.ch WMS (+ WCS zur Kontrolle) | 5 m | FITNAH-3D, GEO-NET | 1.1 m |
| SH | in GDB | Rohdaten data.geo.sh.ch (OGD-ZIP) | 10 m | FITNAH-3D | unbekannt |
| BL | vorhanden, nicht in GDB | geoview.bl.ch / GeoShop; geodienste ab 01.07.2027 | 10 m | FITNAH-3D (sek.) | 2 m (sek.) |
| GE | vorhanden, nicht in GDB | SITG CLIMAT_PET_14H00_P0_2020 | 10 m | FITNAH-3D, GEO-NET | 1.1 m |
| NE | vorhanden, nicht in GDB | SITN, Thema climat | 10 m | FITNAH-3D, GEO-NET | 1.1 m |
| SG | vorhanden, nicht in GDB | geoportal.ch; geodienste Q4 2027 | 10 m | **PALM-4U, Meteotest** | 1.1 m |
| TG | vorhanden, nicht in GDB | ThurGIS WMS (opendata.swiss) | 10 m | unbekannt | unbekannt |
| GR | nur PDF-Karten (Teilgebiete) | klimawandel.gr.ch | – | Meteotest | – |
| AR, GL | in Erarbeitung / unklar (Partner Projekt Raum Ostschweiz, PALM-4U) | – | – | – | – |
| VS | in Erarbeitung | – | – | – | – |
| AI, JU | keine gefunden | – | – | – | – |
| TI | keine Modellierung (nur Satelliten-Hitzeinselstudie SUPSI 2023) | – | – | – | – |

„sek.“ = nur aus Sekundärquelle (Suchtreffer, Querverweis), nicht im Originaldokument verifiziert.

**Warum BL, GE, NE, SG und TG nicht in der GDB sind:** Für diese Kantone gibt es keinen Dienst, aus dem die
Rasterwerte frei und automatisiert beziehbar waren. Die Dienste brauchen Shop-Bestellung oder Login, sind
in diesem Cloud-Netz gesperrt oder bieten nur einen Darstellungsdienst ohne Werte. Für BL und SG ist der
geodienste.ch-Dienst für 2027 angekündigt.

**Bundesebene:** MeteoSchweiz, BAFU und swisstopo bieten keinen PET-Layer an. Der harmonisierte Dienst
„Kantonale Klimakarte – PET“ auf geodienste.ch (KGK-Modell K001) ist ein Aggregationsdienst der Kantone.
Er bietet derzeit nur einen WMS; der Datenbezug ist für alle Kantone „im Aufbau“.

## 2. Wie die Werte gewonnen wurden

### geodienste.ch-WMS (13 Kantone)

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

### Validierung gegen Originaldaten

| Prüfung | Bias | MAE | Anteil Abweichung ≤ 0.5 °C | r | Gleiche K001-Klasse |
|---|---|---|---|---|---|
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
| Modell / Antrieb | FITNAH-3D mit idealisiertem autochthonem Tag (GEO-NET) bei den meisten Kantonen. SG dagegen: PALM-4U mit einem realen Hitzetag (24.07.2019, COSMO-1-Antrieb). AG, FR, NW, OW, UR: nicht dokumentiert. |
| PET-Höhe über Grund | **2 m**: BE, BS, (ZG, BL sek.). **1.1 m**: LU, SO, SZ, VD, ZH, GE, NE, SG |
| Auflösung | **5 m**: AG, FR, NW, OW, SZ, UR, ZH. **10 m**: BE, BS, LU, SO, VD, ZG, SH (BL, GE, NE, SG, TG) |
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
│   ├── PET_Kantone_Status        26 Kantone: Status, Quelle, Modell, Auflösung, Höhe, Referenz, Links
│   ├── PET_Datenabdeckung        tatsächliche Datenabdeckung je Datensatz (50 m)
│   ├── PET_Datensaetze           Tabelle: Datei, Quelle, Statistik, Validierung
│   ├── PET_Ueberlappung          Tabelle: Grenzvergleich zwischen Kantonen
│   └── PET_K001_Legende          K001-Klassen und Farben (KGK-Darstellungsmodell)
├── raster/
│   ├── pet_<kt>_<res>m.tif       PET in °C (float32, NoData 9999), je Kanton
│   └── pet_k001_<kt>_<res>m.tif  K001-Klassen 1–16 mit Farbtabelle (sofort darstellbar)
├── scripts/                      reproduzierbare Verarbeitung (siehe unten)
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
- geocat.ch-Metadaten: SZ 78a0ea0f, SO 9b7eafbb, ZG c2ab3520, SH 2f81947a, LU 938d693a, ZH f0a3e580, UR ur-2226, TG fbbc7781, BL e37973fa
- Kantonsgrenzen: swisstopo swissBOUNDARIES3D 2026-01

Nutzungsbedingungen: Es gelten die Bedingungen der Kantone, in der Regel „freie Nutzung, Quellenangabe
Pflicht“; bei BS ist die kommerzielle Nutzung bewilligungspflichtig. Die Quellenangabe je Kanton steht im
Feld `quellen`.
