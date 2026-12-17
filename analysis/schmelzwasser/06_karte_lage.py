"""Schritt 6: Lagekarte eines Eisfalls zum Einzeichnen (Satellit, Wanderkarte, Schummerung, Hangneigung, Exposition).

Baut einen Ordner mit index.html + Bildern, der ohne Kachelserver läuft (Bilder liegen als Dateien daneben,
weil Artefakt-Seiten keine fremden Kacheln laden dürfen).

- Satellit: basemap.at Orthofoto (CC BY 4.0, basemap.at)
- Wanderkarte: OpenTopoMap (CC-BY-SA, Daten OpenStreetMap) + Waymarked Trails Wanderwege
- Schummerung, Hangneigung, Exposition: BEV-ALS-DTM 1 m (CC BY 4.0, BEV), auf das Web-Mercator-Gitter gerechnet
- Einzugsgebiet und Bäche aus out/uid_<UID>/ (01_einzugsgebiet.py)

Aufruf: python 06_karte_lage.py --uid 916 --dem "<IcePulse>/data/DEM/BEV_1m/mosaik/*.tif" --bbox 10.815,47.024,10.872,47.054
"""
import argparse, base64, glob, io, json, math, time, urllib.request
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from PIL import Image
from pyproj import Transformer

HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("--uid", type=int, required=True)
ap.add_argument("--dem", required=True)
ap.add_argument("--bbox", required=True, help="lon_min,lat_min,lon_max,lat_max")
ap.add_argument("--z-foto", type=int, default=17)
ap.add_argument("--z-karte", type=int, default=16)
a = ap.parse_args()
OUT = HERE / "out" / f"uid_{a.uid}"
KD = OUT / "karte_lage"; KD.mkdir(parents=True, exist_ok=True)
TC = HERE / "data" / "_kacheln"; TC.mkdir(parents=True, exist_ok=True)
lo0, la0, lo1, la1 = map(float, a.bbox.split(","))
UA = {"User-Agent": "Mozilla/5.0 (compatible; icefall-map-builder)"}
R = 6378137.0


def tile_xy(lon, lat, z):
    n = 2 ** z
    x = (lon + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def merc(lon, lat):
    return R * math.radians(lon), R * math.asinh(math.tan(math.radians(lat)))


def mosaic(url, z, name, sub=""):
    x0, y0 = tile_xy(lo0, la1, z); x1, y1 = tile_xy(lo1, la0, z)
    xs, ys = range(int(x0), int(x1) + 1), range(int(y0), int(y1) + 1)
    img = Image.new("RGBA", (256 * len(xs), 256 * len(ys)))
    for j, ty in enumerate(ys):
        for i, tx in enumerate(xs):
            f = TC / f"{name}_{z}_{tx}_{ty}.png"
            if not f.exists():
                u = url.format(z=z, x=tx, y=ty, s=sub)
                for k in range(4):
                    try:
                        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60) as q:
                            Image.open(io.BytesIO(q.read())).save(f); break
                    except Exception as e:
                        if k == 3: raise RuntimeError(f"{u}: {e}")
                        time.sleep(2 * (k + 1))
                time.sleep(0.1)
            img.paste(Image.open(f).convert("RGBA"), (256 * i, 256 * j))
    # Ausschnitt exakt auf die bbox
    px = lambda v, o: int(round((v - o) * 256))
    box = (px(x0, xs[0]), px(y0, ys[0]), px(x1, xs[0]), px(y1, ys[0]))
    return img.crop(box)


print("Orthofoto ...")
foto = mosaic("https://mapsneu.wien.gv.at/basemap/bmaporthofoto30cm/normal/google3857/{z}/{y}/{x}.jpeg", a.z_foto, "ortho")
foto.convert("RGB").save(KD / "satellit.jpg", quality=82, optimize=True)
print("Wanderkarte ...")
topo = mosaic("https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png", a.z_karte, "otm", sub="a")
wege = mosaic("https://tile.waymarkedtrails.org/hiking/{z}/{x}/{y}.png", a.z_karte, "wmt")
topo = Image.alpha_composite(topo, wege)
topo.convert("RGB").save(KD / "wanderkarte.jpg", quality=85, optimize=True)

# --- DGM auf Mercator-Gitter -----------------------------------------------------------------
W, H = 2400, int(round(2400 * (merc(lo1, la1)[1] - merc(lo1, la0)[1]) / (merc(lo1, la0)[0] - merc(lo0, la0)[0])))
mx0, my0 = merc(lo0, la0); mx1, my1 = merc(lo1, la1)
tr = rasterio.Affine((mx1 - mx0) / W, 0, mx0, 0, -(my1 - my0) / H, my1)
z = np.full((H, W), np.nan)
for f in sorted(glob.glob(a.dem)):
    with rasterio.open(f) as s:
        b = s.bounds
        t = Transformer.from_crs(s.crs, 3857, always_xy=True)
        bx, by = t.transform([b.left, b.right, b.left, b.right], [b.bottom, b.bottom, b.top, b.top])
        if max(bx) < mx0 or min(bx) > mx1 or max(by) < my0 or min(by) > my1:
            continue
        with WarpedVRT(s, crs="EPSG:3857", transform=tr, width=W, height=H, resampling=Resampling.bilinear,
                       nodata=np.nan, src_nodata=s.nodata) as v:
            d = v.read(1).astype("float64"); ok = np.isfinite(d) & ~np.isfinite(z) & (d > 0); z[ok] = d[ok]
print(f"DGM {W}x{H}, gültig {np.isfinite(z).mean():.1%}")
lat_c = math.radians((la0 + la1) / 2)
dx = tr.a * math.cos(lat_c)                       # echte Meter je Pixel
zz = np.where(np.isfinite(z), z, np.nanmean(z))
gy, gx = np.gradient(zz, dx)                      # gy: Zeilen nach Süden
slope = np.degrees(np.arctan(np.hypot(gx, gy)))
aspect = (np.degrees(np.arctan2(-gx, gy)) + 360) % 360   # 0 = N, 90 = O
az, alt = math.radians(315), math.radians(45)
# Lambert mit Licht aus NW: Normalenvektor direkt
nx_, ny_, nz_ = -gx, gy, np.ones_like(gx)
nrm = np.sqrt(nx_ ** 2 + ny_ ** 2 + 1)
hs = np.clip((nx_ * math.sin(az) * math.cos(alt) + ny_ * math.cos(az) * math.cos(alt) + nz_ * math.sin(alt)) / nrm, 0, 1)
hsg = (60 + 195 * hs).astype(np.uint8)
Image.fromarray(hsg).save(KD / "schummerung.jpg", quality=85, optimize=True)
shade = (0.55 + 0.45 * hs)[..., None]

# Hangneigung: Klassen wie in Lawinen-/Hangneigungskarten
cls = [(0, 25, (255, 255, 255)), (25, 30, (255, 241, 118)), (30, 35, (255, 180, 60)), (35, 40, (240, 90, 40)),
       (40, 45, (200, 30, 60)), (45, 55, (140, 40, 140)), (55, 91, (60, 40, 110))]
rgb = np.zeros((H, W, 3))
for lo, hi, c in cls:
    m = (slope >= lo) & (slope < hi); rgb[m] = c
Image.fromarray((rgb * shade).clip(0, 255).astype(np.uint8)).save(KD / "hangneigung.jpg", quality=85, optimize=True)

# Exposition: Farbkreis, flaches Gelände grau
import colorsys
lut = np.array([colorsys.hsv_to_rgb(h / 360, 0.75, 1.0) for h in range(360)]) * 255
rgb = lut[aspect.astype(int) % 360]
rgb[slope < 5] = (200, 200, 200)
Image.fromarray((rgb * shade).clip(0, 255).astype(np.uint8)).save(KD / "exposition.jpg", quality=85, optimize=True)

# Höhe als Int16 (Dezimeter) für die Anzeige beim Klick, auf 1/3 Auflösung
step = 3
zs = np.round(np.where(np.isfinite(z), z, 0)[::step, ::step]).astype("<i2")
(KD / "hoehe.json").write_text(json.dumps({"i16le_b64": base64.b64encode(zs.tobytes()).decode()}))

# --- Einzugsgebiet und Bäche als GeoJSON ---------------------------------------------------------
info = json.loads((OUT / "catchment_info.json").read_text(encoding="utf-8"))
geo = {"type": "FeatureCollection", "features": []}
with rasterio.open(OUT / "catchment_mask.tif") as s:
    m = s.read(1) == 1
    from rasterio.features import shapes
    t = Transformer.from_crs(s.crs, 4326, always_xy=True)
    for g, v in shapes(m.astype("uint8"), mask=m, transform=s.transform):
        ring = [list(map(lambda q: round(q, 6), t.transform(*p))) for p in g["coordinates"][0]]
        geo["features"].append({"type": "Feature", "properties": {"art": "einzugsgebiet"},
                                "geometry": {"type": "Polygon", "coordinates": [ring]}})
with rasterio.open(OUT / "flowacc_10m.tif") as s:
    acc = s.read(1); t = Transformer.from_crs(s.crs, 4326, always_xy=True)
    rr, cc = np.nonzero(acc >= 300)                # ab 3 ha
    xs, ys = rasterio.transform.xy(s.transform, rr, cc)
    lon, lat = t.transform(np.array(xs), np.array(ys))
    sel = (lon > lo0) & (lon < lo1) & (lat > la0) & (lat < la1)
    pts = [[round(float(x), 6), round(float(y), 6), round(float(acc[r, c]) * 1e-4, 3)]
           for x, y, r, c, k in zip(lon, lat, rr, cc, sel) if k]
meta = dict(uid=a.uid, name=info["name"], lat=info["lat"], lon=info["lon"], pour=[info["pour_lat"], info["pour_lon"], info["pour_z"]],
            area_km2=info["area_km2"], bbox=[lo0, la0, lo1, la1], hoehe=dict(w=int(zs.shape[1]), h=int(zs.shape[0])),
            geo=geo, bach=pts)
(KD / "daten.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
print("fertig:", KD)
