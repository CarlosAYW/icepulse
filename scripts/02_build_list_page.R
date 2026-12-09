# ============================================================
# Build list page (summary table) for GitHub Pages + offline viewing
# - meta:        data/Koordinaten_Wasserfaelle/eisklettern_links_entries_diff.csv
# - assignments: data/AWS/icefalls_nearest_station.csv (optional)
# - sun:         data/suntime/sun_uid_<uid>.csv (optional)
# - model runs:  data/ModelRuns/model_uid<uid>.csv
# - outputs:     site/icefalls_table.json + site/list.html
#   plus copies to repo root: icefalls_table.json + list.html
# ============================================================

suppressPackageStartupMessages({
  library(dplyr)
  library(readr)
  library(lubridate)
  library(jsonlite)
  library(tibble)
})

TZ_LOCAL <- "Europe/Vienna"

# Current local day (used for sun summaries)
today <- as.Date(with_tz(Sys.time(), TZ_LOCAL))

# ----------------------------
# Paths
# ----------------------------
PATH_ASSIGN <- "data/AWS/icefalls_nearest_station.csv"
PATH_META   <- "data/Koordinaten_Wasserfaelle/eisklettern_links_entries_diff.csv"
DIR_SUN     <- "data/suntime"
DIR_MODELS  <- "data/ModelRuns"

OUT_DIR  <- "site"
OUT_JSON <- file.path(OUT_DIR, "icefalls_table.json")
OUT_HTML <- file.path(OUT_DIR, "list.html")

ROOT_JSON <- "icefalls_table.json"
ROOT_HTML <- "list.html"

dir.create(OUT_DIR, showWarnings = FALSE, recursive = TRUE)

# ----------------------------
# Helpers
# ----------------------------
parse_uid <- function(x) {
  as.integer(readr::parse_number(as.character(x)))
}

to_num <- function(x) {
  if (is.null(x)) return(NA_real_)
  if (is.numeric(x)) return(x)
  x <- as.character(x)
  x[x %in% c("", "NA", "NaN", "NULL")] <- NA_character_
  x <- gsub(",", ".", x, fixed = TRUE)
  suppressWarnings(as.numeric(x))
}

read_any_delim <- function(path, force_character = FALSE) {
  col_spec <- if (isTRUE(force_character)) readr::cols(.default = readr::col_character()) else readr::cols()
  x <- tryCatch(readr::read_delim(path, delim = "\t", col_types = col_spec, show_col_types = FALSE, progress = FALSE), error = function(e) NULL)
  if (!is.null(x) && ncol(x) > 1) return(x)
  x <- tryCatch(readr::read_delim(path, delim = ";", col_types = col_spec, show_col_types = FALSE, progress = FALSE), error = function(e) NULL)
  if (!is.null(x) && ncol(x) > 1) return(x)
  readr::read_csv(path, col_types = col_spec, show_col_types = FALSE, progress = FALSE)
}

find_sun_file_for_uid <- function(uid, dir_sun = DIR_SUN) {
  uid_i <- suppressWarnings(as.integer(uid))
  if (!is.finite(uid_i)) return(NA_character_)
  cand <- c(
    file.path(dir_sun, sprintf("sun_uid_%03d.csv", uid_i)),
    file.path(dir_sun, sprintf("sun_uid_%d.csv", uid_i))
  )
  hit <- cand[file.exists(cand)]
  if (length(hit) == 0) return(NA_character_)
  hit[[1]]
}

load_sun_for_uids <- function(uids, dir_sun = DIR_SUN) {
  out <- vector("list", length(uids))
  missing_uids <- integer(0)
  for (i in seq_along(uids)) {
    uid <- as.integer(uids[[i]])
    f <- find_sun_file_for_uid(uid, dir_sun = dir_sun)
    if (is.na(f)) {
      missing_uids <- c(missing_uids, uid)
      next
    }
    df <- tryCatch(read_any_delim(f), error = function(e) NULL)
    if (is.null(df) || nrow(df) == 0) {
      missing_uids <- c(missing_uids, uid)
      next
    }
    out[[i]] <- df
  }
  list(
    data = dplyr::bind_rows(out),
    missing_uids = sort(unique(missing_uids))
  )
}

get_chr <- function(df, ...) {
  cands <- c(...)
  for (nm in cands) if (nm %in% names(df)) return(as.character(df[[nm]]))
  rep(NA_character_, nrow(df))
}

get_num <- function(df, ...) {
  cands <- c(...)
  for (nm in cands) if (nm %in% names(df)) return(to_num(df[[nm]]))
  rep(NA_real_, nrow(df))
}

first_nonempty <- function(x) {
  x <- as.character(x)
  x[x %in% c("", "NA", "NaN", "NULL")] <- NA_character_
  x <- x[!is.na(x)]
  if (length(x) == 0) return(NA_character_)
  x[[1]]
}

parse_time_any <- function(x, tz = TZ_LOCAL) {
  if (inherits(x, "POSIXct")) return(with_tz(x, tz))
  x <- as.character(x)
  x[x %in% c("", "NA", "NaN", "NULL")] <- NA_character_

  # Parse timezone-aware timestamps (Z / +HH:MM) in UTC first, then convert.
  has_tz_offset <- grepl("(Z|[+-][0-9]{2}:?[0-9]{2})$", x)
  t <- as.POSIXct(rep(NA_real_, length(x)), origin = "1970-01-01", tz = tz)
  if (any(has_tz_offset, na.rm = TRUE)) {
    x_tz <- x[has_tz_offset]
    t_tz <- suppressWarnings(lubridate::parse_date_time(
      x_tz,
      orders = c("Y-m-dTH:M:SZ", "Y-m-dTH:MZ", "Y-m-dTH:M:S z", "Y-m-dTH:M z", "Y-m-d H:M:S z", "Y-m-d H:M z"),
      tz = "UTC"
    ))
    t[has_tz_offset] <- suppressWarnings(with_tz(t_tz, tz))
  }

  no_tz <- !has_tz_offset
  if (any(no_tz, na.rm = TRUE)) {
    x_local <- x[no_tz]
    x_local <- gsub("T", " ", x_local, fixed = TRUE)
    t_local <- suppressWarnings(lubridate::ymd_hms(x_local, tz = tz))
    if (all(is.na(t_local))) t_local <- suppressWarnings(lubridate::ymd_hm(x_local, tz = tz))
    if (all(is.na(t_local))) t_local <- suppressWarnings(lubridate::parse_date_time(
      x_local,
      orders = c("Ymd HMS", "Ymd HM", "Y-m-d H:M:S", "Y-m-d H:M", "Y-m-dTH:M:S", "Y-m-dTH:M"),
      tz = tz
    ))
    t[no_tz] <- t_local
  }

  t
}

parse_time_iso_z <- function(x, out_tz = TZ_LOCAL) {
  if (is.null(x)) return(as.POSIXct(NA))
  x <- as.character(x)
  x[x %in% c("", "NA", "NaN", "NULL")] <- NA_character_
  x2 <- sub("Z$", "", x)
  x2 <- gsub("T", " ", x2, fixed = TRUE)
  t <- suppressWarnings(lubridate::ymd_hms(x2, tz = "UTC"))
  if (all(is.na(t))) t <- suppressWarnings(lubridate::ymd_hm(x2, tz = "UTC"))
  suppressWarnings(lubridate::with_tz(t, out_tz))
}

fmt_num <- function(x, digits = 2) {
  ifelse(is.finite(x), formatC(x, format = "f", digits = digits), NA_character_)
}

fmt_pct <- function(x, digits = 0) {
  ifelse(is.finite(x), paste0(round(x * 100, digits), "%"), NA_character_)
}

fmt_hm <- function(t) {
  ifelse(!is.na(t), format(t, "%H:%M"), NA_character_)
}

fmt_duration_h <- function(h) {
  h <- to_num(h)
  out <- rep(NA_character_, length(h))
  ok <- is.finite(h)
  mins <- round(h[ok] * 60)
  hh <- mins %/% 60
  mm <- mins %% 60
  out[ok] <- paste0(hh, " h ", mm, " min")
  out
}

normalize_angle_deg <- function(x) {
  ((x %% 360) + 360) %% 360
}

angle_diff_deg <- function(a, b) {
  a <- normalize_angle_deg(a)
  b <- normalize_angle_deg(b)
  d <- abs(a - b)
  pmin(d, 360 - d)
}

normalize_cardinal <- function(x) {
  x <- toupper(trimws(as.character(x)))
  x <- gsub("NORTH", "N", x, fixed = TRUE)
  x <- gsub("SOUTH", "S", x, fixed = TRUE)
  x <- gsub("EAST", "E", x, fixed = TRUE)
  x <- gsub("WEST", "W", x, fixed = TRUE)
  x <- gsub("[^NSEW]", "", x)
  x[x == "NO"] <- "NE"
  x[x == "O"] <- "E"
  x[x == "SO"] <- "SE"
  x[x == "NNO"] <- "NNE"
  x[x == "ONO"] <- "ENE"
  x[x == "OSO"] <- "ESE"
  x[x == "SSO"] <- "SSE"
  x
}

cardinal_to_degree <- function(x) {
  key <- normalize_cardinal(x)
  lut <- c(
    "N" = 0, "NNE" = 22.5, "NE" = 45, "ENE" = 67.5,
    "E" = 90, "ESE" = 112.5, "SE" = 135, "SSE" = 157.5,
    "S" = 180, "SSW" = 202.5, "SW" = 225, "WSW" = 247.5,
    "W" = 270, "WNW" = 292.5, "NW" = 315, "NNW" = 337.5
  )
  out <- unname(lut[key])
  out[is.na(out)] <- NA_real_
  as.numeric(out)
}

is_degree_consistent_with_cardinal <- function(deg, cardinal) {
  target <- cardinal_to_degree(cardinal)
  is.finite(deg) & is.finite(target) & angle_diff_deg(deg, target) <= 45
}

# Fix common encoding / symbol issues (e.g., degree sign)
normalize_text <- function(x) {
  if (is.null(x)) return(NA_character_)
  x <- as.character(x)
  # best-effort to UTF-8 (no-op if already UTF-8)
  x <- suppressWarnings(iconv(x, from = "", to = "UTF-8"))
  # normalize degree symbol variants / mojibake
  x <- gsub("Â°", "°", x, fixed = TRUE)
  x <- gsub("º",  "°", x, fixed = TRUE)
  x <- gsub("ø",  "°", x, fixed = TRUE)
  x
}



# ----------------------------
# 1) Load meta (CSV)
# ----------------------------
if (!file.exists(PATH_META)) stop("Missing: ", PATH_META)

meta_raw <- read_any_delim(PATH_META, force_character = TRUE) %>%
  rename_with(tolower)

if (!"uid" %in% names(meta_raw)) stop("META CSV has no 'uid' column.")

meta <- tibble(
  uid = parse_uid(meta_raw$uid),
  name = get_chr(meta_raw, "name"),
  topo_url = get_chr(meta_raw, "topo_url"),
  topo_slug = get_chr(meta_raw, "topo_slug"),
  latitude  = get_num(meta_raw, "latitude", "lat"),
  longitude = get_num(meta_raw, "longitude", "lon"),
  elev_m = get_num(meta_raw, "elevation_dgm5m", "elevation_m", "elevation", "elev_m", "altitude_m"),
  difficulty = get_chr(meta_raw, "difficulty", "grade"),
  aspect = get_num(meta_raw, "aspect_deg", "aspect", "exposure_deg"),
  aspect_deg = get_num(meta_raw, "aspect_deg", "aspect", "exposure_deg"),
  aspect_cardinal = normalize_cardinal(get_chr(meta_raw, "aspect_cardinal", "exposure", "direction")),
  icefall_height_m = get_num(meta_raw, "icefall_height_m", "height_m", "height"),
  approach = get_chr(meta_raw, "approach"),
  descent  = get_chr(meta_raw, "descent"),
  first_ascent = get_chr(meta_raw, "first_ascent"),
  description  = get_chr(meta_raw, "description")
) %>%
  filter(!is.na(uid)) %>%
  mutate(dplyr::across(where(is.character), normalize_text))

uid_raw <- as.character(meta_raw$uid)
uid_parsed <- parse_uid(uid_raw)
message(
  "META: rows=", nrow(meta_raw),
  " | parsed rows=", nrow(meta),
  " | unique uids=", length(unique(meta$uid)),
  " | uid NA=", sum(is.na(uid_parsed)), "/", length(uid_parsed)
)
message("META uid examples: ", paste(head(uid_raw, 8), collapse = " | "))
if (nrow(meta) <= 1) {
  warning(
    "META parsed to ", nrow(meta), " row(s).",
    " This often means PATH_META is a diff/partial file or uid parsing failed."
  )
}

# ----------------------------
# 2) Load assign (optional)
# ----------------------------
assign <- NULL
if (file.exists(PATH_ASSIGN)) {
  assign <- read_any_delim(PATH_ASSIGN) %>%
    mutate(uid = parse_uid(uid))
}

# Who measures the station: shown on the detail page as data credit.
# LWD_AT stations come from lawinen.at, but are run by many operators (data/AWS/stations_lwd_at.csv).
lwd_at_ops <- if (file.exists("data/AWS/stations_lwd_at.csv")) {
  read.csv("data/AWS/stations_lwd_at.csv", encoding = "UTF-8", stringsAsFactors = FALSE)
} else NULL
LWD_AT_REGION <- c(vor = "Vorarlberg", sbg = "Salzburg", stm = "Styria", ooe = "Upper Austria", noe = "Lower Austria")
station_credit <- function(source, station_id) {
  if (is.null(source) || is.na(source)) return(NULL)
  if (identical(source, "GeoSphere")) return("GeoSphere Austria")
  if (identical(source, "LWD")) return("Land Tirol (avalanche warning service Tyrol)")
  if (identical(source, "LWD_AT")) {
    reg <- "Austrian avalanche warning services"
    op <- NA_character_
    if (!is.null(lwd_at_ops) && !is.null(station_id)) {
      i <- match(station_id, lwd_at_ops$station_id)
      if (!is.na(i)) {
        op <- lwd_at_ops$operator[i]
        rg <- LWD_AT_REGION[lwd_at_ops$smet_region[i]]
        if (!is.na(rg)) reg <- paste("avalanche warning service", rg)
      }
    }
    if (!is.na(op) && grepl("^LWD", op)) op <- NA_character_
    return(if (!is.na(op) && nzchar(op)) paste0(op, ", via ", reg, " (lawinen.at)") else paste0(reg, " (lawinen.at)"))
  }
  NULL
}

# ----------------------------
# 3) Sun horizons (optional)
# ----------------------------
sun <- NULL
sun_missing_uids <- integer(0)
if (dir.exists(DIR_SUN)) {
  sun_loaded <- load_sun_for_uids(unique(meta$uid), dir_sun = DIR_SUN)
  sun_missing_uids <- sun_loaded$missing_uids
  if (length(sun_loaded$missing_uids) > 0) {
    message(
      "Warning: missing sun files for UIDs: ",
      paste(sprintf("%03d", sun_loaded$missing_uids), collapse = ", ")
    )
  }

  sun_raw <- sun_loaded$data %>%
    rename_with(tolower) %>%
    mutate(
      uid = parse_uid(uid),
      date = as.Date(get_chr(., "date"))
    )

  if (!"sun_hours_topo" %in% names(sun_raw)) {
    sun_raw$sun_hours_topo <- NA_real_
  }
  
  sun <- sun_raw %>%
    filter(.data$date == today) %>%
    group_by(uid) %>%
    summarise(
      sunrise_topo_local = parse_time_iso_z(first_nonempty(sunrise_topo), out_tz = TZ_LOCAL),
      sunset_topo_local  = parse_time_iso_z(first_nonempty(sunset_topo),  out_tz = TZ_LOCAL),
      sun_hours_today_h = to_num(first_nonempty(sun_hours_topo)),
      sun_today_range_txt = dplyr::if_else(
        is.na(sunrise_topo_local) | is.na(sunset_topo_local),
        NA_character_,
        paste0(fmt_hm(sunrise_topo_local), "-", fmt_hm(sunset_topo_local))
      ),
      sun_duration_today_txt = fmt_duration_h(sun_hours_today_h),
      .groups = "drop"
    )
  
  if (all(is.na(sun$sun_hours_today_h))) {
    sun <- sun %>%
      mutate(
        sun_hours_today_h = as.numeric(difftime(sunset_topo_local, sunrise_topo_local, units = "hours")),
        sun_duration_today_txt = fmt_duration_h(sun_hours_today_h)
      )
  }
} else {
  message("Warning: sun directory missing: ", DIR_SUN)
}

# ----------------------------
# 4) Model summary (latest historical value)
# ----------------------------
summarise_uid_model <- function(uid) {
  f <- file.path(DIR_MODELS, sprintf("model_uid%s.csv", uid))
  
  empty <- tibble(
    uid = uid,
    thickness_latest_m = NA_real_,
    thickness_latest_time_local = NA_character_
  )
  
  if (!file.exists(f) || file.info(f)$size <= 0) return(empty)
  
  df <- tryCatch(readr::read_csv(f, show_col_types = FALSE, progress = FALSE), error = function(e) NULL)
  if (is.null(df) || !"time" %in% names(df)) return(empty)
  
  df <- df %>%
    mutate(
      time = parse_time_any(.data$time, tz = TZ_LOCAL),
      date = as.Date(with_tz(time, TZ_LOCAL)),
      thickness_m = if ("thickness_m" %in% names(df)) to_num(.data$thickness_m) else NA_real_
    ) %>%
    filter(!is.na(time), is.finite(thickness_m), time <= Sys.time()) %>%
    arrange(time)
  
  if (nrow(df) == 0) return(empty)
  latest <- df[nrow(df), , drop = FALSE]
  
  tibble(
    uid = uid,
    thickness_latest_m = latest$thickness_m[[1]],
    thickness_latest_time_local = format(with_tz(latest$time[[1]], TZ_LOCAL), "%d.%m.%Y %H:%M")
  )
}

uids <- sort(unique(meta$uid))
model_sum <- bind_rows(lapply(uids, summarise_uid_model))

# ----------------------------
# 5) Merge
# ----------------------------
out <- meta %>% left_join(model_sum, by = "uid")

if (!is.null(assign)) {
  assign_slim <- assign %>%
    dplyr::select(dplyr::any_of(c(
      "uid", "station_id", "station_name", "source", "dist_km", "elev_diff_m",
      "icefall_name", "ice_lon", "ice_lat", "icefall_elev_m", "icefall_height_m"
    ))) %>%
    dplyr::mutate(uid = parse_uid(uid))
  
  out <- out %>%
    left_join(assign_slim, by = "uid") %>%
    mutate(
      name = coalesce(as.character(.data$icefall_name), .data$name, paste0("UID ", .data$uid)),
      latitude  = coalesce(to_num(.data$ice_lat), .data$latitude),
      longitude = coalesce(to_num(.data$ice_lon), .data$longitude),
      elev_m = coalesce(to_num(.data$icefall_elev_m), .data$elev_m),
      icefall_height_m = coalesce(to_num(.data$icefall_height_m), .data$icefall_height_m)
    )
} else {
  out$station_id <- NA_character_
  out$source <- NA_character_
  out$dist_km <- NA_real_
  out$elev_diff_m <- NA_real_
}

# Merged entries (scripts/merge_icefalls.py): old UID -> kept UID, with name + topo link
MERGED_CSV <- file.path("data", "Koordinaten_Wasserfaelle", "merged_uids.csv")
merged_df <- if (file.exists(MERGED_CSV)) {
  readr::read_delim(MERGED_CSV, delim = ";", col_types = readr::cols(.default = "c"),
                    show_col_types = FALSE, progress = FALSE)
} else {
  data.frame(old_uid = character(), new_uid = character(), old_name = character(),
             old_difficulty = character(), old_topo_url = character())
}
merged_df$old_uid <- suppressWarnings(as.integer(merged_df$old_uid))
merged_df$new_uid <- suppressWarnings(as.integer(merged_df$new_uid))

# route_name = name of the route that kept the UID (shown in "Routes at this icefall").
# route_names = all route names at this point, incl. merged ones, so the search finds them.
out$route_name <- out$name
merged_names <- merged_df[!is.na(merged_df$new_uid) & !is.na(merged_df$old_name) & nzchar(merged_df$old_name), , drop = FALSE]
out$route_names <- vapply(seq_len(nrow(out)), function(i) {
  nms <- c(out$route_name[i], merged_names$old_name[merged_names$new_uid == out$uid[i]])
  nms <- unique(nms[!is.na(nms) & nzchar(nms)])
  if (length(nms) > 1) paste(nms, collapse = " | ") else NA_character_
}, character(1))

# Display names for points with several routes (uid;display_name), e.g. 089 Hängende Gärten / Easy Afternoon
DISPLAY_CSV <- file.path("data", "Koordinaten_Wasserfaelle", "display_names.csv")
if (file.exists(DISPLAY_CSV)) {
  disp <- readr::read_delim(DISPLAY_CSV, delim = ";", col_types = readr::cols(.default = "c"),
                            show_col_types = FALSE, progress = FALSE)
  disp <- disp[!is.na(disp$display_name) & nzchar(trimws(disp$display_name)), , drop = FALSE]
  idx <- match(out$uid, parse_uid(disp$uid))
  out$name <- ifelse(is.na(idx), out$name, trimws(disp$display_name[idx]))
}

if (!is.null(sun)) {
  out <- out %>% left_join(sun, by = "uid")
} else {
  if (!"topo_url" %in% names(out)) out$topo_url <- NA_character_
  if (!"topo_slug" %in% names(out)) out$topo_slug <- NA_character_
  out$sun_today_range_txt <- NA_character_
  out$sun_hours_today_h <- NA_real_
  out$sun_duration_today_txt <- NA_character_
}

out <- out %>%
  mutate(
    sun_status = dplyr::case_when(
      uid %in% sun_missing_uids ~ "missing_file",
      is.finite(sun_hours_today_h) & !is.na(sun_today_range_txt) ~ "has_values",
      TRUE ~ "no_values_day"
    ),
    sun_today_range_txt = dplyr::case_when(
      sun_status == "missing_file" ~ "NO SUN DATA",
      sun_status == "no_values_day" ~ "no direct sunlight",
      TRUE ~ sun_today_range_txt
    )
  )

if ("topo_url.y" %in% names(out) || "topo_slug.y" %in% names(out)) {
  out <- out %>%
    mutate(
      topo_url = dplyr::coalesce(.data$topo_url, .data$topo_url.y),
      topo_slug = dplyr::coalesce(.data$topo_slug, .data$topo_slug.y)
    ) %>%
    select(-dplyr::any_of(c("topo_url.y", "topo_slug.y")))
}

out <- out %>%
  mutate(
    plot_url = sprintf("plots/uid_%03d.png", uid),
    thickness_latest_txt = fmt_num(thickness_latest_m, 2)
  ) %>%
  arrange(desc(thickness_latest_m))

# ----------------------------
# 6) Write JSON
# ----------------------------
jsonlite::write_json(out, OUT_JSON, pretty = TRUE, auto_unbox = TRUE, na = "null")
message("✅ Wrote JSON: ", OUT_JSON)

# ----------------------------
# 7) Write list.html
#    JSON is embedded as Base64, so the page also works offline (file://)
# ----------------------------
today_str <- format(today, "%d.%m.%Y")

embedded_json <- jsonlite::toJSON(out, auto_unbox = TRUE, na = "null")
embedded_b64  <- jsonlite::base64_enc(charToRaw(enc2utf8(embedded_json)))

# External JS (kept separate for maintainability)
ASSET_DIR <- file.path(OUT_DIR, "assets")
OUT_JS <- file.path(ASSET_DIR, "list.js")
dir.create(ASSET_DIR, showWarnings = FALSE, recursive = TRUE)

js_source_path <- file.path('scripts', 'list.js')
js_lines <- readLines(js_source_path, warn = FALSE)
if (!length(js_lines)) {
  stop('Missing JS source: ', js_source_path)
}

# Build HTML as lines to avoid locale/size parser limits (notably on Windows)
# and to keep the R source ASCII-only (umlauts via HTML entities).
html_lines <- c(
  '<!doctype html>',
  '<html lang="en">',
  '<head>',
  '  <meta charset="utf-8"/>',
  '  <meta name="viewport" content="width=device-width, initial-scale=1"/>',
  '  <link rel="icon" href="assets/favicon.svg" type="image/svg+xml"/>',
  '  <link rel="icon" href="assets/favicon.ico" sizes="any"/>',
  '  <link rel="apple-touch-icon" href="assets/apple-touch-icon.png"/>',
  '  <title>IcePulse - Icefall list</title>',
  '  <style>',
  '    body { font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; margin: 0; padding: 0; color: #111; }',
  '    header { padding: 10px 14px; border-bottom: 1px solid #ddd; display:flex; gap:12px; align-items:center; flex-wrap:wrap; }',
  '    header a { text-decoration:none; padding:6px 10px; border:1px solid #ddd; border-radius:8px; color:#111; }',
  '    header a:hover { background:#f4f4f4; }',
  '    .wrap { padding: 12px 14px; }',
  '    .controls { display:flex; gap:10px; flex-wrap:wrap; align-items:center; margin-bottom:10px; }',
  '    .controls > * { flex: 0 1 auto; }',
  '    input[type="search"], input[type="number"], select { padding:10px 12px; border:1px solid #ccc; border-radius:10px; font-size:16px; }',
  '    input[type="range"] { width: 220px; }',
  '    .table-wrap { overflow-x:auto; border:1px solid #eee; border-radius:12px; }',
  '    table { width:100%; min-width: 980px; border-collapse: collapse; }',
  '    th, td { padding: 10px 8px; border-bottom: 1px solid #eee; vertical-align: top; }',
  '    th { text-align:left; position: sticky; top: 0; background: #fff; z-index: 1; cursor:pointer; user-select:none; }',
  '    tr:hover { background: #fafafa; }',
  '    .muted { color:#666; font-size:12px; }',
  '    .btn { display:inline-flex; gap:6px; align-items:center; padding:6px 10px; border:1px solid #ddd; border-radius:10px; background:#fff; cursor:pointer; }',
  '    .btn:hover { background:#f4f4f4; }',
  '    .small { font-size: 12px; }',
  '    details > summary { list-style: none; }',
  '    details > summary::-webkit-details-marker { display:none; }',
  '    #filters .panel { margin-top:10px; padding:12px; border:1px solid #eee; border-radius:12px; background:#fafafa; display:flex; flex-direction:column; gap:12px; }',
  '    #filters .section { padding:10px; border:1px solid #e6e6e6; border-radius:12px; background:#fff; display:flex; flex-direction:column; gap:8px; }',
  '    #filters .section-title { font-size:12px; color:#444; font-weight:700; letter-spacing:0.02em; text-transform:uppercase; }',
  '    #filters .row { display:flex; flex-wrap:wrap; gap:10px; align-items:center; }',
  '    #filters label { font-size:12px; color:#666; min-width:140px; }',
  '    #filters input[type="text"] { min-width:240px; }',
  '    #modal { display:none; position:fixed; inset:0; background:rgba(0,0,0,0.8); z-index:9999; }',
  '    #modal .inner { position:absolute; inset:0; display:flex; flex-direction:column; }',
  '    #modal .bar { padding:10px; display:flex; gap:10px; align-items:center; justify-content:space-between; color:#fff; }',
  '    #modal img { flex:1; width:100%; height:100%; object-fit: contain; }',
  '    #modal .bar button, #modal .bar a {',
  '      color:#fff; border:1px solid rgba(255,255,255,0.35);',
  '      background: transparent; padding:8px 12px; border-radius:10px; cursor:pointer;',
  '      text-decoration:none;',
  '    }',
  '    #modal .bar button:hover, #modal .bar a:hover { background: rgba(255,255,255,0.12); }',
  '    @media (max-width: 720px) {',
  '      header { gap:8px; }',
  '      header a { flex: 1 1 auto; text-align:center; }',
  '      .controls { flex-direction: column; align-items: stretch; }',
  '      .controls > * { width: 100%; }',
  '      #filters .panel { padding:10px; }',
  '      #filters .section { gap:10px; }',
  '      #filters .row { flex-direction: column; align-items: stretch; }',
  '      #filters label { min-width: 0; }',
  '      input[type="search"] { width: 100%; min-width: 0; }',
  '      input[type="range"] { width: 100%; }',
  '      th, td { padding: 12px 6px; }',
  '      table { min-width: 760px; }',
  '    }',
  '  </style>',
  '</head>',
  '<body>',
  '  <header>',
  '    <a href="index.html">🏠 Home</a>',
  '    <a href="map.html">Map</a>',
  '    <a href="list.html"><b>Overview</b></a>',
  paste0('    <span class="muted">Today: ', today_str, ' (TZ: Europe/Vienna)</span>'),
  '  </header>',
  '',
  '  <div class="wrap">',
  '    <div class="controls">',
  '      <input id="q" type="search" placeholder="Search: name, grade, station ...">',
  '',
  '      <details id="filters">',
  '        <summary class="btn" type="button">Filters</summary>',
  '        <div class="panel">',
  '          <div class="section">',
  '            <div class="section-title">Location</div>',
  '            <div class="row">',
  '              <label for="radiusKm">Radius</label>',
  '              <input id="radiusKm" type="number" min="0" step="1" value="0" style="width:110px;" title="Radius in km (0 = off)">',
  '              <span class="muted">0 km = no filter</span>',
  '            </div>',
  '',
  '            <div class="row">',
  '              <label>Center</label>',
  '              <button class="btn" id="useGeo" type="button">GPS</button>',
  '              <input id="place" type="text" list="placeSuggestions" placeholder="Enter place (e.g. Obergurgl)">',
  '              <datalist id="placeSuggestions"></datalist>',
  '              <button class="btn" id="geocodeBtn" type="button">Search</button>',
  '            </div>',
  '',
  '            <div class="row">',
  '              <label>Coord.</label>',
  '              <input id="centerLat" type="number" step="0.000001" placeholder="lat" style="width:140px;">',
  '              <input id="centerLon" type="number" step="0.000001" placeholder="lon" style="width:140px;">',
  '              <button class="btn" id="setCustom" type="button">Set</button>',
  '            </div>',
  '',
  '            <div class="muted small">Note: GPS usually works only via https/localhost. Place search needs internet.</div>',
  '            <div class="muted small" id="geoStatus"></div>',
  '          </div>',
  '',
  '          <div class="section">',
  '            <div class="section-title" >Difficulty</div>',
  '            <div class="row">',
  '              <label title="Technical climbing (A) – e.g. A1 to A4">A</label>',
  '              <input id="aMin" type="range" min="0.75" max="4.25" step="0.25" value="0.75" title="A1- to A4+">',
  '              <input id="aMax" type="range" min="0.75" max="4.25" step="0.25" value="4.25" title="A1- to A4+">',
  '              <span class="muted" id="aRangeTxt">A1- – A4+</span>',
  '            </div>',
  '            <div class="row">',
  '              <label title="Mixed climbing (M) – combination of ice & rock">M</label>',
  '              <input id="mMin" type="range" min="0.75" max="13.25" step="0.25" value="0.75" title="M1- to M13+">',
  '              <input id="mMax" type="range" min="0.75" max="13.25" step="0.25" value="13.25" title="M1- to M13+">',
  '              <span class="muted" id="mRangeTxt">M1- – M13+</span>',
  '            </div>',
  '            <div class="row">',
  '              <label title="Water ice (WI) – pure ice grading">WI</label>',
  '              <input id="wiMin" type="range" min="0.75" max="7.25" step="0.25" value="0.75" title="WI1- to WI7+">',
  '              <input id="wiMax" type="range" min="0.75" max="7.25" step="0.25" value="7.25" title="WI1- to WI7+">',
  '              <span class="muted" id="wiRangeTxt">WI1- – WI7+</span>',
  '            </div>',
  '            <div class="row">',
  '              <label>Rock (UIAA)</label>',
  '              <input id="rMin" type="range" min="0.75" max="12.25" step="0.25" value="0.75" title="1- to 12+">',
  '              <input id="rMax" type="range" min="0.75" max="12.25" step="0.25" value="12.25" title="1- to 12+">',
  '              <span class="muted" id="rRangeTxt">1- – 12+</span>',
  '            </div>',
  '          </div>',
  '',
  '          <div class="section">',
  '            <div class="section-title">Sun</div>',
  '            <div class="row">',
  '              <label>Sun today (h)</label>',
  '              <input id="sunMin" type="range" min="0" max="12" step="0.25" value="0" title="Sun duration (topography)">',
  '              <input id="sunMax" type="range" min="0" max="12" step="0.25" value="12" title="Sun duration (topography)">',
  '              <span class="muted" id="sunRangeTxt">0.0 – 12.0 h</span>',
  '            </div>',
  '            <div class="row">',
  '              <label>Elevation (m)</label>',
  '              <input id="elevMin" type="range" min="0" max="4000" step="50" value="0" title="Icefall elevation in m">',
  '              <input id="elevMax" type="range" min="0" max="4000" step="50" value="4000" title="Icefall elevation in m">',
  '              <span class="muted" id="elevRangeTxt">0 – 4000 m</span>',
  '            </div>',
  '          </div>',
  '        </div>',
  '      </details>',
  '',
  '      <span class="muted" style="margin-left:auto;">Click column header = sort</span>',
  '    </div>',
  '',
  '    <div class="muted small" id="status">Loading data ...</div>',
  '',
  '    <div class="table-wrap">',
  '      <table id="tbl">',
  '        <thead>',
  '          <tr>',
  '            <th data-key="name">Icefall</th>',
  '            <th data-key="difficulty">Difficulty</th>',
  '            <th data-key="_grade_a" title="A = aid climbing">A</th>',
  '            <th data-key="_grade_m" title="M = mixed climbing (ice & rock)">M</th>',
  '            <th data-key="_grade_wi" title="WI = water ice">WI</th>',
  '            <th data-key="_grade_r">Rock</th>',
  '            <th data-key="elev_m">Elevation (m)</th>',
  '            <th data-key="_dist_km">Distance (km)</th>',
  '            <th data-key="sun_today_range_txt">Sun today</th>',
  '            <th data-key="sun_hours_today_h">Sun duration</th>',
  '            <th data-key="thickness_latest_m">Latest ice thickness (m)</th>',
  '            <th data-key="_last_upload_ts">Latest upload</th>',
  '            <th>Details</th>',
  '            <th>Topo</th>',
  '          </tr>',
  '        </thead>',
  '        <tbody></tbody>',
  '      </table>',
  '    </div>',
  '  </div>',
  '',
  '  <div id="modal">',
  '    <div class="inner">',
  '      <div class="bar">',
  '        <div id="modalTitle">Chart</div>',
  '        <div style="display:flex; gap:10px; align-items:center;">',
  '          <a id="openNewTab" href="#" target="_blank" rel="noopener">In new tab</a>',
  '          <button id="closeModal">Close</button>',
  '        </div>',
  '      </div>',
  '      <img id="modalImg" src="" alt="Chart"/>',
  '    </div>',
  '  </div>',
  '',
  paste0('  <script id="ICEFALL_DATA_B64" type="text/plain">', embedded_b64, '</script>'),
  '',
  '  <script src="assets/list.js"></script>',
  '</body>',
  '</html>'
)

html <- paste(html_lines, collapse = "\n")

writeLines(enc2utf8(js_lines), OUT_JS, useBytes = TRUE)
message("✅ Wrote JS: ", OUT_JS)

writeLines(enc2utf8(html), OUT_HTML, useBytes = TRUE)
message("✅ Wrote HTML: ", OUT_HTML)

# ----------------------------
# 8) Write detail pages per UID (site/icefalls/uid_###.html)
# ----------------------------

DETAIL_DIR <- file.path(OUT_DIR, "icefalls")
dir.create(DETAIL_DIR, showWarnings = FALSE, recursive = TRUE)
old_detail_pages <- list.files(DETAIL_DIR, pattern = "^uid_[0-9]+[.]html$", full.names = TRUE)
if (length(old_detail_pages) > 0) unlink(old_detail_pages)

# merged_df (old UID -> kept UID) is read in step 5, before the JSON is written.

# Wall geometry per route (analysis/icefall_structure + scripts/structure_fallback.R):
# shown on the detail page so users see how the wall angle for the sun was found.
STRUCT_CSV <- file.path("data", "derived", "icefall_structure", "icefall_structure_analysis.csv")
struct_df <- if (file.exists(STRUCT_CSV)) {
  readr::read_csv(STRUCT_CSV, col_types = readr::cols(.default = "c"), show_col_types = FALSE, progress = FALSE)
} else {
  data.frame(uid = character())
}
struct_df$uid <- suppressWarnings(as.integer(struct_df$uid))
wall_info <- function(uid) {
  w <- struct_df[!is.na(struct_df$uid) & struct_df$uid == uid, , drop = FALSE]
  if (nrow(w) == 0) return(NULL)
  w <- w[1, , drop = FALSE]
  g <- function(col) {
    if (!col %in% names(w)) return(NULL)
    v <- w[[col]][[1]]
    if (is.na(v) || !nzchar(trimws(v)) || v %in% c("NA", "NaN")) return(NULL)
    v
  }
  n <- function(col) { v <- suppressWarnings(as.numeric(g(col))); if (length(v) == 1 && is.finite(v)) round(v, 1) else NULL }
  x <- list(status = g("line_status"), dem = g("dem_source"), res_m = n("dem_resolution_m"),
            slope_mean = n("slope_mean_deg"), slope_p90 = n("slope_p90_deg"))
  x[!vapply(x, is.null, logical(1))]
}

# Cloudflare Worker + R2 Public base
API_BASE  <- "https://icefalls-api.carlos-wydra.workers.dev"
R2_PUBLIC <- "https://pub-1b553d6f009540c0881b434b7791c67c.r2.dev"

# Helper: safe HTML text (very small; JS does most escaping)
esc_html <- function(x) {
  x <- ifelse(is.na(x) | x %in% c("", "NA", "NaN", "NULL"), "", as.character(x))
  x <- gsub("&", "&amp;", x, fixed = TRUE)
  x <- gsub("<", "&lt;",  x, fixed = TRUE)
  x <- gsub(">", "&gt;",  x, fixed = TRUE)
  x <- gsub("\"", "&quot;", x, fixed = TRUE)
  x
}

# Iterate over all rows (one detail page per uid)
for (i in seq_len(nrow(out))) {
  
  r <- out[i, , drop = FALSE]
  
  uid <- as.integer(r$uid[[1]])
  if (!is.finite(uid)) next
  
  uid_pad <- sprintf("%03d", uid)
  
  nm  <- esc_html(r$name[[1]])
  diff <- esc_html(r$difficulty[[1]])

  aspect_cardinal_raw <- NA_character_
  if ("aspect_cardinal" %in% names(r) && length(r[["aspect_cardinal"]]) > 0) {
    aspect_cardinal_raw <- as.character(r[["aspect_cardinal"]][[1]])
  }
  aspect_cardinal_txt <- esc_html(aspect_cardinal_raw)

  aspect_deg <- NA_real_
  if ("aspect_deg" %in% names(r) && length(r[["aspect_deg"]]) > 0 && !is.na(r[["aspect_deg"]][[1]])) {
    aspect_deg <- suppressWarnings(as.numeric(r[["aspect_deg"]][[1]]))
  }
  if (!is.finite(aspect_deg)) {
    if ("aspect" %in% names(r) && length(r[["aspect"]]) > 0 && !is.na(r[["aspect"]][[1]])) {
      aspect_deg <- suppressWarnings(as.numeric(r[["aspect"]][[1]]))
      if (!is.finite(aspect_deg)) aspect_deg <- NA_real_
    } else {
      aspect_deg <- NA_real_
    }
  }

  # If source degree does not fit the cardinal direction, derive degree from cardinal.
  if (!is.na(aspect_cardinal_raw) &&
      nchar(trimws(aspect_cardinal_raw)) > 0 &&
      (is.na(aspect_deg) || !is.finite(aspect_deg) ||
       !is_degree_consistent_with_cardinal(aspect_deg, aspect_cardinal_raw))) {
    aspect_deg <- cardinal_to_degree(aspect_cardinal_raw)
  }
  aspect_deg_txt <- if (is.finite(aspect_deg)) paste0(round(aspect_deg), "&deg;") else ""
  aspect_txt <- dplyr::case_when(
    nchar(aspect_cardinal_txt) > 0 & nchar(aspect_deg_txt) > 0 ~ paste0(aspect_cardinal_txt, " (", aspect_deg_txt, ")"),
    nchar(aspect_cardinal_txt) > 0 ~ aspect_cardinal_txt,
    nchar(aspect_deg_txt) > 0 ~ aspect_deg_txt,
    TRUE ~ "&mdash;"
  )
  elev <- r$elev_m[[1]]
  elev_txt <- if (is.finite(elev)) paste0(round(elev), " m") else "&mdash;"
  
  topo_url <- as.character(r$topo_url[[1]])
  topo_url <- ifelse(is.na(topo_url) | topo_url == "", "", topo_url)
  
  lat <- r$latitude[[1]]
  lon <- r$longitude[[1]]
  lat_txt <- if (is.finite(lat)) sprintf("%.6f", lat) else ""
  lon_txt <- if (is.finite(lon)) sprintf("%.6f", lon) else ""

  sun_range_txt <- as.character(r$sun_today_range_txt[[1]])
  if (is.na(sun_range_txt) || sun_range_txt == "") sun_range_txt <- "&mdash;"
  sun_duration_txt <- as.character(r$sun_duration_today_txt[[1]])
  if (is.na(sun_duration_txt) || sun_duration_txt == "") sun_duration_txt <- "&mdash;"

  sun_series_json <- "[]"
  sun_file <- find_sun_file_for_uid(uid)
  if (!is.na(sun_file)) {
    sun_df_uid <- tryCatch(read_any_delim(sun_file), error = function(e) NULL)
    if (!is.null(sun_df_uid) && nrow(sun_df_uid) > 0) {
      sun_df_uid <- sun_df_uid %>%
        rename_with(tolower)
      if (all(c("date", "sun_hours_topo") %in% names(sun_df_uid))) {
        sun_df_uid <- sun_df_uid %>%
          transmute(
            date = as.Date(as.character(date)),
            sun_hours = to_num(sun_hours_topo)
          ) %>%
          filter(!is.na(date), is.finite(sun_hours)) %>%
          arrange(date)
        if (nrow(sun_df_uid) > 0) {
          sun_df_uid$date <- format(sun_df_uid$date, "%Y-%m-%d")
          sun_series_json <- jsonlite::toJSON(
            sun_df_uid,
            dataframe = "rows",
            auto_unbox = TRUE,
            na = "null"
          )
        }
      }
    }
  }
  
  # plot png relative to site root
  plot_rel <- sprintf("plots/uid_%03d.png", uid)
  
  out_file <- file.path(DETAIL_DIR, sprintf("uid_%s.html", uid_pad))
  
  # The page itself is static (assets/detail.js + detail.css); here only its data is written.
  val <- function(col) {
    if (!col %in% names(r)) return(NULL)
    v <- r[[col]][[1]]
    if (length(v) == 0 || is.na(v)) return(NULL)
    if (is.character(v) && (!nzchar(trimws(v)) || v %in% c("NA", "NaN", "NULL"))) return(NULL)
    if (inherits(v, "POSIXt")) v <- format(v, "%H:%M")
    v
  }
  aspect_plain <- dplyr::case_when(
    !is.na(aspect_cardinal_raw) & nzchar(aspect_cardinal_raw) & is.finite(aspect_deg) ~ paste0(aspect_cardinal_raw, " (", round(aspect_deg), "°)"),
    !is.na(aspect_cardinal_raw) & nzchar(aspect_cardinal_raw) ~ aspect_cardinal_raw,
    is.finite(aspect_deg) ~ paste0(round(aspect_deg), "°"),
    TRUE ~ NA_character_
  )
  page_data <- list(
    uid = uid, uid_pad = uid_pad,
    name = val("name"), route_name = val("route_name"), difficulty = val("difficulty"),
    aspect = if (is.na(aspect_plain)) NULL else aspect_plain,
    aspect_cardinal = val("aspect_cardinal"),
    aspect_deg = if (is.finite(aspect_deg)) round(aspect_deg) else NULL,
    elev_m = if (is.finite(elev)) round(elev) else NULL,
    lat = if (is.finite(lat)) lat else NULL, lon = if (is.finite(lon)) lon else NULL,
    thickness_m = val("thickness_latest_m"), thickness_time = val("thickness_latest_time_local"),
    sun_hours_today = val("sun_hours_today_h"), sun_range = val("sun_today_range_txt"),
    station_id = val("station_id"), station_name = val("station_name"),
    station_credit = station_credit(val("source"), val("station_id")), source = val("source"), dist_km = val("dist_km"), elev_diff_m = val("elev_diff_m"),
    topo_url = val("topo_url"), first_ascent = val("first_ascent"), height = val("icefall_height_m"),
    approach = val("approach"), descent = val("descent"), description = val("description"),
    plot = plot_rel
  )
  wi <- wall_info(as.integer(uid))
  if (length(wi) > 0) page_data$wall <- wi
  mrg <- merged_df[!is.na(merged_df$new_uid) & merged_df$new_uid == as.integer(uid), , drop = FALSE]
  if (nrow(mrg) > 0) {
    page_data$merged_uids <- as.list(mrg$old_uid)
    page_data$merged_routes <- lapply(seq_len(nrow(mrg)), function(j) {
      x <- list(uid = mrg$old_uid[j], name = mrg$old_name[j],
                difficulty = mrg$old_difficulty[j], topo_url = mrg$old_topo_url[j])
      x[!vapply(x, function(v) length(v) == 0 || is.na(v) || !nzchar(as.character(v)), logical(1))]
    })
  }
  page_data <- page_data[!vapply(page_data, is.null, logical(1))]
  page_json <- jsonlite::toJSON(page_data, auto_unbox = TRUE, digits = NA, na = "null")
  safe_js <- function(x) gsub("</", "<\\/", x, fixed = TRUE)

  detail_html <- c(
    "<!doctype html>",
    "<html lang='en'>",
    "<head>",
    "  <meta charset='utf-8'/>",
    "  <meta name='viewport' content='width=device-width, initial-scale=1'/>",
    "  <link rel='icon' href='../assets/favicon.svg' type='image/svg+xml'/>",
    "  <link rel='icon' href='../assets/favicon.ico' sizes='any'/>",
    "  <link rel='apple-touch-icon' href='../assets/apple-touch-icon.png'/>",
    "  <meta name='theme-color' content='#07182a'/>",
    paste0("  <title>", nm, " (UID ", uid_pad, ") - IcePulse</title>"),
    paste0("  <meta name='description' content='Estimated ice thickness, sun and conditions for ", nm, " - IcePulse'/>"),
    "  <link rel='stylesheet' href='../assets/vendor/leaflet-1.9.4/leaflet.css'/>",
    "  <link rel='stylesheet' href='../assets/explore.css'/>",
    "  <link rel='stylesheet' href='../assets/detail.css'/>",
    "</head>",
    "<body>",
    "  <header class='nav'><div class='wrap'>",
    "    <a class='brand' href='../index.html' aria-label='IcePulse home'><svg viewBox='0 0 32 32' aria-hidden='true'><path d='M4 22 L10 22 L13 12 L17 27 L20 17 L22 22 L28 22' fill='none' stroke='#8fd3f5' stroke-width='2.6' stroke-linecap='round' stroke-linejoin='round'/></svg>IcePulse</a>",
    "    <nav class='nav-links'><a class='keep' href='../map.html'>Map</a><a class='keep' href='../list.html'>List</a><a href='../index.html#season'>This winter</a><a class='cta' href='../add_icefall.html' aria-label='Add an icefall'>+ Add<span class='long'> icefall</span></a></nav>",
    "  </div></header>",
    paste0("  <main class='dp' id='app'><h1>", nm, "</h1><noscript>This page needs JavaScript. <a href='../list.html'>All icefalls</a></noscript></main>"),
    paste0("  <script>window.ICEFALL = ", safe_js(page_json), ";\n  window.SUN_SERIES = ", safe_js(sun_series_json), ";</script>"),
    "  <footer class='legal-foot'><a href='../imprint.html'>Imprint</a> · <a href='../privacy.html'>Privacy</a></footer>",
    "  <script src='../assets/vendor/leaflet-1.9.4/leaflet.js'></script>",
    "  <script src='../assets/explore.js'></script>",
    "  <script src='../assets/detail.js'></script>",
    "</body>",
    "</html>"
  )
  
  writeLines(enc2utf8(detail_html), out_file, useBytes = TRUE)
}

# Redirect pages for merged UIDs, so old links and bookmarks keep working
kept_uids <- unique(as.integer(out$uid))
for (j in seq_len(nrow(merged_df))) {
  o <- merged_df$old_uid[j]; n <- merged_df$new_uid[j]
  if (is.na(o) || is.na(n) || !(n %in% kept_uids) || o %in% kept_uids) next
  target <- sprintf("uid_%03d.html", n)
  writeLines(c(
    "<!doctype html>", "<html lang='en'><head><meta charset='utf-8'/>",
    paste0("<meta http-equiv='refresh' content='0; url=", target, "'/>"),
    paste0("<link rel='canonical' href='", target, "'/><title>Moved - IcePulse</title></head>"),
    paste0("<body><p>This icefall was merged. <a href='", target, "'>Continue</a></p></body></html>")
  ), file.path(DETAIL_DIR, sprintf("uid_%03d.html", o)), useBytes = TRUE)
}

message("✅ Wrote detail pages: ", DETAIL_DIR, " (", length(unique(out$uid)), " UIDs)")



message("Done. Outputs:")
message(" - ", normalizePath(OUT_JSON, winslash = "/", mustWork = FALSE))
message(" - ", normalizePath(OUT_HTML, winslash = "/", mustWork = FALSE))
