# Bachspeisung der Eisfälle

Frage: Welche Eisfälle werden von einem Bach gespeist? Für diese Routen wird
„unendlich Wasser“ angenommen. Die übrigen gehen später in die
Schmelzwasser-Rechnung (`analysis/schmelzwasser/`).

## Ergebnis (Stand 2026-12-09)

569 Eisfälle mit Koordinaten (ohne zusammengeführte UIDs), davon 421 in Österreich.

| Klasse | Anzahl | Bedeutung |
|---|---:|---|
| sicher | 80 | GGN-Bach (Einzugsgebiet < 100 km²) ≤ 25 m |
| wahrscheinlich | 41 | derselbe Bachtyp 25–75 m |
| fluss_daneben | 24 | nur großes Gewässer (≥ 100 km²) ≤ 75 m, Talfluss |
| nein | 276 | kein GGN-Gewässer in 75 m → Schmelzwasser |
| ausserhalb_at | 148 | GGN deckt nur Österreich ab |

**Bachgespeist: 121 von 421** Eisfällen in Österreich.
Ergebnis je Eisfall: `bachspeisung.csv`. Karte: `karte/index.html`.

## Daten

- Gesamtgewässernetz Österreich (GGN) v19, Fließgewässer (Routen), nur WRG-Gewässer,
  BMLUK, CC BY 4.0, über data.gv.at: <https://docs.umweltbundesamt.at/s/8gyEkdH7KBAbnMr>.
  Die v19-„nicht WRG-Gewässer“ (Runsen, Tiefenlinien) liegen bei keinem Eisfall näher als 100 m.
- Flussgebietseinheiten Österreich (BMLUK) als Landesgrenze:
  <https://docs.umweltbundesamt.at/s/EMFH3Acz6dqgKn9>.
- OpenStreetMap (waterway=stream) wäre feiner, Overpass war beim Lauf aber gesperrt bzw. überlastet.

## Ablauf

1. `python 01_punkte_projizieren.py` → `daten/punkte_31287.json` (EPSG:31287 wie das GGN).
2. `00_ggn_im_browser.js` im Browser auf docs.umweltbundesamt.at ausführen
   (der Server ist aus dem Cloud-Container nicht erreichbar). Liefert
   `daten/ggn_v19_nahbereich_roh.json` und `daten/uids_ausserhalb_at.txt`.
3. `python 02_auswerten.py` → `bachspeisung.csv`, `gewaesser_nahbereich.geojson`.
4. `python 03_karte_daten.py` → Daten für `karte/`.

## Grenzen

- Topo-Koordinaten liegen meist am Wandfuß und sind einige 10 m ungenau.
- Ein Bach neben der Wand ist nicht automatisch der Speiser (z. B. UID 840, Koordinate am
  Stuibenbach). Solche Fälle stehen in `daten/manuelle_korrekturen.csv`.
- Sehr kleine Rinnsale fehlen im GGN; solche Eisfälle landen bei „nein“.
- Ob ein Bach im Winter Wasser führt, steht nicht im GGN.
