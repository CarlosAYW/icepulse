"""1-m-Ausschnitte (uid_XXX.tif) in ein Mosaik ohne Überlappung einfügen.

Eingabe:  IcePulse/data/DEM/BEV_1m/dtm_1m/uid_*.tif  (3x3 km je Eisfall, Zwischendateien
          von dem_download.py)
Ausgabe:  IcePulse/data/DEM/BEV_1m/mosaik/DTM1m_N<n>E<e>.tif  (10x10 km, EPSG:3035)
          IcePulse/data/DEM/BEV_1m/mosaik/mosaik.vrt          (alle Kacheln)
          IcePulse/data/DEM/BEV_1m/mosaik/_quellen.json       (welche Ausschnitte schon drin sind)

Inkrementell: Nur Ausschnitte, die noch nicht in _quellen.json stehen, werden in die
bestehenden Kacheln eingefügt. Die alten Einzeldateien werden dafür nicht gebraucht.
Pixelraster wie bei BEV: Zellmitten auf ganzen Metern, Kanten auf x,5; Kacheln am
10-km-Raster. Wo sich Ausschnitte überlappen, sind die Werte identisch (gleiche Quelle);
vorhandene Werte im Mosaik bleiben, nur Lücken werden gefüllt.

Mit DEM_ZWISCHEN_LOESCHEN=1 werden die eingefügten uid_XXX.tif nach erfolgreichem
Einfügen und Prüfen gelöscht.
"""
from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

HIER = Path(__file__).resolve().parent
ICEPULSE = HIER.parents[1]
BEV = Path(os.environ.get("DEM_AUSGABE", ICEPULSE / "data" / "DEM" / "BEV_1m"))
QUELLE = BEV / "dtm_1m"
ZIEL = BEV / "mosaik"
JSON = ZIEL / "_quellen.json"
KACHEL = 10000                       # m
PARALLEL = int(os.environ.get("DEM_PARALLEL", "6"))   # je Prozess ~0,5 GB RAM
TIF_OPT = dict(driver="GTiff", compress="deflate", predictor=3, tiled=True,
               blockxsize=512, blockysize=512, BIGTIFF="IF_SAFER", NUM_THREADS="2")


def stand_lesen() -> dict:
    """{"uids": {dateiname: [l, b, r, t]}}. Liest auch das ältere Format (Kachel -> Quellen)."""
    if not JSON.exists():
        return {"uids": {}}
    d = json.loads(JSON.read_text(encoding="utf-8"))
    if "uids" in d:
        return d
    alt = {"uids": {}}
    for k, v in d.items():
        if k.startswith("_"):
            continue
        for eintrag in v:
            alt["uids"].setdefault(eintrag.split("|")[0], None)
    return alt


def im_mosaik() -> set[int]:
    """UIDs, deren Ausschnitt schon im Mosaik steckt (für dem_download.py)."""
    return {int(n[4:-4]) for n in stand_lesen()["uids"]}


def grenzen(p: Path):
    import rasterio
    with rasterio.open(p) as s:
        b = s.bounds
        assert s.crs.to_epsg() == 3035 and s.res == (1.0, 1.0), p
        assert (b.left - 0.5) % 1 == 0 and (b.top - 0.5) % 1 == 0, p
        return [b.left, b.bottom, b.right, b.top]


def kacheln_von(g):
    l, b, r, t = g
    for e in range(int((l + 0.5) // KACHEL) * KACHEL, int(r + 0.5), KACHEL):
        for n in range(int((b + 0.5) // KACHEL) * KACHEL, int(t + 0.5), KACHEL):
            yield f"N{n}E{e}", e, n


def einfuegen(name, e, n, quellen):
    """Bestehende Kachel laden (falls vorhanden), neue Ausschnitte in Lücken einsetzen."""
    import numpy as np
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.transform import from_origin
    from rasterio.windows import from_bounds

    x0, y0, x1, y1 = e - 0.5, n - 0.5, e + KACHEL - 0.5, n + KACHEL - 0.5
    ziel = np.full((KACHEL, KACHEL), np.nan, dtype="float32")
    pfad = ZIEL / f"DTM1m_{name}.tif"
    for p in ([pfad] if pfad.exists() else []) + list(quellen):
        with rasterio.open(p) as s:
            b = s.bounds
            bx0, by0, bx1, by1 = max(x0, b.left), max(y0, b.bottom), min(x1, b.right), min(y1, b.top)
            if bx0 >= bx1 or by0 >= by1:
                continue
            d = s.read(1, window=from_bounds(bx0, by0, bx1, by1, s.transform))
        c0, r0 = int(round(bx0 - x0)), int(round(y1 - by1))
        teil = ziel[r0:r0 + d.shape[0], c0:c0 + d.shape[1]]
        leer = np.isnan(teil)
        teil[leer] = d[leer]
    if np.isnan(ziel).all():
        return name, None
    zeilen = np.where(~np.isnan(ziel).all(axis=1))[0]
    spalten = np.where(~np.isnan(ziel).all(axis=0))[0]
    r0, r1, c0, c1 = zeilen[0], zeilen[-1] + 1, spalten[0], spalten[-1] + 1
    ziel = ziel[r0:r1, c0:c1]
    tmp = pfad.with_suffix(".part.tif")
    with rasterio.open(tmp, "w", height=ziel.shape[0], width=ziel.shape[1], count=1, dtype="float32",
                       crs="EPSG:3035", transform=from_origin(x0 + c0, y1 - r0, 1, 1),
                       nodata=float("nan"), **TIF_OPT) as dst:
        dst.write(ziel, 1)
        dst.build_overviews([4, 16], Resampling.average)
        dst.update_tags(QUELLE="BEV ALS DTM 1m, CC BY 4.0", EPSG="3035")
    tmp.replace(pfad)
    return name, pfad


def vrt_schreiben(teile):
    import rasterio
    import rasterio.crs
    infos = []
    for t in teile:
        with rasterio.open(t) as s:
            infos.append((t, s.bounds, s.width, s.height))
    xmin = min(b.left for _, b, *_ in infos); xmax = max(b.right for _, b, *_ in infos)
    ymin = min(b.bottom for _, b, *_ in infos); ymax = max(b.top for _, b, *_ in infos)
    W, H = int(round(xmax - xmin)), int(round(ymax - ymin))
    quellen = []
    for t, b, w, h in infos:
        xo, yo = int(round(b.left - xmin)), int(round(ymax - b.top))
        quellen.append(
            f'    <ComplexSource><SourceFilename relativeToVRT="1">{t.name}</SourceFilename>'
            f'<SourceBand>1</SourceBand><SrcRect xOff="0" yOff="0" xSize="{w}" ySize="{h}"/>'
            f'<DstRect xOff="{xo}" yOff="{yo}" xSize="{w}" ySize="{h}"/><NODATA>nan</NODATA></ComplexSource>')
    wkt = rasterio.crs.CRS.from_epsg(3035).to_wkt()
    tmp = ZIEL / "mosaik.vrt.part"
    tmp.write_text(
        f'<VRTDataset rasterXSize="{W}" rasterYSize="{H}">\n  <SRS>{wkt}</SRS>\n'
        f'  <GeoTransform>{xmin}, 1, 0, {ymax}, 0, -1</GeoTransform>\n'
        f'  <VRTRasterBand dataType="Float32" band="1">\n    <NoDataValue>nan</NoDataValue>\n'
        + "\n".join(quellen) + "\n  </VRTRasterBand>\n</VRTDataset>\n", encoding="utf-8")
    tmp.replace(ZIEL / "mosaik.vrt")


def gleich_wie_mosaik(p: Path) -> bool:
    """Steckt der Ausschnitt mit identischen Werten im Mosaik?"""
    import numpy as np
    import rasterio
    from rasterio.windows import from_bounds
    with rasterio.open(p) as s, rasterio.open(ZIEL / "mosaik.vrt") as v:
        a = s.read(1)
        b = v.read(1, window=from_bounds(*s.bounds, v.transform), boundless=True, fill_value=np.nan)
    return a.shape == b.shape and np.array_equal(a, b, equal_nan=True)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ZIEL.mkdir(parents=True, exist_ok=True)
    stand = stand_lesen()
    alle = sorted(QUELLE.glob("uid_*.tif")) if QUELLE.is_dir() else []
    neu = [p for p in alle if p.name not in stand["uids"] or not stand["uids"][p.name]]
    print(f"{len(alle)} Ausschnitte in dtm_1m, {len(stand['uids'])} schon im Mosaik verbucht.")

    zuordnung: dict[str, dict] = {}
    grenzen_neu = {}
    for p in neu:
        g = grenzen(p)
        grenzen_neu[p.name] = g
        for name, e, n in kacheln_von(g):
            zuordnung.setdefault(name, dict(e=e, n=n, quellen=[]))["quellen"].append(p)
    print(f"{len(neu)} Ausschnitte einzufügen, {len(zuordnung)} Kacheln betroffen.")

    with ProcessPoolExecutor(PARALLEL) as ex:
        fut = {ex.submit(einfuegen, k, v["e"], v["n"], v["quellen"]): k for k, v in zuordnung.items()}
        for i, f in enumerate(as_completed(fut), 1):
            name, pfad = f.result()
            print(f"  {i:3d}/{len(zuordnung)}  {name}  {'leer' if pfad is None else 'ok'}")

    teile = sorted(ZIEL.glob("DTM1m_N*E*.tif"))
    teile = [t for t in teile if not t.name.endswith(".part.tif")]
    if teile:
        vrt_schreiben(teile)
    stand["uids"].update(grenzen_neu)
    JSON.write_text(json.dumps(stand, indent=1), encoding="utf-8")

    mb = sum(p.stat().st_size for p in teile) / 1e6
    print(f"\nMosaik: {len(teile)} Kacheln, {mb:,.0f} MB, {len(stand['uids'])} Ausschnitte -> {ZIEL / 'mosaik.vrt'}")

    if os.environ.get("DEM_ZWISCHEN_LOESCHEN") and alle:
        geloescht = 0
        for p in alle:
            if p.name in stand["uids"] and gleich_wie_mosaik(p):
                p.unlink()
                geloescht += 1
            else:
                print(f"  NICHT gelöscht (weicht vom Mosaik ab): {p.name}")
        print(f"{geloescht} Zwischendateien gelöscht.")


if __name__ == "__main__":
    main()
