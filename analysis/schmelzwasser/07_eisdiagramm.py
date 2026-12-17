"""Schritt 7: Eisdicke aus der Wasserrechnung als Diagramm, gegen das IcePulse-Modell der Webseite.

Liest out/uid_<UID>/eisaufbau_<start><tag>.csv (aus 04_eisaufbau.py) je Säule und icepulse_modell_<UID>.csv
(10-min-Werte aus data/_cache_model/state_uid<UID>_*.rds). Eisdicke = Eisvolumen / angenommene Eisfläche.

Aufruf: python 07_eisdiagramm.py --uid 916 --start 2026-10-01 --tags _inca_profil_saeule1,_inca_profil_saeule2
"""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("--uid", type=int, required=True)
ap.add_argument("--start", default="2026-10-01")
ap.add_argument("--tags", required=True)
ap.add_argument("--namen", default="Säule 1,Säule 2")
a = ap.parse_args()
OUT = HERE / "out" / f"uid_{a.uid}"
tags, namen = a.tags.split(","), a.namen.split(",")
web = pd.read_csv(OUT / f"icepulse_modell_{a.uid}.csv", parse_dates=["time"]).set_index("time").eis_cm
web.index = web.index.tz_localize("UTC").tz_convert("Europe/Vienna").tz_localize(None)
web = web.resample("D").max()

fig, ax = plt.subplots(len(tags) + 2, 1, figsize=(11, 3.0 * len(tags) + 4.4), sharex=True,
                       gridspec_kw=dict(height_ratios=[3] * len(tags) + [1.6, 1.4]))
FARBE = ["#1f6fd1", "#e07b1f"]
ds = []
for i, (t, n) in enumerate(zip(tags, namen)):
    d = pd.read_csv(OUT / f"eisaufbau_{a.start}{t}.csv", parse_dates=["date"]).set_index("date")
    ds.append(d)
    ohne, s = [], 0.0
    for f, p in zip(d.FDH, d.PDH):
        s = max(0.0, s + (0.5 * f - 0.6 * p) / 10); ohne.append(s)
    x = ax[i]
    x.axhspan(15, 200, color="#e8f3ea", zorder=0)
    x.axhline(15, color="#2e7d32", lw=0.8); x.text(d.index[0], 15.5, " 15 cm: kletterbar", color="#2e7d32", fontsize=9, va="bottom")
    x.plot(d.index, ohne, color="#999", lw=1.2, ls="--", label="nur Temperatur (Wasser immer da)")
    x.plot(web.index, web.values, color="#222", lw=1.4, label="IcePulse-Webseite (UID 916, Koordinate am Bach)")
    for A, al in ((100, 1.0), (300, 0.55)):
        x.plot(d.index, d[f"eis_m3_A{A}"] / A * 100, color=FARBE[i], lw=2.2, alpha=al,
               label=f"mit Schmelzwasser, Eisfläche {A} m²")
    x.set_ylim(0, max(40, max(web.max(), 30) * 1.15)); x.set_ylabel("Eisdicke (cm)")
    x.set_title(n, loc="left", fontsize=11, fontweight="bold")
    x.legend(loc="upper left", fontsize=8.5, frameon=False, bbox_to_anchor=(0, 0.93))
x = ax[-2]
w = 0.4
for i, (d, n) in enumerate(zip(ds, namen)):
    x.bar(d.index + pd.Timedelta(hours=-5 + 10 * i), d.wasser_m3 / 86.4, width=w, color=FARBE[i], label=n)
x.set_ylabel("Wasser aus\nder Rinne (L/s)"); x.legend(fontsize=8.5, frameon=False, loc="upper right")
x = ax[-1]
x.plot(ds[0].index, ds[0].T_wand, color="#222", lw=1.2); x.axhline(0, color="#999", lw=0.8)
x.fill_between(ds[0].index, ds[0].T_wand, 0, where=ds[0].T_wand < 0, color="#9ecae1", interpolate=True)
x.set_ylabel("Temperatur\nan der Wand (°C)")
MON = "Jän Feb Mär Apr Mai Jun Jul Aug Sep Okt Nov Dez".split()
x.xaxis.set_major_locator(mdates.DayLocator(bymonthday=[1, 15]))
x.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{mdates.num2date(v).day}. {MON[mdates.num2date(v).month-1]}"))
for y in ax:
    y.spines[["top", "right"]].set_visible(False); y.grid(axis="y", color="#eee"); y.set_axisbelow(True)
    y.axvline(pd.Timestamp("2026-11-19"), color="#c62828", lw=1, ls=":")
ax[0].text(pd.Timestamp("2026-11-19"), ax[0].get_ylim()[1] * 0.97, " 19.11.: vor Ort, kaum Eis", color="#c62828", fontsize=9, va="top")
fig.suptitle("Piösmesfälle: Eisdicke aus dem Schmelzwasser der Rinnen", x=0.01, ha="left", fontsize=13)
fig.text(0.01, 0.005, "Wasser: ETI-Schneeschmelze + Regen im Einzugsgebiet (BEV 1 m, INCA-Strahlung/Niederschlag, Temperatur Seirlöcher Kogel 2410 m "
         "und St. Leonhard 1454 m),\nohne Quelle/Basisabfluss. Eis: 0,50 mm je Kältegradstunde, 0,60 mm Abschmelzen je Wärmegradstunde, "
         "gefroren wird höchstens das Wasser des Tages. Data source: GeoSphere Austria, LWD Tirol.",
         fontsize=7.5, color="#666")
fig.tight_layout(rect=(0, 0.035, 1, 0.97))
f = OUT / f"fig_eisdicke_{a.start}.png"
fig.savefig(f, dpi=130); print(f)
