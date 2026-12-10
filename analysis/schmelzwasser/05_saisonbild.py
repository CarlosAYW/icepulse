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
    x.grid(axis="y", color="#eeeeee"); x.spines[["top", "right"]].set_visible(False)
ax[2].xaxis.set_major_locator(mdates.MonthLocator()); MON = "Jän Feb Mär Apr Mai Jun Jul Aug Sep Okt Nov Dez".split()
ax[2].xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{MON[mdates.num2date(v).month-1]} {mdates.num2date(v):%y}"))
fig.text(0.01, 0.005, "Modell: ETI-Schneeschmelze je 10-m-Zelle (Copernicus GLO-30). Temperatur: Stationen Kühtai Hochalter 2678 m, "
         "Nassereither Alm 1750 m, Umhausen 1035 m.\nStrahlung und Niederschlag: Umhausen (+3 %/100 m). Ohne Versickerung und Fließzeit, "
         "Wasser = Obergrenze dessen, was am Wandfuß ankommen kann.", fontsize=7, color="#666666")
fig.tight_layout(rect=(0, 0.05, 1, 1))
fig.savefig(OUT / f"fig_saison{a.tag}_{a.start[:4]}.png", dpi=150)
print("ok")
