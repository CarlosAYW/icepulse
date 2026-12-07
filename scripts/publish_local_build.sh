#!/usr/bin/env bash
# Publish a site built on this machine.
#
#   bash scripts/publish_local_build.sh          # build everything, then publish
#   bash scripts/publish_local_build.sh --no-build
#
# Builds like build_site.yml, but on all local cores. Then packs site/ and the weather,
# model and INCA caches, uploads them to the release "local-build" and starts
# .github/workflows/publish_local_build.yml, which deploys the site and stores the caches
# for the daily run. Push the code first: the workflow uses the pushed scripts for the
# cache keys.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -d "/c/Program Files/R/R-4.5.3/bin" ]; then export PATH="/c/Program Files/R/R-4.5.3/bin:$PATH"; fi
TAG="${TAG:-local-build}"

if [ "${1:-}" != "--no-build" ]; then
  Rscript scripts/00_roll_sun_tables.R
  Rscript scripts/00_build_plots_all.R
  Rscript scripts/02_build_list_page.R
  Rscript scripts/03_build_season_compare.R || echo "Season comparison failed; the homepage hides it."
  Rscript scripts/04_pick_read_example.R || echo "Example chart pick failed; the homepage uses a fallback."
  mkdir -p site/assets
  cp assets/index.html site/index.html
  cp assets/add_icefall.html site/add_icefall.html
  find assets -mindepth 1 -maxdepth 1 ! -name index.html ! -name add_icefall.html -exec cp -R {} site/assets/ \;
  Rscript scripts/01_build_map.R
fi

test -s site/map.html
test -s site/list.html
total=$(tail -n +2 data/AWS/icefalls_nearest_station.csv | cut -d, -f1 | sort -u | wc -l)
failed=0
[ -f site/plots_failed_uids.txt ] && failed=$(wc -l < site/plots_failed_uids.txt)
echo "Routes: $total, failed: $failed"
if [ $((failed * 10)) -gt "$total" ]; then
  echo "More than 10 % of the routes failed; not published." >&2
  exit 1
fi

out="$(mktemp -d)"
tar -czf "$out/site.tar.gz" site
tar -czf "$out/caches.tar.gz" data/_cache_weather data/_cache_model $(ls data/inca_nordtirol/*.nc 2>/dev/null)
ls -lh "$out"

if ! gh release view "$TAG" >/dev/null 2>&1; then
  gh release create "$TAG" --prerelease --title "Local build" --notes "Site and caches built locally, published by publish_local_build.yml."
fi
gh release upload "$TAG" "$out/site.tar.gz" "$out/caches.tar.gz" --clobber
gh workflow run publish_local_build.yml -f release_tag="$TAG"
echo "Started publish_local_build.yml"
