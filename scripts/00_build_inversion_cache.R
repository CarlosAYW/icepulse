# ============================================================
# Inversion per icefall (not one global series).
#
# Each icefall in Austria has its own profile of real weather stations
# (data/AWS/inversion_profiles.csv, built by scripts/build_inversion_profiles.py):
#   level 1 = valley floor (Tal), level 2 = slope (Hang, only where the relief
#   is >= 900 m), last level = ridge (Kamm). Up to 3 stations per level; their
#   temperatures and heights are averaged per 10-min step.
# Icefalls with the same set of stations share one profile series.
#
# Output: data/_cache_inversion/inversion_YYYYMMDD/
#   index.rds: list(map = tibble(uid, profile_key),
#                   files = named chr profile_key -> "profile_NNNN.rds")
#   profile_NNNN.rds: tibble(time, inv_active, inv_class,
#               inv_grad_max_C_per_100m, inv_score_C, grad01_K_per_m,
#               grad12_K_per_m, grad02_K_per_m, I01, I12, I02, z0_m, z1_m, z2_m))
# Icefalls without a profile (outside Austria, no valley station) get no
# inversion in diagram_uid.R (constant lapse rate).
# ============================================================

suppressPackageStartupMessages({
  library(httr2)
  library(jsonlite)
  library(dplyr)
  library(lubridate)
  library(tidyr)
  library(readr)
  library(zoo)
})

TZ_LOCAL <- "Europe/Vienna"
MODEL_STEP_MIN <- 10
step_str <- paste0(MODEL_STEP_MIN, " mins")

PATH_PROFILES <- "data/AWS/inversion_profiles.csv"

source("scripts/weather_cache.R")
source("scripts/station_fetch.R")

# ----------------------------
# Time range (as in the model)
# ----------------------------
model_end_date_raw <- Sys.getenv("MODEL_END_DATE", "")
END_DATE <- if (nzchar(model_end_date_raw)) as.Date(model_end_date_raw) else as.Date(with_tz(Sys.time(), TZ_LOCAL))
if (is.na(END_DATE)) stop("MODEL_END_DATE is not a valid date: ", model_end_date_raw)

season_start_oct <- function(d) {
  d <- as.Date(d)
  y <- year(d); m <- month(d)
  as.Date(sprintf("%d-10-01", ifelse(m >= 10, y, y - 1)))
}
START_DATE <- season_start_oct(END_DATE)

grid <- tibble(time = seq(
  as.POSIXct(START_DATE, tz = TZ_LOCAL),
  as.POSIXct(END_DATE + 1, tz = TZ_LOCAL) - lubridate::minutes(MODEL_STEP_MIN),
  by = step_str
))

# Same thresholds as before (deg C per 100 m, persistence 3 h on / 2 h off)
INV_ON_C_100M  <- 0.20
INV_OFF_C_100M <- 0.05
win_on  <- as.integer(3 * 60 / MODEL_STEP_MIN)
win_off <- as.integer(2 * 60 / MODEL_STEP_MIN)
MAX_GAP_STEPS <- as.integer(6 * 60 / MODEL_STEP_MIN)

# ----------------------------
# 1) Profiles
# ----------------------------
if (!file.exists(PATH_PROFILES)) stop("Missing: ", PATH_PROFILES)
prof <- readr::read_csv(PATH_PROFILES, show_col_types = FALSE, progress = FALSE,
                        col_types = cols(uid = col_integer(), level = col_integer(),
                                         station_id = col_character(), source = col_character(),
                                         altitude_m = col_double(), .default = col_character()))

keys <- prof %>%
  arrange(uid, level, source, station_id) %>%
  group_by(uid) %>%
  summarise(profile_key = paste(paste0(level, ":", source, ":", station_id), collapse = "|"), .groups = "drop")

# ----------------------------
# 2) Station temperatures (shared weather cache with diagram_uid.R)
# ----------------------------
stations <- prof %>% distinct(source, station_id, altitude_m)
message("Inversion: ", nrow(keys), " icefalls, ", n_distinct(keys$profile_key), " profiles, ",
        nrow(stations), " stations")

fetch_station_tl <- function(source, station_id) {
  res <- tryCatch(
    incremental_fetch(
      file.path(WX_CACHE_DIR, sprintf("station_%s_%s_%s.rds", source, station_id, format(START_DATE, "%Y%m%d"))),
      START_DATE, END_DATE,
      fetch = function(from, to) get_station_tlrf(from, to, station_id, source),
      time_col = "timestamp",
      whole_season = identical(source, "LWD")
    ),
    error = function(e) {
      message("  station ", source, " ", station_id, " failed: ", conditionMessage(e))
      NULL
    }
  )
  if (is.null(res) || !"TL" %in% names(res) || nrow(res) == 0) return(NULL)
  res %>%
    transmute(time = floor_date(with_tz(as.POSIXct(timestamp, tz = TZ_LOCAL), TZ_LOCAL), step_str),
              TL = to_num(TL)) %>%
    filter(!is.na(time)) %>%
    group_by(time) %>%
    summarise(TL = if (all(is.na(TL))) NA_real_ else mean(TL, na.rm = TRUE), .groups = "drop") %>%
    right_join(grid, by = "time") %>%
    arrange(time) %>%
    mutate(TL = zoo::na.approx(TL, na.rm = FALSE, maxgap = MAX_GAP_STEPS)) %>%
    pull(TL)
}

# Downloads run in parallel (network-bound, one cache file per station). The result
# list keeps the station order, so it is the same as with a serial loop.
# INV_FETCH_CORES sets the number of parallel downloads; on Windows they run serially.
n_fetch <- suppressWarnings(as.integer(Sys.getenv("INV_FETCH_CORES", "6")))
if (length(n_fetch) != 1 || !is.finite(n_fetch) || n_fetch < 1) n_fetch <- 1L
if (.Platform$OS.type == "windows") n_fetch <- 1L
tl_raw <- parallel::mclapply(
  seq_len(nrow(stations)),
  function(i) fetch_station_tl(stations$source[i], stations$station_id[i]),
  mc.cores = n_fetch, mc.preschedule = FALSE
)
tl <- list()
for (i in seq_len(nrow(stations))) {
  k <- paste0(stations$source[i], ":", stations$station_id[i])
  v <- tl_raw[[i]]
  if (inherits(v, "try-error")) {
    message("  station ", stations$source[i], " ", stations$station_id[i], " failed: ", as.character(v))
    next
  }
  if (!is.null(v) && any(is.finite(v))) tl[[k]] <- v
}
message("Inversion: ", length(tl), " of ", nrow(stations), " stations with temperature")

# ----------------------------
# 3) One series per profile
# ----------------------------
roll_all <- function(x, w) zoo::rollapplyr(x, w, FUN = function(v) all(v, na.rm = TRUE),
                                           fill = FALSE, partial = TRUE)

level_mean <- function(rows) {
  # mean temperature and mean height of the stations that report at each step
  ks <- paste0(rows$source, ":", rows$station_id)
  ok <- ks %in% names(tl)
  n <- nrow(grid)
  if (!any(ok)) return(list(T = rep(NA_real_, n), z = rep(NA_real_, n)))
  Tm <- do.call(cbind, tl[ks[ok]])
  Zm <- matrix(rows$altitude_m[ok], nrow = n, ncol = sum(ok), byrow = TRUE)
  Zm[is.na(Tm)] <- NA
  list(T = rowMeans(Tm, na.rm = TRUE) |> (\(x) ifelse(is.nan(x), NA_real_, x))(),
       z = rowMeans(Zm, na.rm = TRUE) |> (\(x) ifelse(is.nan(x), NA_real_, x))())
}

profile_series <- function(rows) {
  lv <- sort(unique(rows$level))
  L <- lapply(lv, function(l) level_mean(rows[rows$level == l, ]))
  T0 <- L[[1]]$T; z0 <- L[[1]]$z
  T1 <- if (length(L) >= 2) L[[2]]$T else NA_real_
  z1 <- if (length(L) >= 2) L[[2]]$z else NA_real_
  T2 <- if (length(L) >= 3) L[[3]]$T else NA_real_
  z2 <- if (length(L) >= 3) L[[3]]$z else NA_real_

  # A missing middle level: use the valley-to-top gradient instead
  if (length(L) >= 3) {
    miss1 <- is.na(T1)
    T1[miss1] <- T2[miss1]; z1[miss1] <- z2[miss1]
    T2[miss1] <- NA_real_; z2[miss1] <- NA_real_
  }

  I01 <- T1 - T0; I12 <- T2 - T1; I02 <- ifelse(is.na(T2), T1, T2) - T0
  g01 <- ifelse(is.finite(z1 - z0) & (z1 - z0) > 50, I01 / (z1 - z0), NA_real_)
  g12 <- ifelse(is.finite(z2 - z1) & (z2 - z1) > 50, I12 / (z2 - z1), NA_real_)
  g02 <- ifelse(is.finite(I02), I02 / (ifelse(is.na(z2), z1, z2) - z0), NA_real_)

  gmax <- pmax(0, pmax(g01, g12, na.rm = TRUE), na.rm = TRUE) * 100
  gmax[is.na(g01)] <- NA_real_   # no valley station or no upper level -> unknown

  cond_on  <- !is.na(gmax) & gmax >= INV_ON_C_100M
  cond_off <- is.na(gmax) | gmax < INV_OFF_C_100M
  on_ok  <- roll_all(cond_on,  win_on)
  off_ok <- roll_all(cond_off, win_off)
  active <- logical(length(gmax)); state <- FALSE
  for (i in seq_along(gmax)) {
    if (!state && on_ok[i])  state <- TRUE
    if ( state && off_ok[i]) state <- FALSE
    active[i] <- state
  }

  tibble(
    time = grid$time,
    inv_active = active,
    inv_class = case_when(
      is.na(gmax)              ~ "none",
      gmax < INV_OFF_C_100M    ~ "none",
      gmax < INV_ON_C_100M     ~ "weak",
      gmax < 0.50              ~ "moderate",
      TRUE                     ~ "strong"
    ),
    inv_grad_max_C_per_100m = gmax,
    inv_score_C = 0.7 * pmax(0, coalesce(I01, 0)) + 0.3 * pmax(0, coalesce(I12, 0)),
    grad01_K_per_m = g01, grad12_K_per_m = g12, grad02_K_per_m = g02,
    I01 = I01, I12 = I12, I02 = I02,
    z0_m = z0, z1_m = z1, z2_m = z2
  )
}

ukeys <- unique(keys$profile_key)
data <- setNames(vector("list", length(ukeys)), ukeys)
for (k in ukeys) {
  u <- keys$uid[match(k, keys$profile_key)]
  data[[k]] <- profile_series(prof[prof$uid == u, ])
}

share_on <- mean(vapply(data, function(d) mean(d$inv_active), numeric(1)))
message("Inversion: mean share of time with active inversion = ", round(100 * share_on, 1), " %")

# ----------------------------
# 4) Save
# ----------------------------
dir.create("data/_cache_inversion", recursive = TRUE, showWarnings = FALSE)
# One small file per profile plus an index: each route process (diagram_uid.R)
# then reads only its own profile instead of all of them.
out_dir <- file.path("data/_cache_inversion", sprintf("inversion_%s", format(END_DATE, "%Y%m%d")))
tmp_dir <- paste0(out_dir, ".", Sys.getpid(), ".tmp")
unlink(tmp_dir, recursive = TRUE)
dir.create(tmp_dir, recursive = TRUE, showWarnings = FALSE)
files <- setNames(sprintf("profile_%04d.rds", seq_along(ukeys)), ukeys)
for (k in ukeys) saveRDS(data[[k]], file.path(tmp_dir, files[[k]]))
saveRDS(list(map = keys, files = files), file.path(tmp_dir, "index.rds"))
unlink(out_dir, recursive = TRUE)
if (!file.rename(tmp_dir, out_dir)) {
  # OneDrive can keep the (now empty) old folder locked, so the rename fails
  # and every route silently runs without inversion. Copy into it instead.
  dir.create(out_dir, recursive = TRUE, showWarnings = FALSE)
  src <- list.files(tmp_dir, full.names = TRUE)
  ok <- all(file.copy(src, out_dir, overwrite = TRUE))
  if (!ok || !file.exists(file.path(out_dir, "index.rds"))) {
    stop("Could not write inversion cache: ", out_dir)
  }
  unlink(tmp_dir, recursive = TRUE)
}
message("Inversion cache written: ", out_dir, " (", length(ukeys), " profiles)")
