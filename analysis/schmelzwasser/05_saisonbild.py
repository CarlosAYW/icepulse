"""Saisonbild: tägliches Schmelz-/Regenwasser aus dem Einzugsgebiet, Modell-Schnee und Temperatur.

Aufruf: python 05_saisonbild.py --uid 182 --tag _profil
Ausgabe: out/uid_<UID>/fig_saison<tag>.png (drei Felder untereinander, gemeinsame Zeitachse, keine Doppelachse)
"""
import argparse, json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import matplotlib.ticker
import pandas as pd

HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("--uid", type=int, required=True)
ap.add_argument("--tag", default="")
ap.add_argument("--start", default="2025-10-01"); ap.add_argument("--ende", default="2026-05-31")
a = ap.parse_args()
OUT = HERE / "out" / f"uid_{a.uid}"
s = json.loads((OUT / f"summary{a.tag}.json").read_text(encoding="utf-8"))
d = pd.read_csv(OUT / f"daily_catchment{a.tag}.csv", parse_dates=["date"]).set_index("date").loc[a.start:a.ende]

BLAU, GRAU, TEXT = "#2a6fdb", "#8a94a6", "#333333"
plt.rcParams.update({"font.size": 9, "axes.edgecolor": "#bbbbbb", "axes.labelcolor": TEXT,
                     "xtick.color": TEXT, "ytick.color": TEXT})
fig, ax = plt.subplots(3, 1, figsize=(9, 6.4), sharex=True, gridspec_kw={"height_ratios": [2.2, 1, 1]})
ax[0].bar(d.index, d.outflow_Ls, width=0.9, color=BLAU, linewidth=0)
ax[0].set_ylabel("Wasser aus dem\nEinzugsgebiet (L/s,\nTagesmittel)")
ax[0].set_title(f"{s['name']} (UID {a.uid}): Schmelz- und Regenwasser je Tag, "
                f"{s['area_ha']:.1f} ha, {s['z_min']}–{s['z_max']} m", loc="left", fontsize=10, color=TEXT)
ax[1].fill_between(d.index, d.swe_model_mm, color=GRAU, alpha=.45, linewidth=0)
ax[1].plot(d.index, d.swe_model_mm, color=GRAU, lw=1.5)
ax[1].set_ylabel("Schnee im\nEinzugsgebiet\n(mm Wasserwert)")
ax[2].plot(d.index, d.T_mean, color=TEXT, lw=1.2)
ax[2].axhline(0, color="#bbbbbb", lw=.8)
ax[2].set_ylabel("Lufttemperatur\nEinzugsgebiet\n(°C, Tagesmittel)")
for x in ax:
    x.set_axisbelow(True); x.grid(axis="y", color="#eeeeee"); x.spines[["top", "right"]].set_visible(False)
ax[2].xaxis.set_major_locator(mdates.MonthLocator()); MON = "Jän Feb Mär Apr Mai Jun Jul Aug Sep Okt Nov Dez".split()
ax[2].xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{MON[mdates.num2date(v).month-1]} {mdates.num2date(v):%y}"))
dem = ", ".join(json.loads((OUT / "catchment_info.json").read_text(encoding="utf-8")).get("dem", []))
DGM = "BEV-ALS-DTM 1 m" if "DTM1m" in dem else "Copernicus GLO-30"
INCA = str(s.get("strahlung_niederschlag", "")).startswith("INCA")
PROFIL = {"lwd_NASS2_LT.csv:1750,lwd_KUET1_LT.csv:2678": "Kühtai Hochalter 2678 m, Nassereither Alm 1750 m, Umhausen 1035 m",
          "lwd_SLSE1_LT.csv:2410": "Seirlöcher Kogel 2410 m, St. Leonhard im Pitztal 1454 m"}
TQ = ("INCA (1 km, auf Zellhöhe umgerechnet)" if s.get("temperatur") == "INCA-T2M"
      else ("Stationen " + PROFIL.get(s["temperatur_profil"], s["temperatur_profil"])) if s.get("temperatur_profil")
      else f"Station {s['station']}")
SQ = "INCA" if INCA else f"Station {s['station']} (+{s.get('rr_gradient_prozent_100m', 0):g} %/100 m)"
fig.text(0.01, 0.005, f"Modell: ETI-Schneeschmelze je 10-m-Zelle ({DGM}). Temperatur: {TQ}.\nStrahlung und Niederschlag: {SQ}. "
         "Ohne Versickerung und Fließzeit, Wasser = Obergrenze dessen, was am Wandfuß ankommen kann.\n"
         + ("Data source: GeoSphere Austria - https://data.hub.geosphere.at" if INCA else ""), fontsize=6.5, color="#666666")
fig.tight_layout(rect=(0, 0.065, 1, 1))
fig.savefig(OUT / f"fig_saison{a.tag}_{a.start[:4]}.png", dpi=150)
print("ok")
