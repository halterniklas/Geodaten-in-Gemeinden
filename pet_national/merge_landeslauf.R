# PET-Landeskarte Schweiz (Landeslauf 2026-12): Kantonsdateien zu je einer Schweizer Karte zusammenfuegen.
#
# Eingabe: ein Ordner mit allen Dateien des Laufs (flach, ohne Unterordner), z. B. der OneDrive-Ordner
#   Desktop/Geodaten/Schweiz/PET/landeslauf_2026-12
#   pet_14h_<kt>_10m.tif bzw. pet_14h_<kt>_10m_partIJ.tif (grosse Kantone in Teilen), heatclass_<kt>_10m.tif,
#   quality_<kt>_10m.tif (2 Baender), pet_14h_<kt>_100m.tif. 5-m-Dateien (nur einzelne Staedte) werden nicht verwendet.
# Ausgabe (im Ordner "schweiz" daneben, Cloud Optimized GeoTIFF, LV95 / EPSG:2056):
#   pet_14h_schweiz_10m.tif     PET 14 Uhr, Grad C x 10 (int16), NA ausserhalb Siedlung + 100 m
#   heatclass_schweiz_10m.tif   Hitzeklassen 1 < 23, 2 23-29, 3 29-35, 4 35-41, 5 >= 41 Grad C
#   quality_schweiz_10m.tif     Band 1 Flags, Band 2 erwarteter Fehler (K x 10)
#   pet_14h_schweiz_100m.tif    100-m-Uebersicht
# Alle Kantone liegen im gleichen 10-m-Raster; wo sich die Ausschnitte zweier Kantone ueberlappen, hat nur einer Werte
# (jede Karte ist auf ihren Kanton zugeschnitten), daher reicht "erster gueltiger Wert".
#
# Benoetigt: install.packages("terra")
# Aufruf in R:  source("merge_landeslauf.R"); merge_landeslauf("C:/Users/<Name>/OneDrive - .../Desktop/Geodaten/Schweiz/PET/landeslauf_2026-12")
# oder in der Konsole:  Rscript merge_landeslauf.R "<Ordner>"
# Dauer: einige Minuten; braucht etwa 3 GB freien Platz fuer Zwischendateien.

library(terra)

merge_landeslauf <- function(ordner, ziel = file.path(ordner, "schweiz")) {
  dir.create(ziel, showWarnings = FALSE)
  terraOptions(progress = 1)
  alle <- list.files(ordner, pattern = "\\.tif$", full.names = TRUE)

  zusammen <- function(muster, datei, datatype, prepare = NULL) {
    f <- grep(muster, basename(alle), value = TRUE)
    if (length(f) == 0) stop("keine Dateien fuer ", muster)
    message(datei, ": ", length(f), " Dateien")
    rs <- lapply(file.path(ordner, f), function(x) {
      r <- rast(x)
      if (!is.null(prepare)) r <- prepare(r)
      r
    })
    m <- merge(sprc(rs), filename = tempfile(fileext = ".tif"), overwrite = TRUE,
               wopt = list(datatype = datatype))
    out <- file.path(ziel, datei)
    writeRaster(m, out, overwrite = TRUE, datatype = datatype, filetype = "COG",
                gdal = c("COMPRESS=DEFLATE", "PREDICTOR=2", "BIGTIFF=IF_SAFER"))
    message("  -> ", out, " (", round(file.size(out) / 1e6, 1), " MB)")
    invisible(out)
  }

  # PET 10 m: Kantonsdateien und Teile grosser Kantone (nodata -32768 ist in den Dateien gesetzt)
  zusammen("^pet_14h_[a-z]{2}_10m(_part[0-9]{2}(_[0-9]{2})?)?\\.tif$", "pet_14h_schweiz_10m.tif", "INT2S")
  # Hitzeklassen 10 m (nodata 0 ist gesetzt)
  zusammen("^heatclass_[a-z]{2}_10m\\.tif$", "heatclass_schweiz_10m.tif", "INT1U")
  # Qualitaet 10 m: ohne nodata-Angabe gespeichert; "keine Daten" ist Band 1 = 255 bzw. Band 2 = 0
  zusammen("^quality_[a-z]{2}_10m\\.tif$", "quality_schweiz_10m.tif", "INT1U", prepare = function(r) {
    r1 <- classify(r[[1]], cbind(255, NA)); r2 <- classify(r[[2]], cbind(0, NA))
    q <- c(r1, r2); names(q) <- c("flags", "expected_error_Kx10"); q
  })
  # Uebersicht 100 m
  zusammen("^pet_14h_[a-z]{2}_100m\\.tif$", "pet_14h_schweiz_100m.tif", "INT2S")
  message("fertig: ", ziel)
}

if (!interactive()) {
  a <- commandArgs(trailingOnly = TRUE)
  if (length(a) < 1) stop("Aufruf: Rscript merge_landeslauf.R <Ordner mit den Kantonsdateien>")
  merge_landeslauf(a[1])
}
