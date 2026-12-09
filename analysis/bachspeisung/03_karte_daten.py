"""Daten für die Karte (karte/index.html) zusammenstellen."""
import json
import shutil
from pathlib import Path

import pandas as pd

HIER = Path(__file__).resolve().parent
K = HIER / "karte"
x = pd.read_csv(HIER / "bachspeisung.csv", sep=";")
def v(x):
    return None if pd.isna(x) else x


pts = [[int(r.uid), r["name"], round(r.latitude, 5), round(r.longitude, 5), r.klasse,
        None if pd.isna(r.abstand_bach_m) else round(float(r.abstand_bach_m)),
        v(r.bach), v(r.bach_quelle),
        None if pd.isna(r.elevation_m) else int(r.elevation_m), v(r.notiz),
        None if pd.isna(r.abstand_ggn_m) else round(float(r.abstand_ggn_m)), v(r.ggn_gewaesser),
        None if pd.isna(r.ggn_kategorie) else r.ggn_kategorie.replace(" Gewässer", ""),
        None if pd.isna(r.get("dgm_a0_km2")) else round(float(r.dgm_a0_km2), 4),
        None if pd.isna(r.get("dgm_gefaelle15_grad")) else round(float(r.dgm_gefaelle15_grad))] for _, r in x.iterrows()]
(K / "punkte.json").write_text(json.dumps(pts, ensure_ascii=False, separators=(",", ":")))
shutil.copy(HIER / "gewaesser_nahbereich.geojson", K / "gewaesser.json")
shutil.copy(HIER / "daten/orientierung_wgs84.json", K / "orientierung.json")
print("Kartendaten geschrieben:", len(pts), "Punkte")
