"""Schritt 4: Wie viel vom Schmelzwasser kann an der Wand zu Eis werden?

Tagesbilanz an der Eisfläche (Höhe der Fallkoordinate):
- Gefrierkapazität wie im IcePulse-Modell (scripts/diagram_uid.R): 0,50 mm Eis je Kältegradstunde (FDH),
  ohne Wind- und Trockenheitsfaktor (die sind >= 1, also eher Untergrenze)
- Abschmelzen 0,60 mm je Wärmegradstunde (PDH), ohne Strahlungsschmelze an der Wand
- Eis entsteht nur aus angebotenem Wasser: gefroren = min(Wasserangebot, Kapazität) je Tag
Temperatur an der Wand je Stunde aus dem Höhenprofil (Umhausen + Nassereither Alm).

Aufruf: python 04_eisaufbau.py --uid 840 --start 2026-11-22 [--flaechen 300,750,1500]
"""
import argparse, json
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("--uid", type=int, required=True)
ap.add_argument("--start", default="2026-11-22")
ap.add_argument("--ende", default=None)
ap.add_argument("--flaechen", default="300,750,1500", help="angenommene Eisfläche in m²")
ap.add_argument("--profil", default="lwd_NASS2_LT.csv:1750")
ap.add_argument("--z-station", type=float, default=1035.0, help="Höhe der Talstation (Umhausen 1035 m)")
ap.add_argument("--tag", default="_profil", help="welche daily_catchment<tag>.csv das Wasser liefert")
a = ap.parse_args()
OUT = HERE / "out" / f"uid_{a.uid}"; DATA = HERE / "data" / f"uid_{a.uid}"
info = json.loads((OUT / "catchment_info.json").read_text(encoding="utf-8"))
Z_WAND = 1405.0 if a.uid == 840 else info["pour_z"]
d = pd.read_csv(OUT / f"daily_catchment{a.tag}.csv", parse_dates=["date"]).set_index("date")
st = next(DATA.glob("station_*_1h.csv"))
u = pd.read_csv(st, parse_dates=["time"]).set_index("time").tl
u.index = u.index.tz_localize(None)
fn, zp = a.profil.split(":"); zp = float(zp)
n = pd.read_csv(DATA / fn, parse_dates=["time"]).set_index("time").value
n.index = n.index - pd.Timedelta(hours=1)
n = n[~n.index.duplicated()].reindex(u.index).interpolate(limit=3)
Z_ST = a.z_station
tw = (u + (n - u) * (Z_WAND - Z_ST) / (zp - Z_ST)).fillna(u - 0.0065 * (Z_WAND - Z_ST))
df = pd.DataFrame({"T_wand": tw.resample("D").mean(),
                   "FDH": (-tw).clip(lower=0).resample("D").sum(),
                   "PDH": tw.clip(lower=0).resample("D").sum(),
                   "wasser_m3": d.outflow_m3}).loc[a.start:a.ende]
res = {}
for A in [float(x) for x in a.flaechen.split(",")]:
    cap = 0.50 * df.FDH / 1000 * A * 0.917            # m³ Wasser, die gefrieren könnten
    frz = np.minimum(df.wasser_m3, cap)
    melt = 0.60 * df.PDH / 1000 * A                    # m³ Eis
    ice, s = 0.0, []
    for f, m in zip(frz, melt):
        ice = max(0.0, ice + f / 0.917 - m); s.append(ice)
    df[f"eis_m3_A{A:.0f}"] = s
    res[f"{A:.0f} m²"] = dict(wasser_angebot_m3=round(df.wasser_m3.sum()), gefrierkapazitaet_m3=round(cap.sum()),
                             gefroren_m3=round(frz.sum()), anteil_gefroren=round(frz.sum() / max(df.wasser_m3.sum(), 1e-9), 3),
                             eis_ende_m3=round(s[-1]), eis_dicke_cm=round(s[-1] / A * 100, 1),
                             eis_dicke_ohne_wasserlimit_cm=round(max(0, (0.5 * df.FDH.sum() - 0.6 * df.PDH.sum()) / 10), 1))
df.round(2).to_csv(OUT / f"eisaufbau_{a.start}{a.tag}.csv", index_label="date")
(OUT / f"eisaufbau_{a.start}{a.tag}.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
print(json.dumps(res, indent=2, ensure_ascii=False))
