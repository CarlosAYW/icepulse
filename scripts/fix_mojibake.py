"""Repair broken umlauts in the route tables (one-off, safe to re-run).

Two kinds of damage were found in the text fields that came from the scraped
route sources:

A) Text that was stored in the old DOS code page CP850 and later read as
   Windows-1252, e.g. "Hansj”rg" (Hansjörg), "Groáglockner" (Großglockner),
   "55ø" (55°), "S\\x81dwand" (Südwand), "šber" (Über).
   Fix: encode the character as Windows-1252 again and decode it as CP850.
   Only applied to fields that contain one of the typical marks (MARK_A), so
   correct text such as "Hadrian’s" or "Pisciadù" stays untouched.

B) UTF-8 text whose bytes went through Mac-Roman -> CP850 -> Windows-1252 and
   lost its lead byte to a "?", e.g. "w?õhrend" (während), "?Ž–Sibirien?Ž£"
   („Sibirien“), "Fu?\\x81ball" (Fußball). The lost lead byte is C3 for letters
   and E2 80 for punctuation; the remaining byte is recovered by reversing the
   chain. A sequence is only replaced if the result is valid UTF-8.

Both are repaired in one pass per character, so no character is converted twice.

Run from the repository root:  python scripts/fix_mojibake.py [--dry-run]
"""
import re
import sys
from pathlib import Path

FILES = [
    "data/Koordinaten_Wasserfaelle/eisklettern_links_entries_diff.csv",
    "data/AWS/icefalls_nearest_station.csv",
    "data/CAP/cap_index.csv",
    "data/CAP/icefall_station_cap.csv",
    "data/derived/icefall_structure/icefall_structure_analysis.csv",
] + sorted(str(p).replace("\\", "/") for p in Path("data/suntime").glob("sun_uid_*.csv"))

# Characters that only occur in fields damaged in way A
MARK_A = set("\u201d\u201e\x81\u017d\u0161\u00f8\u00e1\u201a\u00aa\u00b8")

LEAD_LETTER = bytes([0xC3])
LEAD_PUNCT = bytes([0xE2, 0x80])
TOKEN = re.compile("\\?\u017d[^\\x00-\\x7f]|\\?[^\\x00-\\x7f]|.", re.S)


def cp1252_byte(ch):
    try:
        return ch.encode("cp1252")
    except UnicodeEncodeError:
        return bytes([ord(ch)]) if ord(ch) < 256 else None


def chain_byte(ch):
    """Undo byte -> mac_roman -> cp850 -> cp1252 for one character."""
    b = cp1252_byte(ch)
    if b is None:
        return None
    try:
        return b.decode("cp850").encode("mac_roman")
    except (UnicodeDecodeError, UnicodeEncodeError):
        return None


def fix_b_token(tok):
    """'?Ž' + c or '?' + c -> the lost UTF-8 character, or None."""
    if tok.startswith("?\u017d") and len(tok) == 3:
        b = chain_byte(tok[2])
        if b is None:
            return None
        try:
            return (LEAD_PUNCT + b).decode("utf-8")
        except UnicodeDecodeError:
            return None
    b = chain_byte(tok[1])
    if b is None:
        return None
    try:
        out = (LEAD_LETTER + b).decode("utf-8")
    except UnicodeDecodeError:
        return None
    return out if out.isalpha() else None


def fix_char(ch, mark_a):
    if not mark_a or ord(ch) < 0x80:
        return ch
    b = cp1252_byte(ch)
    return b.decode("cp850") if b is not None else ch


def fix_field(field):
    mark_a = bool(set(field) & MARK_A)
    out = []
    for m in TOKEN.finditer(field):
        tok = m.group(0)
        if len(tok) > 1:
            fixed = fix_b_token(tok)
            if fixed is not None:
                out.append(fixed)
                continue
            out.extend(fix_char(c, mark_a) for c in tok)
        else:
            out.append(fix_char(tok, mark_a))
    return "".join(out).replace("\u00ac\u00a9", "\u00a9")


def delimiter(text):
    return ";" if ";" in text.split("\n", 1)[0] else ","


def fix_text(text):
    d = delimiter(text)
    return "\n".join(d.join(fix_field(f) for f in line.split(d)) for line in text.split("\n"))


def main():
    dry = "--dry-run" in sys.argv
    changed = {}
    for name in FILES:
        p = Path(name)
        if not p.exists():
            continue
        text = p.read_bytes().decode("utf-8")
        new = fix_text(text)
        if new == text:
            continue
        d = delimiter(text)
        n = 0
        for old_line, new_line in zip(text.split("\n"), new.split("\n")):
            if old_line != new_line:
                n += 1
                for a, b in zip(old_line.split(d), new_line.split(d)):
                    if a != b:
                        changed[a] = b
        print(f"{name}: {n} lines")
        if not dry:
            p.write_bytes(new.encode("utf-8"))
    print(f"\n{len(changed)} distinct values changed")
    for a, b in sorted(changed.items(), key=lambda x: x[1]):
        print(f"  {a[:90]!r}\n   -> {b[:90]!r}")


if __name__ == "__main__":
    main()
