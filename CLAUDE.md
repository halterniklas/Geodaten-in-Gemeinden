# Hinweise für Claude

> **Zweig `claude/pet-landeslauf-auto`:** Zuerst `AUTONOM_PET.md` lesen. Dort steht, wie der PET-Landeslauf
> ohne Rückfragen läuft und wohin die Ergebnisse kommen; das hat Vorrang vor «nachfragen» unten.

## Wo liegen welche Dateien?

Dieses Projekt nutzt **zwei Speicherorte**:

| Speicherort | Inhalt |
|---|---|
| **Dieses GitHub-Repo** | Skripte (`.py`), Notizen (`.md`), kleine Excel-/Word-Dateien (< 10 MB) |
| **SharePoint/OneDrive, Ordner `PET-Modell`** | Grosse Dateien (Geodaten, Modelle, grosse Exporte) |

Der SharePoint-Ordner liegt unter: `Dokumente > rag_datasets > PET-Modell` (Halter OneDrive).
Der Freigabe-Link wird bewusst **nicht** hier gespeichert, weil dieses Repo öffentlich ist.

## Regeln

1. **Keine Dateien über 10 MB ins Repo committen.** Grosse Dateien gehören in den Ordner `PET-Modell`.
2. **Keine Pfade fest in Skripte schreiben.** Skripte lesen den Ordner aus der Umgebungsvariable `PET_MODELL_DIR`:
   ```python
   import os
   from pathlib import Path
   DATA_DIR = Path(os.environ["PET_MODELL_DIR"])
   ```
3. Wenn `PET_MODELL_DIR` nicht gesetzt ist oder der Ordner nicht erreichbar ist: **nachfragen**, keine Daten erfinden und keine Ersatzdaten herunterladen.
4. Neue grosse Ergebnisdateien in `PET_MODELL_DIR` speichern, nicht im Repo.

## Lokal (eigener Computer)

Der Ordner `PET-Modell` wird über OneDrive mit dem Computer synchronisiert. Den lokalen Pfad einmalig setzen (PowerShell):

```
setx PET_MODELL_DIR "C:\Users\<Name>\<OneDrive-Ordner>\rag_datasets\PET-Modell"
```

## Cloud-Sessions (Claude Code im Browser/in der App)

Cloud-Sessions sehen SharePoint/OneDrive **nicht als Ordner**, können aber über den **Microsoft-365-Connector**
in den Ordner `PET-Modell` schreiben und daraus lesen (getestet am 10.12.2026).

- Ordner finden: Tool `sharepoint_folder_search` mit Name `PET-Modell`. Es liefert `driveId` und die Ordner-`id`.
  Die IDs und die Web-Adresse **nicht** ins Repo schreiben, weil das Repo öffentlich ist.
- Unterordner anlegen: `sharepoint_create_folder`.
- Dateien hochladen: `sharepoint_upload_file` mit `contentBase64` als **Dateiverweis**
  `sha256:<SHA-256 der Datei>:<absoluter Pfad>`. Den Inhalt nie als Base64 abtippen.
  - Grenze pro Datei etwa **7 MB** (in manchen Sessions bis 10 MB).
  - Grössere Karten vorher in Kacheln unter 7 MB aufteilen (GeoTIFF, deflate, predictor 3).
  - Getestet mit einem 5-MB-GeoTIFF.
  - Der Dateiverweis klappt nur für Dateien **im Repo-Ordner** (z. B. `pet_pilot/export/`, von `.gitignore`
    ausgeschlossen), nicht für Dateien unter `/home/user/data`. Vor dem Hochladen dorthin kopieren.
- Lesen: `read_resource` mit der `file:///…`-URI aus der Suche.
- Ist der Connector in einer Session nicht verfügbar: den Benutzer bitten, ihn unter
  claude.ai → Einstellungen → Connectors zu verbinden und eine neue Session zu starten.

Zwischendaten (Höhenmodelle, 2.5-m-Stapel) bleiben im Cloud-Container unter `/home/user/data`. Sie gehen verloren,
wenn der Container endet, und lassen sich mit den Skripten im Repo jederzeit neu erzeugen.

`PET_MODELL_DIR` gilt nur lokal. In Cloud-Sessions ersetzt der Connector diese Variable.

## Stand des PET-Projekts

Siehe `pet_pilot/README.md` (Pilot Schweiz, Dezember 2026), `pet_national/README.md` (Testlauf Zug) und `pet_pilot/NEXT_SESSION.md`
(Ablauf und Start-Prompt für den nächsten Lauf).
