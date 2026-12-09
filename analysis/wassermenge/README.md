# Wassermenge aus dem Einzugsgebiet prüfen

Carlos (9.12.2026): Wie sicher ist die Wassermenge aus dem Einzugsgebiet? Prüfung an gemessenen Pegeln.

## 1. Winter-Basisabfluss kleiner Pegel (eHYD)
`daten/pegel_q.csv`: alle 628 Abflusspegel mit Q-Tagesmittel aus eHYD (Stammdaten: Einzugsgebiet, Pegelnullpunkt).
`daten/monat.json`: Monatsmittel und -minima 2005–2023 von 18 Pegeln mit 9–40 km² über 950 m.
Ergebnis (`jaenner_spende.png` in project-files): Jänner-Spende über 1200 m 3–11 L/s/km² (Median ~7),
unter 1000 m 7–40 (Winterregen). Passt zu Gauthier et al. 2013 (J. Glaciol. 59(215): 1,8 km², 6–7 L/s ≈ 3,5 L/s/km²).

Datenweg: eHYD nur über den eingebauten Browser (Container/VM gesperrt):
`/services/Messstellen/json?filter=alle`, `/services/MessstellenExtraData/owf?id=<HZB>&file=<n>` (1 Stammdaten, 5 Q-Tagesmittel).

## 2. Schneemodell gegen Pegel Fundusalm (HZB 230383)
`02_pegeltest_schnee.py`: Modell aus `analysis/schmelzwasser/02_schmelzwasser.py` (ETI, Literaturparameter)
auf das Einzugsgebiet (Copernicus DEM 30 m → 25 m, pysheds, 13,09 km², 1580–3081 m), Station Umhausen 136 (1035 m),
Winter 2018/19–2022/23. Routing: zwei Speicher (2 d / 60 d, je halb), gesetzt, nicht angepasst.
`03_pegeltest_abbildung.py` → `pegeltest_fundus.png`, `daten/fundus_kennzahlen.json`.

Befund:
- Wassermenge Okt–Juni: mit Stationsniederschlag 70–75 % der Messung, mit +3 %/100 m 80–100 %.
- Hochwinter (Dez–Feb): Modell ohne Schmelze, Messung ebenfalls nur langsam fallender Basisabfluss. Passt.
- Schmelzbeginn: Modell 4–7 Wochen zu früh (März statt Mitte/Ende April); 1.3.–15.4. gibt das Modell
  2- bis 3-mal so viel Wasser ab wie gemessen. Ursache offen (Kältespeicher/Wiedergefrieren in der Schneedecke,
  Versickerung, zu warme Temperatur aus der Talstation, Strahlungsschmelze).
- Folge für Eisfälle: Schmelzpulse im Winter (z. B. UID 840) sind eher zu hoch.
