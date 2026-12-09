"""Eisfall-Koordinaten (WGS84) nach MGI/Austria Lambert (EPSG:31287) für das Browser-Skript."""
import json
from pathlib import Path

import pandas as pd
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[2]
HIER = Path(__file__).resolve().parent

d = pd.read_csv(ROOT / "data/Koordinaten_Wasserfaelle/route_coordinates.csv", sep=";")
d = d[d.merged_into.isna() & d.latitude.notna()]
t = Transformer.from_crs(4326, 31287, always_xy=True)
pts = [[int(r.uid), *[round(v, 1) for v in t.transform(r.longitude, r.latitude)]] for r in d.itertuples()]
(HIER / "daten").mkdir(exist_ok=True)
(HIER / "daten/punkte_31287.json").write_text(json.dumps(pts, separators=(",", ":")))
print(len(pts), "Punkte geschrieben")
