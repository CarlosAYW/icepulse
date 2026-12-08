#!/usr/bin/env python3
"""Ordnet Eisfällen in Österreich außerhalb Tirols die passende Wetterstation zu.

Gleiche Logik wie compute_station_assignments() in add_new_icefalls.R:
12 nächste Stationen innerhalb 20 km (sonst die nächste), Score aus Distanz,
Höhendifferenz, Topo-Position (Talboden/Hang/Kamm) und Geländebarriere.
Einziger Unterschied: Der Höhenunterschied zählt stärker (150 m = 1 km statt
400 m = 1 km), weil das Modell nur mit festem Temperaturgradienten korrigiert
und Gipfelstationen bei Inversion weit danebenliegen (--m-per-km).
Statt des Tiroler 5-m-DGM nimmt das Skript das Copernicus-DEM (30 m), weil es
ganz Österreich abdeckt.

Kandidaten sind nur Stationen mit Temperatur UND Feuchte (GeoSphere, LWD Tirol,
LWD_AT aus den lawinen.at-Netzen). Kein INCA-Ersatz.

Aufruf:
  python3 scripts/assign_stations_at.py --dem-dir <Ordner mit Copernicus-Kacheln> \
      [--write] [--out-candidates data/AWS/station_candidates_at.csv]

Ohne --write wird nur verglichen und nichts in icefalls_nearest_station.csv geändert.
Tiroler Eisfälle und Eisfälle im Ausland bleiben immer unverändert.
"""
import argparse
import csv
import json
import math
import os
import sys

import numpy as np
import rasterio
from rasterio.windows import Window

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH_STATIONS = os.path.join(ROOT, "data/AWS/stations_all.csv")
PATH_ASSIGN = os.path.join(ROOT, "data/AWS/icefalls_nearest_station.csv")
PATH_META = os.path.join(ROOT, "data/Koordinaten_Wasserfaelle/eisklettern_links_entries_diff.csv")
PATH_LAENDER = os.path.join(ROOT, "data/AWS/bundeslaender_at.geojson")

ASSIGN_COLS = [
    "uid", "icefall_name", "ice_lat", "ice_lon", "station_id", "station_name", "source",
    "station_lat", "station_lon", "dist_km", "icefall_elev_m", "elev_diff_m", "has_temp",
    "has_precip", "has_rh_or_td", "ice_topo_pos", "station_topo_pos", "topo_pos_diff",
    "path_barrier_m", "same_valley_dem", "thermal_score",
]


def num(x):
    try:
        v = float(str(x).replace(",", "."))
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def truthy(x):
    return str(x).strip().upper() in ("TRUE", "T", "1", "YES")


def hav_km(lat1, lon1, lat2, lon2):
    p = math.radians
    a = math.sin(p(lat2 - lat1) / 2) ** 2 + math.cos(p(lat1)) * math.cos(p(lat2)) * math.sin(p(lon2 - lon1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(a))


# ---------------------------------------------------------------------------
# DEM: 1x1-Grad-Kacheln Copernicus GLO-30, werden bei Bedarf geöffnet
# ---------------------------------------------------------------------------
class Dem:
    def __init__(self, folder):
        self.folder = folder
        self.tiles = {}

    def _tile(self, lat, lon):
        key = (math.floor(lat), math.floor(lon))
        if key not in self.tiles:
            name = "Copernicus_DSM_COG_10_N%02d_00_E%03d_00_DEM" % key
            path = os.path.join(self.folder, name + ".tif")
            if not os.path.exists(path):
                print("Hinweis: DEM-Kachel fehlt:", name, file=sys.stderr)
                self.tiles[key] = None
                return None
            ds = rasterio.open(path)
            self.tiles[key] = (ds, ds.read(1, masked=True).filled(np.nan).astype("float32"))
        return self.tiles[key]

    def z(self, lat, lon):
        tile = self._tile(lat, lon)
        if tile is None:
            return None
        ds, arr = tile
        r, c = ds.index(lon, lat)
        r = min(max(r, 0), arr.shape[0] - 1)
        c = min(max(c, 0), arr.shape[1] - 1)
        v = float(arr[r, c])
        return v if math.isfinite(v) else None

    def topo_position(self, lat, lon, radius_m=750.0):
        """Anteil der Zellen im Umkreis, die tiefer liegen (0 = Talboden, 1 = Kamm)."""
        z0 = self.z(lat, lon)
        if z0 is None:
            return None
        dlat = radius_m / 111320.0
        dlon = radius_m / (111320.0 * math.cos(math.radians(lat)))
        vals = []
        # 25-m-Raster wie im R-Code (aggregiertes DGM)
        step = 25.0
        n = int(radius_m // step)
        for i in range(-n, n + 1):
            for j in range(-n, n + 1):
                if (i * step) ** 2 + (j * step) ** 2 > radius_m ** 2:
                    continue
                v = self.z(lat + i * step / 111320.0, lon + j * step / (111320.0 * math.cos(math.radians(lat))))
                if v is not None:
                    vals.append(v)
        if len(vals) < 10:
            return None
        vals = np.asarray(vals)
        return float(np.mean(vals <= z0))

    def barrier(self, lat_a, lon_a, lat_b, lon_b, n=80):
        prof = [self.z(lat_a + (lat_b - lat_a) * k / (n - 1), lon_a + (lon_b - lon_a) * k / (n - 1)) for k in range(n)]
        prof = [v for v in prof if v is not None]
        za, zb = self.z(lat_a, lon_a), self.z(lat_b, lon_b)
        if len(prof) < 5 or za is None or zb is None:
            return None
        return max(0.0, max(prof) - max(za, zb))


# ---------------------------------------------------------------------------
# Bundesland per Punkt-in-Polygon (ohne shapely)
# ---------------------------------------------------------------------------
def load_laender(path):
    with open(path, encoding="utf-8") as f:
        gj = json.load(f)
    out = []
    for ft in gj["features"]:
        g = ft["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        out.append((ft["properties"]["name"], polys))
    return out


def in_ring(x, y, ring):
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-15) + xi:
            inside = not inside
        j = i
    return inside


def land_of(lon, lat, laender, tol_deg=0.003):
    for dx, dy in [(0, 0), (tol_deg, 0), (-tol_deg, 0), (0, tol_deg), (0, -tol_deg)]:
        for name, polys in laender:
            for poly in polys:
                if in_ring(lon + dx, lat + dy, poly[0]) and not any(in_ring(lon + dx, lat + dy, h) for h in poly[1:]):
                    return name
    return None


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dem-dir", required=True)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--out-candidates", default="")
    ap.add_argument("--m-per-km", type=float, default=150.0,
                    help="Höhenunterschied in m, der 1 km Distanz entspricht (Masterarbeit: 400)")
    args = ap.parse_args()

    dem = Dem(args.dem_dir)
    laender = load_laender(PATH_LAENDER)

    with open(PATH_STATIONS, encoding="utf-8") as f:
        stations = []
        for r in csv.DictReader(f):
            lat, lon = num(r["lat"]), num(r["lon"])
            if lat is None or lon is None:
                continue
            has_t = truthy(r.get("tl"))
            has_rh = truthy(r.get("rf")) or truthy(r.get("td_lwd"))
            if not (has_t and has_rh):
                continue
            stations.append(dict(
                station_id=r["station_id"], name=r["name"], source=r["source"], lat=lat, lon=lon,
                alt=num(r["altitude_m"]), has_precip=truthy(r.get("rr")),
            ))

    with open(PATH_ASSIGN, encoding="utf-8") as f:
        old_rows = list(csv.DictReader(f))
    old = {int(r["uid"]): r for r in old_rows}

    with open(PATH_META, encoding="utf-8") as f:
        meta = list(csv.DictReader(f, delimiter=";"))

    new_rows, cand_rows = {}, []
    for m in meta:
        lat, lon = num(m["latitude"]), num(m["longitude"])
        if lat is None or lon is None:
            continue
        land = land_of(lon, lat, laender)
        if land is None or land == "Tirol":
            continue
        uid = int(m["uid"])

        ice_elev = num(m.get("elevation_dgm5m"))
        if ice_elev is None or not (-500 < ice_elev < 6000):
            ice_elev = dem.z(lat, lon)
        ice_topo = dem.topo_position(lat, lon)

        dists = sorted(((hav_km(lat, lon, s["lat"], s["lon"]), s) for s in stations), key=lambda t: t[0])[:12]
        cands = [t for t in dists if t[0] <= 20] or dists[:1]

        scored = []
        for d, s in cands:
            st_topo = dem.topo_position(s["lat"], s["lon"])
            bar = dem.barrier(lat, lon, s["lat"], s["lon"])
            dz = (ice_elev - s["alt"]) if (ice_elev is not None and s["alt"] is not None) else None
            tdiff = abs(st_topo - ice_topo) if (st_topo is not None and ice_topo is not None) else None
            score = (
                1.0 * d
                + abs(dz if dz is not None else 0) / args.m_per_km
                + 3.0 * (tdiff if tdiff is not None else 0.5)
                + max(0.0, (bar if bar is not None else 150.0) - 80.0) / 250.0
            )
            scored.append((score, d, s, dz, st_topo, tdiff, bar))
            cand_rows.append(dict(
                uid=uid, icefall_name=m["name"], land=land, station_id=s["station_id"], station_name=s["name"],
                source=s["source"], dist_km=round(d, 2), elev_diff_m=None if dz is None else round(dz),
                topo_pos_diff=None if tdiff is None else round(tdiff, 3),
                path_barrier_m=None if bar is None else round(bar), thermal_score=round(score, 3),
            ))
        scored.sort(key=lambda t: t[0])
        score, d, s, dz, st_topo, tdiff, bar = scored[0]
        new_rows[uid] = dict(
            uid=uid, icefall_name=m["name"], ice_lat=lat, ice_lon=lon,
            station_id=s["station_id"], station_name=s["name"], source=s["source"],
            station_lat=s["lat"], station_lon=s["lon"], dist_km=d, icefall_elev_m=ice_elev,
            elev_diff_m=dz, has_temp="TRUE", has_precip="TRUE" if s["has_precip"] else "FALSE",
            has_rh_or_td="TRUE", ice_topo_pos=ice_topo, station_topo_pos=st_topo, topo_pos_diff=tdiff,
            path_barrier_m=bar,
            same_valley_dem="TRUE" if (tdiff is not None and bar is not None and tdiff <= 0.30 and bar <= 120) else "FALSE",
            thermal_score=score,
        )
        prev = old.get(uid)
        tag = "neu" if prev is None else ("gleich" if prev["station_id"] == s["station_id"] else "gewechselt")
        print("%4d %-32s %-16s -> %-28s %-9s %5.1f km dz %5s  [%s%s]" % (
            uid, m["name"][:32], land, s["name"][:28], s["source"], d, "-" if dz is None else "%d" % dz, tag,
            "" if prev is None or tag == "gleich" else ", vorher " + prev["station_name"]))

    n_new = sum(1 for u in new_rows if u not in old)
    n_chg = sum(1 for u, r in new_rows.items() if u in old and old[u]["station_id"] != r["station_id"])
    print("\nEisfälle AT ohne Tirol: %d, neu zugeordnet: %d, Station gewechselt: %d" % (len(new_rows), n_new, n_chg))

    if args.out_candidates:
        with open(os.path.join(ROOT, args.out_candidates), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(cand_rows[0].keys()))
            w.writeheader()
            w.writerows(cand_rows)

    if args.write:
        merged = dict((int(r["uid"]), r) for r in old_rows)
        merged.update(new_rows)
        with open(PATH_ASSIGN, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=ASSIGN_COLS, extrasaction="ignore")
            w.writeheader()
            for uid in sorted(merged):
                row = {k: ("" if v is None else v) for k, v in merged[uid].items()}
                w.writerow(row)
        print("geschrieben:", PATH_ASSIGN)


if __name__ == "__main__":
    sys.exit(main())
