"""Schritt 0c: INCA-Stundenfelder (1 km) rund um das Einzugsgebiet holen.

Data source: GeoSphere Austria - https://data.hub.geosphere.at (inca-v1-1h-1km; T2M, GL, RR)

Aufruf (nach 01_einzugsgebiet.py, braucht Internet): python 00c_inca_holen.py --uid 182 [--start 2025-10-01] [--rand 1500]
Ausgabe: data/uid_<UID>/inca_1h.nc (Rohdaten, alle Pixel über dem Einzugsgebiet plus Rand, Zeit in UTC)
"""
import argparse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer

HERE = Path(__file__).resolve().parent
URL = "https://dataset.api.hub.geosphere.at/v1/grid/historical/inca-v1-1h-1km"

ap = argparse.ArgumentParser()
ap.add_argument("--uid", type=int, required=True)
ap.add_argument("--start", default="2025-10-01")
ap.add_argument("--rand", type=float, default=1500.0, help="Rand um das Einzugsgebiet in m")
a = ap.parse_args()

with rasterio.open(HERE / "out" / f"uid_{a.uid}" / "catchment_mask.tif") as s:
    r, c = np.nonzero(s.read(1) == 1)
    x, y = rasterio.transform.xy(s.transform, r, c)
    x, y = np.array(x), np.array(y)
    lon, lat = Transformer.from_crs(s.crs, 4326, always_xy=True).transform(
        [x.min() - a.rand, x.max() + a.rand], [y.min() - a.rand, y.max() + a.rand])
end = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:00")
url = (f"{URL}?parameters=T2M,GL,RR&start={a.start}T00:00&end={end}"
       f"&bbox={min(lat):.4f},{min(lon):.4f},{max(lat):.4f},{max(lon):.4f}&output_format=netcdf")
with urllib.request.urlopen(url, timeout=600) as q:
    b = q.read()
OUTD = HERE / "data" / f"uid_{a.uid}"
OUTD.mkdir(parents=True, exist_ok=True)
(OUTD / "inca_1h.nc").write_bytes(b)
print(f"INCA: {len(b)/1e3:.0f} kB bis {end} UTC")
