# ============================================================================
# Saisonvergleich der Startseite: fruehere Winter bis 31. Mai neu rechnen
# ----------------------------------------------------------------------------
# Abgeleitet aus Masterarbeit/FF2_Stationen/02_ff2_modelllauf.R (Dekadenlauf
# mit Stationstemperatur, Kapitel 3.6). Gerechnet werden nur die Referenzrouten
# aus data/seasons/reference_uids.csv in allen 14 Wintern 2012/13-2025/26, jetzt
# vom 1. Oktober bis 31. Mai statt bis 30. April. Ergebnis:
#   data/seasons/past_seasons_median.csv  (winter, date, thickness_m, n_routes)
# Der Median wird wie in der Masterarbeit ueber die Zeilen von reference_uids.csv
# gebildet (einige Routen stehen dort mehrfach, weil sie in der Stationsliste
# doppelt vorkommen; das bleibt so, damit Oktober-April gleich bleibt).
#
# Der Ordner der Masterarbeit wird nur gelesen:
#   Modell        Ice fall modeling/GitHub/ice-waterfalls (wie in der Arbeit)
#   Stationen     FF2_Stationen/cache (Stundenwerte, Okt-Apr); fehlende
#                 Mai-Stunden der GeoSphere-Stationen werden nachgeladen
#   Sonne         Nov-Apr aus dem alten Repo, Mai aus IcePulse data/suntime
#                 (Naeherung, siehe README); fuer Referenzrouten, die IcePulse
#                 nicht mehr fuehrt, aus analysis/saison_mai/suntime_extra
#                 (gleiches Verfahren: scripts/sun_mai_glo30.py + sun_mai_delta.py)
#   INCA          Okt-Apr aus dem alten Arbeitsordner %LOCALAPPDATA%/FF2_modell
#                 (falls vorhanden), Mai wird nachgeladen
# Arbeitsordner: %LOCALAPPDATA%/FF2_modell_mai (kann danach geloescht werden).
#
# AUSFUEHREN (PowerShell, im IcePulse-Ordner):
#   & $env:RSCRIPT_BIN analysis/saison_mai/02_ff2_modelllauf_mai.R probe
#   & $env:RSCRIPT_BIN analysis/saison_mai/02_ff2_modelllauf_mai.R voll
# "probe": 4 Routen x 2 Winter, vergleicht Okt-Apr mit dem alten Lauf.
# "voll":  alle Laeufe (abbrechbar, fertige Laeufe bleiben), danach wird
#          past_seasons_median.csv geschrieben und mit der alten Datei verglichen.
# ============================================================================

args  <- commandArgs(trailingOnly = TRUE)
MODUS <- if (length(args)) args[1] else "probe"
if (!MODUS %in% c("probe", "voll")) stop("MODUS muss \"probe\" oder \"voll\" sein.")
N_WORKER      <- as.integer(Sys.getenv("N_WORKER", NA))   # NA = automatisch
WINTERS       <- 2012:2025
END_MD        <- "05-31"
INCA_CHUNK    <- 24          # Routenpunkte je INCA-Abfrage (nur Mai)
INCA_CHUNK_FULL <- 8         # ... je Abfrage, wenn Okt-Mai komplett fehlt
PROBE_UIDS    <- c(1, 26, 183, 195)
PROBE_WINTERS <- c(2015, 2025)          # 2015/16 enthaelt einen Schalttag

need <- c("dplyr", "readr", "lubridate", "tidyr", "zoo", "httr2", "httr", "jsonlite", "stringr")
miss <- need[!vapply(need, requireNamespace, logical(1), quietly = TRUE)]
if (length(miss)) stop("Fehlende R-Pakete: ", paste(miss, collapse = ", "))
options(timeout = max(900, getOption("timeout")))

get_script_dir <- function() {
  a <- commandArgs(trailingOnly = FALSE)
  f <- sub("^--file=", "", a[grep("^--file=", a)])
  if (length(f)) return(dirname(normalizePath(f)))
  for (i in rev(seq_len(sys.nframe()))) {
    of <- sys.frame(i)$ofile
    if (!is.null(of)) return(dirname(normalizePath(of)))
  }
  normalizePath(file.path(getwd(), "analysis", "saison_mai"))
}
BASE    <- get_script_dir()
ICEP    <- normalizePath(file.path(BASE, "..", ".."))           # IcePulse-Klon
MA      <- Sys.getenv("MASTERARBEIT_DIR", unset = file.path(Sys.getenv("USERPROFILE"),
                      "OneDrive - Universität Graz", "Graz", "Masterarbeit"))
REPO    <- file.path(MA, "Ice fall modeling", "GitHub", "ice-waterfalls")
CACHE   <- file.path(MA, "FF2_Stationen", "cache")
LOCAL   <- if (.Platform$OS.type == "windows") Sys.getenv("LOCALAPPDATA") else file.path(BASE, "_work")
WORK    <- Sys.getenv("FF2_WORK", unset = file.path(LOCAL, "FF2_modell_mai"))
OLDWORK <- Sys.getenv("FF2_OLDWORK", unset = file.path(LOCAL, "FF2_modell"))
RSCRIPT <- file.path(R.home("bin"), if (.Platform$OS.type == "windows") "Rscript.exe" else "Rscript")
PAST    <- file.path(ICEP, "data", "seasons", "past_seasons_median.csv")
REF     <- file.path(ICEP, "data", "seasons", "reference_uids.csv")

for (p in c(file.path(REPO, "scripts", "diagram_uid.R"), CACHE, REF))
  if (!file.exists(p)) stop("Nicht gefunden: ", p)
DAILY <- file.path(WORK, "tage")
for (d in c(WORK, DAILY, file.path(WORK, "logs"))) dir.create(d, recursive = TRUE, showWarnings = FALSE)
LOGFILE <- file.path(WORK, sprintf("protokoll_%s.txt", MODUS))
say <- function(...) {
  m <- paste0(format(Sys.time(), "%H:%M:%S"), "  ", paste0(...))
  message(m); cat(m, "\n", file = LOGFILE, append = TRUE)
}
wlab  <- function(y) sprintf("%d/%02d", y, (y + 1) %% 100)
d_end <- function(y) as.Date(sprintf("%d-%s", y + 1, END_MD))
tag   <- function(y) format(d_end(y), "%Y%m%d")

# ------------------------------------------------------ Routenauswahl -------
ref <- read.csv(REF, stringsAsFactors = FALSE, colClasses = "character")
assign <- read.csv(file.path(REPO, "data", "AWS", "icefalls_nearest_station.csv"),
                   encoding = "UTF-8", stringsAsFactors = FALSE,
                   colClasses = c(uid = "character", station_id = "character"))
assign <- assign[!duplicated(assign$uid), ]
uids <- unique(ref$uid)
if (!all(uids %in% assign$uid)) stop("Referenzrouten fehlen in der Stationszuordnung: ",
                                     paste(setdiff(uids, assign$uid), collapse = ", "))
jobs <- expand.grid(uid = uids, winter = WINTERS, stringsAsFactors = FALSE)
if (MODUS == "probe")
  jobs <- jobs[jobs$uid %in% as.character(PROBE_UIDS) & jobs$winter %in% PROBE_WINTERS, ]
jobs <- jobs[order(jobs$winter, as.integer(jobs$uid)), ]
rownames(jobs) <- NULL
say("==== Saisonvergleich bis 31. Mai, Modus ", MODUS, " ====")
say(sprintf("Referenzrouten: %d Zeilen, %d verschiedene; Modelllaeufe: %d", nrow(ref), length(uids), nrow(jobs)))

# ------------------------------------------- Arbeitskopie einrichten --------
patch_file <- function(src, dst, patches) {
  s <- paste(sub("\r$", "", readLines(src, warn = FALSE, encoding = "UTF-8")), collapse = "\n")
  for (p in patches) {
    n <- lengths(regmatches(s, gregexpr(p[["old"]], s, fixed = TRUE)))
    if (n != p[["n"]]) stop("Anpassung passt nicht zu ", basename(src), " (erwartet ",
                            p[["n"]], "x, gefunden ", n, "x):\n  ", substr(p[["old"]], 1, 90))
    s <- gsub(p[["old"]], p[["new"]], s, fixed = TRUE)
  }
  writeLines(s, dst, useBytes = TRUE)
}

# Ersatz fuer get_station_tlrf() im Modell (unveraendert aus FF2): Temperatur aus
# dem Stundencache der Station, rel. Feuchte aus der INCA-Datei der Route.
ff2_station_fun <- function(start_date, end_date, station_id, source) {
  f <- file.path(Sys.getenv("FF2_CACHE"), sprintf("%s_%s.rds",
                 if (identical(source, "LWD")) "LWD" else "GEO", station_id))
  if (!file.exists(f)) stop("FF2: Stationscache fehlt: ", f)
  h <- readRDS(f)
  grid <- seq(as.POSIXct(as.Date(start_date), tz = TZ_LOCAL),
              as.POSIXct(as.Date(end_date) + 1, tz = TZ_LOCAL) - MODEL_STEP_MIN * 60,
              by = MODEL_STEP_MIN * 60)
  g <- as.numeric(grid)
  tc <- as.numeric(h$hour) + 1800
  sel <- tc >= min(g) - 7200 & tc <= max(g) + 7200
  tc <- tc[sel]; tv <- h$tl[sel]
  TL <- rep(NA_real_, length(g))
  if (length(tc) >= 2) {
    TL <- stats::approx(tc, tv, xout = g, rule = 2)$y
    i <- findInterval(g, tc); n <- length(tc)
    inner <- i >= 1 & i < n
    span <- rep(Inf, length(g)); span[inner] <- tc[i[inner] + 1] - tc[i[inner]]
    edge <- pmin(ifelse(i >= 1, g - tc[pmax(i, 1)], Inf),
                 ifelse(i < n, tc[pmin(i + 1, n)] - g, Inf))
    TL[!((inner & span <= 3600) | edge <= 1800)] <- NA_real_
  }
  fi <- file.path(PATH_INCA_DIR, sprintf("inca_uid%s_ts_%s_%s.csv", UID_TEST,
                  format(as.Date(start_date), "%Y%m%d"), format(as.Date(end_date), "%Y%m%d")))
  if (!file.exists(fi)) stop("FF2: INCA-Datei fehlt: ", fi)
  d <- read_geosphere_csv(fi)
  tcol <- names(d)[grepl("time", tolower(names(d)))][1]
  rcol <- names(d)[grepl("^rh2m", tolower(names(d)))][1]
  if (is.na(tcol) || is.na(rcol)) stop("FF2: Spalte RH2M fehlt in ", fi)
  tt <- d[[tcol]]
  rt <- if (inherits(tt, "POSIXct")) as.numeric(tt) else {
    x <- sub("(Z|[+]00:?00)$", "", as.character(tt))
    p1 <- as.numeric(as.POSIXct(x, format = "%Y-%m-%dT%H:%M:%S", tz = "UTC"))
    p2 <- as.numeric(as.POSIXct(x, format = "%Y-%m-%dT%H:%M", tz = "UTC"))
    ifelse(is.na(p1), p2, p1)
  }
  rv <- suppressWarnings(as.numeric(d[[rcol]]))
  ok <- !is.na(rt); rt <- rt[ok]; rv <- rv[ok]
  if (!length(rt)) stop("FF2: keine lesbaren Zeitstempel in ", fi)
  o <- order(rt); rt <- rt[o]; rv <- rv[o]
  j <- findInterval(g, rt)
  RF <- rep(NA_real_, length(g))
  k <- which(j >= 1)
  RF[k] <- rv[j[k]]
  RF[k[(g[k] - rt[j[k]]) > 3 * 3600]] <- NA_real_
  tibble::tibble(timestamp = grid, TL = TL, RF = RF)
}

PATCH_MODEL <- list(
  list(old = 'PATH_OUT      <- sprintf("data/ModelRuns/model_uid%s.csv", UID_TEST)',
       new = 'PATH_OUT      <- sprintf("data/ModelRuns/model_uid%s_%s.csv", UID_TEST, format(END_DATE, "%Y%m%d"))',
       n = 1),
  list(old = "# 1) Load inputs (only required columns -> faster)",
       new = paste0('source(file.path("scripts", "ff2_override.R"))  # FF2: Station-TL + INCA-RH\n',
                    "# 1) Load inputs (only required columns -> faster)"),
       n = 1),
  list(old = "write_csv(mod, PATH_OUT)",
       new = "write_csv(mod, PATH_OUT)\nquit(save = \"no\", status = 0)  # FF2: keine Einzelplots",
       n = 1))

PATCH_INV <- list(
  list(old = paste0("      val = zoo::na.locf(val, na.rm = FALSE),\n",
                    "      val = zoo::na.locf(val, na.rm = FALSE, fromLast = TRUE)"),
       new = "      val = zoo::na.approx(val, na.rm = FALSE, maxgap = 36)  # FF2: Luecken > 6 h bleiben leer",
       n = 1),
  list(old = "cond_on  <- inv$inv_grad_max_C_per_100m >= 0.20",
       new = "cond_on  <- !is.na(inv$inv_grad_max_C_per_100m) & inv$inv_grad_max_C_per_100m >= 0.20",
       n = 2),
  list(old = "cond_off <- inv$inv_grad_max_C_per_100m <  0.05",
       new = "cond_off <- is.na(inv$inv_grad_max_C_per_100m) | inv$inv_grad_max_C_per_100m <  0.05",
       n = 2))

STATIC <- c("data/AWS/icefalls_nearest_station.csv", "data/AWS/stations_all.csv",
            "data/Wind/wind_vulnerability_5deg.csv",
            "data/derived/icefall_structure/icefall_structure_analysis.csv",
            "data/CAP/icefall_station_cap.csv",
            "data/Koordinaten_Wasserfaelle/eisklettern_links_entries_diff.csv")

setup_workcopy <- function() {
  for (d in c("scripts", "cache", "data/suntime", "data/inca_nordtirol/point_timeseries",
              "data/_cache_inversion", "data/ModelRuns", dirname(STATIC)))
    dir.create(file.path(WORK, d), recursive = TRUE, showWarnings = FALSE)
  for (f in STATIC) if (!file.copy(file.path(REPO, f), file.path(WORK, f), overwrite = TRUE))
    stop("Kopieren fehlgeschlagen: ", f)
  patch_file(file.path(REPO, "scripts", "diagram_uid.R"),
             file.path(WORK, "scripts", "diagram_uid.R"), PATCH_MODEL)
  patch_file(file.path(REPO, "scripts", "00_build_inversion_cache.R"),
             file.path(WORK, "scripts", "00_build_inversion_cache.R"), PATCH_INV)
  writeLines(c("# FF2-Ersatz fuer get_station_tlrf(), erzeugt von 02_ff2_modelllauf_mai.R",
               paste("get_station_tlrf <-",
                     paste(deparse(ff2_station_fun, width.cutoff = 500L), collapse = "\n"))),
             file.path(WORK, "scripts", "ff2_override.R"), useBytes = TRUE)
}

# ------------------------------------------------------------ Downloads -----
fetch <- function(url, tries = 5) {
  tmp <- tempfile(fileext = ".csv")
  for (k in seq_len(tries)) {
    r <- tryCatch(download.file(url, tmp, method = "libcurl", quiet = TRUE, mode = "wb"),
                  error = function(e) e, warning = function(w) w)
    if (identical(r, 0L)) return(tmp)
    msg <- if (inherits(r, "condition")) conditionMessage(r) else ""
    if (grepl("429", msg)) { say("    Rate-Limit der GeoSphere-API - warte 60 s"); Sys.sleep(60); next }
    if (grepl("400|404|422", msg)) { say("    Abfrage abgelehnt: ", substr(msg, 1, 160)); return(NULL) }
    Sys.sleep(5 * k)
  }
  NULL
}

# Stationscache: Kopie aus FF2_Stationen/cache, fehlende Mai-Stunden der
# GeoSphere-Stationen aus klima-v2-1h (wie 01_stationscheck.R). LWD-Dateien
# enthalten den Mai schon (Saisondateien laufen bis September).
T_RANGE <- c(-50, 45)
station_ids <- function(u) unique(assign$station_id[match(u, assign$uid)])
build_station_cache <- function(ids) {
  for (id in ids) {
    src <- if (grepl("[A-Za-z]", id)) "LWD" else "GEO"
    dst <- file.path(WORK, "cache", sprintf("%s_%s.rds", src, id))
    if (file.exists(dst)) next
    h <- readRDS(file.path(CACHE, basename(dst)))
    if (src == "GEO") {
      yrs <- WINTERS + 1
      have <- vapply(yrs, function(y) sum(format(h$hour, "%Y-%m") == sprintf("%d-05", y)), 1L)
      add <- list()
      for (y in yrs[have < 600]) {
        f <- fetch(paste0("https://dataset.api.hub.geosphere.at/v1/station/historical/klima-v2-1h",
                          "?parameters=tl&station_ids=", id, "&start=", y, "-05-01T00:00&end=",
                          y, "-05-31T23:00&output_format=csv"))
        if (is.null(f)) { say("  WARNUNG: Station ", id, " Mai ", y, " nicht geladen"); next }
        d <- read.csv(f, stringsAsFactors = FALSE); unlink(f)
        col <- intersect(c("tl", "TL"), names(d))[1]
        if (!nrow(d) || is.na(col)) next
        x <- data.frame(hour = as.POSIXct(substr(d$time, 1, 16), format = "%Y-%m-%dT%H:%M", tz = "UTC"),
                        tl = suppressWarnings(as.numeric(d[[col]])))
        add[[length(add) + 1]] <- x[!is.na(x$hour) & !is.na(x$tl) & x$tl > T_RANGE[1] & x$tl < T_RANGE[2], ]
      }
      if (length(add)) {
        h <- rbind(h, do.call(rbind, add))
        h <- h[!duplicated(h$hour), ]; h <- h[order(h$hour), ]
      }
      say(sprintf("  Station %s: Mai nachgeladen fuer %s", id,
                  if (any(have < 600)) paste(yrs[have < 600], collapse = ", ") else "-"))
    }
    saveRDS(h, dst)
  }
}

# Sonnenzeiten: Nov-Apr aus dem alten Repo, Mai aus IcePulse (bzw. suntime_extra);
# fuer jeden Winter dieselben Kalendertage mit denselben Uhrzeiten (UTC), der
# Schalttag erhaelt die Werte des 28. Februar. Oktober fehlt wie im Original.
sun_file <- function(dir, u) {
  ui <- as.integer(u)
  for (p in c(sprintf("sun_uid_%03d.csv", ui), sprintf("sun_uid_%d.csv", ui))) {
    f <- file.path(dir, p); if (file.exists(f)) return(f)
  }
  NA_character_
}
read_sun <- function(f) read.csv(f, stringsAsFactors = FALSE, encoding = "UTF-8", check.names = FALSE,
                                 colClasses = "character")
build_sun <- function(uids) {
  for (u in uids) {
    src <- sun_file(file.path(REPO, "data", "suntime"), u)
    if (is.na(src)) { say("  Hinweis: keine Sonnendatei fuer uid ", u); next }
    dst <- file.path(WORK, "data", "suntime", basename(src))
    if (file.exists(dst)) next
    s <- read_sun(src)
    s <- s[!substr(s$date, 6, 7) %in% c("05", "06", "07", "08", "09"), ]
    mf <- sun_file(file.path(ICEP, "data", "suntime"), u)
    if (is.na(mf)) mf <- sun_file(file.path(BASE, "suntime_extra"), u)
    if (is.na(mf)) stop("Keine Mai-Sonnenzeiten fuer uid ", u)
    m <- read_sun(mf)
    m <- m[substr(m$date, 6, 7) == "05", names(s)]
    if (nrow(m) != 31) stop("Mai-Sonnenzeiten unvollstaendig fuer uid ", u, " (", mf, ")")
    # Mai auf das Jahr des Endes der Basissaison der alten Tabelle legen
    yb <- max(as.integer(substr(s$date, 1, 4)))
    fix <- function(x) ifelse(is.na(x) | !nzchar(x), x, paste0(yb, substring(x, 5)))
    m$date <- fix(m$date); m$sunrise_topo <- fix(m$sunrise_topo); m$sunset_topo <- fix(m$sunset_topo)
    s <- rbind(s, m)
    d0 <- as.Date(s$date)
    md <- format(d0, "%m-%d"); yr0 <- as.integer(format(d0, "%Y"))
    base_y <- ifelse(as.integer(format(d0, "%m")) >= 10, yr0, yr0 - 1)
    out <- lapply(WINTERS, function(w) {
      nd <- as.Date(sprintf("%d-%s", yr0 - base_y + w, md))
      x <- s
      x$date <- format(nd)
      x$sunrise_topo <- ifelse(is.na(x$sunrise_topo) | !nzchar(x$sunrise_topo), x$sunrise_topo,
                               paste0(format(nd), substring(x$sunrise_topo, 11)))
      x$sunset_topo  <- ifelse(is.na(x$sunset_topo) | !nzchar(x$sunset_topo), x$sunset_topo,
                               paste0(format(nd), substring(x$sunset_topo, 11)))
      leap <- as.Date(sprintf("%d-02-29", w + 1), optional = TRUE)
      if (!is.na(leap)) {
        f28 <- which(format(nd, "%m-%d") == "02-28")
        if (length(f28)) {
          z <- x[f28[1], ]; z$date <- format(leap)
          if (!is.na(z$sunrise_topo) && nzchar(z$sunrise_topo)) z$sunrise_topo <- paste0(format(leap), substring(z$sunrise_topo, 11))
          if (!is.na(z$sunset_topo) && nzchar(z$sunset_topo))  z$sunset_topo  <- paste0(format(leap), substring(z$sunset_topo, 11))
          x <- rbind(x[seq_len(f28[1]), ], z, x[-seq_len(f28[1]), ])
        }
      }
      x
    })
    write.csv(do.call(rbind, out), dst, row.names = FALSE)
  }
}

# INCA: Okt-Apr aus dem alten Arbeitsordner, Mai nachladen und anhaengen
inca_name <- function(uid, y, end = tag(y)) sprintf("inca_uid%s_ts_%d1001_%s.csv", uid, y, end)
inca_path <- function(uid, y) file.path(WORK, "data", "inca_nordtirol", "point_timeseries", inca_name(uid, y))
inca_old  <- function(uid, y) file.path(OLDWORK, "data", "inca_nordtirol", "point_timeseries",
                                        inca_name(uid, y, sprintf("%d0430", y + 1)))

inca_download_chunk <- function(pts, start, end) {
  url <- paste0("https://dataset.api.hub.geosphere.at/v1/timeseries/historical/inca-v1-1h-1km",
                "?parameters=UU%2CVV%2CGL%2CRH2M",
                "&start=", start, "T00%3A00&end=", end, "T23%3A00",
                paste0("&lat_lon=", sprintf("%.6f%%2C%.6f", pts$lat, pts$lon), collapse = ""),
                "&output_format=csv")
  f <- fetch(url)
  if (is.null(f)) return(NULL)
  d <- tryCatch(read.csv(f, stringsAsFactors = FALSE, check.names = FALSE), error = function(e) NULL)
  unlink(f)
  d
}

split_inca <- function(d, pts) {
  lat <- d[["lat"]]; lon <- d[["lon"]]; tt <- d[["time"]]
  if (is.null(lat) || is.null(lon) || is.null(tt)) return(NULL)
  br <- c(TRUE, lat[-1] != lat[-length(lat)] | lon[-1] != lon[-length(lon)] |
            tt[-1] <= tt[-length(tt)])
  grp <- cumsum(br)
  if (max(grp) != nrow(pts)) return(NULL)
  blocks <- split(d, grp)
  for (i in seq_along(blocks))
    if (abs(blocks[[i]]$lat[1] - pts$lat[i]) > 0.02 || abs(blocks[[i]]$lon[1] - pts$lon[i]) > 0.02)
      return(NULL)
  blocks
}

get_inca <- function(jobs) {
  need <- jobs[!file.exists(inca_path(jobs$uid, jobs$winter)), ]
  if (!nrow(need)) { say("INCA: alle Dateien vorhanden"); return(invisible()) }
  need$has_old <- file.exists(inca_old(need$uid, need$winter))
  say(sprintf("INCA: %d Routen-Winter, davon %d nur Mai nachladen ...", nrow(need), sum(need$has_old)))
  for (y in sort(unique(need$winter))) for (only_may in c(TRUE, FALSE)) {
    u <- need$uid[need$winter == y & need$has_old == only_may]
    if (!length(u)) next
    pts <- assign[match(u, assign$uid), c("uid", "ice_lat", "ice_lon")]
    names(pts) <- c("uid", "lat", "lon")
    start <- if (only_may) sprintf("%d-05-01", y + 1) else sprintf("%d-10-01", y)
    end   <- format(d_end(y))
    ch <- split(pts, ceiling(seq_len(nrow(pts)) / if (only_may) INCA_CHUNK else INCA_CHUNK_FULL))
    for (k in seq_along(ch)) {
      p <- ch[[k]]
      d <- inca_download_chunk(p, start, end)
      b <- if (!is.null(d)) split_inca(d, p) else NULL
      if (is.null(b)) b <- lapply(seq_len(nrow(p)), function(i) inca_download_chunk(p[i, ], start, end))
      for (i in seq_len(nrow(p))) {
        if (is.null(b[[i]]) || !nrow(b[[i]])) next
        x <- b[[i]]
        if (only_may) {
          o <- read.csv(inca_old(p$uid[i], y), stringsAsFactors = FALSE, check.names = FALSE)
          if (!identical(names(o), names(x))) { say("  WARNUNG: INCA-Spalten passen nicht, uid ", p$uid[i]); next }
          x <- rbind(o, x)
        }
        write.csv(x, inca_path(p$uid[i], y), row.names = FALSE)
      }
      say(sprintf("  INCA %s (%s): Block %d/%d fertig", wlab(y), if (only_may) "Mai" else "Okt-Mai", k, length(ch)))
    }
  }
  miss <- sum(!file.exists(inca_path(jobs$uid, jobs$winter)))
  if (miss) say("  WARNUNG: fuer ", miss, " Routen-Winter fehlt INCA - diese Laeufe entfallen.")
}

# ------------------------------------------------------------ Inversion -----
inv_path <- function(y) file.path(WORK, "data", "_cache_inversion", sprintf("inversion_%s.rds", tag(y)))
build_inversion <- function(y) {
  if (file.exists(inv_path(y))) return(TRUE)
  owd <- setwd(WORK); on.exit(setwd(owd))
  Sys.setenv(MODEL_END_DATE = format(d_end(y)))
  log <- file.path("logs", sprintf("inversion_%d.log", y))
  system2(RSCRIPT, c("scripts/00_build_inversion_cache.R"), stdout = log, stderr = log)
  file.exists(inv_path(y))
}

# ----------------------------------------------------------- Modelllauf -----
run_job <- function(uid, y) {
  out <- file.path(DAILY, sprintf("w%d", y), sprintf("uid_%s.csv", uid))
  if (file.exists(out)) return(data.frame(uid = uid, winter = y, status = "vorhanden", sec = NA))
  dir.create(dirname(out), showWarnings = FALSE)
  t0 <- Sys.time()
  owd <- setwd(WORK); on.exit(setwd(owd))
  end <- as.Date(sprintf("%d-%s", y + 1, END_MD))
  Sys.setenv(MODEL_END_DATE = format(end), FF2_CACHE = "cache", UID_TEST = uid)
  log <- file.path("logs", sprintf("w%d_uid%s.log", y, uid))
  system2(RSCRIPT, c("scripts/diagram_uid.R", uid), stdout = log, stderr = log)
  mf <- file.path("data", "ModelRuns", sprintf("model_uid%s_%s.csv", uid, format(end, "%Y%m%d")))
  sec <- as.numeric(difftime(Sys.time(), t0, units = "secs"))
  if (!file.exists(mf)) return(data.frame(uid = uid, winter = y, status = "FEHLER", sec = sec))
  m <- readr::read_csv(mf, show_col_types = FALSE, progress = FALSE,
                       col_select = dplyr::any_of(c("date", "thickness_m", "TLz", "FDH", "PDH",
                                                    "weather_ok", "use_prof", "RF", "GLOW",
                                                    "cap_temp_adjust_C")))
  m$date <- as.Date(m$date)
  m <- m[m$date >= as.Date(sprintf("%d-10-01", y)) & m$date <= end, ]
  dly <- dplyr::summarise(dplyr::group_by(m, date),
    thickness_m = stats::median(thickness_m, na.rm = TRUE),
    thick_max   = max(thickness_m, na.rm = TRUE),
    TLz_mean    = mean(TLz, na.rm = TRUE),
    fdh_Ch      = sum(FDH, na.rm = TRUE) / 6,
    pdh_Ch      = sum(PDH, na.rm = TRUE) / 6,
    ok_share    = mean(as.logical(weather_ok), na.rm = TRUE),
    prof_share  = mean(as.logical(use_prof), na.rm = TRUE),
    rf_mean     = mean(RF, na.rm = TRUE),
    sw_MJ       = sum(GLOW, na.rm = TRUE) * 600 / 1e6,
    cap_mean_C  = mean(cap_temp_adjust_C, na.rm = TRUE),
    .groups = "drop")
  tmp <- paste0(out, ".tmp")
  write.csv(dly, tmp, row.names = FALSE)
  file.rename(tmp, out)
  unlink(mf)
  data.frame(uid = uid, winter = y, status = "ok", sec = sec)
}

# ======================================================== Ablauf ============
setup_workcopy()
say("Stationscache (Mai ergaenzen) ...")
build_station_cache(station_ids(unique(jobs$uid)))
build_sun(unique(jobs$uid))
get_inca(jobs)

say("Inversion je Winter ...")
inv_ok <- vapply(sort(unique(jobs$winter)), build_inversion, logical(1))
if (!all(inv_ok)) say("  WARNUNG: Inversion fehlt fuer ", paste(wlab(sort(unique(jobs$winter))[!inv_ok]), collapse = ", "))

todo <- jobs[file.exists(inca_path(jobs$uid, jobs$winter)), ]
nw <- if (is.na(N_WORKER)) max(1L, min(12L, parallel::detectCores() - 4L)) else N_WORKER
say(sprintf("Modelllaeufe: %d, parallel: %d", nrow(todo), nw))
cl <- parallel::makeCluster(nw)
parallel::clusterExport(cl, c("WORK", "DAILY", "RSCRIPT", "END_MD", "run_job"))
res <- list(); t_start <- Sys.time()
batches <- split(seq_len(nrow(todo)), ceiling(seq_len(nrow(todo)) / (nw * 4)))
for (b in seq_along(batches)) {
  idx <- batches[[b]]
  r <- parallel::clusterMap(cl, run_job, todo$uid[idx], todo$winter[idx], SIMPLIFY = FALSE,
                            .scheduling = "dynamic")
  res <- c(res, r)
  done <- max(idx); el <- as.numeric(difftime(Sys.time(), t_start, units = "mins"))
  n_new <- sum(vapply(res, function(x) x$status != "vorhanden", logical(1)))
  eta <- if (n_new > 0) el / n_new * (nrow(todo) - done) else NA
  say(sprintf("  %d/%d Laeufe (%.0f%%), %.0f min vergangen%s", done, nrow(todo), 100 * done / nrow(todo), el,
              if (is.na(eta)) "" else sprintf(", noch ca. %.0f min", eta)))
}
parallel::stopCluster(cl)
res <- if (length(res)) do.call(rbind, res) else
  data.frame(uid = character(), winter = integer(), status = character(), sec = numeric())
write.csv(res, file.path(WORK, sprintf("laufstatus_%s.csv", MODUS)), row.names = FALSE)
nf <- sum(res$status == "FEHLER")
if (nf) say("  WARNUNG: ", nf, " Laeufe fehlgeschlagen - Logs in ", file.path(WORK, "logs"))

# ================================================= Auswertung ===============
read_daily <- function(dir, uid, y) {
  f <- file.path(dir, sprintf("w%d", y), sprintf("uid_%s.csv", uid))
  if (!file.exists(f)) return(NULL)
  d <- read.csv(f, stringsAsFactors = FALSE); d$date <- as.Date(d$date)
  d$uid <- uid; d$winter <- y; d
}
D <- do.call(rbind, Map(function(u, y) read_daily(DAILY, u, y), jobs$uid, jobs$winter))
if (is.null(D) || !nrow(D)) stop("Keine Ergebnisse vorhanden - siehe Protokoll und Logs.")

# Vergleich Okt-Apr je Route und Tag mit dem alten Lauf (FF2_modell/tage)
O <- do.call(rbind, Map(function(u, y) read_daily(file.path(OLDWORK, "tage"), u, y), jobs$uid, jobs$winter))
if (!is.null(O)) {
  cmp <- merge(D[, c("uid", "winter", "date", "thickness_m")], O[, c("uid", "winter", "date", "thickness_m")],
               by = c("uid", "winter", "date"), suffixes = c("_neu", "_alt"))
  cmp$diff <- cmp$thickness_m_neu - cmp$thickness_m_alt
  say(sprintf("Vergleich Okt-Apr je Route/Tag mit altem Lauf: %d Tage, mittl. |Diff| %.4f m, max |Diff| %.4f m, Tage mit |Diff| > 1 cm: %d",
              nrow(cmp), mean(abs(cmp$diff), na.rm = TRUE), max(abs(cmp$diff), na.rm = TRUE),
              sum(abs(cmp$diff) > 0.01, na.rm = TRUE)))
  w <- aggregate(diff ~ uid + winter, cmp, function(x) max(abs(x)))
  say("  max |Diff| je Route und Winter:\n", paste(capture.output(print(w, row.names = FALSE)), collapse = "\n"))
}
may <- D[format(D$date, "%m") == "05", ]
say(sprintf("Mai: %d Routen-Wintertage, Median der Dicke %.3f m (Anteil > 0: %.0f%%)",
            nrow(may), stats::median(may$thickness_m, na.rm = TRUE), 100 * mean(may$thickness_m > 0, na.rm = TRUE)))

if (MODUS == "voll") {
  # Median je Winter und Tag ueber die Zeilen von reference_uids.csv (wie bisher)
  R <- merge(ref[, "uid", drop = FALSE], D[, c("uid", "winter", "date", "thickness_m")], by = "uid")
  sv <- stats::aggregate(thickness_m ~ winter + date, R, stats::median)
  sv$n_routes <- stats::aggregate(thickness_m ~ winter + date, R, length)$thickness_m
  sv <- sv[order(sv$winter, sv$date), ]
  old <- read.csv(PAST, stringsAsFactors = FALSE); old$date <- as.Date(old$date)
  cm <- merge(sv, old, by = c("winter", "date"), suffixes = c("_neu", "_alt"))
  say(sprintf("Median Okt-Apr gegen alte Datei: %d Tage, mittl. |Diff| %.4f m, max |Diff| %.4f m, n_routes gleich: %s",
              nrow(cm), mean(abs(cm$thickness_m_neu - cm$thickness_m_alt)),
              max(abs(cm$thickness_m_neu - cm$thickness_m_alt)), all(cm$n_routes_neu == cm$n_routes_alt)))
  print(aggregate(cbind(d = abs(thickness_m_neu - thickness_m_alt)) ~ winter, cm, max))
  write.csv(sv, PAST, row.names = FALSE)
  say("Geschrieben: ", PAST, " (", nrow(sv), " Zeilen, bis ", format(max(sv$date)), ")")
}
say("Fertig.")
