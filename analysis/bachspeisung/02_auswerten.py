"""Ist ein Eisfall von einem Bach gespeist? Auswertung der GGN-Verschneidung.

Regel (Koordinaten aus Topos liegen meist am Wandfuß, Genauigkeit einige 10 m):
  sicher          GGN-Bach (Einzugsgebiet-Klasse < 10 km² oder 10 km²) <= 25 m entfernt
  wahrscheinlich  derselbe Bachtyp 25–75 m entfernt
  fluss_daneben   größeres Gewässer (>= 100 km²) <= 75 m: Talfluss, speist keinen Eisfall
  nein            kein Gewässer des GGN innerhalb 75 m -> später Schmelzwasser-Rechnung
  ausserhalb_at   GGN deckt nur Österreich ab, nicht bewertet
Manuelle Korrekturen (daten/manuelle_korrekturen.csv) gehen vor.
Für "sicher" und "wahrscheinlich" wird unendlich Wasser angenommen.
"""
import json
from pathlib import Path

import pandas as pd
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[2]
HIER = Path(__file__).resolve().parent
D = HIER / "daten"

KLEIN = {"< 10 km² Gewässer", "10 km² Gewässer"}
SICHER_M, WAHRSCH_M = 25, 75

roh = json.loads((D / "ggn_v19_nahbereich_roh.json").read_text())
ausserhalb = {int(u) for u in (D / "uids_ausserhalb_at.txt").read_text().strip().split(",")}
korr = pd.read_csv(D / "manuelle_korrekturen.csv").set_index("uid")
rc = pd.read_csv(ROOT / "data/Koordinaten_Wasserfaelle/route_coordinates.csv", sep=";").set_index("uid")
namen = pd.read_csv(ROOT / "data/Koordinaten_Wasserfaelle/display_names.csv", sep=None, engine="python")

rows = []
for uid, dist, rec, _ax, _ in roh["best"]:
    r = rc.loc[uid]
    g = roh["recs"].get(str(rec), {})
    kat = g.get("GEW_KAT")
    if uid in ausserhalb:
        k = "ausserhalb_at"
    elif dist <= WAHRSCH_M and kat in KLEIN:
        k = "sicher" if dist <= SICHER_M else "wahrscheinlich"
    elif dist <= WAHRSCH_M:
        k = "fluss_daneben"
    else:
        k = "nein"
    notiz = ""
    if uid in korr.index:
        k, notiz = korr.loc[uid, "klasse"], korr.loc[uid, "notiz"]
    rows.append(dict(
        uid=uid, name=r["name"], latitude=r.latitude, longitude=r.longitude,
        elevation_m=round(r.elevation_dgm5m, 0) if pd.notna(r.elevation_dgm5m) else None,
        klasse=k, bachgespeist=k in ("sicher", "wahrscheinlich"),
        abstand_gewaesser_m=None if uid in ausserhalb else dist,
        gewaesser=None if uid in ausserhalb else g.get("NAME"),
        gewaesser_kategorie=None if uid in ausserhalb else kat,
        ggn_kurzrid=None if uid in ausserhalb else g.get("KURZRID"),
        notiz=notiz,
    ))
x = pd.DataFrame(rows).sort_values("uid")
x.to_csv(HIER / "bachspeisung.csv", index=False, sep=";")

# Linienstücke im Umkreis von 500 m als GeoJSON (WGS84) für die Karte
t = Transformer.from_crs(31287, 4326, always_xy=True)
feats = []
for rec, parts in roh["kept"].items():
    g = roh["recs"].get(rec, {})
    coords = [[[round(v, 6) for v in t.transform(px, py)] for px, py in p] for p in parts]
    feats.append({"type": "Feature", "properties": {"name": g.get("NAME"), "kat": g.get("GEW_KAT"), "klein": g.get("GEW_KAT") in KLEIN},
                  "geometry": {"type": "MultiLineString", "coordinates": coords}})
(HIER / "gewaesser_nahbereich.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False, separators=(",", ":")))

at = x[x.klasse != "ausserhalb_at"]
print(f"Eisfälle gesamt: {len(x)}, davon in Österreich: {len(at)}")
print(at.klasse.value_counts().to_string())
print(f"bachgespeist (sicher + wahrscheinlich): {at.bachgespeist.sum()} von {len(at)}")
