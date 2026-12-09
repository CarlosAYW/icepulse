#!/usr/bin/env python3
"""Kaltluftsee-Potenzial v2 (cap_terrain_v2) aus dem Gelände am Punkt.

Warum neu: Die alte "Kältefalle" (retention_fac in diagram_uid.R) hing nur an
der Beziehung Eisfall-Station (Höhenunterschied, Grat auf der geraden Linie,
ähnliche Hanglage). Das ist kein Standortmerkmal: Scheisskluppenfall (UID 220)
bekam den vollen Wert, Bafflfall (UID 839) 800 m daneben 0. Der alte
CAP-Index (cap_dem_v1) erklärt nur 1-3 % der gemessenen Abweichungen.

Ansatz nach der Fachliteratur (Kurzfassung, Quellen in README_cap_v2.md):
  * Kaltluft sammelt sich auf flachen, konkaven Talböden und in Becken; an
    steilen Hängen fließt sie ab (Lundquist et al. 2008, Whiteman et al. 2004).
  * Die Stärke des Sees steigt mit der Taltiefe/Abschirmung (Sheridan et al.
    2014), mit dem Sky-View-Factor am Boden (Whiteman et al. 2004) und sinkt,
    wenn der Talboden steil ist und die Luft abfließt (Lundquist et al. 2008).
  * Wer über der Obergrenze des Sees am Hang liegt, sitzt im warmen Hanggürtel
    (thermal belt), nicht in der Kälte (Daly et al. 2010, Pepin et al. 2011).

Für jeden Punkt (Eisfall oder Station):
  1. Talboden: dem D8-Fließweg vom Punkt abwärts folgen, bis das Einzugsgebiet
     >= A_FLOOR_KM2 ist (dort liegt das Tal, in dem der See entsteht).
  2. h_floor = Höhe des Punkts über diesem Talboden.
  3. Taltiefe D_v = Median der Kammhöhen (16 Richtungen, 3 km) über dem Boden.
  4. Talbodengefälle auf 1 km abwärts, Senkentiefe (Becken) am Boden.
  5. Sky-View-Factor am Boden und am Punkt (16 Richtungen, 5 km).
  6. Rinnen-TPI am Punkt (Höhe minus Mittel im 150-m-Kreis).

  stärke   = abschirmung(D_v) * (0.25 + 0.75 * sammeln(gefälle, becken))
             * (0.6 + 0.4 * auskühlung(SVF_boden))
  see_höhe = clamp(0.3 * D_v, 50, 250) m
  im_see   = clamp01(1 - h_floor / see_höhe)
  cap_v2   = max(stärke * im_see, 0.2 * rinne)

Daten: Copernicus GLO-30 (frei, AWS), Kacheln werden in --dem-dir gecacht.

Aufruf:
  python3 analysis/cold_air_pooling/06_cap_terrain_v2.py \
      [--dem-dir data/DEM/_cache_copernicus30] [--uids 220,839]
Ausgabe: data/CAP/cap_terrain_v2.csv (Eisfälle und Stationen). Mit --uids
werden nur diese Eisfälle und ihre Stationen neu gerechnet und ersetzt.
Braucht: numpy, scipy, rasterio, pyproj, pysheds.
"""
import argparse
import csv
import math
import os
import sys
import urllib.request

import numpy as np
import rasterio
from rasterio.merge import merge
from rasterio.warp import reproject, Resampling
from rasterio.transform import from_origin
from scipy.ndimage import map_coordinates

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH_ASSIGN = os.path.join(ROOT, "data/AWS/icefalls_nearest_station.csv")
PATH_STATIONS = os.path.join(ROOT, "data/AWS/stations_all.csv")
PATH_PROFILES = os.path.join(ROOT, "data/AWS/inversion_profiles.csv")
PATH_OUT = os.path.join(ROOT, "data/CAP/cap_terrain_v2.csv")
TILE_URL = "https://copernicus-dem-30m.s3.amazonaws.com/{n}/{n}.tif"

VERSION = "cap_terrain_v2"
RES = 30.0             # m, Arbeitsraster (EPSG:3035)
WIN_M = 7500           # Fensterhalbbreite
A_FLOOR_KM2 = 5.0      # Einzugsgebiet, ab dem der Fließweg "im Tal" ist
SVF_DIST_M = 5000
RIDGE_DIST_M = 3000
N_AZ = 16


def clamp01(x):
    return max(0.0, min(1.0, x))


def num(x):
    try:
        v = float(str(x).replace(",", "."))
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


class Tiles:
    def __init__(self, folder):
        self.folder = folder
        os.makedirs(folder, exist_ok=True)
        self.open = {}

    def get(self, la, lo):
        key = (la, lo)
        if key in self.open:
            return self.open[key]
        n = "Copernicus_DSM_COG_10_N%02d_00_E%03d_00_DEM" % (la, lo)
        p = os.path.join(self.folder, n + ".tif")
        if not os.path.exists(p):
            print("lade", n, file=sys.stderr)
            try:
                urllib.request.urlretrieve(TILE_URL.format(n=n), p + ".part")
                os.replace(p + ".part", p)
            except Exception as e:
                print("  nicht verfügbar:", e, file=sys.stderr)
                self.open[key] = None
                return None
        self.open[key] = rasterio.open(p)
        return self.open[key]

    def window(self, lat, lon):
        """DEM-Fenster in EPSG:3035 (RES m), Punkt in der Mitte."""
        from pyproj import Transformer
        tr = Transformer.from_crs(4326, 3035, always_xy=True)
        x, y = tr.transform(lon, lat)
        dlat = (WIN_M + 2000) / 111000.0
        dlon = (WIN_M + 2000) / (111000.0 * math.cos(math.radians(lat)))
        srcs = []
        for la in range(int(math.floor(lat - dlat)), int(math.floor(lat + dlat)) + 1):
            for lo in range(int(math.floor(lon - dlon)), int(math.floor(lon + dlon)) + 1):
                s = self.get(la, lo)
                if s is not None:
                    srcs.append(s)
        if not srcs:
            return None
        arr, trf = merge(srcs, bounds=(lon - dlon, lat - dlat, lon + dlon, lat + dlat))
        n = int(2 * WIN_M / RES) + 1
        dst = np.full((n, n), np.nan, dtype="float32")
        dtr = from_origin(x - WIN_M - RES / 2, y + WIN_M + RES / 2, RES, RES)
        reproject(arr[0].astype("float32"), dst, src_transform=trf, src_crs="EPSG:4326",
                  dst_transform=dtr, dst_crs="EPSG:3035", resampling=Resampling.bilinear,
                  src_nodata=-32767, dst_nodata=np.nan)
        return dst


def flow(Z):
    if not hasattr(np, "in1d"):  # pysheds 0.5 mit numpy >= 2.4
        np.in1d = np.isin
    from pysheds.grid import Grid
    from pysheds.view import Raster, ViewFinder
    Zf = np.where(np.isfinite(Z), Z, np.nanmin(Z) - 1).astype("float64")
    vf = ViewFinder(affine=from_origin(0, Z.shape[0] * RES, RES, RES), shape=Z.shape, nodata=-9999.0)
    dem = Raster(Zf, viewfinder=vf)
    g = Grid(viewfinder=vf)
    filled = g.fill_depressions(g.fill_pits(dem))
    inflated = g.resolve_flats(filled)
    fdir = g.flowdir(inflated)
    acc = g.accumulation(fdir)
    return np.asarray(filled), np.asarray(fdir), np.asarray(acc)


# pysheds D8-Kodierung (N, NE, E, SE, S, SW, W, NW)
D8 = {64: (-1, 0), 128: (-1, 1), 1: (0, 1), 2: (1, 1), 4: (1, 0), 8: (1, -1), 16: (0, -1), 32: (-1, -1)}


def follow(fdir, r, c, stop):
    path = [(r, c)]
    seen = set(path)
    while True:
        if stop(r, c, path):
            return path
        d = D8.get(int(fdir[r, c]))
        if d is None:
            return path
        r, c = r + d[0], c + d[1]
        if not (0 <= r < fdir.shape[0] and 0 <= c < fdir.shape[1]) or (r, c) in seen:
            return path
        path.append((r, c))
        seen.add((r, c))


def path_len(path):
    return sum(math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(path, path[1:])) * RES


def horizons(Z, r, c, dist_m):
    z0 = Z[r, c]
    d = np.arange(RES, dist_m + RES, RES)
    out = []
    for k in range(N_AZ):
        az = 2 * math.pi * k / N_AZ
        rr = r - np.cos(az) * d / RES
        cc = c + np.sin(az) * d / RES
        z = map_coordinates(Z, [rr, cc], order=1, mode="nearest")
        ok = np.isfinite(z)
        if not ok.any():
            out.append((0.0, 0.0))
            continue
        ang = np.arctan((z[ok] - z0) / d[ok])
        out.append((max(0.0, float(ang.max())), float(np.nanmax(z) - z0)))
    return out


def svf(hz):
    return float(np.mean([math.cos(h) ** 2 for h, _ in hz]))


def terrain(Z):
    n = Z.shape[0]
    c0 = n // 2
    z0 = float(Z[c0, c0])
    if not math.isfinite(z0):
        return None
    filled, fdir, acc = flow(Z)
    cell_km2 = RES * RES / 1e6
    a_thr = A_FLOOR_KM2 / cell_km2
    p = follow(fdir, c0, c0, lambda r, c, _: acc[r, c] >= a_thr)
    fr, fc = p[-1]
    z_floor = float(Z[fr, fc])
    reached = acc[fr, fc] >= a_thr
    # Gefälle 1 km abwärts ab dem Talboden
    q = follow(fdir, fr, fc, lambda r, c, path: path_len(path) >= 1000)
    L = path_len(q)
    slope_deg = math.degrees(math.atan((z_floor - float(Z[q[-1]])) / L)) if L > 100 else float("nan")
    basin_m = float(filled[fr, fc] - Z[fr, fc])
    hz_f = horizons(Z, fr, fc, SVF_DIST_M)
    ridge = horizons(Z, fr, fc, RIDGE_DIST_M)
    D_v = float(np.median([rel for _, rel in ridge]))
    hz_p = horizons(Z, c0, c0, SVF_DIST_M)
    rad = int(150 / RES)
    yy, xx = np.mgrid[-rad:rad + 1, -rad:rad + 1]
    m = (yy ** 2 + xx ** 2) <= rad ** 2
    tpi150 = z0 - float(np.nanmean(Z[c0 - rad:c0 + rad + 1, c0 - rad:c0 + rad + 1][m]))
    return dict(
        elev_dem_m=z0, floor_elev_m=z_floor, h_floor_m=z0 - z_floor,
        floor_dist_m=path_len(p), floor_reached=reached,
        floor_catchment_km2=float(acc[fr, fc] * cell_km2),
        floor_slope_deg=slope_deg, floor_basin_m=basin_m,
        valley_depth_m=D_v, svf_floor=svf(hz_f), svf_point=svf(hz_p), tpi150_m=tpi150,
    )


def score(t):
    D_v = t["valley_depth_m"]
    shelter = clamp01((D_v - 150) / 450)
    s = t["floor_slope_deg"]
    collect = clamp01((8 - s) / 6) if math.isfinite(s) else 0.5
    collect = max(collect, clamp01(t["floor_basin_m"] / 30))
    cool = clamp01((t["svf_floor"] - 0.45) / 0.40)
    strength = shelter * (0.25 + 0.75 * collect) * (0.6 + 0.4 * cool)
    pool_depth = min(250.0, max(50.0, 0.3 * D_v))
    inside = clamp01(1 - max(0.0, t["h_floor_m"]) / pool_depth)
    gully = clamp01(-t["tpi150_m"] / 40)
    cap = max(strength * inside, 0.2 * gully)
    return dict(shelter_score=shelter, collect_score=collect, cooling_score=cool,
                pool_strength=strength, pool_depth_m=pool_depth, inside_pool=inside,
                gully_score=gully, cap_v2=cap)


def load_points(uids):
    pts = []
    with open(PATH_ASSIGN, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    st_ids = set()
    for r in rows:
        u = int(r["uid"])
        st_ids.add(r["station_id"])
        if uids and u not in uids:
            continue
        la, lo = num(r["ice_lat"]), num(r["ice_lon"])
        if la is None or lo is None:
            continue
        pts.append(("icefall", str(u), r["icefall_name"], la, lo))
    if uids:
        st_ids = {r["station_id"] for r in rows if int(r["uid"]) in uids}
    else:
        with open(PATH_PROFILES, encoding="utf-8") as f:
            st_ids |= {r["station_id"] for r in csv.DictReader(f)}
    with open(PATH_STATIONS, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["station_id"] in st_ids:
                la, lo = num(r["lat"]), num(r["lon"])
                if la is not None and lo is not None:
                    pts.append(("station", r["station_id"], r["name"], la, lo))
    return pts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dem-dir", default=os.path.join(ROOT, "data/DEM/_cache_copernicus30"))
    ap.add_argument("--uids", default="")
    ap.add_argument("--out", default=PATH_OUT)
    a = ap.parse_args()
    uids = {int(x) for x in a.uids.split(",") if x.strip()}
    tiles = Tiles(a.dem_dir)
    pts = load_points(uids)
    cols = ["entity_type", "entity_id", "name", "lat", "lon", "elev_dem_m", "floor_elev_m", "h_floor_m",
            "floor_dist_m", "floor_reached", "floor_catchment_km2", "floor_slope_deg", "floor_basin_m",
            "valley_depth_m", "svf_floor", "svf_point", "tpi150_m", "shelter_score", "collect_score",
            "cooling_score", "pool_strength", "pool_depth_m", "inside_pool", "gully_score", "cap_v2",
            "dem_source", "cap_algorithm_version"]
    out = []
    for i, (et, eid, name, la, lo) in enumerate(pts):
        Z = tiles.window(la, lo)
        t = terrain(Z) if Z is not None else None
        row = dict(entity_type=et, entity_id=eid, name=name, lat=la, lon=lo,
                   dem_source="Copernicus GLO-30", cap_algorithm_version=VERSION)
        if t:
            row.update(t)
            row.update(score(t))
        out.append(row)
        if i % 25 == 0:
            print(f"{i + 1}/{len(pts)} {et} {eid} {name}: cap_v2={row.get('cap_v2', float('nan')):.2f}",
                  file=sys.stderr)
    if uids and os.path.exists(a.out):  # nur diese Punkte ersetzen, Rest behalten
        done = {(r["entity_type"], r["entity_id"]) for r in out}
        with open(a.out, encoding="utf-8") as f:
            keep = [r for r in csv.DictReader(f) if (r["entity_type"], r["entity_id"]) not in done]
        out = keep + out
        out.sort(key=lambda r: (r["entity_type"] != "icefall", int(r["entity_id"]) if str(r["entity_id"]).isdigit() else 0, str(r["entity_id"])))
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in out:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})
    print("geschrieben:", a.out, len(out), "Zeilen", file=sys.stderr)


if __name__ == "__main__":
    main()
