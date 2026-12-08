# Schmelzwasser aus dem Einzugsgebiet eines Eisfalls

Verallgemeinerung des Machbarkeitstests für den Zwingenfall (UID 298, liegt im Masterarbeits-Ordner
unter `Test_SNOWGRID_Schmelzwasser`, dort unverändert). Gleiche Methode, aber:

- **für beliebige UIDs** (`--uid`), Koordinate aus `data/Koordinaten_Wasserfaelle/route_coordinates.csv`
- **Geländemodell**: BEV-ALS-DTM 1 m (EPSG:3035, Kacheln aus `data/DEM/BEV_1m/mosaik/`), auf 10 m gemittelt
- **Antrieb aus der Wetterstation** (GeoSphere `klima-v2-1h`: `tl`, `cglo`, `rr`) statt INCA,
  Station aus `data/AWS/icefalls_nearest_station.csv`
- **SNOWGRID-CL** als Zeitreihe am Pixel des Einzugsgebiets (1991 bis heute)
- Auslass wahlweise als Punkt (wie beim Zwingenfall: größte Akkumulation im Snap-Radius) oder als
  **Wandbereich** (`--wand R`): alle steilen Zellen im Umkreis R über der Fallkoordinate. Das passt für Eis an einer
  Felsstufe ohne eigenen Bach, wo die Koordinate am Wandfuß liegt.

Nur Python nötig (numpy, pandas, rasterio, pyproj, scipy, matplotlib), z. B. die Umgebung `C:\Users\Alien\venvs\snowgrid`.

```powershell
python analysis/schmelzwasser/01_einzugsgebiet.py --uid 840 --wand 100
python analysis/schmelzwasser/00_daten_holen.py  --uid 840 --start 2025-10-01   # braucht Internet
python analysis/schmelzwasser/02_schmelzwasser.py --uid 840
python analysis/schmelzwasser/03_abbildungen.py  --uid 840
```

Ergebnisse je UID in `out/uid_<UID>/` (`catchment_info.json`, `summary.json`, `daily_catchment.csv`, Abbildungen),
Eingangsdaten in `data/uid_<UID>/`.

## UID 840 Rinne und Ghostbusters Ochsengarten (Stand 2026-12-08)

UID 840 ist selbst die Ziel-UID der Zusammenführung (862 Mixed Gartl wurde in 840 geführt), es gibt keine andere UID.

**Auslass.** Die Koordinate liegt im Talboden direkt am Bach (1383 m, Fließakkumulation 4,6 km²). Mit dem
Snap-Verfahren des Zwingenfalls würde man den ganzen Talbach erwischen, der den Eisfall aber nicht speist.
Das Eis hängt an der Felsstufe direkt nördlich darüber (steile Zellen 1410–1460 m). Deshalb Wand-Auslass mit 100 m Radius.

**Einzugsgebiet:** 4,8 ha, 1413–1693 m, mittlere Neigung 32°, Exposition SSO (161°), Sky-View 0,84.
Der Hang ist **südseitig** und bekommt im Mittel sogar etwas mehr Strahlung als die Horizontale (Faktor 1,08).

**Ergebnisse** (Schneemodell mit Station 136 Umhausen, 1035 m, auf die Zellhöhe mit −6,5 K/km):

| Zeitraum | Modell (B): Wasser frei | Ø L/s | Spitze Tag L/s | Tage mit Abfluss | SNOWGRID (A): SWE-Abnahme |
|---|---|---|---|---|---|
| 2025/26 Dez–Feb | 4 550 m³ | **0,59** | 8,2 | 49 von 90 | 2 070 m³ (0,27 L/s) |
| 2025/26 Nov–März | 5 930 m³ | 0,46 | 8,2 | 67 | 4 470 m³ |
| 2025/26 Okt–Mai | 10 640 m³ | 0,51 | 8,2 | 102 | 8 130 m³ |
| 2026/27 bis 8.12. | 3 040 m³ | 0,51 | 7,0 | 24 | 480 m³ |

SNOWGRID-Klimatologie am Pixel (1991/92–2025/26): SWE-Maximum im Median 136 mm (2025/26: 112 mm).
Im Dez–Feb werden im Median 28 mm frei (≈ 0,17 L/s), 2025/26 waren es 43 mm.

**Vergleich Zwingenfall (UID 298):** dort 0,12 L/s im Dez–Feb an nur 15 Tagen (4,5 ha, NW-Exposition, 1990–2360 m).
Bei UID 840 ist es im Mittel etwa **fünfmal so viel und an dreimal so vielen Tagen**: Der Südhang liegt tiefer,
ist stark besonnt und schmilzt auch im Hochwinter immer wieder an (Pulse bis 8 L/s nach Neuschnee und Sonne,
z. B. Anfang bis Mitte Dezember, Anfang Februar und Ende Februar 2026). Das passt zur Beobachtung, dass der Fall stark aus
Schmelzwasser gespeist wird: Er bekommt wiederholt Schmelzwasserschübe, die an der schattigen Felsstufe gefrieren.

**Einschränkungen**
- Niederschlag kommt von der Talstation (1035 m). Schneefall in 1400–1700 m ist damit sicher zu niedrig:
  das Modell erreicht nur 41 mm SWE gegen 112 mm bei SNOWGRID. Die Wassermengen sind daher eher eine Untergrenze
  dessen, was die Schneedecke hergeben könnte, die zeitliche Abfolge der Pulse ist aussagekräftiger.
- Talstation im Winter oft im Kaltluftsee: −6,5 K/km von dort aus unterschätzt die Hangtemperatur an Inversionstagen
  eher (also eher zu wenig Schmelze).
- Die ETI-Parameter sind nicht kalibriert (Gletscherwerte, wie beim Zwingenfall). Kein Routing, keine Infiltration.
- Der Auslass ist eine Annahme aus dem Gelände. Wenn das Wasser an einer bestimmten Stelle über die Kante kommt
  oder aus einer Quelle am Wandfuß austritt, sollte man das mit Ortskenntnis nachziehen (`--lat/--lon --snap`).
- Das DGM-Fenster hat Lücken (Mosaik nur um Eisfälle). Das Einzugsgebiet berührt keine Lücke.
