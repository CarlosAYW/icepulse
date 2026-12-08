"""Merge icefall entries that describe the same spot.

Reads data/Koordinaten_Wasserfaelle/merged_uids.csv (old_uid;new_uid;old_name;old_difficulty;old_topo_url;merged_on).
The original coordinates of every route (also merged ones) are kept in
route_coordinates.csv (column merged_into).

All old_uid rows are removed from every data table (same tables as
scripts/remove_icefalls.py). Name, difficulty and topo link of the merged routes stay
in merged_uids.csv.

The CSV stays in the repo: 02_build_list_page.R writes redirect pages
icefalls/uid_OLD.html -> uid_NEW.html and the detail page also shows photos
uploaded under the old UIDs.

    python scripts/merge_icefalls.py            # apply
    python scripts/merge_icefalls.py --dry-run  # only report
"""

import csv
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import remove_icefalls as rm  # noqa: E402

ROOT = rm.ROOT
MERGED = ROOT / "data" / "Koordinaten_Wasserfaelle" / "merged_uids.csv"
MAIN = ROOT / "data" / "Koordinaten_Wasserfaelle" / "eisklettern_links_entries_diff.csv"
MARK = "Also covers:"


REF = "data/seasons/reference_uids.csv"


def remap_reference(merges, olds, dry):
    """The season comparison uses a fixed set of reference routes (same set as in the
    past-winter medians). A merged route is replaced by its kept UID instead of being
    dropped, so the set keeps its size and weighting."""
    to_new = {rm.norm_uid(m["old_uid"]): rm.norm_uid(m["new_uid"]) for m in merges}
    p = ROOT / REF
    lines = p.read_text(encoding="utf-8").splitlines(keepends=True)
    out, n = [lines[0]], 0
    for ln in lines[1:]:
        head, sep, rest = ln.partition(",")
        u = rm.norm_uid(head)
        if u in olds:
            ln, n = to_new[u] + sep + rest, n + 1
        out.append(ln)
    if n and not dry:
        p.write_text("".join(out), encoding="utf-8")
    print(f"  {REF}: {n} UIDs replaced by kept UID")


def read_merges():
    with open(MERGED, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def add_descriptions(merges, present, dry):
    by_new = {}
    for m in merges:
        if rm.norm_uid(m["old_uid"]) in present:
            by_new.setdefault(rm.norm_uid(m["new_uid"]), []).append(m)
    raw = MAIN.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    recs = rm.split_records(raw.decode("utf-8-sig"))
    header = next(csv.reader([recs[0]], delimiter=";"))
    i_uid, i_desc = header.index("uid"), header.index("description")
    out, n = [recs[0]], 0
    for rec in recs[1:]:
        fields = next(csv.reader(io.StringIO(rec), delimiter=";"), [])
        u = rm.norm_uid(fields[i_uid]) if fields else None
        if u in by_new and MARK not in fields[i_desc]:
            extra = MARK + " " + ", ".join(f"{m['old_name']} (UID {m['old_uid']})" for m in by_new[u])
            fields[i_desc] = (fields[i_desc].strip() + " " + extra).strip()
            buf = io.StringIO()
            csv.writer(buf, delimiter=";", lineterminator=rec[len(rec.rstrip("\r\n")):] or "\n").writerow(fields)
            rec, n = buf.getvalue(), n + 1
        out.append(rec)
    if n and not dry:
        MAIN.write_bytes((b"\xef\xbb\xbf" if bom else b"") + "".join(out).encode("utf-8"))
    return n


def main():
    dry = "--dry-run" in sys.argv
    merges = read_merges()
    with open(MAIN, encoding="utf-8-sig", newline="") as f:
        present = {rm.norm_uid(r["uid"]) for r in csv.DictReader(f, delimiter=";")}
    olds = {rm.norm_uid(m["old_uid"]) for m in merges} & present
    news = {rm.norm_uid(m["new_uid"]) for m in merges}
    if olds & news:
        sys.exit(f"UIDs both merged away and kept: {sorted(olds & news, key=int)}")
    print(f"{'[dry run] ' if dry else ''}{len(olds)} UIDs to merge into {len(news)} entries")
    if not olds:
        return
    remap_reference(merges, olds, dry)
    for path, delim, col, cond in rm.TABLES:
        if path == REF:
            continue
        print(f"  {path}: {rm.filter_table(path, delim, col, cond, olds, dry)} rows")
    for path in rm.GEOJSON:
        print(f"  {path}: {rm.filter_geojson(path, olds, dry)} features")
    n = 0
    for u in olds:
        f = ROOT / "data" / "suntime" / f"sun_uid_{int(u):03d}.csv"
        if f.exists():
            n += 1
            if not dry:
                f.unlink()
    print(f"  data/suntime: {n} files")


if __name__ == "__main__":
    main()
