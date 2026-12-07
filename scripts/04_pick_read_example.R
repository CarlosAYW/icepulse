# Pick the example chart for "How to read a chart" on the homepage: a route below
# 2500 m whose modeled ice has grown and melted the most this season, so both
# rising and falling parts are visible. Writes site/read_example.json.
# Runs after 00_build_plots_all.R (needs data/_cache_model) and 02_build_list_page.R.

suppressPackageStartupMessages(library(jsonlite))

tb <- fromJSON("site/icefalls_table.json")
if (!is.data.frame(tb)) tb <- tb$rows
tb$elev_m <- suppressWarnings(as.numeric(tb$elev_m))
tb$uid <- as.integer(tb$uid)

season_tag <- sprintf("%d1001", as.integer(format(Sys.Date(), "%Y")) - (as.integer(format(Sys.Date(), "%m")) < 10))
files <- list.files("data/_cache_model", pattern = paste0("_", season_tag, "\\.rds$"), full.names = TRUE)
if (length(files) == 0) stop("No model states for this season in data/_cache_model")

score <- do.call(rbind, lapply(files, function(f) {
  s <- tryCatch(readRDS(f), error = function(e) NULL)
  if (is.null(s) || is.null(s$surface_mm)) return(NULL)
  uid <- as.integer(sub("^state_uid([0-9]+)_.*$", "\\1", basename(f)))
  th <- (s$surface_mm + s$core_mm + s$core_reserve_mm) / 1000
  day <- format(as.POSIXct(s$time, origin = "1970-01-01", tz = "UTC"), "%Y-%m-%d")
  dm <- tapply(th, day, mean)
  dd <- diff(dm)
  data.frame(uid = uid, melt_m = sum(-dd[dd < 0]), last_m = unname(tail(dm, 1)))
}))

cand <- merge(score, tb[, c("uid", "elev_m", "plot_url")], by = "uid")
cand <- cand[is.finite(cand$elev_m) & cand$elev_m < 2500 & cand$last_m > 0.15 & nzchar(cand$plot_url), ]
if (nrow(cand) == 0) stop("No route below 2500 m with more than 15 cm of ice")
best <- cand[order(-cand$melt_m), ][1, ]

write_json(list(uid = best$uid, melt_m = round(best$melt_m, 3)), "site/read_example.json", auto_unbox = TRUE)
message("Read example: UID ", best$uid, " (melt ", round(best$melt_m, 2), " m this season)")
