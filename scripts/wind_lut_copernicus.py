#!/usr/bin/env python3
"""Wind-Abschattung (wind_vuln_0_9 je 5°) für Eisfälle ohne Eintrag in der Wind-LUT.

Gleiche Rechnung wie compute_wind_lut() in add_new_icefalls.R: Für jede Richtung
der größte Erhebungswinkel des Geländes in 50 bis 3000 m Entfernung; 0° = voll
ausgesetzt (9), ab 20° = geschützt (0). Grundlage ist das Copernicus-DEM (30 m),
weil das Tiroler DGM außerhalb Tirols fehlt. Copernicus ist ein Oberflächenmodell,
Wald zählt also als Schutz mit.

Aufruf:
  python3 scripts/wind_lut_copernicus.py --dem-dir <Ordner> [--uids 1,2,3] [--write]
Ohne --uids: alle Eisfälle mit Koordinaten (Metadaten) ohne Wind-LUT, für die das DEM reicht.
"""
import argparse
import csv
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from assign_stations_at import Dem, ROOT, num  # noqa: E402

PATH_WIND = os.path.join(ROOT, "data/Wind/wind_vulnerability_5deg.csv")
PATH_META = os.path.join(ROOT, "data/Koordinaten_Wasserfaelle/eisklettern_links_entries_diff.csv")


def vuln(shelter_deg, cap=20.0):
    s = max(0.0, shelter_deg)
    v = 9 * (1 - min(s, cap) / cap)
    # R round() rundet .5 auf gerade Zahl, Python round() ebenso
    return int(round(max(0.0, min(9.0, v))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dem-dir", required=True)
    ap.add_argument("--uids", default="")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    dem = Dem(args.dem_dir)

    with open(PATH_WIND, encoding="utf-8") as f:
        wind_rows = list(csv.DictReader(f))
    have = {r["uid"] for r in wind_rows}
    with open(PATH_META, encoding="utf-8") as f:
        assign = {}
        for r in csv.DictReader(f, delimiter=";"):
            if num(r["latitude"]) is not None and num(r["longitude"]) is not None:
                assign[str(int(r["uid"]))] = {"ice_lat": r["latitude"], "ice_lon": r["longitude"]}

    uids = [u.strip() for u in args.uids.split(",") if u.strip()] or [u for u in assign if u not in have]
    dirs = list(range(0, 360, 5))
    dists = list(range(50, 3001, 50))
    new = []
    for uid in uids:
        r = assign.get(uid)
        if r is None:
            print("UID", uid, "ohne Koordinaten")
            continue
        lat, lon = num(r["ice_lat"]), num(r["ice_lon"])
        z0 = dem.z(lat, lon)
        if z0 is None:
            print("UID", uid, "kein DEM, übersprungen")
            continue
        kx = 111320.0 * math.cos(math.radians(lat))
        vals = []
        for d in dirs:
            a = math.radians(d)
            best = 0.0
            for s in dists:
                z = dem.z(lat + s * math.cos(a) / 111320.0, lon + s * math.sin(a) / kx)
                if z is not None:
                    best = max(best, math.degrees(math.atan2(z - z0, s)))
            vals.append(vuln(best))
            new.append({"uid": uid, "dir_deg": d, "wind_vuln_0_9": vals[-1]})
        print("UID %s: mittlere Ausgesetztheit %.2f" % (uid, sum(vals) / len(vals)))

    if args.write and new:
        keep = [r for r in wind_rows if r["uid"] not in set(uids)]
        out = keep + [{k: str(v) for k, v in r.items()} for r in new]
        out.sort(key=lambda r: (int(r["uid"]), int(float(r["dir_deg"]))))
        with open(PATH_WIND, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(wind_rows[0].keys()), extrasaction="ignore", lineterminator="\n")
            w.writeheader()
            w.writerows(out)
        print("geschrieben:", PATH_WIND, len(new), "Zeilen neu")


if __name__ == "__main__":
    main()
