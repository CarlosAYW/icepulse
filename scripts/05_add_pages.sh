#!/usr/bin/env bash
# Copy the static pages into site/ and write site/last_update.json.
# Map and list are static pages that read site/icefalls_table.json
# (written by 02_build_list_page.R), so no map is built in R any more.
set -euo pipefail
cd "$(dirname "$0")/.."

PAGES="index.html add_icefall.html map.html list.html imprint.html privacy.html"
mkdir -p site/assets
for p in $PAGES; do cp "assets/$p" "site/$p"; done
find assets -mindepth 1 -maxdepth 1 \
  ! -name index.html ! -name add_icefall.html ! -name map.html ! -name list.html ! -name imprint.html ! -name privacy.html \
  -exec cp -R {} site/assets/ \;

# Version the shared scripts/styles so browsers do not keep an old copy after a deploy
V="$(date +%s)"
shopt -s nullglob
sed -i -E "s#(assets/(explore|detail)\.(js|css))(['\"])#\1?v=${V}\4#g" site/*.html site/icefalls/*.html

# Leftovers of the old R/leaflet map with the INCA ice overlay
rm -rf site/map_files site/img

# One line: multi-line -e arguments break under Git Bash on Windows
Rscript -e 'writeLines(jsonlite::toJSON(list(last_update = format(Sys.time(), tz = "Europe/Vienna", "%d.%m.%Y %H:%M %Z"), last_update_iso = format(Sys.time(), tz = "UTC", "%Y-%m-%dT%H:%M:%SZ")), auto_unbox = TRUE), "site/last_update.json")'

echo "Pages copied: $PAGES"
