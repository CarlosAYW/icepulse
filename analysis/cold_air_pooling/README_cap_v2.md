# Kaltluftsee (CAP) und Kältefalle, Version 2 (`cap_terrain_v2`)

Stand: 9. 12. 2026

## Warum neu

* **Kältefalle** (`retention_fac` in `scripts/diagram_uid.R`) hing bisher nur an der
  Beziehung zwischen Eisfall und Wetterstation: Höhenunterschied ≥ 450 m, ein Grat auf
  der geraden Linie Eisfall–Station mehr als 240 m über der höheren Stelle und ähnliche
  Hanglage. Das beschreibt das Stationspaar, nicht den Standort. Beispiel: Scheisskluppenfall
  (UID 220) bekam den vollen Wert 1, Bafflfall (UID 839) 800 m daneben 0. Vor Ort ist
  der Scheisskluppenfall keine Kältefalle.
* **CAP-Korrektur der Lufttemperatur** (`cap_dem_v1`) erklärte in der Kalibrierung nur
  1–3 % der gemessenen Temperaturabweichungen (`cap_k_calibration.csv`, r² 0,01–0,03).

## Was die Fachliteratur sagt

| Befund | Quelle |
|---|---|
| Kaltluft sammelt sich auf flachen, konkaven Talböden und in Becken; an steilen Hängen und in steilen Rinnen fließt sie ab. Flache, tiefliegende, konkave Lage ist das Kriterium für CAP-Kartierung aus dem DGM, Fehler sinken damit im Mittel um 1 °C. | Lundquist, Pepin & Rochford 2008, JGR 113, D22107 |
| Der Sky-View-Factor am Boden ist in Dolinen der wichtigste Geländeparameter: SVF 0,9 kühlte 5–9 K stärker aus als SVF 0,6. Tiefe, Einzugsgebiet und Volumen allein bestimmen das Minimum kaum. | Whiteman et al. 2004, J. Appl. Meteorol. 43 |
| Im Grünloch steigt die Temperatur vom Boden zur Wand um ~0,15 K/m, über ~100 m ist die Inversion zu Ende, die oberen Hänge sind fast isotherm. | Steinacker et al. 2007, BAMS 88 |
| Je tiefer und abgeschirmter ein Tal, desto stärker der See, bis zu einer kritischen Tiefe; Wind und Wolken (weniger Ausstrahlung) schwächen ihn. | Sheridan, Vosper & Brown 2014, QJRMS 140 |
| Ein sehr kleinräumiger Lage-Index (150 m) erklärte 63 % der Unterschiede; Talböden entkoppeln, Grate und Hänge folgen der freien Atmosphäre. Darüber liegt der warme Hanggürtel. | Daly, Conklin & Unsworth 2010, Int. J. Climatol. 30; Pepin et al. 2011, JGR 116 |
| Kleines Alpental (Seefeld): Aufbau nach Sonnenuntergang in wenigen Stunden, Wind über ~1–2 m/s mischt den See aus. | Rauchöcker et al. 2024, QJRMS, doi 10.1002/qj.4644 |
| Seetiefe folgt dem umgebenden Gelände, Seitentäler speisen den See mit Kaltluft, in Engstellen bleibt er länger. | Arduini et al. 2020, QJRMS 146 |

Folgerung für Eisfälle: Die meisten Eisfälle hängen an Steilwänden oder in Rinnen. Entscheidend
ist, **wie hoch der Eisfall über dem Talboden liegt, in dem sich die Kaltluft sammelt**, und
**ob dieser Talboden überhaupt Kaltluft hält** (flach, tief eingeschnitten, offen zum Himmel).
Ein Grat zwischen Eisfall und Wetterstation spielt dafür keine Rolle.

## Neue Berechnung

Skript: `06_cap_terrain_v2.py` (Copernicus GLO-30, 30 m, für Eisfälle und Stationen gleich).

1. **Talboden**: dem Fließweg (D8) vom Punkt abwärts folgen, bis das Einzugsgebiet ≥ 5 km² ist.
2. **Höhe über dem Talboden** `h_floor_m`.
3. **Taltiefe** `valley_depth_m`: Median der Kammhöhen in 16 Richtungen (3 km) über dem Boden.
4. **Sammeln oder Abfließen**: Gefälle des Talbodens auf 1 km abwärts, Senkentiefe (Becken).
5. **Sky-View-Factor** am Boden (16 Richtungen, 5 km).
6. **Rinne** am Punkt: Höhe minus Mittel im 150-m-Kreis.

```
abschirmung = clamp01((Taltiefe − 150) / 450)
sammeln     = max(clamp01((8° − Gefälle) / 6°), clamp01(Senkentiefe / 30 m))
auskühlung  = clamp01((SVF_Boden − 0,45) / 0,40)
seestärke   = abschirmung · (0,25 + 0,75·sammeln) · (0,6 + 0,4·auskühlung)
seetiefe    = clamp(0,3 · Taltiefe, 50 m, 250 m)
im_see      = clamp01(1 − h_floor / seetiefe)
cap_v2      = max(seestärke · im_see, 0,2 · clamp01(−Rinnen-TPI / 40 m))
```

## Verwendung im Modell (`diagram_uid.R`)

* **Kältefalle** `retention_fac = cap_v2` des Eisfalls (reine Standorteigenschaft).
* **CAP-Temperaturkorrektur**: `cap_delta = cap_v2(Eisfall) − cap_v2(Station)`,
  Vertrauen 0,9; Wind-, Sonnen-, Inversions- und Aufbaufaktoren wie bisher (max. 6,5 K).
  Ein Eisfall über dem See wird damit gegenüber einer Talstation im See wärmer
  (warmer Hanggürtel), ein Eisfall im See gegenüber einer Bergstation kälter.
* Beide Größen kommen damit aus derselben Standortgröße. Die Temperaturkorrektur bildet
  den Unterschied zur Station ab, die Kältefalle das Festhalten der Kälte im Eis am
  Standort selbst; ein Eisfall mit Station im selben Kaltluftsee bekommt keine
  Temperaturkorrektur, aber die Kältefalle.
* Fehlt ein Wert in `data/CAP/cap_terrain_v2.csv`, fällt die Temperaturkorrektur auf die alte
  Paartabelle zurück und die Kältefalle ist 0.

## Ergebnis (451 Eisfälle)

* Median `cap_v2` 0,14; 83 Eisfälle > 0,5 (bisher 22), 6 ≥ 0,9 (bisher 7 mit 1).
  Hohe Werte haben Eisfälle nahe am Talboden tiefer Täler (z. B. Maltatal, Pitztal,
  Felbertauern, Venter Eisfall, Hohe Brücke).
* Scheisskluppenfall (220): 212 m über dem Talboden → 0,10 (bisher 1).
  Bafflfall (839): 127 m über dem Talboden → 0,23 (bisher 0).
* Alle 7 bisherigen Vollwerte sind jetzt ≤ 0,48 (Wageralmfall 797: 98 m über dem Boden).

## Offene Punkte

* Die Stärke (6,5 K) ist nicht neu kalibriert: GeoSphere-Daten sind aus der Cloud nicht
  erreichbar. Lokal mit dem Wettercache gegen Stationsresiduen in klaren, ruhigen Nächten
  prüfen (wie `cap_k_calibration.csv`, Regressor `cap_v2`-Differenz).
* 5 km² als Talboden-Schwelle und die Seetiefe 0,3 × Taltiefe sind Literaturgrößen, keine
  Messungen an den Eisfällen.
