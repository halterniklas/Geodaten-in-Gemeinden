# Hinweise für Claude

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

Cloud-Sessions sehen nur dieses GitHub-Repo, **nicht** SharePoint/OneDrive. Wenn eine Aufgabe die grossen Dateien braucht, den Benutzer bitten, die Session lokal auszuführen oder die benötigte Datei bereitzustellen.
