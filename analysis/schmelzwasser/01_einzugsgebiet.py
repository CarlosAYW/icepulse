"""Schritt 1: Einzugsgebiet eines Eisfalls aus dem Geländemodell.

Übernommen aus dem Machbarkeitstest Zwingenfall (UID 298, Masterarbeit/Test_SNOWGRID_Schmelzwasser)
und für beliebige UIDs verallgemeinert.

Vorgehen (wie beim Zwingenfall)
- Ausschnitt um den Fall aus dem DGM lesen (Standard: BEV-ALS-DTM 1 m, EPSG:3035, Mosaik-Kacheln)
- Auf 10 m mitteln, Senken mit Priority-Flood (+epsilon) füllen (Barnes et al. 2014)
- D8-Fließrichtung, Fließakkumulation
- Auslass auf die Zelle mit der größten Akkumulation im Umkreis SNAP_R um die Fallkoordinate schnappen
- Alle Zellen oberhalb des Auslasses = Einzugsgebiet

Aufruf:
  python 01_einzugsgebiet.py --uid 840 --dem "data/DEM/BEV_1m/mosaik/*.tif" [--half 4000] [--snap 60]
Ausgabe: out/uid_<UID>/catchment_mask.tif, dem_10m.tif, flowacc_10m.tif, catchment_info.json
"""
import argparse
import glob
import heapq
import json
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.enums import Resampling
from rasterio.merge import merge
from rasterio.vrt import WarpedVRT
from pyproj import Transformer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COORDS = ROOT / "data" / "Koordinaten_Wasserfaelle" / "route_coordinates.csv"

ap = argparse.ArgumentParser()
ap.add_argument("--uid", type=int, required=True)
ap.add_argument("--dem", default=str(ROOT / "data/DEM/BEV_1m/mosaik/*.tif"),
                help="GeoTIFF/VRT oder Glob-Muster mehrerer Kacheln (gleiches CRS)")
ap.add_argument("--fill", default="", help="Zusatz-DGM für Lücken (z. B. Copernicus GLO-30 aus 00b_copernicus_dem.py)")
ap.add_argument("--half", type=float, default=4000.0, help="halbe Fensterbreite in m")
ap.add_argument("--res", type=float, default=10.0, help="Zielauflösung in m")
ap.add_argument("--snap", type=float, default=60.0, help="Snap-Radius für den Auslass in m")
ap.add_argument("--lat", type=float); ap.add_argument("--lon", type=float)
ap.add_argument("--wand", type=float, default=0.0,
                help="Radius in m: statt eines Auslasspunkts alle steilen Wandzellen (> --steil) in diesem "
                     "Umkreis, die höher als die Fallkoordinate liegen, als Auslass nehmen (Eis an einer Felsstufe "
                     "ohne eigenen Bach). 0 = Auslass wie beim Zwingenfall auf die größte Akkumulation schnappen.")
ap.add_argument("--tag", default="", help="Zusatz für catchment_mask/-info; das Fenster bleibt dann auf der Fallkoordinate, "
                "damit die Maske auf dem Gitter von dem_10m.tif liegt (für 02_schmelzwasser.py --maske)")
ap.add_argument("--steil", type=float, default=45.0, help="Mindestneigung der Wandzellen in Grad (für --wand)")
a = ap.parse_args()

rc = pd.read_csv(COORDS, sep=";")
row = rc[rc.uid == a.uid].iloc[0]
LAT = a.lat if a.lat is not None else float(row.latitude)
LON = a.lon if a.lon is not None else float(row.longitude)
NAME = str(row["name"])
OUT = HERE / "out" / f"uid_{a.uid}"
OUT.mkdir(parents=True, exist_ok=True)
RES, HALF, SNAP_R = a.res, a.half, a.snap

files = sorted(glob.glob(a.dem)) or [a.dem]
if a.fill:
    files.append(a.fill)          # steht hinten: füllt nur, was die Hauptkacheln offen lassen
with rasterio.open(files[0]) as s0:
    crs = s0.crs
x0, y0 = Transformer.from_crs(4326, crs, always_xy=True).transform(LON, LAT)
xw, yw = (Transformer.from_crs(4326, crs, always_xy=True).transform(float(row.longitude), float(row.latitude))
          if a.tag else (x0, y0))
bounds = (xw - HALF, yw - HALF, xw + HALF, yw + HALF)
srcs = []
for f in files:
    s = rasterio.open(f)
    b = s.bounds
    if b.right > bounds[0] and b.left < bounds[2] and b.top > bounds[1] and b.bottom < bounds[3]:
        srcs.append(s)
print(f"{NAME} (UID {a.uid}): {len(srcs)} DGM-Kachel(n) im Fenster")
# auf RES mitteln: jede Kachel als WarpedVRT mit Mittelwert-Resampling auf das Zielraster
ny = nx = int(round(2 * HALF / RES))
tr = rasterio.Affine(RES, 0, bounds[0], 0, -RES, bounds[3])
z = np.full((ny, nx), np.nan)
for s in srcs:
    with WarpedVRT(s, crs=crs, transform=tr, width=nx, height=ny,
                   resampling=Resampling.average, nodata=np.nan, src_nodata=s.nodata) as v:
        d = v.read(1).astype("float64")
        ok = np.isfinite(d) & ~np.isfinite(z)
        z[ok] = d[ok]
valid = np.isfinite(z)
print(f"DEM-Ausschnitt {ny}x{nx} @ {RES} m, gültig {valid.mean():.1%}, z {np.nanmin(z):.0f}-{np.nanmax(z):.0f} m")

# Lücken (außerhalb der DGM-Abdeckung) bekommen -inf-artige Höhe, damit dort alles abfließt
# und ein Einzugsgebiet, das bis an eine Lücke reicht, als 'abgeschnitten' erkannt wird.
zf = np.where(valid, z, -1e4)

# --- Priority-Flood (Barnes et al. 2014) mit epsilon ---------------------------
fill = zf.copy()
done = np.zeros(z.shape, bool)
pq = []
edge = np.zeros(z.shape, bool)
edge[0, :] = edge[-1, :] = edge[:, 0] = edge[:, -1] = True
edge |= ~valid
for i, j in zip(*np.nonzero(edge)):
    heapq.heappush(pq, (fill[i, j], i, j)); done[i, j] = True
NB = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
EPS = 1e-4
while pq:
    h, i, j = heapq.heappop(pq)
    for di, dj in NB:
        p, q = i + di, j + dj
        if 0 <= p < ny and 0 <= q < nx and not done[p, q]:
            done[p, q] = True
            if fill[p, q] <= h:
                fill[p, q] = h + EPS
            heapq.heappush(pq, (fill[p, q], p, q))

# --- D8 -------------------------------------------------------------------------
pad = np.pad(fill, 1, constant_values=np.inf)
best = np.zeros(z.shape); rec = -np.ones(z.shape, dtype=np.int64)
for k, (di, dj) in enumerate(NB):
    nbz = pad[1 + di:1 + di + ny, 1 + dj:1 + dj + nx]
    slope = (fill - nbz) / (RES * (np.sqrt(2) if di and dj else 1.0))
    better = slope > best
    best[better] = slope[better]
    ii = np.clip(np.arange(ny)[:, None] + di, 0, ny - 1)
    jj = np.clip(np.arange(nx)[None, :] + dj, 0, nx - 1)
    rec[better] = (ii * nx + jj)[better]
rec[~valid] = -1
rec_f = rec.ravel()
order = np.argsort(-fill.ravel(), kind="stable")
acc = np.ones(ny * nx)
for c in order:
    r = rec_f[c]
    if r >= 0:
        acc[r] += acc[c]
acc = acc.reshape(ny, nx)
acc[~valid] = 0

# --- Auslass ---------------------------------------------------------------------------
inv = ~tr
cj, ci = inv * (x0, y0)
ci, cj = int(ci), int(cj)
donors = [[] for _ in range(ny * nx)]
for c, r in enumerate(rec_f):
    if r >= 0:
        donors[r].append(c)
if a.wand > 0:
    # Eisfall an einer Felsstufe: alle steilen Zellen im Umkreis über dem Wandfuß sind Auslässe
    gy, gx = np.gradient(z, RES)
    slp = np.degrees(np.arctan(np.hypot(gx, gy)))
    yy, xx = np.mgrid[0:ny, 0:nx]
    near = np.hypot(yy - ci, xx - cj) * RES <= a.wand
    seeds = np.nonzero((near & (slp >= a.steil) & (z > z[ci, cj] + 5) & valid).ravel())[0]
    if len(seeds) == 0:
        raise SystemExit("Keine steilen Wandzellen im Umkreis gefunden")
    pi, pj = ci, cj
    px, py = x0, y0
    print(f"Wand-Auslass: {len(seeds)} Zellen > {a.steil:.0f} Grad im Umkreis {a.wand:.0f} m")
else:
    rr = int(SNAP_R / RES)
    sub = acc[ci - rr:ci + rr + 1, cj - rr:cj + rr + 1]
    k = np.unravel_index(np.argmax(sub), sub.shape)
    pi, pj = ci - rr + k[0], cj - rr + k[1]
    px, py = tr * (pj + 0.5, pi + 0.5)
    seeds = [pi * nx + pj]
    print(f"Auslass verschoben um {np.hypot(px - x0, py - y0):.0f} m, Akkumulation {acc[pi, pj]:.0f} Zellen")

# --- Einzugsgebiet: rückwärts über die Empfänger ---------------------------------------
mask = np.zeros(ny * nx, bool)
stack = list(seeds)
while stack:
    c = stack.pop()
    if mask[c]:
        continue
    mask[c] = True
    stack.extend(donors[c])
mask = mask.reshape(ny, nx)
# abgeschnitten, wenn das Gebiet an Fensterrand oder DGM-Lücke grenzt
from scipy.ndimage import binary_dilation
touches = bool((binary_dilation(mask, iterations=2) & edge).any())

zc = z[mask]
to_ll = Transformer.from_crs(crs, 4326, always_xy=True)
lon_p, lat_p = to_ll.transform(px, py)
mr, mc = np.nonzero(mask)
mx, my = rasterio.transform.xy(tr, mr, mc)
lon_c, lat_c = to_ll.transform(float(np.mean(mx)), float(np.mean(my)))
info = dict(
    uid=a.uid, name=NAME, lat=LAT, lon=LON, crs=str(crs),
    outlet="wand" if a.wand > 0 else "punkt", wand_radius_m=a.wand,
    wand_min_slope_deg=a.steil if a.wand > 0 else None, n_outlet_cells=int(len(seeds)),
    pour_x=px, pour_y=py, pour_lat=lat_p, pour_lon=lon_p, pour_z=float(np.nanmin(z[mask])),
    snap_shift_m=float(np.hypot(px - x0, py - y0)),
    centroid_lat=lat_c, centroid_lon=lon_c,
    area_km2=float(mask.sum() * RES * RES / 1e6), z_min=float(zc.min()), z_mean=float(zc.mean()),
    z_max=float(zc.max()), touches_window_edge_or_gap=touches, res_m=RES,
    dem=[Path(s.name).name for s in srcs],
)
print(json.dumps(info, indent=2, ensure_ascii=False))
(OUT / f"catchment_info{a.tag}.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")

prof = dict(driver="GTiff", height=ny, width=nx, count=1, crs=crs, transform=tr, compress="deflate")
with rasterio.open(OUT / "dem_10m.tif", "w", dtype="float32", nodata=-9999, **prof) as d:
    d.write(np.nan_to_num(z, nan=-9999).astype("float32"), 1)
with rasterio.open(OUT / f"catchment_mask{a.tag}.tif", "w", dtype="uint8", nodata=0, **prof) as d:
    d.write(mask.astype("uint8"), 1)
with rasterio.open(OUT / "flowacc_10m.tif", "w", dtype="float32", **prof) as d:
    d.write(acc.astype("float32"), 1)
