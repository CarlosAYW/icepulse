"""Karte mit Hintergrund (Orthofoto, basemap.at, OpenTopoMap) als eine HTML-Datei.

Artifacts auf claude.ai laden keine fremden Kacheln. Diese Datei läuft lokal im Browser
(Internet nötig für die Kacheln) und enthält alle Daten selbst.
"""
import json
from pathlib import Path

HIER = Path(__file__).resolve().parent
K = HIER / "karte"
s = (K / "index.html").read_text()
daten = {n: json.loads((K / f"{n}.json").read_text()) for n in ("orientierung", "gewaesser", "punkte")}

s = s.replace(
    "const [o, g, p] = await Promise.all(['orientierung.json','gewaesser.json','punkte.json'].map(f=>fetch(f).then(r=>r.json())));",
    "const o = DATA.orientierung, g = DATA.gewaesser, p = DATA.punkte;")
s = s.replace(
    "<script>\n{\nconst K = {",
    "<script>const DATA = " + json.dumps(daten, ensure_ascii=False, separators=(",", ":")) + ";</script>\n<script>\n{\nconst K = {")
# Hintergrundkarten
BASE = """
const bm = (lyr, ext, att) => L.tileLayer(`https://mapsneu.wien.gv.at/basemap/${lyr}/normal/google3857/{z}/{y}/{x}.${ext}`, {maxZoom:19, attribution:'Grundkarte: <a href="https://basemap.at">basemap.at</a> (CC BY 4.0)'});
const base = {
  'Orthofoto (basemap.at)': bm('bmaporthofoto30cm','jpeg'),
  'Topo (basemap.at)': bm('geolandbasemap','png'),
  'Gelände (basemap.at)': L.tileLayer('https://mapsneu.wien.gv.at/basemap/bmapgelaende/grau/google3857/{z}/{y}/{x}.jpeg', {maxZoom:19, attribution:'Grundkarte: <a href="https://basemap.at">basemap.at</a> (CC BY 4.0)'}),
  'Schummerung (basemap.at)': L.tileLayer('https://mapsneu.wien.gv.at/basemap/bmapoberflaeche/grau/google3857/{z}/{y}/{x}.jpeg', {maxZoom:19, attribution:'Grundkarte: <a href="https://basemap.at">basemap.at</a> (CC BY 4.0)'}),
  'OpenTopoMap (mit Höhenlinien)': L.tileLayer('https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png', {maxZoom:17, subdomains:'abc', attribution:'Karte: © <a href="https://opentopomap.org">OpenTopoMap</a> (CC BY-SA), © OpenStreetMap'})
};
const hl = bm('bmapoverlay','png');
base['Topo (basemap.at)'].addTo(map);
L.control.layers(base, {'Beschriftung (basemap.at, fürs Orthofoto)': hl}, {collapsed:false, position:'topright'}).addTo(map);
"""
s = s.replace("const layers = {}, markers = {}", BASE + "const layers = {}, markers = {}")
# keine deckende Landfläche über den Kacheln
s = s.replace("  L.polygon(ring, {stroke:false, fillColor:css('--land'), fillOpacity:1, interactive:false}).addTo(map);\n", "")
s = s.replace("<title>Bachgespeiste Eisfälle Österreich</title>", "<title>Bachgespeiste Eisfälle Österreich (mit Hintergrund)</title>")
s = s.replace(".leaflet-container{font:inherit;background:var(--bg)}", ".leaflet-container{font:inherit;background:var(--bg)}\n.leaflet-control-layers{background:var(--panel);color:var(--ink);font-size:13px}")
(K / "karte_mit_hintergrund.html").write_text(s)
print("geschrieben", round(len(s) / 1e6, 2), "MB")
