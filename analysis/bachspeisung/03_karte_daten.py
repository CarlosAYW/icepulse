"""Daten für die Karte (karte/index.html) zusammenstellen."""
import json
import shutil
from pathlib import Path

import pandas as pd

HIER = Path(__file__).resolve().parent
K = HIER / "karte"
x = pd.read_csv(HIER / "bachspeisung.csv", sep=";")
pts = [[int(r.uid), r["name"], round(r.latitude, 5), round(r.longitude, 5), r.klasse,
        None if pd.isna(r.abstand_gewaesser_m) else round(float(r.abstand_gewaesser_m)),
        None if pd.isna(r.gewaesser) else r.gewaesser,
        None if pd.isna(r.gewaesser_kategorie) else r.gewaesser_kategorie.replace(" Gewässer", ""),
        None if pd.isna(r.elevation_m) else int(r.elevation_m),
        None if pd.isna(r.notiz) else r.notiz] for _, r in x.iterrows()]
(K / "punkte.json").write_text(json.dumps(pts, ensure_ascii=False, separators=(",", ":")))
shutil.copy(HIER / "gewaesser_nahbereich.geojson", K / "gewaesser.json")
shutil.copy(HIER / "daten/orientierung_wgs84.json", K / "orientierung.json")
print("Kartendaten geschrieben:", len(pts), "Punkte")
