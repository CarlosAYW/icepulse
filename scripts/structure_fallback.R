#!/usr/bin/env Rscript
# Fallback-Wandgeometrie für Routen, bei denen die automatische Routenerkennung
# (analysis/icefall_structure/03_build_icefall_structure.R) fehlschlug oder unsicher blieb.
#
# Exposition: aus der Routentabelle (aspect_deg).
# Neigung:    Hangneigung aus dem DEM im Umkreis von FALLBACK_RADIUS_M um den Punkt
#             (Mittel und 90-%-Quantil, auf ~2 m gerechnet). Ist das 90-%-Quantil
#             flacher als MIN_WALL_DEG, liegt der Punkt offenbar nicht in der Wand;
#             dann bleibt die Neigung leer und diagram_uid.R nimmt DEFAULT_SOLAR_TILT_DEG.
# Die Zeilen kommen mit line_status = "fallback" in icefall_structure_analysis.csv,
# damit sie später durch eine echte Routenanalyse ersetzt werden können
# (scripts/structure_fehlende.py --uids=... --ersetzen). Die QA-Zeile bleibt als Beleg.
#
# Aufruf aus dem IcePulse-Ordner:  Rscript scripts/structure_fallback.R [--uids=1,2]

suppressPackageStartupMessages({
  library(dplyr)
  library(readr)
  library(terra)
})
terraOptions(progress = 0)

FALLBACK_RADIUS_M <- 30
TARGET_RES_M <- 2
MIN_WALL_DEG <- 35
FALLBACK_FLAGS <- c("route_failed", "low_confidence", "support_metrics_incomplete")

OUT_DIR <- "data/derived/icefall_structure"
PATH_ANALYSIS <- file.path(OUT_DIR, "icefall_structure_analysis.csv")
PATH_QA <- file.path(OUT_DIR, "icefall_structure_qa.csv")
PATH_ROUTES <- "data/Koordinaten_Wasserfaelle/eisklettern_links_entries_diff.csv"
DEM_DIR <- Sys.getenv("ICEFALL_DEM_DIR", "data/DEM")

# gleiche Reihenfolge wie in 03_build_icefall_structure.R
DEM_SPECS <- list(
  list(id = "oetztal_50cm", label = "DOM_Oetztal_50cm", path = file.path(DEM_DIR, "DOM_Oetztal_50cm.tif")),
  list(id = "bev_1m", label = "BEV_ALS_DTM_1m", path = Sys.getenv("ICEFALL_BEV_1M_VRT", "data/DEM/BEV_1m/mosaik/mosaik.vrt")),
  list(id = "tirol_5m", label = "DGM_Tirol_5m_epsg31254_2006_2020", path = file.path(DEM_DIR, "DGM_Tirol_5m_epsg31254_2006_2020.tif")),
  list(id = "at_5m", label = "DGM_AT_5m_epsg31287", path = file.path(DEM_DIR, "DGM_AT_5m_epsg31287.tif")),
  list(id = "eudem_25m", label = "eudem_dem_3035_europe", path = file.path(DEM_DIR, "eudem_dem_3035_europe.tif"))
)

args <- commandArgs(trailingOnly = TRUE)
uid_arg <- sub("^--uids=", "", grep("^--uids=", args, value = TRUE))
uid_filter <- if (length(uid_arg)) as.integer(strsplit(uid_arg[[1]], ",")[[1]]) else integer(0)

to_num <- function(x) suppressWarnings(as.numeric(gsub(",", ".", as.character(x))))

analysis <- read_csv(PATH_ANALYSIS, col_types = cols(.default = col_character()), progress = FALSE)
qa <- read_csv(PATH_QA, col_types = cols(.default = col_character()), progress = FALSE)
routes <- read_delim(PATH_ROUTES, delim = ";", col_types = cols(.default = col_character()), progress = FALSE)

todo <- qa %>% filter(qa_flag %in% FALLBACK_FLAGS, !uid %in% analysis$uid)
if (length(uid_filter)) todo <- todo %>% filter(as.integer(uid) %in% uid_filter)
message(nrow(todo), " Routen für den Fallback.")
if (nrow(todo) == 0) quit(status = 0)

catalog <- Filter(Negate(is.null), lapply(DEM_SPECS, function(s) {
  if (!file.exists(s$path)) return(NULL)
  s$raster <- rast(s$path)
  s
}))

geometrie <- function(lat, lon) {
  pt <- vect(data.frame(x = lon, y = lat), geom = c("x", "y"), crs = "EPSG:4326")
  for (s in catalog) {
    p <- project(pt, crs(s$raster))
    z <- tryCatch(as.numeric(extract(s$raster, p)[1, 2]), error = function(e) NA_real_)
    if (!is.finite(z) || z <= 0) next
    w <- crop(s$raster, ext(buffer(p, FALLBACK_RADIUS_M + 20)), snap = "out")
    r <- mean(res(w))
    if (r < TARGET_RES_M) w <- aggregate(w, fact = round(TARGET_RES_M / r), fun = mean, na.rm = TRUE)
    sl <- terrain(w, v = "slope", unit = "degrees", neighbors = 8)
    v <- extract(sl, buffer(p, FALLBACK_RADIUS_M))[, 2]
    v <- v[is.finite(v)]
    if (length(v) < 5) next
    return(list(label = s$label, res = mean(res(w)), elev = z,
                mean = mean(v), p90 = as.numeric(quantile(v, 0.9, type = 8))))
  }
  NULL
}

neu <- vector("list", nrow(todo))
for (i in seq_len(nrow(todo))) {
  q <- todo[i, ]
  r <- routes %>% filter(uid == q$uid) %>% slice(1)
  lat <- to_num(r$latitude); lon <- to_num(r$longitude)
  asp <- to_num(r$aspect_deg)
  g <- geometrie(lat, lon)
  steil <- !is.null(g) && is.finite(g$p90) && g$p90 >= MIN_WALL_DEG
  note <- if (is.null(g)) {
    "Fallback: no DEM at point; aspect from route table, model default tilt."
  } else if (steil) {
    sprintf("Fallback: aspect from route table, slope from DEM within %d m of the point.", FALLBACK_RADIUS_M)
  } else {
    sprintf("Fallback: DEM slope within %d m only %.0f deg (point not on the wall); aspect from route table, model default tilt.",
            FALLBACK_RADIUS_M, g$p90)
  }
  neu[[i]] <- tibble(
    uid = q$uid, name = r$name, latitude = as.character(lat), longitude = as.character(lon),
    source_aspect_deg = r$aspect_deg, aspect_cardinal = r$aspect_cardinal,
    preferred_aspect_deg = r$aspect_deg,
    elev_m = if (is.null(g)) q$elev_m else as.character(g$elev),
    difficulty = r$difficulty, height_hint_m = q$height_hint_m,
    dem_source = if (is.null(g)) NA_character_ else g$label,
    dem_resolution_m = if (is.null(g)) NA_character_ else as.character(g$res),
    line_status = "fallback",
    slope_mean_deg = if (steil) as.character(g$mean) else NA_character_,
    slope_p90_deg = if (steil) as.character(g$p90) else NA_character_,
    qa_flag = paste0("fallback_after_", q$qa_flag),
    qa_note = note
  )
  message(sprintf("  uid %s %s: Exp %s, %s", q$uid, r$name, r$aspect_deg,
                  if (steil) sprintf("Neigung p90 %.0f°", g$p90) else "Standardneigung"))
}
neu <- bind_rows(neu)
neu <- neu[!is.na(to_num(neu$preferred_aspect_deg)), ]

out <- bind_rows(analysis, neu)
out <- out[, names(analysis)]
write_csv(out, PATH_ANALYSIS, na = "")
message("Angehängt: ", nrow(neu), " Fallback-Zeilen -> ", PATH_ANALYSIS)
