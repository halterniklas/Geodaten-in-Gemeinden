# Auftrag: schweizweites PET-Modell (Übergabe an einen neuen Agenten)

Stand 10.12.2026. Repository `halterniklas/Geodaten-in-Gemeinden`, Branch `claude/sweet-turing-ohbjti`,
Ordner `PET/`. Alle Angaben unten sind aus `PET/README.md`, `PET/daten/uebersicht_kantone_kategorien.csv`
und der GDB `PET/PET_Schweiz.gdb` (Layer `PET_Kantone_Status`, `PET_Datenabdeckung`, `PET_Datensaetze`,
`PET_Ueberlappung`). Lies diese zuerst.

## 1. Was es an PET-Geodaten gibt

PET = physiologisch äquivalente Temperatur, 14 Uhr an einem heissen Sommertag, °C. Es gibt **keinen
PET-Datensatz des Bundes**. Alle Raster liegen in `PET/raster/` (LV95/EPSG:2056, Float32, °C, NoData 9999,
Gebäude = NoData). Liste: `PET/raster/dateien.txt`. Werteraster: `pet_<kt>_<res>m.tif`;
`pet_k001_*` sind nur Klassenbilder (nicht als Zielgrösse verwenden).

| Datensatz | deckt ab | Auflösung | Modell | PET-Höhe | Werte |
|---|---|---|---|---|---|
| pet_ag/fr/nw/ow/sz/ur/zh_5m, pet_be/bs/lu/so/vd/zg_10m | je ganzer Kanton | 5 / 10 m | meist FITNAH-3D (GEO-NET), AG/FR/NW/OW/UR unbekannt | 1.1 m, BE/BS/ZG 2 m | aus WMS rekonstruiert, 0.5-°C-Stufen (MAE 0.4–0.5 °C gegen Rohdaten SO/ZH) |
| pet_sh_10m | SH (+ Umland) | 10 m | FITNAH-3D | ? | Rohwerte |
| pet_ge_10m | GE (+ Umland) | 10 m | FITNAH-3D | 1.1 m | Rohwerte, Referenz 1981–2010 |
| pet_ne_10m | NE (+ Umland) | 10 m | FITNAH-3D | 1.1 m | WMS rekonstruiert, MAE 0.13 °C |
| pet_tg_10m | TG | 10 m | unbekannt (wie SG/Meteotest?) | 1.2 m | WMS rekonstruiert, 0.5 °C |
| pet_sg_10m | SG, AR, AI, GL (86 %), GR-Teil Chur/Landquart/Prättigau (486 km²) | 10 m | **PALM-4U** (Meteotest), realer Hitzetag 24.07.2019 | 1.2 m | Rohwerte 0.1 °C |
| pet_bl_10m | BL | 10 m | FITNAH-3D (sek.) | 2 m (sek.) | **nur 14 Klassen (Klassenmitte, Klassenbreite 1–6 °C)** → nur schwach gewichten oder nur zur Prüfung |

## 2. Wo es keine PET-Geodaten gibt

- **VS:** Karten 2035/2060 erstellt, aber nicht publiziert (geodienste.ch ab 01.07.2027).
- **TI:** keine modellierte PET-Karte; nur Satellitenstudie SUPSI 2023 (PET aus LST, 70 m, nur PDF).
- **JU:** nachweislich keine (geodienste.ch „keine Daten“).
- **GR** ausser dem Raum Chur/Landquart/Prättigau (Thusis/Ilanz nur PDF), **GL** Süden (14 %).

## 3. Warum ein eigenes Modell nötig ist

Die Kantonsdaten wurden **nicht** zusammengeführt: Modell (FITNAH-3D vs. PALM-4U), PET-Höhe (1.1/1.2/2 m),
Antrieb (idealisierter Strahlungstag vs. realer Tag 2019), Referenzperiode und Auflösung unterscheiden sich.
Abweichungen in Überlappungen (`PET/daten/validierung/ueberlappung_wms.csv`):
SG–TG MAE 1.3 °C; NE–VD 2.0 °C; SG–ZH +6.8 °C; SG–SZ +9.2 °C; SH–TG −7.6 °C; BL–SO −2.8 °C; BL–BS −3.5 °C.
**Konsequenz:** Ein Modell darf die Rohwerte nicht naiv poolen. Es muss die Quellenunterschiede abbilden
(z. B. Datensatz-/Modelltyp als Effekt, der bei der Vorhersage auf eine Referenz gesetzt wird, oder
Ziele vorher per Überlappung auf eine Referenz kalibrieren) und das offen dokumentieren.

## 4. Auftrag

1. **Ein schweizweites, einheitliches PET-Modell trainieren** (statistisch/ML, z. B. Gradient Boosting),
   das PET 14 Uhr aus flächendeckend verfügbaren, offenen Prädiktoren schätzt und für die ganze Schweiz
   (inkl. VS, TI, JU, GR) ein Raster liefert. Zielauflösung pragmatisch 25 m (oder 50 m, wenn Rechenzeit/
   Speicher nicht reichen); Gebäude maskieren wie in den Quelldaten.
   - Prädiktoren (Vorschlag, alle offen): Höhe/Hangneigung/Exposition/Besonnung (swissALTI3D bzw. DHM25,
     swisstopo), Gebäude-/Versiegelungsanteil und Gebäudehöhe (swissTLM3D, swissBUILDINGS3D),
     Vegetation/Baumbedeckung und -höhe (swissTLM3D Bodenbedeckung, Vegetationshöhenmodell LFI/WSL,
     Copernicus HRL Tree Cover/Imperviousness), Gewässer, Arealstatistik, Distanz zu Wald/Wasser,
     Nachbarschaftsstatistiken (Fokalfenster 50–500 m), Klimainformation (z. B. MeteoSchweiz-Normwerte
     Tmax Juli, Rasterdaten) und eine Kodierung des Quelldatensatzes/Modelltyps.
   - Stichprobe aus allen Werterastern ziehen (stratifiziert nach Datensatz und Landbedeckung, BL schwach
     oder gar nicht), Training auf aggregierter Auflösung.
2. **Validierung mit räumlich getrennten Städten:** mindestens **2 Städte komplett aus dem Training
   herausnehmen** (Leave-City-Out, inkl. Puffer ~2 km), z. B. **Basel (BS)** und **Genf (GE)** – oder Bern,
   Lausanne, Luzern, St. Gallen, Winterthur, Neuchâtel. Je Stadt gegen die offizielle PET-Karte
   vergleichen: Bias, MAE, RMSE, r, Anteil gleiche K001-Klasse (2-°C-Klassen), Karten
   Modell/Referenz/Differenz, Verteilung nach Landbedeckung. Zusätzlich normale räumliche CV nach Kanton.
   Zum Vergleich: wie gut ist das Modell im Verhältnis zu den Unterschieden zwischen den kantonalen
   Modellen selbst (Überlappungs-MAE oben)?
3. **Plausibilität in Lückenkantonen** (keine Referenz): z. B. Sion, Lugano, Delémont, Chur-Süd – Karten
   und Kennwerte zeigen, klar als ungeprüft kennzeichnen. Wo vorhanden, mit der TI-Satellitenstudie
   qualitativ vergleichen.
4. **Ablage:** Skripte nach `PET/modell/scripts/`, Ergebnisse (Kennzahlen CSV/JSON, PNG-Karten, Bericht
   `PET/modell/README.md`) nach `PET/modell/`. Das CH-Raster nur ins Repo, wenn < 100 MB (sonst gekachelt
   oder als Cloud-Optimized GeoTIFF mit Kompression/Rundung auf 0.1 °C; keine Datei > 100 MB committen).
   Commit und Push auf `claude/sweet-turing-ohbjti`; Commit-Nachrichten enden mit den Attributionszeilen
   aus der Sitzung. Kein Pull Request.

## 5. Hinweise

- Der Netzwerkzugang ist eingeschränkt. Erreichbar sein sollten Paketregistries und GitHub; swisstopo
  (data.geo.admin.ch, api3.geo.admin.ch) und andere Hosts eventuell nicht → bei Blockade den Host nennen
  und, wo möglich, auf eine erreichbare offene Quelle ausweichen. Keine Daten erfinden.
- Speicherplatz ist begrenzt: Prädiktoren nur auf benötigte Auflösung laden, Zwischenstände im Scratchpad.
- Das Modell ersetzt keine Klimamodellierung (FITNAH/PALM). Im Bericht klar sagen, was es kann
  (einheitliche, grobe Abschätzung mit Unsicherheit) und was nicht.
