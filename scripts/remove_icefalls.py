"""Remove icefalls from every data table of the repository.

By default the UIDs come from add_new/review_keine_eisfaelle.csv, rows whose
column deine_entscheidung is "entfernen". UIDs can also be given directly:

    python scripts/remove_icefalls.py              # from the review CSV
    python scripts/remove_icefalls.py 12 345       # these UIDs
    python scripts/remove_icefalls.py --dry-run    # only report

Rows are removed record by record; all other rows keep their exact text, so the
git diff shows only deletions. Sun tables data/suntime/sun_uid_XXX.csv of the
removed UIDs are deleted.
"""

import csv
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REVIEW = ROOT / "add_new" / "review_keine_eisfaelle.csv"

# path, delimiter, uid column, optional (filter column, value)
TABLES = [
    ("data/Koordinaten_Wasserfaelle/eisklettern_links_entries_diff.csv", ";", "uid", None),
    ("data/AWS/icefalls_nearest_station.csv", ",", "uid", None),
    ("data/CAP/icefall_station_cap.csv", ",", "uid", None),
    ("data/CAP/cap_index.csv", ",", "entity_id", ("entity_type", "icefall")),
    ("data/Wind/wind_vulnerability_5deg.csv", ",", "uid", None),
    ("data/derived/icefall_structure/icefall_structure_analysis.csv", ",", "uid", None),
    ("data/derived/icefall_structure/icefall_structure_qa.csv", ",", "uid", None),
    ("data/AWS/inversion_profiles.csv", ",", "uid", None),
    ("data/seasons/reference_uids.csv", ",", "uid", None),
]
GEOJSON = ["data/derived/icefall_structure/icefall_routes.geojson"]


def norm_uid(x):
    try:
        return str(int(float(str(x).strip())))
    except ValueError:
        return None


def uids_from_review():
    with open(REVIEW, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    return {norm_uid(r["uid"]) for r in rows if r["deine_entscheidung"].strip() == "entfernen"}


def split_records(text):
    """Split CSV text into raw records (quoted newlines stay inside a record)."""
    records, buf, quotes = [], [], 0
    for line in text.splitlines(keepends=True):
        buf.append(line)
        quotes += line.count('"')
        if quotes % 2 == 0:
            records.append("".join(buf))
            buf, quotes = [], 0
    if buf:
        records.append("".join(buf))
    return records


def filter_table(path, delim, col, cond, remove, dry):
    p = ROOT / path
    if not p.exists():
        return 0
    raw = p.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    recs = split_records(text)
    header = next(csv.reader([recs[0]], delimiter=delim))
    i_uid = header.index(col)
    i_cond = header.index(cond[0]) if cond else None
    keep, dropped = [recs[0]], 0
    for rec in recs[1:]:
        fields = next(csv.reader(io.StringIO(rec), delimiter=delim), [])
        hit = len(fields) > i_uid and norm_uid(fields[i_uid]) in remove
        if hit and cond and fields[i_cond] != cond[1]:
            hit = False
        if hit:
            dropped += 1
        else:
            keep.append(rec)
    if dropped and not dry:
        p.write_bytes((b"\xef\xbb\xbf" if bom else b"") + "".join(keep).encode("utf-8"))
    return dropped


def filter_geojson(path, remove, dry):
    p = ROOT / path
    if not p.exists():
        return 0
    g = json.loads(p.read_text(encoding="utf-8"))
    before = len(g["features"])
    g["features"] = [f for f in g["features"] if norm_uid(f.get("properties", {}).get("uid")) not in remove]
    dropped = before - len(g["features"])
    if dropped and not dry:
        p.write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")
    return dropped


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry = "--dry-run" in sys.argv
    remove = {norm_uid(a) for a in args} if args else uids_from_review()
    remove.discard(None)
    print(f"{'[dry run] ' if dry else ''}{len(remove)} UIDs: {', '.join(sorted(remove, key=int))}")
    for path, delim, col, cond in TABLES:
        print(f"  {path}: {filter_table(path, delim, col, cond, remove, dry)} rows")
    for path in GEOJSON:
        print(f"  {path}: {filter_geojson(path, remove, dry)} features")
    n = 0
    for u in remove:
        f = ROOT / "data" / "suntime" / f"sun_uid_{int(u):03d}.csv"
        if f.exists():
            n += 1
            if not dry:
                f.unlink()
    print(f"  data/suntime: {n} files")


if __name__ == "__main__":
    main()
