"""Bachspeisung nachschärfen (nach 02_auswerten.py laufen lassen).

Carlos hat in zwei Runden 34 Eisfälle mit ja/nein bewertet
(daten/bach_bewertung_carlos.json). Daraus:

* Liegt der kartierte Bach 20 bis 75 m entfernt, war es fast immer KEIN Bach am
  Eisfall (2 von 7 ja): Der Bach läuft unten in der Schlucht oder im Tal, der
  Eisfall hängt an der Seitenwand.
* Liegt er bis 20 m entfernt, aber das Gelände rundherum ist flach (mittlere
  Neigung im 30-m-Umkreis aus dem 1-m-DGM unter 29°), liegt der Punkt am Talboden
  am Bach, nicht am Eis.
* Fließwege aus dem DGM allein (Einzugsgebiet am Eisfall) trennen nicht: steile
  Rinnen mit 5–15 ha waren genauso oft trocken wie nass. Daher kein „nur Gelände“.
* Sehr kleine Rinnsale, die in keiner Karte stehen, findet keine Regel.

Regel: bachgespeist = kartierter Bach (GGN-Bach oder OSM stream/drain/ditch)
höchstens 20 m entfernt UND Neigung im 30-m-Umkreis mindestens 29°.
Auf den 34 Bewertungen: 25 richtig, 8 von 10 „ja“ stimmen, 7 übersehene
(meist Rinnsale „nicht der aus OSM“). Vorher (75 m): 20 richtig.

Klassen:
  bach_am_eisfall  bachgespeist (Regel oben)
  bach_talboden    Bach ≤ 20 m, aber flaches Gelände
  bach_daneben     Bach 20–75 m (Seitenwand, Schlucht daneben)
  fluss_daneben, nein, ausserhalb_at wie in 02_auswerten.py
Carlos' eigene Bewertungen (ja/nein) gehen vor.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

HIER = Path(__file__).resolve().parent
D = HIER / "daten"
D_MAX, NEIG_MIN = 20, 29

x = pd.read_csv(HIER / "bachspeisung.csv", sep=";")
if "klasse_karte" in x.columns:
    raise SystemExit("bachspeisung.csv ist schon geprüft, erst 02_auswerten.py laufen lassen")
dgm = json.loads((D / "dgm_fliesswege.json").read_text())
lab = json.loads((D / "bach_bewertung_carlos.json").read_text())


def f(u, k):
    o = dgm.get(str(u))
    return np.nan if not o or o.get(k) is None else o[k]


for k, n in (("A0", "dgm_a0_km2"), ("s15", "dgm_gefaelle15_grad"), ("neig30", "dgm_neigung30_grad")):
    x[n] = [f(u, k) for u in x.uid]

x["klasse_karte"] = x.klasse
karte = x.klasse.isin(["sicher", "wahrscheinlich"])
nah = karte & (x.abstand_bach_m <= D_MAX)
steil = x.dgm_neigung30_grad >= NEIG_MIN
x.loc[nah & steil, "klasse"] = "bach_am_eisfall"
x.loc[nah & ~steil, "klasse"] = "bach_talboden"
x.loc[karte & ~nah, "klasse"] = "bach_daneben"

for u, l in lab.items():
    i = x.index[x.uid == int(u)]
    if len(i) == 0 or l.get("speisung") not in ("ja", "nein"):
        continue
    x.loc[i, "klasse"] = "bach_am_eisfall" if l["speisung"] == "ja" else "nein"
    t = f"von Carlos bewertet: {l['speisung']}" + (f", {l['groesse']}er Bach" if l.get("groesse") else "")
    if l.get("notiz"):
        t += f" ({l['notiz']})"
    x.loc[i, "notiz"] = t

x["bachgespeist"] = x.klasse == "bach_am_eisfall"
x.to_csv(HIER / "bachspeisung.csv", sep=";", index=False)
print(x.klasse.value_counts().to_string())
print("bachgespeist in AT:", int(x.bachgespeist.sum()), "von", int((x.klasse != "ausserhalb_at").sum()))
