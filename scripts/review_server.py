"""Local review page for add_new/review_keine_eisfaelle.csv.

Run from the repository root:

    python scripts/review_server.py

Then open http://127.0.0.1:8765/ . Every decision is written straight into the
CSV (column deine_entscheidung). Public tour details (title photo and text from
the tour page) are fetched once and cached in add_new/_review_cache.json.
Topos and photo galleries on bergsteigen.com are members-only content and are
not fetched: the page opens the tour page in a side window instead.
"""

import csv
import html
import json
import re
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "add_new" / "review_keine_eisfaelle.csv"
CACHE_PATH = ROOT / "add_new" / "_review_cache.json"
TABLE_PATH = ROOT / "data" / "Koordinaten_Wasserfaelle" / "eisklettern_links_entries_diff.csv"
PAGE_PATH = Path(__file__).resolve().parent / "review.html"
PORT = 8765
DECISIONS = {"", "behalten", "entfernen"}
LABELS = ["Charakter", "Exposition", "Höhe Einstieg", "Wandhöhe", "Kletterlänge",
          "Gebirge", "Berg", "Zustieg zur Wand", "Ergänzung zur Schwierigkeit",
          "Infostand", "Genaue Routenbeschreibung"]

lock = threading.Lock()
cache = {}
fetch_state = {"done": 0, "total": 0, "running": False}


def read_csv():
    with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=";")
        return reader.fieldnames, list(reader)


def write_csv(fields, rows):
    tmp = CSV_PATH.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter=";", lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(CSV_PATH)


def read_table():
    out = {}
    if not TABLE_PATH.exists():
        return out
    for enc in ("utf-8-sig", "cp1252"):
        try:
            with open(TABLE_PATH, encoding=enc, newline="") as f:
                for r in csv.DictReader(f, delimiter=";"):
                    out[r["uid"]] = r
            return out
        except UnicodeDecodeError:
            out = {}
    return out


def page_text_lines(src):
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", src, flags=re.S | re.I)
    t = re.sub(r"<br\s*/?>", "\n", t, flags=re.I)
    t = re.sub(r"<[^>]+>", "\n", t)
    return [l.strip() for l in html.unescape(t).split("\n") if l.strip()]


def parse_tour(url, src):
    info = {"image": "", "facts": {}}
    m = re.search(r'property="og:image"\s+content="([^"]+)"', src) or \
        re.search(r'content="([^"]+)"\s+property="og:image"', src)
    if m:
        info["image"] = urljoin(url, html.unescape(m.group(1)))
    lines = page_text_lines(src)
    label_set = {l + ":" for l in LABELS}
    stop = re.compile(r"^[A-ZÄÖÜ][^:]{1,40}:$")
    for i, line in enumerate(lines):
        if line in label_set:
            key = line[:-1]
            if key in info["facts"]:
                continue
            vals = []
            for nxt in lines[i + 1:i + 25]:
                if stop.match(nxt) or nxt in ("Ausgangspunkt / Anfahrt", "Anfahrtsplanung"):
                    break
                vals.append(nxt)
            info["facts"][key] = " ".join(vals)[:700]
    if "Exposition" not in info["facts"]:
        m = re.search(r"Exposition\s*\n\s*([A-Za-zÄÖÜäöü/ -]{1,20})\n", "\n".join(lines))
        if m:
            info["facts"]["Exposition"] = m.group(1).strip()
    return info


def fetch_one(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (IcePulse review)"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        src = resp.read().decode("utf-8", errors="replace")
    return parse_tour(url, src)


def save_cache():
    with lock:
        data = json.dumps(cache, ensure_ascii=False, indent=1)
    CACHE_PATH.write_text(data, encoding="utf-8")


def fetch_missing():
    _, rows = read_csv()
    todo = [r["topo_url"] for r in rows if r["topo_url"].startswith("http") and r["topo_url"] not in cache]
    fetch_state.update(done=0, total=len(todo), running=True)
    for i, url in enumerate(todo):
        try:
            info = fetch_one(url)
        except Exception as e:  # keep going, mark the error
            info = {"image": "", "facts": {}, "error": str(e)[:200]}
        with lock:
            cache[url] = info
        fetch_state["done"] = i + 1
        if (i + 1) % 10 == 0:
            save_cache()
        time.sleep(0.6)
    save_cache()
    fetch_state["running"] = False


def build_data():
    _, rows = read_csv()
    table = read_table()
    out = []
    for r in rows:
        t = table.get(r["uid"], {})
        with lock:
            c = cache.get(r["topo_url"], {})
        out.append({
            **r,
            "lat": (t.get("latitude") or "").replace(",", "."),
            "lon": (t.get("longitude") or "").replace(",", "."),
            "aspect": t.get("aspect_cardinal", ""),
            "description": t.get("description", ""),
            "image": c.get("image", ""),
            "facts": c.get("facts", {}),
        })
    return {"rows": out, "fetch": fetch_state}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.send(200, PAGE_PATH.read_text(encoding="utf-8"), "text/html; charset=utf-8")
        elif self.path == "/api/data":
            self.send(200, json.dumps(build_data(), ensure_ascii=False), "application/json")
        else:
            self.send(404, "not found", "text/plain")

    def do_POST(self):
        if self.path != "/api/decide":
            return self.send(404, "not found", "text/plain")
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        uid, value = str(body.get("uid", "")), str(body.get("value", ""))
        if value not in DECISIONS:
            return self.send(400, "bad value", "text/plain")
        with lock:
            fields, rows = read_csv()
            hit = [r for r in rows if r["uid"] == uid]
            if not hit:
                return self.send(404, "uid not found", "text/plain")
            for r in hit:
                r["deine_entscheidung"] = value
            write_csv(fields, rows)
        self.send(200, json.dumps({"ok": True}), "application/json")


def main():
    if CACHE_PATH.exists():
        cache.update(json.loads(CACHE_PATH.read_text(encoding="utf-8")))
    if "--fetch-only" in sys.argv:
        fetch_missing()
        print(f"cached {len(cache)} tour pages")
        return
    threading.Thread(target=fetch_missing, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Review page: http://127.0.0.1:{PORT}/  (Ctrl+C to stop)")
    srv.serve_forever()


if __name__ == "__main__":
    main()
