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

### Nachtrag 2026-12-09: Inversionen über ein Temperatur-Höhenprofil

Carlos' Beobachtung: In den sonnigen Tagen Ende November/Anfang Dezember ist der Schnee auf den Wiesen über dem Fall
geschmolzen. Mit −6,5 K/km von der Talstation Umhausen sah das Modell davon nichts, weil Umhausen im Kaltluftsee lag
(Tagesmittel −5 °C, Nassereither Alm auf 1750 m gleichzeitig +2 bis +3 °C, 24 h über 0 °C).

Neu: `02_schmelzwasser.py --profil lwd_NASS2_LT.csv:1750,lwd_KUET1_LT.csv:2678 --tag _profil` interpoliert die
Temperatur je Stunde linear zwischen Umhausen, Nassereither Alm und Kühtai Hochalter (LWD Tirol, wiski OGD).
Ergebnisse in `summary_profil.json` / `daily_catchment_profil.csv`; die Karte `out/uid_840/karte.html` nutzt diese Variante.

| Zeitraum | Wasser | Ø L/s | Einstrahlung Hang | absorbiert |
|---|---|---|---|---|
| 2026/27 Okt bis 9.12. | 4 090 m³ (davon 1 545 m³ Schmelze) | 0,68 | 555 MJ/m² | 19 000 GJ |
| Frostphase ab 22.11. | 1 110 m³ | 0,72 | 85 MJ/m² | 1 620 GJ |
| Sonnige Inversion 29.11.–8.12. | 940 m³ | 1,1 (Spitze 3,2 am 2.12.) | 58 MJ/m² = 2 760 GJ | 1 390 GJ |
| 2025/26 Dez–Feb | 4 320 m³ | 0,56 | 568 MJ/m² | 15 900 GJ |

Die Wand selbst (≈1400 m) blieb in der Inversion im Tagesmittel bei −0,6 bis −2 °C: Schmelzwasser vom besonnten Hang
trifft auf eine kalte Wand, also genau die Lage, in der der Fall wächst. SNOWGRID (1 km) zeigt in dieser Zeit keine
SWE-Abnahme, es löst den Südhang und die Inversion nicht auf. Die gemessene Globalstrahlung in Umhausen lag an den
klaren Tagen bei etwa 85 % der theoretischen Klarhimmel-Strahlung auf die Horizontale, ist also brauchbar.

### Nachtrag 2026-12-09: Wie viel davon wird Eis? (`04_eisaufbau.py`)

Tagesbilanz an der Wand (1405 m, Temperatur aus dem Höhenprofil) mit den Koeffizienten des IcePulse-Modells
(0,50 mm Eis je Kältegradstunde, 0,60 mm Abschmelzen je Wärmegradstunde, ohne Wind-/Trockenheitsfaktor und ohne
Strahlungsschmelze an der Wand). Gefroren wird je Tag höchstens das angebotene Wasser.

22.11.–9.12.2026, Wasserangebot 1 114 m³:

| angenommene Eisfläche | gefroren | Anteil | Eis am 9.12. | Dicke |
|---|---|---|---|---|
| 300 m² | 50 m³ Wasser | 4 % | 33 m³ | 11 cm |
| 750 m² | 113 m³ | 10 % | 71 m³ | 9 cm |
| 1 500 m² | 207 m³ | 19 % | 121 m³ | 8 cm |

Ohne Wasserlimit (Annahme der Webseite: Wasser immer da) wären es 33 cm. In den Inversionstagen war viel Wasser da,
aber es war an der Wand nur knapp unter 0 °C, also gefriert nur ein kleiner Teil. In den kalten Tagen 26.–28.11.
hätte die Wand viel gefrieren können, aber da kam kein Wasser.

## UID 182 Irzweg – Irzwände (Stand 2026-12-10)

Kühtai, Fallkoordinate 2530 m. Im Copernicus-DGM liegt sie an der **Südseite** der Irzwände (Exposition um 200°,
die Sonnentabelle `data/suntime/sun_uid_182.csv` gibt im November rund 7 h Sonne). Das "N" in
`route_coordinates.csv` passt dazu nicht und sollte geprüft werden.

DGM: Copernicus GLO-30 (`00b_copernicus_dem.py`, BEV-Mosaik lag in der Cloud nicht vor). Einzugsgebiet mit Wand-Auslass
(`--wand 150 --steil 40`): **5,3 ha, 2535–2743 m**, Neigung 49°, SSW, Sky-View 0,77, Strahlung 1,3-mal so viel wie
auf die Horizontale. Nur die Rinne direkt über dem Punkt (Snap 60 m) wären 1,3 ha. Die Wassermengen skalieren grob mit der Fläche.

Temperatur: Profil Umhausen 1035 m / Nassereither Alm 1750 m / **Kühtai Hochalter 2678 m** (1,2 km vom Fall).
Strahlung und Niederschlag: Umhausen, Niederschlag +3 %/100 m (Pegeltest Fundusalm), also Faktor 1,48.

```
python analysis/schmelzwasser/01_einzugsgebiet.py --uid 182 --dem glo30_uid182.tif --half 3000 --wand 150 --steil 40
python analysis/schmelzwasser/02_schmelzwasser.py --uid 182 --station 136 --profil lwd_NASS2_LT.csv:1750,lwd_KUET1_LT.csv:2678 --rr-gradient 3 --tag _profil
python analysis/schmelzwasser/05_saisonbild.py --uid 182 --tag _profil [--start 2026-10-01 --ende 2026-12-09]
```

| Zeitraum | Wasser | Ø L/s | Spitze Tag | Tage mit Wasser |
|---|---|---|---|---|
| 2025/26 Dez–Feb | 4 450 m³ | 0,57 | 11 L/s | 16 von 90 |
| 2025/26 Nov–März | 6 740 m³ | 0,52 | 11 L/s | 27 |
| 2025/26 April–Mai | 8 950 m³ | 1,70 | 16 L/s | 34 von 61 |
| 2026/27 Okt bis 9.12. | 4 220 m³ | 0,70 | 9 L/s | 22 |
| Inversion 29.11.–8.12.2026 | 920 m³ | 1,1 | 5,5 L/s | 3 |

Im Hochwinter kommt das Wasser in wenigen Schüben (Mitte bis Ende Dez., Ende Feb., März), der Jänner 2026 war fast trocken.
**Der Winter ist durch Wärme begrenzt, nicht durch Schnee:** doppelter Niederschlagsgradient (+6 %/100 m) ändert Dez–Feb nur
von 4 450 auf 4 930 m³, ohne Gradient 3 740 m³. Im Frühjahr ist es umgekehrt (April–Mai 5 390 / 8 950 / 13 190 m³).

Einschränkungen: 30-m-DGM; Strahlung und Niederschlag aus dem Ötztal (12 km); ETI-Schwelle 1 °C Lufttemperatur verpasst
Schmelze an der sonnigen Wand bei Frost (Hochwinter eher unterschätzt); laut Pegeltest beginnt die Frühjahrsschmelze im
Modell zu früh. Kein SNOWGRID-Vergleich (API aus der Cloud gesperrt). INCA wäre für die Fläche laut Carlos okay,
Kühtai Hochalter liegt aber näher und höher.
