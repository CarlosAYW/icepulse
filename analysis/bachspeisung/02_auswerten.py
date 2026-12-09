"""Ist ein Eisfall von einem Bach gespeist? Auswertung der GGN-Verschneidung.

Zwei Gewässernetze: amtliches GGN v19 (BMLUK) und OpenStreetMap (Geofabrik-Auszug
Österreich, waterway=stream/drain/ditch; OSM enthält viele kleine, namenlose Gerinne).
Als "Bach" zählt ein GGN-Gewässer der Klasse < 10 km² oder 10 km², oder ein OSM-stream/drain/ditch.

Regel (Koordinaten aus Topos liegen meist am Wandfuß, Genauigkeit einige 10 m):
  sicher          Bach <= 25 m entfernt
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
osm = json.loads((D / "osm_nahbereich_roh.json").read_text())
osm_best = {b[0]: b for b in osm["best"]}  # uid, d_alle, rec, d_bach, rec_bach
ausserhalb = {int(u) for u in (D / "uids_ausserhalb_at.txt").read_text().strip().split(",")}
korr = pd.read_csv(D / "manuelle_korrekturen.csv").set_index("uid")
rc = pd.read_csv(ROOT / "data/Koordinaten_Wasserfaelle/route_coordinates.csv", sep=";").set_index("uid")
namen = pd.read_csv(ROOT / "data/Koordinaten_Wasserfaelle/display_names.csv", sep=None, engine="python")

rows = []
for uid, dist, rec, _ax, _ in roh["best"]:
    r = rc.loc[uid]
    g = roh["recs"].get(str(rec), {})
    kat = g.get("GEW_KAT")
    ob = osm_best.get(uid)
    o_d, o_rec, o_ds, o_recs = (ob[1], ob[2], ob[3], ob[4]) if ob else (1e9, -1, 1e9, -1)
    o_s = osm["recs"].get(str(o_recs), {})
    # nächster Bach aus beiden Netzen
    d_ggn_bach = dist if kat in KLEIN else 1e9
    if o_ds < d_ggn_bach:
        d_bach, bach, quelle = o_ds, (o_s.get("name") or "namenloser Bach"), "OSM"
    else:
        d_bach, bach, quelle = d_ggn_bach, g.get("NAME"), "GGN"
    d_alle = min(dist, o_d)
    if uid in ausserhalb:
        k = "ausserhalb_at"
    elif d_bach <= WAHRSCH_M:
        k = "sicher" if d_bach <= SICHER_M else "wahrscheinlich"
    elif d_alle <= WAHRSCH_M:
        k = "fluss_daneben"
    else:
        k = "nein"
    notiz = ""
    if uid in korr.index:
        k, notiz = korr.loc[uid, "klasse"], korr.loc[uid, "notiz"]
    aus = uid in ausserhalb
    rows.append(dict(
        uid=uid, name=r["name"], latitude=r.latitude, longitude=r.longitude,
        elevation_m=round(r.elevation_dgm5m, 0) if pd.notna(r.elevation_dgm5m) else None,
        klasse=k, bachgespeist=k in ("sicher", "wahrscheinlich"),
        abstand_bach_m=None if aus or d_bach >= 1e9 else round(d_bach, 1),
        bach=None if aus or d_bach >= 1e9 else bach,
        bach_quelle=None if aus or d_bach >= 1e9 else quelle,
        abstand_ggn_m=None if aus else dist,
        ggn_gewaesser=None if aus else g.get("NAME"),
        ggn_kategorie=None if aus else kat,
        abstand_osm_bach_m=None if o_ds >= 1e9 else o_ds,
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
    feats.append({"type": "Feature", "properties": {"name": g.get("NAME"), "kat": g.get("GEW_KAT"), "klein": g.get("GEW_KAT") in KLEIN, "quelle": "GGN"},
                  "geometry": {"type": "MultiLineString", "coordinates": coords}})
for rec, parts in osm["kept"].items():
    o = osm["recs"].get(rec, {})
    feats.append({"type": "Feature", "properties": {"name": o.get("name"), "kat": "OSM " + (o.get("fclass") or ""), "klein": o.get("fclass") in ("stream", "drain", "ditch"), "quelle": "OSM"},
                  "geometry": {"type": "MultiLineString", "coordinates": parts}})
(HIER / "gewaesser_nahbereich.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False, separators=(",", ":")))

at = x[x.klasse != "ausserhalb_at"]
print(f"Eisfälle gesamt: {len(x)}, davon in Österreich: {len(at)}")
print(at.klasse.value_counts().to_string())
print(f"bachgespeist (sicher + wahrscheinlich): {at.bachgespeist.sum()} von {len(at)}")
print("Quelle des nächsten Bachs bei bachgespeisten:", at[at.bachgespeist].bach_quelle.value_counts().to_dict())
