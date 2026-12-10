# PET Schweiz in R laden – automatisch von GitHub (Pakete: terra, sf)
# install.packages(c("terra", "sf"))
library(terra); library(sf)

release <- "https://github.com/halterniklas/Geodaten-in-Gemeinden/releases/download/pet-2026-12-10"
ziel <- file.path(path.expand("~"), "PET_Schweiz"); dir.create(ziel, showWarnings = FALSE)
gpkg <- file.path(ziel, "PET_Schweiz.gpkg")
if (!file.exists(gpkg)) {
  options(timeout = 3600)
  download.file(paste0(release, "/PET_Schweiz.gpkg"), gpkg, mode = "wb")
}

# Vektorlayer und Tabellen (Status mit 5 Kategorien, Abdeckung, Datensaetze, Ueberlappung, Legende)
st_layers(gpkg)
status <- st_read(gpkg, "PET_Kantone_Status")

# Alle PET-Raster als benannte Liste (Werte in degC, NoData bereits maskiert)
tabellen <- st_read(gpkg, query = "select table_name from gpkg_contents where data_type <> 'features' and data_type <> 'attributes'", quiet = TRUE)$table_name
pet <- lapply(setNames(tabellen, tabellen), function(t) rast(paste0("GPKG:", gpkg, ":", t)))
names(pet)
plot(pet$pet_zh_5m, main = "PET 14 Uhr ZH (degC)")
