"""Bachspeisung mit dem Gelände prüfen (nach 02_auswerten.py laufen lassen).

Carlos' Bewertung (Dez 2026) zeigte: Oft liegt ein Bach in einer steilen Schlucht
nahe am Punkt, der Eisfall hängt aber an der Seitenwand. Der Bach läuft dann
nicht durch den Eisfall. Deshalb zählt jetzt, ob die Fließlinie aus dem 1-m-DGM
(auf 5 m gemittelt, D8) durch den Eisfall selbst läuft.

Merkmale aus 06_dgm_fliesswege.py (daten/dgm_fliesswege.json):
  A0     Einzugsgebiet der Zelle am Eisfall (±5 m), km²
  s15    Gefälle der Fließlinie an der größten Rinne im 15-m-Umkreis, Grad
  neig30 mittlere Hangneigung im 30-m-Umkreis, Grad

Klassen:
  durch_eisfall  kartierter Bach (GGN/OSM ≤ 75 m) UND Rinne durch den Eisfall (A0 ≥ 0,01 km²)
  nur_dgm        keine Karte, aber deutliche steile Rinne durch den Eisfall
                 (A0 ≥ 0,05 km², s15 ≥ 15°, neig30 ≥ 30°)
  seitenwand     kartierter Bach ≤ 75 m, aber er läuft am Eisfall vorbei
  fluss_daneben, nein, ausserhalb_at wie in 02_auswerten.py
Carlos' eigene Bewertungen (daten/bach_bewertung_carlos.json, ja/nein) gehen vor.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

HIER = Path(__file__).resolve().parent
D = HIER / "daten"
A0_KARTE, A0_DGM, S_MIN, NEIG_MIN = 0.01, 0.05, 15, 30

x = pd.read_csv(HIER / "bachspeisung.csv", sep=";")
if "klasse_karte" in x.columns:
    raise SystemExit("bachspeisung.csv ist schon geprüft, erst 02_auswerten.py laufen lassen")
dgm = json.loads((D / "dgm_fliesswege.json").read_text())
lab = json.loads((D / "bach_bewertung_carlos.json").read_text())


def f(u, k):
    o = dgm.get(str(u))
    return np.nan if not o or o.get(k) is None else o[k]


for k, n in (("A0", "dgm_a0_km2"), ("A15", "dgm_a15_km2"), ("s15", "dgm_gefaelle15_grad"), ("neig30", "dgm_neigung30_grad")):
    x[n] = [f(u, k) for u in x.uid]

x["klasse_karte"] = x.klasse
karte = x.klasse.isin(["sicher", "wahrscheinlich"])
at = x.klasse != "ausserhalb_at"
durch = x.dgm_a0_km2 >= A0_KARTE
rinne = (x.dgm_a0_km2 >= A0_DGM) & (x.dgm_gefaelle15_grad >= S_MIN) & (x.dgm_neigung30_grad >= NEIG_MIN)
manuell = x.notiz.fillna("").str.len() > 0  # Overrides aus 02_auswerten.py (z. B. 840)

x.loc[at & karte & durch & ~manuell, "klasse"] = "durch_eisfall"
x.loc[at & karte & ~durch & ~manuell, "klasse"] = "seitenwand"
x.loc[at & ~karte & rinne & ~manuell, "klasse"] = "nur_dgm"

for u, l in lab.items():
    i = x.index[x.uid == int(u)]
    if len(i) == 0 or l.get("speisung") not in ("ja", "nein"):
        continue
    x.loc[i, "klasse"] = "durch_eisfall" if l["speisung"] == "ja" else "nein"
    t = f"von Carlos bewertet: {l['speisung']}" + (f", {l['groesse']}er Bach" if l.get("groesse") else "")
    if l.get("notiz"):
        t += f" ({l['notiz']})"
    x.loc[i, "notiz"] = t

x["bachgespeist"] = x.klasse.isin(["durch_eisfall", "nur_dgm"])
x.to_csv(HIER / "bachspeisung.csv", sep=";", index=False)
print(x.klasse.value_counts().to_string())
print("bachgespeist in AT:", int(x.bachgespeist.sum()), "von", int(at.sum()))
