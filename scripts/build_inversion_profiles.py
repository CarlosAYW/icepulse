#!/usr/bin/env python3
"""Inversionsprofil je Eisfall (Tal / Hang / Kamm) aus echten Wetterstationen.

Statt eines einzigen Profils (Imst / Muttekopfhütte / Maldonkopf) für alle Routen
bekommt jeder Eisfall in Österreich ein eigenes Profil aus Stationen in seiner Nähe:

1. Relief: Talsohle (2 %-Wert im Umkreis von 5 km) und Kammhöhe (95 %-Wert im
   Umkreis von 8 km) aus dem Copernicus-DEM GLO-90. Unter 900 m Höhenunterschied
   gibt es nur die Stufen Tal und Kamm, sonst zusätzlich Hang (Mitte).
2. Tal: Stationen am Talboden (höchstens 150 m über dem tiefsten Punkt im Umkreis
   von 2,5 km), die vom Talboden unter dem Eisfall aus erreichbar sind, ohne mehr
   als 300 m über die höhere der beiden aufzusteigen. Distanz entlang des Geländes,
   höchstens 25 km (Notlösung bis 35 km mit tieferem Band).
3. Hang: Stationen um die Mitte zwischen Talsohle und Kamm (±350 m), höchstens
   12 km entfernt, gleiche Verbindungsregel (Luftlinie).
4. Kamm: Stationen ab 450 m unter der Kammhöhe, bis 10/15/22/30 km, ohne
   Verbindungsregel (über den Kämmen ist die Luft großräumig gleich). Ohne Treffer:
   die höchsten Stationen bis 30 km, sofern deutlich über der Stufe darunter.
5. Je Stufe bis zu 3 Stationen: die nächste und alle bis zur 1,6-fachen Entfernung
   (mindestens +4 km). Das Modell mittelt Temperatur und Höhe je Stufe.

Nur Stationen mit tl=TRUE aus data/AWS/stations_all.csv, nur Eisfälle in Österreich.
Ausgabe: data/AWS/inversion_profiles.csv (eine Zeile je Eisfall, Stufe und Station).

Aufruf:
  python3 scripts/build_inversion_profiles.py [--dem-dir data/DEM/_cache_copernicus90]
Fehlende DEM-Kacheln (Copernicus GLO-90, öffentlich auf AWS) werden geladen.
Benötigt: numpy, scipy, scikit-image, rasterio, shapely.
"""
import argparse
import csv
import json
import math
import os
import statistics
import sys
import urllib.request

import numpy as np
import rasterio
from rasterio.merge import merge
from scipy import ndimage
from shapely.geometry import Point, shape
from shapely.ops import unary_union
from skimage.graph import MCP_Geometric

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH_STATIONS = os.path.join(ROOT, "data/AWS/stations_all.csv")
PATH_META = os.path.join(ROOT, "data/Koordinaten_Wasserfaelle/eisklettern_links_entries_diff.csv")
PATH_AT = os.path.join(ROOT, "data/AWS/bundeslaender_at.geojson")
PATH_OUT = os.path.join(ROOT, "data/AWS/inversion_profiles.csv")

LAT_TILES = range(46, 49)
LON_TILES = range(9, 17)
TILE_URL = "https://copernicus-dem-90m.s3.amazonaws.com/{n}/{n}.tif"

BAR_M = 300            # erlaubter Anstieg über der höheren Seite (Talverbindung)
VALLEY_TOL_M = 150     # Talstation: höchstens so hoch über dem Talboden (2,5 km)
REL_3_LEVELS_M = 900   # ab diesem Relief drei Stufen
MAX_PER_LEVEL = 3


def num(x):
    try:
        v = float(str(x).replace(",", "."))
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def hav(la1, lo1, la2, lo2):
    p = math.pi / 180
    a = math.sin((la2 - la1) * p / 2) ** 2 + math.cos(la1 * p) * math.cos(la2 * p) * math.sin((lo2 - lo1) * p / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(a))


class Dem:
    def __init__(self, folder):
        os.makedirs(folder, exist_ok=True)
        paths = []
        for la in LAT_TILES:
            for lo in LON_TILES:
                n = "Copernicus_DSM_COG_30_N%02d_00_E%03d_00_DEM" % (la, lo)
                p = os.path.join(folder, n + ".tif")
                if not os.path.exists(p):
                    print("lade", n, file=sys.stderr)
                    try:
                        urllib.request.urlretrieve(TILE_URL.format(n=n), p + ".part")
                        os.replace(p + ".part", p)
                    except Exception as e:  # Meereskacheln o. Ä. gibt es nicht
                        print("  nicht verfügbar:", e, file=sys.stderr)
                        continue
                paths.append(p)
        srcs = [rasterio.open(p) for p in paths]
        arr, self.tr = merge(srcs, res=(1 / 600, 1 / 1200))
        self.A = arr[0].astype("float32")
        self.A[self.A < -100] = np.nan

    def rc(self, lat, lon):
        return int((lat - self.tr.f) / self.tr.e), int((lon - self.tr.c) / self.tr.a)

    def disk(self, lat, lon, r_km):
        dlat = r_km / 111.0
        dlon = r_km / (111.0 * math.cos(math.radians(lat)))
        r0, c0 = self.rc(lat + dlat, lon - dlon)
        r1, c1 = self.rc(lat - dlat, lon + dlon)
        r0, c0 = max(r0, 0), max(c0, 0)
        w = self.A[r0:r1, c0:c1]
        yy, xx = np.mgrid[r0:r1, c0:c1]
        la = self.tr.f + yy * self.tr.e
        lo = self.tr.c + xx * self.tr.a
        d = np.hypot((la - lat) * 111, (lo - lon) * 111 * math.cos(math.radians(lat)))
        v = w[(d <= r_km) & np.isfinite(w)]
        return v

    def pct(self, lat, lon, r_km, q):
        v = self.disk(lat, lon, r_km)
        return float(np.percentile(v, q)) if v.size else None

    def z(self, lat, lon):
        r, c = self.rc(lat, lon)
        v = float(self.A[r, c])
        return v if math.isfinite(v) else None


class Conn:
    """Geländeverbindung vom Talboden unter einem Eisfall aus."""

    def __init__(self, dem, lat, lon, r_km=24):
        self.dem = dem
        dlat = r_km / 111.0
        dlon = r_km / (111.0 * math.cos(math.radians(lat)))
        self.r0, self.c0 = dem.rc(lat + dlat, lon - dlon)
        r1, c1 = dem.rc(lat - dlat, lon + dlon)
        self.r0, self.c0 = max(self.r0, 0), max(self.c0, 0)
        self.W = np.nan_to_num(dem.A[self.r0:r1, self.c0:c1], nan=9999)
        self.lat = lat
        self.cache = {}
        r, c = dem.rc(lat, lon)
        r -= self.r0
        c -= self.c0
        k = 13  # ~1,2–1,6 km: Talboden unter dem Eisfall
        sub = self.W[max(r - k, 0):r + k + 1, max(c - k, 0):c + k + 1]
        i = np.unravel_index(np.argmin(sub), sub.shape)
        self.seed = (max(r - k, 0) + i[0], max(c - k, 0) + i[1])
        self.zseed = float(self.W[self.seed])

    def _local(self, lat, lon):
        r, c = self.dem.rc(lat, lon)
        return r - self.r0, c - self.c0

    def connected(self, lat, lon, T):
        T = int(math.ceil(T / 50.0) * 50)
        if ("lab", T) not in self.cache:
            self.cache[("lab", T)] = ndimage.label(self.W <= T)[0]
        L = self.cache[("lab", T)]
        r, c = self._local(lat, lon)
        if not (0 <= r < L.shape[0] and 0 <= c < L.shape[1]):
            return False
        ls = L[self.seed]
        return bool(ls and (L[max(r - 3, 0):r + 4, max(c - 3, 0):c + 4] == ls).any())

    def valley_dist(self, lat, lon, T):
        T = int(math.ceil(T / 50.0) * 50)
        if ("mcp", T) not in self.cache:
            cost = np.where(self.W <= T, 1.0, np.inf)
            m = MCP_Geometric(cost, sampling=(abs(self.dem.tr.e) * 111,
                                               self.dem.tr.a * 111 * math.cos(math.radians(self.lat))))
            self.cache[("mcp", T)] = m.find_costs([self.seed])[0]
        cum = self.cache[("mcp", T)]
        r, c = self._local(lat, lon)
        if not (0 <= r < cum.shape[0] and 0 <= c < cum.shape[1]):
            return float("inf")
        return float(cum[max(r - 3, 0):r + 4, max(c - 3, 0):c + 4].min())


def pick(cands):
    cands = sorted(cands, key=lambda s: s["_d"])
    if not cands:
        return []
    d0 = cands[0]["_d"]
    return [s for s in cands if s["_d"] <= max(d0 * 1.6, d0 + 4)][:MAX_PER_LEVEL]


def profile_for(dem, ice, stations):
    lat, lon = ice["lat"], ice["lon"]
    z = ice["z"] if ice["z"] is not None else dem.z(lat, lon)
    F = dem.pct(lat, lon, 5, 2)
    Rg = dem.pct(lat, lon, 8, 95)
    near = []
    for s in stations:
        d = hav(lat, lon, s["lat"], s["lon"])
        if d <= 30:
            near.append(dict(s, _d=d))
    cn = Conn(dem, lat, lon)

    def ok(s):
        return cn.connected(s["lat"], s["lon"], max(cn.zseed, s["z"]) + BAR_M)

    bands = [("Tal", F - 600, min(F + 350, max(z + 100, F + 150)))]
    three = (Rg - F) >= REL_3_LEVELS_M
    if three:
        mid = (F + Rg) / 2
        bands.append(("Hang", max(F + 350, mid - 350), min(Rg - 450, mid + 350)))
    bands.append(("Kamm", (Rg - 450) if three else F + 450, Rg + 700))

    out = []
    for name, lo, hi in bands:
        sel, note = [], ""
        if name == "Tal":
            c = []
            for s in near:
                if s["valley"] and lo <= s["z"] <= hi:
                    vd = cn.valley_dist(s["lat"], s["lon"], max(cn.zseed, s["z"]) + BAR_M)
                    if vd <= 25:
                        c.append(dict(s, _d=vd))
            sel = pick(c)
            if not sel:
                c = []
                for s in near:
                    if s["valley"] and F - 1300 <= s["z"] <= F + 350:
                        vd = cn.valley_dist(s["lat"], s["lon"], max(cn.zseed, s["z"]) + BAR_M)
                        if vd <= 35:
                            c.append(dict(s, _d=vd))
                sel, note = pick(c), "notloesung"
        else:
            radii = (10, 15, 22, 30) if name == "Kamm" else (8, 12)
            for rad in radii:
                c = [s for s in near if s["_d"] <= rad and lo <= s["z"] <= hi]
                if name == "Hang":
                    c = [s for s in c if ok(s)]
                sel = pick(c)
                if sel:
                    if rad > 22:
                        note = "weit"
                    break
            if not sel and name == "Kamm":
                prev = max([o["z"] for o in out if o["st"]] or [F])
                c = [s for s in near if s["_d"] <= 30 and s["z"] >= max(F + 700, prev + 300)]
                c.sort(key=lambda s: -s["z"])
                sel = [s for s in c if s["z"] >= c[0]["z"] - 250][:MAX_PER_LEVEL] if c else []
                note = "tiefer_als_kamm" if sel else ""
        out.append(dict(name=name, st=sel, note=note,
                        z=statistics.mean(s["z"] for s in sel) if sel else None))
    return dict(z=z, floor=F, ridge=Rg, levels=out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dem-dir", default=os.path.join(ROOT, "data/DEM/_cache_copernicus90"))
    args = ap.parse_args()

    dem = Dem(args.dem_dir)
    at = unary_union([shape(f["geometry"]) for f in json.load(open(PATH_AT, encoding="utf-8"))["features"]])

    stations = []
    with open(PATH_STATIONS, encoding="utf-8") as fh:
        for d in csv.DictReader(fh):
            if d.get("tl") != "TRUE":
                continue
            la, lo, z = num(d["lat"]), num(d["lon"]), num(d["altitude_m"])
            if None in (la, lo, z) or not (9.1 < lo < 16.9 and 46.1 < la < 48.9):
                continue
            floor = dem.pct(la, lo, 2.5, 2)
            stations.append(dict(id=d["station_id"], name=d["name"], lat=la, lon=lo, z=z,
                                 source=d["source"], valley=(floor is not None and z - floor < VALLEY_TOL_M)))

    ices = []
    with open(PATH_META, encoding="utf-8") as fh:
        for d in csv.DictReader(fh, delimiter=";"):
            la, lo = num(d.get("latitude")), num(d.get("longitude"))
            if la is None or lo is None or not at.contains(Point(lo, la)):
                continue
            ices.append(dict(uid=int(d["uid"]), name=d["name"], lat=la, lon=lo, z=num(d.get("elevation_dgm5m"))))

    rows, n3, n2, nt = [], 0, 0, 0
    for ice in sorted(ices, key=lambda x: x["uid"]):
        p = profile_for(dem, ice, stations)
        k = 0
        for lv in p["levels"]:
            if not lv["st"]:
                continue
            k += 1
            for s in lv["st"]:
                rows.append(dict(uid=ice["uid"], level=k, level_name=lv["name"], station_id=s["id"],
                                 source=s["source"], station_name=s["name"], altitude_m=round(s["z"]),
                                 dist_km=round(s["_d"], 1), note=lv["note"],
                                 icefall_elev_m=round(p["z"]) if p["z"] is not None else "",
                                 valley_floor_m=round(p["floor"]), ridge_m=round(p["ridge"])))
        has_tal = bool(p["levels"][0]["st"])
        nt += not has_tal
        n3 += has_tal and k >= 3
        n2 += has_tal and k == 2

    cols = ["uid", "level", "level_name", "station_id", "source", "station_name", "altitude_m", "dist_km",
            "note", "icefall_elev_m", "valley_floor_m", "ridge_m"]
    with open(PATH_OUT, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(ices)} Eisfälle in AT: {n3} mit 3 Stufen, {n2} mit 2 Stufen, {nt} ohne Talstation -> {PATH_OUT}")


if __name__ == "__main__":
    main()
