"""Hilfsschritt: Copernicus GLO-30 (frei, AWS Open Data) um einen Eisfall nach EPSG:3035 / 10 m umprojizieren,
wenn kein BEV-Mosaik vorliegt (z. B. in der Cloud). Kacheln vorher laden, z. B.
https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N47_00_E011_00_DEM/Copernicus_DSM_COG_10_N47_00_E011_00_DEM.tif

Aufruf: python 00b_copernicus_dem.py --uid 182 --out glo30_uid182.tif kachel1.tif kachel2.tif
Danach: python 01_einzugsgebiet.py --uid 182 --dem glo30_uid182.tif --half 3000 ...
"""
import argparse
from pathlib import Path
import numpy as np, pandas as pd, rasterio
from rasterio.warp import reproject, Resampling
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser()
ap.add_argument("--uid", type=int, required=True); ap.add_argument("--out", required=True)
ap.add_argument("--half", type=float, default=5000); ap.add_argument("--res", type=float, default=10)
ap.add_argument("kacheln", nargs="+")
a = ap.parse_args()
rc = pd.read_csv(ROOT / "data/Koordinaten_Wasserfaelle/route_coordinates.csv", sep=";")
row = rc[rc.uid == a.uid].iloc[0]
x0, y0 = Transformer.from_crs(4326, 3035, always_xy=True).transform(row.longitude, row.latitude)
n = int(2 * a.half / a.res); tr = rasterio.Affine(a.res, 0, x0 - a.half, 0, -a.res, y0 + a.half)
dst = np.full((n, n), np.nan, "float32")
for f in a.kacheln:
    tmp = np.full((n, n), np.nan, "float32")
    with rasterio.open(f) as s:
        reproject(rasterio.band(s, 1), tmp, dst_transform=tr, dst_crs="EPSG:3035",
                  resampling=Resampling.cubic, dst_nodata=np.nan)
    ok = np.isfinite(tmp) & ~np.isfinite(dst); dst[ok] = tmp[ok]
with rasterio.open(a.out, "w", driver="GTiff", height=n, width=n, count=1, dtype="float32", crs="EPSG:3035",
                   transform=tr, nodata=np.nan, compress="deflate") as d:
    d.write(dst, 1)
print(f"{a.out}: {np.isfinite(dst).mean():.1%} gültig, {np.nanmin(dst):.0f}-{np.nanmax(dst):.0f} m")
