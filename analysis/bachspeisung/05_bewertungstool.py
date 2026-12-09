"""Bewertungs-Tool: Carlos entscheidet je Eisfall (Stichprobe), ob bachgespeist.

Erzeugt tool/bach_bewerten.html (eine Datei, lokal im Browser öffnen, Internet für
Kartenkacheln und Fotos nötig). Ergebnis speichert das Tool als bach_bewertung.json.
"""
import json
from pathlib import Path

import pandas as pd

HIER = Path(__file__).resolve().parent
ROOT = HIER.parents[1]
x = pd.read_csv(HIER / "bachspeisung.csv", sep=";")
rc = pd.read_csv(ROOT / "data/Koordinaten_Wasserfaelle/route_coordinates.csv", sep=";").set_index("uid")
x = x.join(rc[["topo_url", "source", "aspect_deg", "difficulty"]], on="uid")
st = pd.read_csv(HIER / "daten/stichprobe2.csv")  # Runde 2 (Runde 1: stichprobe.csv)
topo = json.loads((HIER / "daten/topo_bilder_stichprobe.json").read_text())


def v(a):
    return None if pd.isna(a) else (float(a) if isinstance(a, float) else a)


pts = {}
for _, r in x.iterrows():
    pts[int(r.uid)] = dict(
        name=r["name"], lat=round(r.latitude, 6), lon=round(r.longitude, 6), klasse=r.klasse,
        bach=v(r.bach), quelle=v(r.bach_quelle), d_bach=v(r.abstand_bach_m),
        d_ggn=v(r.abstand_ggn_m), ggn=v(r.ggn_gewaesser), ggn_kat=v(r.ggn_kategorie),
        d_osm=v(r.abstand_osm_bach_m), hoehe=v(r.elevation_m), exposition=v(r.aspect_deg),
        schwierigkeit=v(r.difficulty), topo=v(r.topo_url), quelle_topo=v(r.source),
        a0=v(r.get("dgm_a0_km2")), gefaelle=v(r.get("dgm_gefaelle15_grad")), neigung=v(r.get("dgm_neigung30_grad")),
    )
daten = dict(
    punkte=pts,
    stichprobe=[[int(u), g] for u, g in zip(st.uid, st.gruppe)],
    topo={int(k): {"imgs": v_.get("imgs", []), "caps": v_.get("caps", [])} for k, v_ in topo.items()},
    gewaesser=json.loads((HIER / "gewaesser_nahbereich.geojson").read_text()),
)
html = (HIER / "tool/vorlage.html").read_text().replace("/*DATA*/null", json.dumps(daten, ensure_ascii=False, separators=(",", ":")))
(HIER / "tool/bach_bewerten.html").write_text(html)
print("geschrieben", round(len(html) / 1e6, 2), "MB,", len(daten["stichprobe"]), "Eisfälle in der Stichprobe")
