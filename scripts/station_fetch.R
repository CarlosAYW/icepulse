# =====================================================================
# Station weather TL/RF (10-min) for all station sources.
# Shared by diagram_uid.R and 00_build_inversion_cache.R.
# Sources: GeoSphere (klima-v2-10min), LWD (Tirol, wiski OGD), LWD_AT (lawinen.at SMET)
# Needs: httr2, jsonlite, dplyr, lubridate, tidyr, readr; TZ_LOCAL.
# =====================================================================
if (!exists("TZ_LOCAL")) TZ_LOCAL <- "Europe/Vienna"
if (!exists("to_num")) {
  to_num <- function(x) {
    if (is.numeric(x)) return(x)
    x <- as.character(x)
    x <- gsub(",", ".", x, fixed = TRUE)
    suppressWarnings(as.numeric(x))
  }
}

# Station weather TL/RF (GeoSphere JSON OR LWD CSV)
# ----------------------------
get_geosphere_station_tlrf <- function(start_date, end_date, station_id) {
  base_url <- "https://dataset.api.hub.geosphere.at/v1/station/historical/klima-v2-10min"
  
  # historical station endpoints expect datetime-like strings (safe choice)
  start_q <- sprintf("%sT00:00", as.character(as.Date(start_date)))
  end_q   <- sprintf("%sT23:50", as.character(as.Date(end_date)))  # 10-min grid
  
  # try both parameter casings (some datasets use lower-case, some upper-case)
  param_tries <- c("tl,rf", "TL,RF")
  
  last_msg <- NULL
  
  for (p in param_tries) {
    resp <- request(base_url) |>
      req_url_query(
        station_ids = as.character(station_id),
        parameters  = p,
        start       = start_q,
        end         = end_q
        # IMPORTANT: do NOT send output_format="json"
      ) |>
      req_user_agent("icefall-model/1.0 (R httr2)") |>
      req_retry(max_tries = 3) |>
      req_error(is_error = function(r) FALSE) |>
      req_perform()
    
    st <- resp_status(resp)
    if (st < 400) {
      dat <- jsonlite::fromJSON(resp_body_string(resp), simplifyVector = FALSE)
      
      ts_raw <- dat[["timestamps"]]
      time_utc <- suppressWarnings(lubridate::ymd_hms(ts_raw, tz = "UTC"))
      if (all(is.na(time_utc))) {
        ts_fix <- ts_raw
        has_colon_tz <- grepl("([+-][0-9]{2}):([0-9]{2})$", ts_fix)
        ts_fix[has_colon_tz] <- paste0(
          substr(ts_fix[has_colon_tz], 1, nchar(ts_fix[has_colon_tz]) - 3),
          substr(ts_fix[has_colon_tz], nchar(ts_fix[has_colon_tz]) - 1, nchar(ts_fix[has_colon_tz]))
        )
        time_utc <- as.POSIXct(strptime(ts_fix, "%Y-%m-%dT%H:%M%z", tz = "UTC"))
      }
      
      feat   <- dat[["features"]][[1]]
      params <- feat[["properties"]][["parameters"]]
      
      pull_anycase <- function(name) {
        # try exact, lower, upper
        cand <- c(name, tolower(name), toupper(name))
        for (nm in cand) {
          p0 <- params[[nm]]
          if (!is.null(p0) && !is.null(p0[["data"]])) {
            lst <- p0[["data"]]
            out <- rep(NA_real_, length(time_utc))
            m <- min(length(lst), length(time_utc))
            out[seq_len(m)] <- vapply(lst[seq_len(m)], function(x) if (is.null(x)) NA_real_ else as.numeric(x), numeric(1))
            return(out)
          }
        }
        rep(NA_real_, length(time_utc))
      }
      
      return(tibble::tibble(
        timestamp = with_tz(time_utc, TZ_LOCAL),
        TL = pull_anycase("tl"),
        RF = pull_anycase("rf")
      ))
    }
    
    # try next casing
    last_msg <- tryCatch(resp_body_string(resp), error = function(e) "")
  }
  
  stop(
    "GeoSphere klima-v2-10min Station-Request failed (tried tl/rf + TL/RF). ",
    "HTTP ", resp_status(resp), ". Response: ", last_msg
  )
}


season_label <- function(date) {
  y <- year(date); m <- month(date)
  ifelse(m >= 10, sprintf("%d_%d", y, y + 1), sprintf("%d_%d", y - 1, y))
}

parse_dt_any <- function(x, tz = TZ_LOCAL) {
  x <- as.character(x)
  x[x %in% c("", "NA", "NaN", "NULL")] <- NA_character_
  out <- suppressWarnings(lubridate::dmy_hms(x, tz = tz))
  if (all(is.na(out))) out <- suppressWarnings(lubridate::dmy_hm(x, tz = tz))
  if (all(is.na(out))) out <- suppressWarnings(lubridate::ymd_hms(x, tz = tz))
  if (all(is.na(out))) out <- suppressWarnings(lubridate::ymd_hm(x, tz = tz))
  out
}

read_lwd_param <- function(station_code, param, season) {
  url <- sprintf("https://wiski.tirol.gv.at/lawine/produkte/ogd/%s/%s_%s_%s.csv",
                 station_code, station_code, param, season)
  
  resp <- tryCatch(request(url) |> req_user_agent("icefall-model/1.0 (R httr2)") |> req_perform(), error = function(e) NULL)
  if (is.null(resp) || resp_status(resp) != 200) return(NULL)
  
  raw <- tryCatch(resp_body_raw(resp), error = function(e) NULL)
  if (is.null(raw) || length(raw) == 0) return(NULL)
  
  txt0 <- tryCatch(rawToChar(raw), error = function(e) NA_character_)
  if (is.na(txt0)) return(NULL)
  txt <- iconv(txt0, from = "", to = "UTF-8", sub = "byte")
  
  tmp <- tryCatch(
    readr::read_delim(file = I(txt), delim = ";", show_col_types = FALSE, progress = FALSE),
    error = function(e) NULL
  )
  if (is.null(tmp) || nrow(tmp) == 0) return(NULL)
  
  nms <- names(tmp)
  nms_low <- tolower(iconv(nms, from = "", to = "ASCII//TRANSLIT", sub = ""))
  dt_i <- which(grepl("datetime|date_time|zeitstempel|timestamp|datumzeit|datum_zeit", nms_low))
  dt_col <- if (length(dt_i)) nms[dt_i[1]] else NA_character_
  
  if (!is.na(dt_col)) {
    t <- parse_dt_any(tmp[[dt_col]], tz = TZ_LOCAL)
    val_col <- setdiff(nms, dt_col)[1]
    return(tibble(timestamp = t, value = to_num(tmp[[val_col]])) %>% filter(!is.na(timestamp)))
  }
  
  # fallback: first two cols
  if (ncol(tmp) >= 2) {
    t <- parse_dt_any(tmp[[1]], tz = TZ_LOCAL)
    return(tibble(timestamp = t, value = to_num(tmp[[2]])) %>% filter(!is.na(timestamp)))
  }
  NULL
}

get_lwd_station_tlrf <- function(start_date, end_date, station_code) {
  seasons <- unique(season_label(seq(as.Date(start_date), as.Date(end_date), by = "day")))
  
  tl <- bind_rows(lapply(seasons, function(seas) read_lwd_param(station_code, "LT", seas))) %>%
    mutate(param = "TL")
  rf <- bind_rows(lapply(seasons, function(seas) read_lwd_param(station_code, "LF", seas))) %>%
    mutate(param = "RF")
  
  long <- bind_rows(tl, rf)
  if (nrow(long) == 0) stop("No LWD data for station ", station_code)
  
  wide <- long %>%
    select(timestamp, param, value) %>%
    pivot_wider(names_from = param, values_from = value) %>%
    arrange(timestamp) %>%
    filter(timestamp >= as.POSIXct(start_date, tz = TZ_LOCAL),
           timestamp <  as.POSIXct(end_date + 1, tz = TZ_LOCAL))
  
  for (cc in c("TL","RF")) if (!cc %in% names(wide)) wide[[cc]] <- NA_real_
  wide
}

# ----------------------------
# LWD stations of the other provinces (Vbg, Sbg, Stmk, OÖ, NÖ) via lawinen.at
# SMET files: "woche" = last 7 days, "jahr" = last 365 days (10-min, partly 5/15/30-min).
# TA in Kelvin, RH as fraction 0..1, nodata -999, timestamps UTC.
# ----------------------------
PATH_LWD_AT <- "data/AWS/stations_lwd_at.csv"

lwd_at_region <- function(station_id) {
  if (!file.exists(PATH_LWD_AT)) stop("Missing: ", PATH_LWD_AT)
  meta <- readr::read_csv(PATH_LWD_AT, show_col_types = FALSE, progress = FALSE,
                          col_types = readr::cols(.default = readr::col_character()))
  reg <- meta$smet_region[match(as.character(station_id), meta$station_id)]
  if (length(reg) == 0 || is.na(reg)) stop("LWD_AT station not in ", PATH_LWD_AT, ": ", station_id)
  reg
}

read_smet_tlrf <- function(url) {
  # PID in the name: parallel (forked) downloads must not share a temp file.
  tmp <- tempfile(pattern = paste0("smet", Sys.getpid(), "_"), fileext = ".smet.gz")
  on.exit(unlink(tmp), add = TRUE)
  resp <- request(url) |>
    req_user_agent("icefall-model/1.0 (R httr2)") |>
    req_retry(max_tries = 4) |>
    req_error(is_error = function(r) FALSE) |>
    req_perform(path = tmp)
  if (resp_status(resp) >= 400) stop("SMET download failed (HTTP ", resp_status(resp), "): ", url)

  lines <- readLines(gzfile(tmp), warn = FALSE, encoding = "UTF-8")
  hdr_val <- function(key) {
    l <- grep(paste0("^", key, "\\s*="), lines, value = TRUE)
    if (length(l) == 0) return(NA_character_)
    trimws(sub("^[^=]*=", "", l[1]))
  }
  fields <- strsplit(hdr_val("fields"), "\\s+")[[1]]
  nodata <- suppressWarnings(as.numeric(hdr_val("nodata")))
  if (!is.finite(nodata)) nodata <- -999
  i_data <- grep("^\\[DATA\\]", lines)
  if (length(i_data) == 0 || i_data[1] >= length(lines)) {
    return(tibble(timestamp = as.POSIXct(character(), tz = TZ_LOCAL), TL = numeric(), RF = numeric()))
  }
  body <- lines[(i_data[1] + 1):length(lines)]
  body <- body[nzchar(trimws(body))]
  parts <- strsplit(trimws(body), "\\s+")
  col <- function(name) {
    j <- match(name, fields)
    if (is.na(j)) return(rep(NA_real_, length(parts)))
    v <- suppressWarnings(as.numeric(vapply(parts, function(p) if (length(p) >= j) p[[j]] else NA_character_, character(1))))
    v[!is.finite(v) | v == nodata] <- NA_real_
    v
  }
  ts <- vapply(parts, `[[`, character(1), 1)
  ta_k <- col("TA")
  rh <- col("RH")
  tibble(
    timestamp = with_tz(lubridate::ymd_hms(ts, tz = "UTC", quiet = TRUE), TZ_LOCAL),
    TL = ta_k - 273.15,
    RF = rh * 100
  ) %>%
    filter(!is.na(timestamp)) %>%
    # implausible values (sensor errors) are dropped
    mutate(
      TL = ifelse(TL < -45 | TL > 40, NA_real_, TL),
      RF = ifelse(RF < 0 | RF > 105, NA_real_, pmin(RF, 100))
    )
}

get_lwd_at_station_tlrf <- function(start_date, end_date, station_id) {
  reg <- lwd_at_region(station_id)
  # The weekly file is small; the yearly file is needed for anything older than ~6 days.
  period <- if (as.Date(start_date) >= Sys.Date() - 6) "woche" else "jahr"
  url <- sprintf("https://lawinen.at/smet/%s/%s/%s.smet.gz", reg, period, station_id)
  read_smet_tlrf(url) %>%
    filter(timestamp >= as.POSIXct(start_date, tz = TZ_LOCAL),
           timestamp <  as.POSIXct(as.Date(end_date) + 1, tz = TZ_LOCAL)) %>%
    arrange(timestamp)
}

get_station_tlrf <- function(start_date, end_date, station_id, source) {
  if (identical(source, "GeoSphere")) return(get_geosphere_station_tlrf(start_date, end_date, station_id))
  if (identical(source, "LWD"))      return(get_lwd_station_tlrf(start_date, end_date, station_id))
  if (identical(source, "LWD_AT"))   return(get_lwd_at_station_tlrf(start_date, end_date, station_id))
  stop("Unknown source: ", source)
}
