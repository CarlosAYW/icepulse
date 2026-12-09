"""Fließwege aus dem 1-m-DGM (BEV-Mosaik) je Eisfall: wie viel Fläche entwässert über den Eisfall?

Läuft nur mit numpy (keine GDAL nötig): liest die GeoTIFF-Kacheln (Deflate, Float-Predictor)
selbst, mittelt auf 5 m, rechnet D8-Abflussakkumulation in einem Fenster von ±2 km und
gibt je Punkt die größte Einzugsfläche im Umkreis von 15/30/50 m aus, dazu die Hangneigung
an diesen Zellen.

Aufruf: python3 06_dgm_fliesswege.py <mosaik-ordner> <punkte_3035.json> <ausgabe.json>
Punkte: [[uid, x, y], ...] in EPSG:3035 (wie die Kacheln DTM1m_N<y>E<x>.tif).
"""
import json
import os
import struct
import sys
import time
import zlib

import numpy as np

MOS, PTS, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
RES = 5          # Zielauflösung m
HALB = 1200      # Fensterhalbbreite m (Einzugsgebiete > ~1 km² sind ohnehin Bäche)
RADIEN = (15, 30, 50)
ZEITLIMIT = float(os.environ.get("ZEITLIMIT", "1e9"))  # s, für Läufe in Etappen

_cache = {}


def tiff_info(path):
    if path in _cache:
        return _cache[path]
    with open(path, "rb") as fh:
        b = fh.read()
    bo = "<" if b[:2] == b"II" else ">"
    off = struct.unpack(bo + "I", b[4:8])[0]
    n = struct.unpack(bo + "H", b[off:off + 2])[0]
    tags = {}
    sz = {3: 2, 4: 4, 12: 8, 2: 1, 16: 8}
    fmt = {3: "H", 4: "I", 12: "d", 16: "Q"}
    for i in range(n):
        t, ty, c, v = struct.unpack(bo + "HHII", b[off + 2 + 12 * i:off + 14 + 12 * i])
        if ty == 2:
            continue
        if sz[ty] * c <= 4:
            raw = b[off + 10 + 12 * i:off + 10 + 12 * i + sz[ty] * c]
        else:
            raw = b[v:v + sz[ty] * c]
        tags[t] = struct.unpack(bo + fmt[ty] * c, raw)
    info = dict(b=b, bo=bo, W=tags[256][0], H=tags[257][0], tw=tags[322][0], th=tags[323][0],
                offs=tags[324], cnts=tags[325], comp=tags[259][0], pred=tags.get(317, (1,))[0],
                sx=tags[33550][0], sy=tags[33550][1], x0=tags[33922][3], y0=tags[33922][4],
                nodata=None)
    assert info["comp"] == 8 and info["pred"] in (1, 3)
    _cache.clear()
    _cache[path] = info
    return info


def read_tile(info, k):
    tw, th = info["tw"], info["th"]
    raw = zlib.decompress(info["b"][info["offs"][k]:info["offs"][k] + info["cnts"][k]])
    a = np.frombuffer(raw, dtype=np.uint8).reshape(th, tw * 4)
    if info["pred"] == 3:
        a = np.cumsum(a, axis=1, dtype=np.uint8)
        a = a.reshape(th, 4, tw).transpose(0, 2, 1)  # Byte-Ebenen, höchstwertiges Byte zuerst
        if info["bo"] == "<":
            a = a[:, :, ::-1]
        return np.ascontiguousarray(a).view("<f4").reshape(th, tw)
    return a.view(info["bo"] + "f4").reshape(th, tw)


def window(xc, yc):
    """DGM-Ausschnitt um (xc, yc), auf RES gemittelt. NaN wo keine Daten."""
    n = int(2 * HALB / RES)
    out = np.full((n, n), np.nan, dtype=np.float32)
    xmin, ymax = xc - HALB, yc + HALB
    for ty in range(int((yc - HALB) // 10000), int((yc + HALB) // 10000) + 1):
        for tx in range(int((xc - HALB) // 10000), int((xc + HALB) // 10000) + 1):
            p = os.path.join(MOS, f"DTM1m_N{ty * 10000}E{tx * 10000}.tif")
            if not os.path.exists(p):
                continue
            inf = tiff_info(p)
            # Pixelbereich der Kachel im Fenster
            c0 = max(0, int((xmin - inf["x0"]) / inf["sx"]))
            c1 = min(inf["W"], int((xmin + 2 * HALB - inf["x0"]) / inf["sx"]))
            r0 = max(0, int((inf["y0"] - ymax) / inf["sy"]))
            r1 = min(inf["H"], int((inf["y0"] - (ymax - 2 * HALB)) / inf["sy"]))
            if c1 <= c0 or r1 <= r0:
                continue
            ntx = (inf["W"] + inf["tw"] - 1) // inf["tw"]
            blk = np.full((r1 - r0, c1 - c0), np.nan, dtype=np.float32)
            for tr in range(r0 // inf["th"], (r1 - 1) // inf["th"] + 1):
                for tc in range(c0 // inf["tw"], (c1 - 1) // inf["tw"] + 1):
                    t = read_tile(inf, tr * ntx + tc)
                    rr0, cc0 = tr * inf["th"], tc * inf["tw"]
                    a0, a1 = max(r0, rr0), min(r1, rr0 + inf["th"])
                    b0, b1 = max(c0, cc0), min(c1, cc0 + inf["tw"])
                    blk[a0 - r0:a1 - r0, b0 - c0:b1 - c0] = t[a0 - rr0:a1 - rr0, b0 - cc0:b1 - cc0]
            blk[(blk < -1000) | (blk > 5000)] = np.nan
            # auf RES mitteln
            f = int(round(RES / inf["sx"]))
            gx0 = inf["x0"] + c0 * inf["sx"]
            gy0 = inf["y0"] - r0 * inf["sy"]
            oc = int(round((gx0 - xmin) / RES))
            orow = int(round((ymax - gy0) / RES))
            hh, ww = blk.shape[0] // f, blk.shape[1] // f
            if hh == 0 or ww == 0:
                continue
            m = np.nanmean(blk[:hh * f, :ww * f].reshape(hh, f, ww, f), axis=(1, 3))
            a0, b0 = max(0, orow), max(0, oc)
            a1, b1 = min(n, orow + hh), min(n, oc + ww)
            if a1 > a0 and b1 > b0:
                sub = m[a0 - orow:a1 - orow, b0 - oc:b1 - oc]
                tgt = out[a0:a1, b0:b1]
                ok = ~np.isnan(sub)
                tgt[ok] = sub[ok]
    return out


def d8_accum(z):
    """D8-Abflussakkumulation in Zellen (einfache Version ohne Senkenfüllung)."""
    n0, n1 = z.shape
    zz = np.where(np.isnan(z), np.inf, z)
    best = np.zeros(z.shape, dtype=np.float32)
    rec = np.full(z.shape, -1, dtype=np.int64)
    idx = np.arange(z.size).reshape(z.shape)
    for dr, dc in ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)):
        dist = RES * (1.4142 if dr and dc else 1.0)
        sh = np.full(z.shape, np.inf, dtype=np.float64)
        ish = np.full(z.shape, -1, dtype=np.int64)
        rs = slice(max(0, dr), n0 + min(0, dr)); rt = slice(max(0, -dr), n0 + min(0, -dr))
        cs = slice(max(0, dc), n1 + min(0, dc)); ct = slice(max(0, -dc), n1 + min(0, -dc))
        sh[rt, ct] = zz[rs, cs]
        ish[rt, ct] = idx[rs, cs]
        slope = (zz - sh) / dist
        better = (slope > best) & np.isfinite(slope)
        best = np.where(better, slope, best)
        rec = np.where(better, ish, rec)
    order = np.argsort(-zz, axis=None, kind="stable")
    acc = np.ones(z.size, dtype=np.float64)
    acc[~np.isfinite(zz.ravel())] = 0
    r = rec.ravel()
    for i in order:
        j = r[i]
        if j >= 0:
            acc[j] += acc[i]
    return acc.reshape(z.shape) * RES * RES, np.degrees(np.arctan(best))


def main():
    pts = json.load(open(PTS))
    res = {}
    if os.path.exists(OUT):
        res = json.load(open(OUT))
    t0 = time.time()
    for k, (uid, x, y) in enumerate(pts):
        if str(uid) in res:
            continue
        if time.time() - t0 > ZEITLIMIT:
            break
        z = window(x, y)
        n = z.shape[0]
        c = n // 2
        if np.isnan(z[c - 10:c + 10, c - 10:c + 10]).all():
            res[str(uid)] = None
            continue
        acc, slp = d8_accum(z)
        rr, cc = np.mgrid[0:n, 0:n]
        dd = np.hypot(rr - c, cc - c) * RES
        o = {"z": float(np.nanmean(z[c - 1:c + 2, c - 1:c + 2])), "luecke": float(np.isnan(z).mean())}
        for R in RADIEN:
            m = dd <= R
            a = np.where(m, acc, 0)
            i = np.unravel_index(np.argmax(a), a.shape)
            o[f"A{R}"] = round(float(a[i]) / 1e6, 5)        # km²
            o[f"s{R}"] = round(float(slp[i]), 1)             # Gefälle der Fließrichtung dort, °
            o[f"z{R}"] = round(float(z[i]), 1)
            o[f"d{R}"] = round(float(dd[i]), 1)
            # steilster Abschnitt mit nennenswerter Fläche (>= 0,01 km²)
            mm = m & (acc >= 1e4)
            o[f"smax{R}"] = round(float(slp[mm].max()), 1) if mm.any() else None
            # nur Zellen auf etwa gleicher Höhe wie der Eisfall (±15 m):
            # Schluchtbach tief unter dem Eisfall zählt dann nicht
            mg = m & (np.abs(z - o["z"]) <= 15)
            ag = np.where(mg, acc, 0)
            o[f"Ag{R}"] = round(float(ag.max()) / 1e6, 5)
        # mittlere Neigung im 30-m-Umkreis (Wand oder Talboden?)
        o["A0"] = round(float(acc[c - 1:c + 2, c - 1:c + 2].max()) / 1e6, 5)
        o["neig30"] = round(float(np.nanmean(slp[dd <= 30])), 1)
        # Ausschnitt ±100 m (5-m-Raster) für Nachauswertung: Höhe und Fläche
        h = int(100 / RES)
        o["patch_z"] = np.round(z[c - h:c + h + 1, c - h:c + h + 1], 1).tolist()
        o["patch_a"] = np.round(acc[c - h:c + h + 1, c - h:c + h + 1] / 1e6, 5).tolist()
        res[str(uid)] = o
        if k % 10 == 0:
            json.dump(res, open(OUT, "w"))
            print(k, len(pts), round(time.time() - t0), flush=True)
    json.dump(res, open(OUT, "w"))
    print("stand", len(res), "von", len(pts), flush=True)


if __name__ == "__main__":
    main()
