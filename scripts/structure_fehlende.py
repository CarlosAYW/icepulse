"""Routenstruktur (Wandneigung + Exposition für den Sonneneinstrahlungswinkel) für alle
Eisfälle nachrechnen, die noch keine haben.

Bisher stehen nur 133 Routen in data/derived/icefall_structure/icefall_structure_analysis.csv
(46 aus der Masterarbeit + 87 Tirol). Für alle anderen rechnet diagram_uid.R ohne
Wandgeometrie (Einstrahlungsfaktor 1). Dieses Skript ruft
analysis/icefall_structure/03_build_icefall_structure.R nur für die fehlenden UIDs auf
(in Österreich mit dem 1-m-Mosaik data/DEM/BEV_1m/mosaik/mosaik.vrt, sonst wie bisher
5-m-/EU-DEM) und hängt die Ergebnisse an. Bestehende Zeilen bleiben unverändert.

Aufruf aus dem IcePulse-Ordner:
    python scripts/structure_fehlende.py              # alle fehlenden
    python scripts/structure_fehlende.py --uids=866,869
    python scripts/structure_fehlende.py --trocken    # nur auflisten
    python scripts/structure_fehlende.py --uids=2,3 --ersetzen   # vorhandene neu rechnen
Braucht RSCRIPT_BIN (oder Rscript im PATH) und ICEFALL_DEM_DIR wie die anderen Skripte.
"""
from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROUTEN = ROOT / "data" / "Koordinaten_Wasserfaelle" / "eisklettern_links_entries_diff.csv"
OUT = ROOT / "data" / "derived" / "icefall_structure"
ANALYSIS, QA, GEOJSON = OUT / "icefall_structure_analysis.csv", OUT / "icefall_structure_qa.csv", OUT / "icefall_routes.geojson"
SKRIPT = ROOT / "analysis" / "icefall_structure" / "03_build_icefall_structure.R"


def uids(pfad: Path, delim=","):
    if not pfad.exists():
        return set()
    return {int(r["uid"]) for r in csv.DictReader(pfad.read_text(encoding="utf-8").splitlines(), delimiter=delim)
            if (r.get("uid") or "").strip().isdigit()}


def anhaengen(ziel: Path, neu: Path):
    """Zeilen aus neu (gleiche Kopfzeile) an ziel anhängen; ziel bleibt sonst byte-gleich."""
    if not neu.exists():
        return 0
    zeilen = neu.read_text(encoding="utf-8").splitlines()
    if len(zeilen) <= 1:
        return 0
    if not ziel.exists() or not ziel.read_text(encoding="utf-8").strip():
        shutil.copyfile(neu, ziel)
        return len(zeilen) - 1
    alt = ziel.read_text(encoding="utf-8")
    if alt.splitlines()[0] != zeilen[0]:
        sys.exit(f"Kopfzeile von {neu.name} passt nicht zu {ziel}")
    with open(ziel, "a", encoding="utf-8", newline="") as f:
        if not alt.endswith("\n"):
            f.write("\n")
        f.write("\n".join(zeilen[1:]) + "\n")
    return len(zeilen) - 1


def ersetzen(ziel: Path, neu: dict[int, str], alle_neu: set[int]):
    """Zeilen der UIDs in alle_neu ersetzen (an ihrer Stelle) bzw. entfernen; neue anhängen."""
    if not ziel.exists():
        return
    z = ziel.read_text(encoding="utf-8").splitlines()
    out, gesetzt = [z[0]], set()
    for l in z[1:]:
        k = l.split(",", 1)[0]
        u = int(k) if k.isdigit() else None
        if u in alle_neu:
            if u in neu and u not in gesetzt:
                out.append(neu[u]); gesetzt.add(u)
            continue
        out.append(l)
    out += [neu[u] for u in sorted(set(neu) - gesetzt)]
    ziel.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


def zeilen_nach_uid(p: Path) -> dict[int, str]:
    if not p.exists():
        return {}
    z = p.read_text(encoding="utf-8").splitlines()
    return {int(l.split(",", 1)[0]): l for l in z[1:] if l.split(",", 1)[0].isdigit()}


def main():
    args = sys.argv[1:]
    alle = uids(ROUTEN, ";")
    fertig = uids(ANALYSIS) | uids(QA)
    wahl = [a for a in args if a.startswith("--uids=")]
    neu_rechnen = "--ersetzen" in args
    if neu_rechnen and not wahl:
        sys.exit("--ersetzen nur zusammen mit --uids=")
    if wahl:
        ziel = {int(u) for u in wahl[0][7:].split(",") if u.strip()}
        ziel = sorted(ziel if neu_rechnen else ziel - fertig)
    else:
        ziel = sorted(alle - fertig)
    print(f"{len(alle)} Routen, {len(fertig)} mit Struktur (inkl. QA), {len(ziel)} zu rechnen.")
    if not ziel or "--trocken" in args:
        print(", ".join(map(str, ziel)))
        return

    rscript = os.environ.get("RSCRIPT_BIN") or shutil.which("Rscript") or "Rscript"
    with tempfile.TemporaryDirectory(prefix="structure_") as tmp:
        env = dict(os.environ, ICEFALL_STRUCTURE_OUT_DIR=tmp)
        # gleicher Cache wie der normale Lauf, damit Fenster nicht doppelt berechnet werden
        (Path(tmp) / "cache").mkdir()
        env["ICEFALL_STRUCTURE_CACHE_DIR"] = str(OUT / "cache")
        r = subprocess.run([rscript, str(SKRIPT), "--uids=" + ",".join(map(str, ziel))], cwd=ROOT, env=env)
        if r.returncode != 0:
            sys.exit(f"03_build_icefall_structure.R ist mit Fehler {r.returncode} abgebrochen; nichts übernommen.")
        tmp = Path(tmp)
        if neu_rechnen:
            na = zeilen_nach_uid(tmp / "icefall_structure_analysis.csv")
            nq = zeilen_nach_uid(tmp / "icefall_structure_qa.csv")
            ersetzen(ANALYSIS, na, set(ziel))
            ersetzen(QA, nq, set(ziel))
            n_a, n_q = len(na), len(nq)
        # nur UIDs übernehmen, die noch fehlen (Schutz gegen Doppelte)
        for name in ("icefall_structure_analysis.csv", "icefall_structure_qa.csv"):
            p = tmp / name
            if p.exists():
                z = p.read_text(encoding="utf-8").splitlines()
                if not z:
                    continue
                rows = [z[0]] + [l for l in z[1:] if l.split(",", 1)[0].isdigit() and int(l.split(",", 1)[0]) not in fertig]
                p.write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
        if not neu_rechnen:
            n_a = anhaengen(ANALYSIS, tmp / "icefall_structure_analysis.csv")
            n_q = anhaengen(QA, tmp / "icefall_structure_qa.csv")
        g_neu = tmp / "icefall_routes.geojson"
        if g_neu.exists():
            neu = json.loads(g_neu.read_text(encoding="utf-8"))
            if GEOJSON.exists():
                alt = json.loads(GEOJSON.read_text(encoding="utf-8"))
                weg = {f["properties"]["uid"] for f in neu["features"]}
                alt["features"] = [f for f in alt["features"] if f["properties"]["uid"] not in weg] + neu["features"]
            else:
                alt = neu
            GEOJSON.write_text(json.dumps(alt), encoding="utf-8", newline="\n")
    print(f"Übernommen: {n_a} Routen mit Struktur, {n_q} nur QA (Route nicht sicher erkannt).")


if __name__ == "__main__":
    main()
