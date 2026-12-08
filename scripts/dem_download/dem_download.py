"""BEV ALS-Geländemodell (DTM) für alle Eisfälle in Österreich herunterladen.

Standard: nur die 1-m-Ausschnitte. Die 10-m-Umgebung ist abgeschaltet (MIT_10M = False),
weil für den Horizont schon DGM_AT_5m_epsg31287.tif vorhanden ist.

IcePulse-Fassung: liest data/Koordinaten_Wasserfaelle/eisklettern_links_entries_diff.csv
und schreibt nach data/DEM/BEV_1m. Schon im Mosaik (data/DEM/BEV_1m/mosaik, siehe dem_mosaik.py) enthaltene Eisfälle werden
ebenfalls übersprungen; neue Ausschnitte landen als Zwischendateien in dtm_1m und werden
danach von dem_mosaik.py ins Mosaik eingefügt.
Trockenlauf ohne Download: Umgebungsvariable DEM_TROCKENLAUF=1.

Pro Eisfall:  1 m DTM, Quadrat mit +-RADIUS_1M_M um den Punkt  -> BEV_1m/dtm_1m/uid_XXX.tif
Umgebung:     10 m DTM, alle 50-km-Kacheln, die ein Kreis von RADIUS_10M_M um
              irgendeinen Eisfall berührt (für Horizont/Sonne)  -> daten/dtm_10m/*.tif + dtm_10m.vrt

Quelle: BEV, ALS DTM Höhenraster 1 m, EPSG:3035, CC BY 4.0 (Namensnennung: BEV).
Die BEV-Dateien sind Cloud-optimierte GeoTIFFs: es werden nur die benötigten
Ausschnitte geladen, nicht die ganzen Kacheln (je bis zu 7 GB).
Schon vorhandene Dateien werden übersprungen; ein Abbruch kann also einfach
neu gestartet werden.
"""
from __future__ import annotations

import csv
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

# ---------------------------------------------------------------- Einstellungen
HIER = Path(__file__).resolve().parent
ICEPULSE = HIER.parents[1]                      # IcePulse/scripts/dem_download -> IcePulse
EISFAELLE_CSV = ICEPULSE / "data" / "Koordinaten_Wasserfaelle" / "eisklettern_links_entries_diff.csv"
import os
AUSGABE = Path(os.environ.get("DEM_AUSGABE", ICEPULSE / "data" / "DEM" / "BEV_1m"))

RADIUS_1M_M = 1500      # halbe Kantenlänge des 1-m-Ausschnitts (deckt das 1400-m-CAP-Fenster)
RADIUS_10M_M = 20000    # Umkreis für den Horizont (10 m)
AUFLOESUNG_GROB = 10    # m
MIT_10M = False         # 10-m-Umgebung laden? (aus: dafür gibt es schon DGM_AT_5m_epsg31287.tif)
PARALLEL = 4            # gleichzeitige Downloads

STICHTAG_FALLBACK = "20250915"
KATALOG = "https://data.bev.gv.at/geonetwork/srv/api/search/records/_search"
URL_MUSTER = "https://data.bev.gv.at/download/ALS/DTM/{datum}/ALS_DTM_CRS3035RES50000m{kachel}.tif"
KACHEL = 50000

GDAL_OPT = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="5",
                GDAL_HTTP_RETRY_DELAY="3", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
                GDAL_HTTP_MULTIRANGE="YES", GDAL_CACHEMAX="512")
os.environ.update(GDAL_OPT)   # gilt auch in den Download-Threads
TIF_OPT = dict(driver="GTiff", compress="deflate", predictor=3, tiled=True,
               blockxsize=256, blockysize=256, BIGTIFF="IF_SAFER")


def abhaengigkeiten():
    try:
        import rasterio  # noqa: F401
        import pyproj  # noqa: F401
    except ImportError:
        import subprocess
        print("Installiere rasterio und pyproj ...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "rasterio", "pyproj"])


# ---------------------------------------------------------------- BEV-Katalog
def kacheln_aus_katalog() -> dict[str, str]:
    """{Kachelname: URL der neuesten Version}. Ohne Netz zum Katalog: fester Stichtag."""
    import re
    abfrage = {"size": 2000, "_source": ["resourceTitleObject.default", "link"],
               "query": {"query_string": {"query": 'resourceTitleObject.default:"ALS DTM"'}}}
    try:
        req = urllib.request.Request(KATALOG, data=json.dumps(abfrage).encode(),
                                     headers={"Content-Type": "application/json",
                                              "Accept": "application/json"})
        d = json.load(urllib.request.urlopen(req, timeout=60))
    except Exception as e:  # noqa: BLE001
        print(f"Katalog nicht erreichbar ({e}); nehme Stichtag {STICHTAG_FALLBACK}.")
        return {}
    beste: dict[str, tuple[str, str]] = {}
    for h in d["hits"]["hits"]:
        titel = h["_source"]["resourceTitleObject"]["default"]
        m = re.search(r"ALS DTM CRS3035RES50000m(N\d+E\d+).*Stichtag (\d\d)\.(\d\d)\.(\d{4})", titel)
        if not m:
            continue
        datum = m.group(4) + m.group(3) + m.group(2)
        urls = [l["urlObject"]["default"] for l in h["_source"].get("link", [])
                if l["urlObject"]["default"].endswith(".tif") and "/download/ALS/DTM/" in l["urlObject"]["default"]]
        if urls and datum > beste.get(m.group(1), ("", ""))[0]:
            beste[m.group(1)] = (datum, urls[0])
    return {k: v[1] for k, v in beste.items()}


def kachel_von(x: float, y: float) -> str:
    e = int(x // KACHEL) * KACHEL
    n = int(y // KACHEL) * KACHEL
    return f"N{n}E{e}"


def kachel_grenzen(name: str):
    n = int(name[1:name.index("E")])
    e = int(name[name.index("E") + 1:])
    return e, n, e + KACHEL, n + KACHEL


# ---------------------------------------------------------------- Eisfälle
def eisfaelle_lesen():
    from pyproj import Transformer
    roh = EISFAELLE_CSV.read_bytes()
    try:
        text = roh.decode("utf-8")
    except UnicodeDecodeError:
        text = roh.decode("cp1252")
    tr = Transformer.from_crs(4326, 3035, always_xy=True)
    out = []
    for r in csv.DictReader(text.splitlines(), delimiter=";"):
        try:
            lat = float(r["latitude"].replace(",", "."))
            lon = float(r["longitude"].replace(",", "."))
            uid = int(r["uid"])
        except (ValueError, KeyError, TypeError):
            continue
        x, y = tr.transform(lon, lat)
        out.append(dict(uid=uid, name=r.get("name", ""), lat=lat, lon=lon, x=x, y=y))
    return out


# ---------------------------------------------------------------- Lesen
def ausschnitt(urls: dict[str, str], x0, y0, x1, y1, res):
    """Liest das Rechteck x0..x1 / y0..y1 (Pixelkanten, EPSG:3035) mit Auflösung res (m).

    Die BEV-Zellmitten liegen auf ganzen Metern, die Kanten also auf x,5. Aufrufer
    übergeben deshalb Kanten auf x,5; dann passt jeder 1-m-Pixel genau auf die Quelle.
    Ausschnitte über Kachelgrenzen werden aus mehreren Kacheln zusammengesetzt.
    """
    import numpy as np
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.transform import from_origin
    from rasterio.windows import from_bounds

    breite = int(round((x1 - x0) / res))
    hoehe = int(round((y1 - y0) / res))
    ziel = np.full((hoehe, breite), np.nan, dtype="float32")
    namen = {kachel_von(x + 0.5, y + 0.5) for x in (x0, x1 - 1) for y in (y0, y1 - 1)}
    for name in sorted(namen):
        url = urls.get(name)
        if not url:
            continue
        ke0, kn0, ke1, kn1 = (v - 0.5 for v in kachel_grenzen(name))   # Kachel in Kantenkoordinaten
        bx0, by0, bx1, by1 = max(x0, ke0), max(y0, kn0), min(x1, ke1), min(y1, kn1)
        if bx0 >= bx1 or by0 >= by1:
            continue
        c0 = int(round((bx0 - x0) / res)); c1 = int(round((bx1 - x0) / res))
        r0 = int(round((y1 - by1) / res)); r1 = int(round((y1 - by0) / res))
        with rasterio.open("/vsicurl/" + url) as src:
            fenster = from_bounds(bx0, by0, bx1, by1, src.transform)
            daten = src.read(1, window=fenster, out_shape=(r1 - r0, c1 - c0),
                             resampling=Resampling.average if res > 1 else Resampling.nearest,
                             masked=True, boundless=True, fill_value=src.nodata)
        ziel[r0:r1, c0:c1] = daten.filled(np.nan).astype("float32")
    return ziel, from_origin(x0, y1, res, res)


def vrt_schreiben(pfad: Path, teile: list[Path]):
    """Einfaches GDAL-VRT-Mosaik aus gleich aufgelösten, ausgerichteten 10-m-Kacheln."""
    import rasterio
    infos = []
    for t in teile:
        with rasterio.open(t) as s:
            infos.append((t, s.bounds, s.width, s.height, s.res[0]))
    res = infos[0][4]
    xmin = min(b.left for _, b, *_ in infos); xmax = max(b.right for _, b, *_ in infos)
    ymin = min(b.bottom for _, b, *_ in infos); ymax = max(b.top for _, b, *_ in infos)
    W = int(round((xmax - xmin) / res)); H = int(round((ymax - ymin) / res))
    quellen = []
    for t, b, w, h, _ in infos:
        xo = int(round((b.left - xmin) / res)); yo = int(round((ymax - b.top) / res))
        quellen.append(
            f'    <ComplexSource><SourceFilename relativeToVRT="1">{t.parent.name}/{t.name}</SourceFilename>'
            f'<SourceBand>1</SourceBand><SrcRect xOff="0" yOff="0" xSize="{w}" ySize="{h}"/>'
            f'<DstRect xOff="{xo}" yOff="{yo}" xSize="{w}" ySize="{h}"/><NODATA>nan</NODATA></ComplexSource>')
    import rasterio.crs
    wkt = rasterio.crs.CRS.from_epsg(3035).to_wkt()
    pfad.write_text(
        f'<VRTDataset rasterXSize="{W}" rasterYSize="{H}">\n'
        f'  <SRS>{wkt}</SRS>\n'
        f'  <GeoTransform>{xmin}, {res}, 0, {ymax}, 0, {-res}</GeoTransform>\n'
        f'  <VRTRasterBand dataType="Float32" band="1">\n    <NoDataValue>nan</NoDataValue>\n'
        + "\n".join(quellen) + "\n  </VRTRasterBand>\n</VRTDataset>\n", encoding="utf-8")


def schreiben(pfad: Path, daten, trafo):
    import rasterio
    tmp = pfad.with_suffix(".part.tif")
    with rasterio.open(tmp, "w", height=daten.shape[0], width=daten.shape[1], count=1,
                       dtype="float32", crs="EPSG:3035", transform=trafo, nodata=float("nan"),
                       **TIF_OPT) as dst:
        dst.write(daten, 1)
        dst.update_tags(QUELLE="BEV ALS DTM 1m, CC BY 4.0", EPSG="3035")
    tmp.replace(pfad)


def mit_wiederholung(fn, *a, versuche=4):
    for i in range(versuche):
        try:
            return fn(*a)
        except Exception as e:  # noqa: BLE001
            if i == versuche - 1:
                raise
            print(f"   Fehler ({e}); neuer Versuch in {10 * (i + 1)} s")
            time.sleep(10 * (i + 1))


# ---------------------------------------------------------------- Ablauf
def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    abhaengigkeiten()
    import numpy as np
    import rasterio

    trocken = bool(os.environ.get("DEM_TROCKENLAUF"))
    d1 = AUSGABE / "dtm_1m"
    if not trocken:
        d1.mkdir(parents=True, exist_ok=True)
    d10 = AUSGABE / "dtm_10m"
    if MIT_10M:
        d10.mkdir(parents=True, exist_ok=True)

    urls = kacheln_aus_katalog()
    eis = eisfaelle_lesen()
    if not urls:
        namen = {kachel_von(e["x"], e["y"]) for e in eis}
        urls = {n: URL_MUSTER.format(datum=STICHTAG_FALLBACK, kachel=n) for n in namen}
    print(f"{len(urls)} BEV-Kacheln im Katalog, {len(eis)} Eisfälle in der Liste.")

    in_at = [e for e in eis if kachel_von(e["x"], e["y"]) in urls]
    print(f"{len(in_at)} Eisfälle liegen in einer BEV-Kachel "
          f"({len(eis) - len(in_at)} außerhalb, z. B. Ausland).")
    if os.environ.get("DEM_TEST_UIDS"):          # nur zum Testen: DEM_TEST_UIDS=1,2
        nur = {int(u) for u in os.environ["DEM_TEST_UIDS"].split(",")}
        in_at = [e for e in in_at if e["uid"] in nur]

    from dem_mosaik import im_mosaik          # gleiche Ordner-Logik wie das Mosaik
    schon_im_mosaik = im_mosaik()

    def vorhanden(e):
        name = f"uid_{e['uid']:03d}.tif"
        if e["uid"] in schon_im_mosaik:
            return "vorhanden (Mosaik)"
        if (d1 / name).exists():
            return "vorhanden"
        return None

    if trocken:
        neu = [e for e in in_at if vorhanden(e) is None]
        mos = sum(vorhanden(e) == "vorhanden (Mosaik)" for e in in_at)
        print(f"Trockenlauf: {len(in_at)} Eisfälle in BEV-Kacheln, {mos} schon im Mosaik, "
              f"{len(in_at) - len(neu) - mos} schon als Einzeldatei, {len(neu)} würden geladen:")
        for e in sorted(neu, key=lambda e: e["uid"]):
            print(f"  uid {e['uid']:3d}  {e['name']}")
        return

    # ---- welche Kacheln werden gebraucht -> Liste schreiben
    k1 = sorted({kachel_von(e["x"], e["y"]) for e in in_at})
    k10 = set()
    for e in in_at:
        for n in urls:
            ke0, kn0, ke1, kn1 = kachel_grenzen(n)
            dx = max(ke0 - e["x"], 0, e["x"] - ke1)
            dy = max(kn0 - e["y"], 0, e["y"] - kn1)
            if dx * dx + dy * dy <= RADIUS_10M_M ** 2:
                k10.add(n)
    k10 = sorted(k10)
    with open(AUSGABE / "kacheln.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["kachel", "eisfaelle", "fuer_1m", "fuer_10m", "url"])
        for n in sorted(set(k1) | set(k10)):
            anz = sum(kachel_von(e["x"], e["y"]) == n for e in in_at)
            w.writerow([n, anz, n in k1, n in k10, urls[n]])
    print(f"Kacheln: {len(k1)} enthalten Eisfälle (1 m), {len(k10)} für den 10-m-Horizont "
          f"-> {AUSGABE / 'kacheln.csv'}")

    if os.environ.get("DEM_NUR_LISTE"):
        return

    # ---- 10 m: je Kachel ein ganzer 10-m-Raster (nur wenn MIT_10M)
    if not MIT_10M:
        k10 = []
    if k10:
        print(f"\n10-m-Raster für {len(k10)} Kacheln ...")
    def job10(n):
        ziel = d10 / f"DTM10m_{n}.tif"
        if ziel.exists():
            return n, "vorhanden"
        e0, n0, e1, n1 = kachel_grenzen(n)
        daten, trafo = mit_wiederholung(ausschnitt, {n: urls[n]}, e0 - 0.5, n0 - 0.5,
                                        e1 - 0.5, n1 - 0.5, AUFLOESUNG_GROB)
        if np.isnan(daten).all():
            return n, "leer"
        schreiben(ziel, daten, trafo)
        return n, "ok"

    with ThreadPoolExecutor(PARALLEL) as ex:
        fut = [ex.submit(job10, n) for n in k10]
        for i, f in enumerate(as_completed(fut), 1):
            n, s = f.result()
            print(f"  {i:3d}/{len(k10)}  {n}  {s}")

    teile = sorted(d10.glob("DTM10m_*.tif")) if d10.exists() else []
    if teile and MIT_10M:
        vrt_schreiben(AUSGABE / "dtm_10m.vrt", teile)
        print(f"  Mosaik: {AUSGABE / 'dtm_10m.vrt'}")

    # ---- 1 m: je Eisfall ein Ausschnitt
    print(f"\n1-m-Ausschnitte (+-{RADIUS_1M_M} m) für {len(in_at)} Eisfälle ...")
    status = {}
    def job1(e):
        ziel = d1 / f"uid_{e['uid']:03d}.tif"
        v = vorhanden(e)
        if v:
            return e["uid"], v
        cx = round(e["x"]); cy = round(e["y"])          # Zellmitte der Quelle (ganze Meter)
        r = RADIUS_1M_M + 0.5
        daten, trafo = mit_wiederholung(ausschnitt, urls, cx - r, cy - r, cx + r, cy + r, 1)
        h, w = daten.shape
        if np.isnan(daten[h // 2, w // 2]):
            return e["uid"], "keine Daten am Punkt (außerhalb Österreich?)"
        schreiben(ziel, daten, trafo)
        return e["uid"], "ok"

    with ThreadPoolExecutor(PARALLEL) as ex:
        fut = {ex.submit(job1, e): e for e in in_at}
        for i, f in enumerate(as_completed(fut), 1):
            e = fut[f]
            try:
                uid, s = f.result()
            except Exception as err:  # noqa: BLE001
                uid, s = e["uid"], f"FEHLER: {err}"
            status[uid] = s
            print(f"  {i:3d}/{len(in_at)}  uid {uid:3d}  {s}")

    with open(AUSGABE / "eisfaelle_status.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["uid", "name", "latitude", "longitude", "x_3035", "y_3035", "kachel", "status"])
        for e in eis:
            n = kachel_von(e["x"], e["y"])
            s = status.get(e["uid"], "außerhalb der BEV-Kacheln")
            w.writerow([e["uid"], e["name"], e["lat"], e["lon"], round(e["x"], 1), round(e["y"], 1), n, s])

    fehler = [u for u, s in status.items() if s.startswith("FEHLER")]
    print(f"\nFertig. Ausgabe in {AUSGABE}")
    if fehler:
        print(f"{len(fehler)} Eisfälle mit Fehler - einfach nochmal starten, fertige werden übersprungen.")


if __name__ == "__main__":
    main()
