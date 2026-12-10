"""Schritt 0: Antriebsdaten für die Schmelzwasser-Rechnung von GeoSphere holen.

- Stundenwerte der zugeordneten Wetterstation (tl, cglo, rr) aus klima-v2-1h.
  Bewusst eine echte Station und kein INCA (Vorgabe für IcePulse).
- SNOWGRID-CL v2.1 (1 km, täglich): SWE und Schneehöhe am Pixel des Einzugsgebiets, 1991 bis heute.

Aufruf (nach 01_einzugsgebiet.py, braucht Internet):
  python 00_daten_holen.py --uid 840 [--start 2025-10-01] [--station 136]
Ausgabe: data/uid_<UID>/station_<ID>_1h.csv, data/uid_<UID>/snowgrid_pixel.csv
"""
import argparse
import csv
import io
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
API = "https://dataset.api.hub.geosphere.at/v1"

ap = argparse.ArgumentParser()
ap.add_argument("--uid", type=int, required=True)
ap.add_argument("--start", default="2025-10-01")
ap.add_argument("--station", help="GeoSphere-Stations-ID, Standard aus data/AWS/icefalls_nearest_station.csv")
a = ap.parse_args()

info = json.loads((HERE / "out" / f"uid_{a.uid}" / "catchment_info.json").read_text(encoding="utf-8"))
station = a.station
if station is None:
    with open(ROOT / "data/AWS/icefalls_nearest_station.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["uid"] == str(a.uid):
                station = r["station_id"]
                if r.get("source") != "GeoSphere":
                    raise SystemExit(f"Station {station} ist keine GeoSphere-Station; bitte --station angeben")
OUTD = HERE / "data" / f"uid_{a.uid}"
OUTD.mkdir(parents=True, exist_ok=True)
end = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:00")


def get(url):
    with urllib.request.urlopen(url, timeout=300) as r:
        return r.read().decode("utf-8")


t = get(f"{API}/station/historical/klima-v2-1h?parameters=tl,cglo,rr&station_ids={station}"
        f"&start={a.start}T00:00&end={end}&output_format=csv")
(OUTD / f"station_{station}_1h.csv").write_text(t.replace("\r", ""), encoding="utf-8", newline="\n")
print(f"Station {station}: {t.count(chr(10)) - 1} Stunden")

lat, lon = info["centroid_lat"], info["centroid_lon"]
t = get(f"{API}/timeseries/historical/snowgrid_cl-v2-1d-1km?parameters=swe_tot,snow_depth"
        f"&lat_lon={lat:.6f},{lon:.6f}&start=1991-09-01T00:00&end={end}&output_format=csv")
rows = list(csv.reader(io.StringIO(t)))
with open(OUTD / "snowgrid_pixel.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["date", "swe_mm", "snow_depth_m"])
    for r in rows[1:]:
        w.writerow([r[0][:10], r[1], r[2]])
print(f"SNOWGRID: {len(rows) - 1} Tage")
