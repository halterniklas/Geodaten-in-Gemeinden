# PET-Landeskarte: autonomer Lauf

Diese Datei gilt für den Zweig `claude/pet-landeslauf-auto` und hat **Vorrang** vor allen Stellen in `CLAUDE.md`
und `pet_pilot/NEXT_SESSION.md`, die «nachfragen» oder «Frag mich vor dem Start» verlangen.

## Arbeitsweise: nicht nachfragen

Der Benutzer hat diesen Lauf im Voraus freigegeben. Er ist während des Laufs **nicht** am Bildschirm.

- **Nicht im Chat nachfragen und nicht auf Bestätigung warten.** Bei offenen Entscheidungen die Vorgabe unten
  nehmen; gibt es keine, die naheliegende Variante wählen und im Bericht festhalten.
- Alle Werkzeugaufrufe, die für diesen Lauf nötig sind, gelten als vom Benutzer genehmigt: Befehle im Container,
  Downloads, Commits und Pushes **auf diesen Zweig**, Ordner anlegen und Dateien hochladen in den Zielordner
  unten.
- Technisch werden Rückfragen des Systems über `.claude/settings.json` (Allow-Regeln) und den Modus «Auto»
  abgeschaltet, nicht über diese Datei. Erscheint trotzdem eine Berechtigungsabfrage, ist sie für den Benutzer
  bestimmt; nicht im Chat darum bitten, sondern mit dem weitermachen, was ohne sie geht.
- Nicht erlaubt bleibt: Dateien in OneDrive/SharePoint löschen oder verschieben, Mails oder Teams-Nachrichten
  senden, auf andere Zweige pushen, Daten erfinden oder Ersatzdaten unterschieben.
- Erst am Ende (oder wenn der Lauf endgültig nicht weitergeht) eine kurze Zusammenfassung schreiben.

## Anleitung zum Rechnen

Die Kette ist fertig und getestet. Alles Nötige steht im Repo (übernommen vom Zweig `claude/clever-bardeen-kx98e1`):

- [`pet_pilot/NEXT_SESSION.md`](pet_pilot/NEXT_SESSION.md): Ablauf, Abschnitt «Plan Landeslauf» und «Zug neu erzeugen»
- [`pet_national/README.md`](pet_national/README.md): Testlauf Zug, Kennzahlen, Produkte
- [`pet_national/run_national.py`](pet_national/run_national.py): ganzer Landeslauf Kanton für Kanton, Zug zuerst als Prüfung
- [`pet_zuerich/model/RECREATE_INTERMEDIATES.md`](pet_zuerich/model/RECREATE_INTERMEDIATES.md) und
  [`pet_zuerich/model/run_all.sh`](pet_zuerich/model/run_all.sh): Grunddaten (swissBOUNDARIES3D, swissTLM3D,
  Stationsmetadaten) neu erzeugen
- [`CLAUDE.md`](CLAUDE.md): Speicherregeln und Upload über den Microsoft-365-Connector

Ursprung auf GitHub: <https://github.com/halterniklas/Geodaten-in-Gemeinden/tree/claude/clever-bardeen-kx98e1>
(Anleitung: [NEXT_SESSION.md](https://github.com/halterniklas/Geodaten-in-Gemeinden/blob/claude/clever-bardeen-kx98e1/pet_pilot/NEXT_SESSION.md),
[pet_national/README.md](https://github.com/halterniklas/Geodaten-in-Gemeinden/blob/claude/clever-bardeen-kx98e1/pet_national/README.md)).
Gibt es dort neuere Commits an `pet_national/`, sie vor dem Start mit `git merge origin/claude/clever-bardeen-kx98e1` holen.

## Vorgaben (statt Rückfragen)

| Frage | Vorgabe |
|---|---|
| Modell | E10 (`pet_national/cfg_E10.json`), keine Anpassung |
| Reihenfolge | `ORDER` in `run_national.py`, Zug zuerst |
| Test-Kantone | LU und NW (wie im Skript, `VALIDATE`) |
| Zug-Prüfung schlägt fehl | Ursache im Bericht festhalten, **nicht** am Modell drehen, Lauf beenden |
| Arbeitsordner | `/home/user/data/nat2` |
| Lauf-Name | `landeslauf_2026-12` |
| Lange Prozesse | mit `setsid nohup … & disown` starten, Fortschritt über `status.json` und Logs prüfen |

## Wohin mit den Ergebnissen

**Ziel: OneDrive des Benutzers, Ordner `Desktop/Geodaten/Schweiz/PET`.** Dieser Ordner wird über OneDrive auf
den Desktop des Benutzers synchronisiert; was dort hochgeladen wird, liegt danach lokal auf seinem Computer.

- Ordner finden: `sharepoint_folder_search` mit Name `PET`; den Treffer nehmen, dessen Pfad auf
  `Desktop/Geodaten/Schweiz/PET` endet. IDs und Web-Adressen **nicht** ins Repo schreiben (Repo ist öffentlich).
- Darin `landeslauf_2026-12/<kürzel>/` anlegen (`sharepoint_create_folder`) und je Kanton die Dateien aus
  `pet_national/export/<kürzel>/` hochladen (`sharepoint_upload_file`, Dateiverweis
  `sha256:<SHA-256>:<absoluter Pfad>`, unter 7 MB je Datei; `run_national.py` teilt grössere Karten schon auf).
- **Nach jedem Kanton** hochladen und Skripte, Berichte und kleine Tabellen auf diesen Zweig committen und pushen.
- Wiederaufnahme: Kantone, deren Unterordner in `landeslauf_2026-12/` schon vollständig ist (alle Dateien aus
  `summary_<kürzel>.json` vorhanden), überspringen.
- Am Ende `pet_national/REPORT_landeslauf.md` schreiben (Kennzahlen je Kanton, Validierung LU/NW, Probleme) und
  dieselbe Datei auch in den Zielordner hochladen.

## Umgebung

Die Cloud-Umgebung installiert beim Start per Setup-Skript: `rasterio geopandas pyogrio shapely pyproj scipy
scikit-learn matplotlib pythermalcomfort pvlib elapid`. Fehlt etwas, selbst mit `pip install` nachinstallieren.

## Grunddaten in einem neuen Container (erprobt am 17.12.2026, etwa 25 Minuten)

```
mkdir -p /home/user/data/{boundary,areal,pet2/src/tlm,output,dl,logs,nat/smn}
pip install planetary-computer pystac-client xarray netCDF4
cd /home/user/data/dl
curl -sSfLO https://data.geo.admin.ch/ch.swisstopo.swissboundaries3d/swissboundaries3d_2026-01/swissboundaries3d_2026-01_2056_5728.gpkg.zip
curl -sSfLO https://data.geo.admin.ch/ch.bfs.arealstatistik/arealstatistik/arealstatistik_2056.csv.zip
curl -sSfL -o ../pet2/src/meta_stations.csv https://data.geo.admin.ch/ch.meteoschweiz.ogd-smn/ogd-smn_meta_stations.csv
curl -sSfL -o tlm.gdb.zip https://data.geo.admin.ch/ch.swisstopo.swisstlm3d/swisstlm3d_2026-02/swisstlm3d_2026-02_2056_5728.gdb.zip
unzip -qo swissboundaries3d_2026-01_2056_5728.gpkg.zip -d ../boundary; unzip -qo arealstatistik_2056.csv.zip -d ../areal
cd ../pet2/src/tlm && unzip -qo /home/user/data/dl/tlm.gdb.zip '*a0000000[1-8].*' '*a00000016.*' '*a00000023.*' '*a00000027.*'; rm /home/user/data/dl/*.zip
cd /home/user/Geodaten-in-Gemeinden
python uhi/uhi_switzerland.py --data-dir /home/user/data/uhi_data --out-dir /home/user/data/output --workers 8   # ~15 min, danach uhi_data löschen
python pet_national/scenario_national.py hotdays /home/user/data/nat/smn                                         # 133 Tage
python pet_national/mask_tiles.py 9 /home/user/data/nat/zg_tmp
python pet_national/fetch_ref_canton.py zg 9 /home/user/data/nat/zg_tmp/tiles.json 5 /home/user/data/nat/zg/ref  # Kantonskarte Zug
setsid nohup python pet_national/run_national.py /home/user/data/nat2 > /home/user/data/logs/national.log 2>&1 & disown
setsid nohup python pet_national/sync_results.py /home/user/data/nat2 claude/pet-landeslauf-auto 120 > /home/user/data/logs/sync.log 2>&1 & disown
```

Der ganze Lauf dauerte am 17./18.12.2026 rund 12 Stunden. Graubünden brauchte Speicherkorrekturen (`water_fields.py`,
`finalize_canton.py`, schon eingebaut). Nach einem Neustart der Session `run_national.py` und `sync_results.py` einfach
neu starten; fertige Kantone und Kacheln werden übersprungen. Hochladen pro Kanton **eine Datei pro Aufruf** mit
`conflictBehavior: replace` (bei einem Neustart gehen parallele Aufrufe verloren). Dateien über 7 MB (Bern
`pet_14h_be_10m_part00.tif`) vor dem Hochladen weiter teilen.
