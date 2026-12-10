# PET Schweiz in R laden - automatisch von GitHub (Pakete: terra, sf)
# install.packages(c("terra", "sf"))
library(terra); library(sf)

basis <- "https://raw.githubusercontent.com/halterniklas/Geodaten-in-Gemeinden/refs/heads/claude/sweet-turing-ohbjti/PET"
ziel  <- file.path(path.expand("~"), "PET_Schweiz")
dir.create(file.path(ziel, "raster"), recursive = TRUE, showWarnings = FALSE)
options(timeout = 3600)

hole <- function(rel) {
  dst <- file.path(ziel, rel)
  if (!file.exists(dst)) download.file(paste0(basis, "/", rel), dst, mode = "wb")
  dst
}

# 1. Alle Raster herunterladen (nur beim ersten Mal, ca. 0.5 GB)
dateien <- readLines(paste0(basis, "/raster/dateien.txt"))
tifs <- vapply(paste0("raster/", dateien), hole, "")

# 2. GDB mit Status (5 Kategorien), Abdeckung und Tabellen
gdbzip <- hole("PET_Schweiz.gdb.zip")
gdb <- file.path(ziel, "PET_Schweiz.gdb")
if (!dir.exists(gdb)) unzip(gdbzip, exdir = ziel)
st_layers(gdb)
status <- st_read(gdb, "PET_Kantone_Status")

# 3. Alle Werteraster (degC, 14 Uhr) als benannte Liste; NoData 9999 ist gesetzt
werte <- tifs[!grepl("k001|klassen", tifs)]
pet <- lapply(setNames(werte, tools::file_path_sans_ext(basename(werte))), rast)
names(pet)
plot(pet$pet_zh_5m, main = "PET 14 Uhr ZH (degC)")
