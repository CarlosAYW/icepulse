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


def main():
    args = sys.argv[1:]
    alle = uids(ROUTEN, ";")
    fertig = uids(ANALYSIS) | uids(QA)
    wahl = [a for a in args if a.startswith("--uids=")]
    if wahl:
        ziel = sorted({int(u) for u in wahl[0][7:].split(",") if u.strip()} - fertig)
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
        # nur UIDs übernehmen, die noch fehlen (Schutz gegen Doppelte)
        for name in ("icefall_structure_analysis.csv", "icefall_structure_qa.csv"):
            p = tmp / name
            if p.exists():
                z = p.read_text(encoding="utf-8").splitlines()
                if not z:
                    continue
                rows = [z[0]] + [l for l in z[1:] if l.split(",", 1)[0].isdigit() and int(l.split(",", 1)[0]) not in fertig]
                p.write_text("\n".join(rows) + "\n", encoding="utf-8")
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
            GEOJSON.write_text(json.dumps(alt), encoding="utf-8")
    print(f"Übernommen: {n_a} Routen mit Struktur, {n_q} nur QA (Route nicht sicher erkannt).")


if __name__ == "__main__":
    main()
