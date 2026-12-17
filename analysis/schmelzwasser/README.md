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

## UID 182 Irzweg – Irzwände (Stand 2026-12-10, neu mit BEV 1 m und INCA)

Kühtai, Fallkoordinate 2530 m, **südseitig** (Carlos: komplett Süd). Das DGM bestätigt das: mittlere Exposition des
Einzugsgebiets 201° (SSW), fast alle Zellen zwischen 135° und 270°. Das "N" in `route_coordinates.csv` ist falsch.

**DGM:** BEV-ALS-DTM 1 m (Einzugsgebiet zu 100 % BEV); Copernicus GLO-30 nur in den Mosaiklücken des 8-km-Fensters,
also nur für den Horizont. **Einzugsgebiet** (`--wand 150 --steil 40`): **4,9 ha, 2539–2756 m**, Neigung 53°,
Sky-View 0,71 (Copernicus: 5,3 ha, 49°, 0,77). Nur die Rinne (Snap 60 m): 1,2 ha, 2482–2754 m, Süd (187°).

**Antrieb:** Strahlung (GL) und Niederschlag (RR) aus **INCA** (bilinear je Zelle, ohne Höhengradient).
Temperatur im Hauptlauf `_inca` aus INCA-T2M (−6,5 K/km von der INCA-Höhe 2516 m), im Vergleichslauf `_inca_profil` aus
Umhausen 1035 m / Nassereither Alm 1750 m / Kühtai Hochalter 2678 m.
Data source: GeoSphere Austria - https://data.hub.geosphere.at

```
python analysis/schmelzwasser/00b_copernicus_dem.py --uid 182 --half 5500 --out glo30_uid182.tif <N47E010.tif> <N47E011.tif>
python analysis/schmelzwasser/01_einzugsgebiet.py --uid 182 --fill glo30_uid182.tif --wand 150 --steil 40
python analysis/schmelzwasser/00_daten_holen.py --uid 182 --station 136
python analysis/schmelzwasser/00c_inca_holen.py --uid 182
python analysis/schmelzwasser/02_schmelzwasser.py --uid 182 --station 136 --inca --temp inca --tag _inca
python analysis/schmelzwasser/02_schmelzwasser.py --uid 182 --station 136 --inca --profil lwd_NASS2_LT.csv:1750,lwd_KUET1_LT.csv:2678 --tag _inca_profil
python analysis/schmelzwasser/05_saisonbild.py --uid 182 --tag _inca [--start 2026-10-01 --ende 2026-12-10]
```

Je Feld: Wasser m³ / Ø L/s / stärkster Tag L/s / Tage mit Wasser.

| Zeitraum | **Hauptlauf INCA-Temperatur** | INCA + Stationsprofil | alter Lauf (Copernicus, Umhausen) |
|---|---|---|---|
| 2025/26 Dez–Feb | **730 / 0,09 / 3,2 / 7** | 4 210 / 0,54 / 11,4 / 17 | 4 450 / 0,57 / 11,0 / 16 |
| 2025/26 Nov–März | **5 720 / 0,44 / 8,1 / 33** | 6 510 / 0,50 / 11,4 / 29 | 6 740 / 0,52 / 11,0 / 27 |
| 2025/26 April–Mai | **15 880 / 3,0 / 15,5 / 36** | 14 400 / 2,7 / 14,0 / 36 | 8 950 / 1,7 / 16,1 / 34 |
| 2026/27 Okt bis 10.12. | **3 340 / 0,55 / 11,3 / 17** | 5 140 / 0,84 / 9,2 / 24 | 4 220 / 0,70 / 9,3 / 22 (bis 9.12.) |
| Inversion 29.11.–8.12.2026 | **3 / 0,00 / 0,04 / 1** | 830 / 0,97 / 5,8 / 3 | 920 / 1,1 / 5,5 / 3 |

**Die Temperaturquelle entscheidet über den Hochwinter.** INCA ist gegen Kühtai Hochalter (auf 2678 m umgerechnet,
1,2 km entfernt) im Dez–Feb 1,2 K zu kalt und in der Inversion 2,5 K zu kalt (auch nachts, also kein Strahlungsfehler
des Sensors); im April–Mai ist INCA 2 K zu warm, tagsüber bis 6 K. Über +1 °C (Schmelzschwelle) liegt INCA im Dez–Feb nur
18 Stunden, die Station 139. Für Winter und Inversionen ist deshalb **`_inca_profil` der glaubwürdigere Lauf**.

**Niederschlag:** INCA gibt im Dez–Feb 191 mm statt 112 mm (Umhausen +3 %/100 m). Das Schnee-Maximum ist damit 223 mm
(Profil 189), SNOWGRID 249, vorher 94. Das passt viel besser. Daher auch die größere Frühjahrsschmelze.
BEV statt Copernicus allein (gleicher Antrieb) ändert Dez–Feb von 4 450 auf 3 980 m³, vor allem über die Fläche.

**INCA-Globalstrahlung hat Geländeschatten des 1-km-Gitters.** Der nächste Pixel ist im Winter oft im Schatten (an einem
klaren Mittag rund 65 statt 350 W/m²), obwohl die Wand sonnig ist. Standard ist daher `--gl-modus unverschattet` (Median der
besonnten Pixel im 4×4-Ausschnitt), den Schatten rechnet das Modell selbst auf 10 m. Mit INCA-Temperatur im Dez–Feb:
unverschattet 730, nächster Pixel 570, bilinear 400 m³. INCA-GL gilt zum Zeitstempel (kein Halbstundenversatz).

**Sensitivität Niederschlag × 1,5:** Dez–Feb 730 → 450 m³ (INCA-Temp.) bzw. 4 210 → 4 120 m³ (Profil): mehr Schnee hält im
Winter mehr Schmelzwasser zurück. April–Mai 15 880 → 26 190 bzw. 14 400 → 24 280 m³. Winter durch Wärme, Frühjahr durch Schnee begrenzt.

**Nur die Rinne (Snap 60 m, 1,2 ha, INCA-Temp.):** Dez–Feb 220, Nov–März 1 540, April–Mai 3 720, 2026/27 bisher 830 m³.

Einschränkungen: ETI-Schwelle 1 °C Lufttemperatur verpasst Schmelze an der sonnigen Wand bei Frost; an 53° steiler Wand
bleibt weniger Schnee liegen als gerechnet (kein Abrutschen im Modell); laut Pegeltest beginnt die Frühjahrsschmelze
zu früh. Parameter nicht kalibriert, kein Routing, keine Versickerung. `out/uid_182/*_profil.*` ohne `inca` ist der alte Lauf.

## UID 916 Piösmesfälle, Pitztal (Stand 2026-12-17)

Anlass: Carlos war am 19.11.2026 dort (Tag mit Franz am Flotter Dreier) und fand kaum Eis, "weil auch das Wasser
aus Schneeschmelze gefehlt hat, kaum Schnee da". Das IcePulse-Modell zeigte an dem Tag 1,5 cm.

**Lage.** Laut Climbers Paradise zwei Eissäulen oberhalb der Arzler Alm am Fuß der Rofelewand. Die Fallkoordinate
(2217 m) liegt direkt am Bach, der Snap trifft ihn 57 m weiter nördlich auf 2192 m. Das ist ein echter Bach:
**Einzugsgebiet 1,85 km², 2192–3346 m (Mittel 2688 m)**, bis zur Rofelewand. Westlich (300–440 m) gibt es zwei steile
NO-Rinnen mit nur 0,15 und 0,31 km²; falls die Säulen dort hängen, ist das Wasser grob flächenanteilig kleiner (8 bzw. 17 %).

```
python analysis/schmelzwasser/01_einzugsgebiet.py --uid 916 --dem "<IcePulse>/data/DEM/BEV_1m/mosaik/*.tif"
python analysis/schmelzwasser/00_daten_holen.py --uid 916 --station 210
python analysis/schmelzwasser/00c_inca_holen.py --uid 916
# lwd_SLSE1_LT.csv: Stundenmittel aus data/_cache_weather/station_LWD_SLSE1_20261001.rds (MEZ), erst ab 1.10.2026
python analysis/schmelzwasser/02_schmelzwasser.py --uid 916 --station 210 --inca --temp inca --tag _inca
python analysis/schmelzwasser/02_schmelzwasser.py --uid 916 --station 210 --inca --profil lwd_SLSE1_LT.csv:2410 --tag _inca_profil
python analysis/schmelzwasser/04_eisaufbau.py --uid 916 --start 2026-10-15 --ende 2026-11-19 --profil lwd_SLSE1_LT.csv:2410 --z-station 1454 --tag _inca_profil --flaechen 200,500,1000
python analysis/schmelzwasser/05_saisonbild.py --uid 916 --tag _inca_profil --start 2026-10-01 --ende 2026-12-16
```

Temperatur im Profillauf: St. Leonhard 1454 m (GeoSphere 210) und Seirlöcher Kogel 2410 m (LWD SLSE1, 1,1 km entfernt),
also echte Stationen. SLSE1 gibt es erst ab 1.10.2026: **Für 2025/26 gilt nur der INCA-Lauf** (der Profillauf rechnet
dort mit −6,5 K/km von St. Leonhard und ist zu kalt).

| Zeitraum | INCA-Temp.: Wasser m³ / Ø L/s / Schneefall mm / Schnee am Ende mm | Stationsprofil |
|---|---|---|
| 1.–19.11.2025 | 75 060 / 46 / 32 / 15 | – |
| 1.–19.11.2026 | 13 610 / 8 / 36 / 49 | 30 630 / 19 / 32 / 28 |
| 20.11.–16.12.2026 | 100 / 0,04 / 103 / 152 | 16 570 / 7 / 103 / 122 |

**Vergleich mit dem Bericht vom 19.11.2026**
- Wenig Schnee: stimmt. Im Einzugsgebiet lagen am 19.11. nur 28–49 mm Wasserwert (SNOWGRID 38 mm), also grob 20–40 cm
  Schnee, und vor dem 9.11. fast nichts. Der Schnee kam erst danach (26.11.: +26 mm, 9.–14.12.: +60 mm).
- Wasser war im November trotzdem da, aber nur an warmen Tagen (5.–6., 10.–12., 15. und 17.11., bis 87 L/s Tagesmittel).
  An den Frosttagen (13., 18., 19.11.) kam praktisch nichts. Kälte und Wasser kamen nie zusammen.
- An der Wand (2192 m, Profil) gab es vom 15.10. bis 19.11. nur 684 Kältegradstunden gegen 2 161 Wärmegradstunden.
  Selbst mit unbegrenzt Wasser bleibt die Eisbilanz bei 0 cm; mit dem Wasserangebot gefriert < 0,1 %.
  **Der Mangel war vor allem Kälte, und an den kalten Tagen zusätzlich Wasser.** Das passt zum IcePulse-Wert (≈ 0–1,5 cm).
- Im Vergleich zum Vorjahr (INCA) kam vom 1.–19.11.2026 nur etwa ein Fünftel des Wassers (13 600 gegen 75 100 m³).
- Danach (20.11.–1.12.) war es kalt, aber laut Rechnung kam kein Schmelzwasser; erst 2.–6.12. wieder Pulse (20–60 L/s).
  Das IcePulse-Modell (Wasser immer da) steigt in dieser Zeit auf 24 cm. Ob das stimmt, hängt am Grundwasser- bzw.
  Basisabfluss des Bachs, den diese Rechnung nicht kennt (kein Routing, keine Speicherung, keine Quelle).

Einschränkungen wie oben (ETI-Parameter nicht kalibriert, kein Routing, keine Versickerung). Bei 1,85 km² ist der
Basisabfluss wahrscheinlich nicht null, also ist "kein Wasser" in Frostphasen eine Untergrenze.

### Nachtrag 2026-12-17: die zwei Säulen (von Carlos auf der Lagekarte markiert)

Säule 1: 47.04065, 10.83749 (2202 m), Säule 2: 47.04094, 10.83652 (2206 m). Beide hängen **nicht am Hauptbach**, sondern an
den zwei steilen Rinnen westlich davon. `01_einzugsgebiet.py --lat/--lon --snap 30 --tag _saeule<N>` (neu: `--tag` lässt das Fenster
auf der Fallkoordinate, die Maske liegt damit auf dem Gitter von dem_10m.tif), dann `02_schmelzwasser.py --maske ... --tag ..._saeule<N>`.

| | Säule 1 | Säule 2 |
|---|---|---|
| Einzugsgebiet | 10 ha, 2220–2772 m, Exposition N (11°) | 33 ha, 2201–3102 m, NO (60°) |
| Wasser 1.–19.11.2026 (Profil / INCA) | 1 830 / 1 590 m³ | 6 180 / 4 780 m³ |
| Wasser 1.–19.11.2025 (INCA) | 4 040 m³ | 11 170 m³ |
| Wasser 20.11.–16.12.2026 (Profil) | 930 m³, nur 2.–6.12. | 3 710 m³ |
| Eis 15.10.–19.11. (Wasserlimit, 100 m²) | 0,2 cm | 1,0 cm |
| Eis 20.11.–16.12. mit Wasserlimit / ohne | 3,3 / 96 cm | 4,8 / 96 cm |

Bis 19.11. war es an der Wand zu warm (Eis auch ohne Wasserlimit 0 cm). Ab 20.11. wäre genug Kälte da, aber das Schmelzwasser
kommt nur an den milden Tagen (2.–6.12.), an denen die Wand kaum gefriert. Ohne Quelle oder Basisabfluss bleiben die Säulen dünn.

### Nachtrag 2026-12-17: Säulen mit oberem und unterem Ende

Carlos' Punkte: Säule 1 unten 47.04067, 10.83744 (2197 m), oben 47.04050, 10.83704 (2242 m); Säule 2 unten 47.04096, 10.83653
(2203 m), oben 47.04086, 10.83637 (2235 m). Einzugsgebiet jetzt ab dem oberen Ende (`--snap 15 --tag _oben<N>`, mit 30 m gleich):

- Säule 1: **0,9 ha**, 2235–2412 m (vorher 10 ha: der Snap vom unteren Ende hatte die Nachbarrinne erwischt). Bei 10-m-Raster unsicher.
- Säule 2: **31 ha**, 2203–3318 m (wie vorher).
- Wasser 1.–19.11.2026 (Profil): 205 bzw. 4 120 m³; 20.11.–16.12.: 94 bzw. 855 m³, nur 2.–6.12.
- Eis (100 m²) am 19.11. bei beiden 0 cm, am 16.12. etwa 3 cm (`fig_eisdicke_2026-10-01_oben.png`). Begrenzt hat an den
  Wassertagen die Kälte, an den kalten Tagen das Wasser. Bild: `fig_einzugsgebiete_saeulen.png`.

Korrektur Carlos (15:28): Säule 1 oben 47.04046, 10.83752 (2232 m). Säule 1 liegt genau an einer Verzweigung der Fließwege.
Im 3-m-Raster (`--res 3 --half 1500`, nur Fläche, im Scratch gerechnet): alter oberer Punkt 11 ha bis 3030 m, neuer Punkt 0,1 ha
(Snap 8 m) oder 5 ha bis 2660 m (Snap 15 m); Säule 2 robust 24 ha bis 3320 m (`fig_einzugsgebiete_3m.png`).
Für die Eisdicke ist das fast egal: Mit 10 ha und mit 0,9 ha kommen am 16.12. jeweils etwa 3 cm heraus, weil an den Tagen mit
Wasser die Kälte begrenzt.
