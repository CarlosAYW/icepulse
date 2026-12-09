# Bachspeisung der Eisfälle

Frage: Welche Eisfälle werden von einem Bach gespeist? Für diese Routen wird
„unendlich Wasser“ angenommen. Die übrigen gehen später in die
Schmelzwasser-Rechnung (`analysis/schmelzwasser/`).

## Ergebnis (Stand 2026-12-09)

569 Eisfälle mit Koordinaten (ohne zusammengeführte UIDs), davon 421 in Österreich.

| Klasse | Anzahl | Bedeutung |
|---|---:|---|
| sicher | 109 | Bach ≤ 25 m |
| wahrscheinlich | 55 | Bach 25–75 m |
| fluss_daneben | 18 | nur großer Fluss (GGN ≥ 100 km² oder OSM river) ≤ 75 m |
| nein | 239 | kein Gewässer in 75 m → Schmelzwasser |
| ausserhalb_at | 148 | beide Netze nur für Österreich ausgewertet |

„Bach“ = GGN-Gewässer der Klasse < 10 km² oder 10 km², oder OSM waterway=stream/drain/ditch.

**Bachgespeist: 164 von 421** Eisfällen in Österreich (nur GGN: 121; OSM bringt 43 dazu,
meist kleine namenlose Gerinne).
Ergebnis je Eisfall: `bachspeisung.csv`. Karte: `karte/index.html` (Artifact, ohne Hintergrund) und
`karte/karte_mit_hintergrund.html` (eine Datei, lokal im Browser öffnen: Orthofoto, Topo,
Gelände, Schummerung von basemap.at und OpenTopoMap; erzeugt mit `04_karte_lokal.py`).

## Daten

- Gesamtgewässernetz Österreich (GGN) v19, Fließgewässer (Routen), nur WRG-Gewässer,
  BMLUK, CC BY 4.0, über data.gv.at: <https://docs.umweltbundesamt.at/s/8gyEkdH7KBAbnMr>.
  Die v19-„nicht WRG-Gewässer“ (Runsen, Tiefenlinien) liegen bei keinem Eisfall näher als 100 m.
- Flussgebietseinheiten Österreich (BMLUK) als Landesgrenze:
  <https://docs.umweltbundesamt.at/s/EMFH3Acz6dqgKn9>.
- OpenStreetMap, Geofabrik-Auszug Österreich vom 2026-12-08 (austria-261208-free.shp.zip),
  Layer gis_osm_waterways_free_1, © OpenStreetMap-Mitwirkende, ODbL. Feiner als das GGN.
- Die Landes-Gewässernetze (z. B. tiris Fliessgewaesser) sind das gleiche GGN v19, nicht feiner.

## Ablauf

1. `python 01_punkte_projizieren.py` → `daten/punkte_31287.json` (EPSG:31287 wie das GGN).
2. `00_ggn_im_browser.js` im Browser auf docs.umweltbundesamt.at ausführen
   (der Server ist aus dem Cloud-Container nicht erreichbar). Liefert
   `daten/ggn_v19_nahbereich_roh.json` und `daten/uids_ausserhalb_at.txt`.
3. `00b_osm_im_browser.js` im Browser auf download.geofabrik.de → `daten/osm_nahbereich_roh.json`.
4. `python 02_auswerten.py` → `bachspeisung.csv`, `gewaesser_nahbereich.geojson`.
5. `python 03_karte_daten.py` → Daten für `karte/`.

## Grenzen

- Topo-Koordinaten liegen meist am Wandfuß und sind einige 10 m ungenau.
- Ein Bach neben der Wand ist nicht automatisch der Speiser (z. B. UID 840, Koordinate am
  Stuibenbach). Solche Fälle stehen in `daten/manuelle_korrekturen.csv`.
- Was in keinem Netz eingezeichnet ist (Sickerwasser, sehr kurze Rinnen), landet bei „nein“.
  Noch feiner ginge es nur über Fließwege aus dem DGM (Abflussakkumulation).
- Ob ein Bach im Winter Wasser führt, steht nicht im GGN.

## Runde 2: Bewertungen und Gelände (Dez 2026)

Carlos hat 34 Eisfälle mit dem Bewertungs-Tool geprüft (`daten/bach_bewertung_carlos.json`,
Stichproben `daten/stichprobe.csv` und `daten/stichprobe2.csv`).

- `06_dgm_fliesswege.py` rechnet je Eisfall aus dem BEV-1-m-DGM (auf 5 m gemittelt,
  ±1,2 km, D8) Einzugsgebiet am Eisfall, Gefälle und Hangneigung. Läuft auf dem Rechner
  mit dem DGM-Mosaik, nur numpy, in Etappen (`ZEITLIMIT`). Ergebnis: `daten/dgm_fliesswege.json`.
- Befund: Liegt der kartierte Bach 20–75 m weg, war es fast nie der Bach am Eisfall
  (Schlucht daneben, Eis an der Seitenwand). Fließwege allein (Einzugsgebiet) trennen nicht:
  steile Rinnen mit 5–15 ha waren genauso oft trocken wie nass.
- `07_dgm_regel.py` (nach `02_auswerten.py`): bachgespeist = Bach ≤ 20 m und Hangneigung
  im 30-m-Umkreis ≥ 29°. Auf den 34 Bewertungen 25 richtig (vorher 20), 8 von 10 „ja“ stimmen.
  Übersehen werden kleine Rinnsale, die in keiner Karte stehen.
- Ergebnis: 87 von 421 bachgespeist. Alte Klasse in `klasse_karte`.
- Reihenfolge: 02 → 07 → 03 → 04 → 05.
