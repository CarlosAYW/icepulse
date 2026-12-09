# =====================================================================
# Season comparison for the homepage
# - past winters 2012/13-2025/26: daily median ice thickness over a fixed
#   set of reference routes (decadal runs of the thesis, FF2_Stationen),
#   stored in data/seasons/past_seasons_median.csv
# - current season: the same statistic from today's model runs
#   (data/ModelRuns/model_uid<uid>.csv) for the same reference routes
# Output: site/season_compare.json
# =====================================================================

suppressPackageStartupMessages({
  library(readr)
  library(dplyr)
  library(lubridate)
  library(jsonlite)
})

TZ_LOCAL  <- "Europe/Vienna"
PATH_PAST <- "data/seasons/past_seasons_median.csv"
PATH_REF  <- "data/seasons/reference_uids.csv"
DIR_MODELS <- "data/ModelRuns"
OUT_JSON  <- "site/season_compare.json"
MIN_ROUTE_SHARE <- 0.6   # a day of the current season needs this share of reference routes
SEASON_DAYS <- 243       # 1 Oct - 31 May (past winters too, see analysis/saison_mai)

season_start_oct <- function(d) {
  y <- year(d); m <- month(d)
  as.Date(sprintf("%d-10-01", ifelse(m >= 10, y, y - 1)))
}
winter_label <- function(y) sprintf("%d/%02d", y, (y + 1) %% 100)

ref  <- read_csv(PATH_REF, show_col_types = FALSE)
past <- read_csv(PATH_PAST, show_col_types = FALSE) %>%
  mutate(date = as.Date(date),
         day = as.integer(date - as.Date(sprintf("%d-10-01", winter)))) %>%
  filter(day >= 0, day < SEASON_DAYS)

today <- as.Date(with_tz(Sys.time(), TZ_LOCAL))
start <- season_start_oct(today)
cur_winter <- year(start)

# Daily median per route, then median over the reference routes (as in the thesis runs)
daily_route <- lapply(ref$uid, function(u) {
  f <- file.path(DIR_MODELS, sprintf("model_uid%s.csv", u))
  if (!file.exists(f) || file.info(f)$size <= 0) return(NULL)
  d <- tryCatch(
    read_csv(f, col_select = c("time", "thickness_m"), show_col_types = FALSE, progress = FALSE),
    error = function(e) NULL
  )
  if (is.null(d) || nrow(d) == 0) return(NULL)
  d %>%
    mutate(time = with_tz(as.POSIXct(time, tz = "UTC"), TZ_LOCAL),
           date = as.Date(time, tz = TZ_LOCAL)) %>%
    filter(is.finite(thickness_m), date >= start, date < today) %>%   # only complete days
    group_by(date) %>%
    summarise(thickness_m = median(thickness_m), .groups = "drop") %>%
    mutate(uid = u)
})
daily_route <- bind_rows(daily_route)

current <- if (nrow(daily_route) > 0) {
  daily_route %>%
    group_by(date) %>%
    summarise(thickness_m = median(thickness_m), n = n(), .groups = "drop") %>%
    filter(n >= MIN_ROUTE_SHARE * nrow(ref)) %>%
    mutate(day = as.integer(date - start)) %>%
    filter(day >= 0, day < SEASON_DAYS) %>%
    arrange(day)
} else {
  tibble(date = as.Date(character()), thickness_m = numeric(), n = integer(), day = integer())
}

# Past winters without the current one (the thesis runs include 2025/26)
past <- past %>% filter(winter != cur_winter)

r3 <- function(x) round(x, 3)
# Values indexed by day of season (0 = 1 Oct); days without data stay null
by_day <- function(day, value) {
  if (length(day) == 0) return(list())
  v <- rep(NA_real_, max(day) + 1)
  v[day + 1] <- r3(value)
  v
}
past_list <- lapply(split(past, past$winter), function(d) {
  d <- arrange(d, day)
  list(winter = winter_label(d$winter[1]),
       peak_m = r3(max(d$thickness_m)),
       values = by_day(d$day, d$thickness_m))
})
names(past_list) <- NULL

typical <- past %>%
  group_by(day) %>%
  summarise(median = median(thickness_m), .groups = "drop") %>%
  arrange(day)

out <- list(
  season_start = format(start, "%Y-%m-%d"),
  season_days = SEASON_DAYS,
  n_reference_routes = nrow(ref),
  current = list(
    winter = winter_label(cur_winter),
    last_date = if (nrow(current)) format(max(current$date), "%Y-%m-%d") else NULL,
    n_routes_last = if (nrow(current)) current$n[nrow(current)] else 0L,
    values = by_day(current$day, current$thickness_m)
  ),
  typical = by_day(typical$day, typical$median),
  past = past_list
)

dir.create(dirname(OUT_JSON), showWarnings = FALSE, recursive = TRUE)
write_json(out, OUT_JSON, auto_unbox = TRUE, digits = NA, null = "null")
message("Wrote ", OUT_JSON, ": ", length(past_list), " past winters, current season ",
        nrow(current), " days from ", length(unique(daily_route$uid)), " of ", nrow(ref), " reference routes")
