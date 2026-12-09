"""Abbildung und Kennzahlen zum Pegeltest Fundusalm (nach 02_pegeltest_schnee.py)."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

D = Path(__file__).resolve().parent / "daten"
r = pd.read_csv(D / "fundus_modell_roh.csv", parse_dates=["date"]).set_index("date")
g = pd.read_csv(D / "fundus_modell_grad3.csv", parse_dates=["date"]).set_index("date")
fig, axs = plt.subplots(5, 1, figsize=(10, 12), sharey=False)
kenn = {}
for ax, y in zip(axs, range(2019, 2024)):
    p, pg = r.loc[f"{y-1}-10-01":f"{y}-06-30"], g.loc[f"{y-1}-10-01":f"{y}-06-30"]
    ax.fill_between(p.index, p.q_mess_Ls, color="#9ad7f5", label="gemessen (eHYD)")
    ax.plot(p.index, p.q_modell_Ls, color="#a8551b", lw=1, label="Modell, Stationsniederschlag")
    ax.plot(pg.index, pg.q_modell_Ls, color="#0a4f9a", lw=1, label="Modell, +3 % Niederschlag je 100 m")
    ax.set_yscale("log"); ax.set_ylim(20, 3000); ax.set_ylabel("L/s"); ax.set_title(f"Winter {y-1}/{y % 100:02d}", fontsize=10, loc="left")
    ax.grid(alpha=.3, which="both")
    # Schmelzbeginn: erster Tag ab 1.3., an dem der Abfluss das 2-Fache des Feb-Mittels übersteigt (7-Tage-Mittel)
    def beginn(s):
        b = s.loc[f"{y}-02-01":f"{y}-02-28"].mean(); s7 = s.loc[f"{y}-03-01":].rolling(7).mean()
        hit = s7[s7 > 2 * b]
        return hit.index[0] if len(hit) else None
    bm, bo = beginn(p.q_mess_Ls), beginn(pg.q_modell_Ls)
    mj = pg.loc[f"{y}-03-01":]
    kenn[f"{y-1}/{y % 100:02d}"] = dict(schmelzbeginn_mess=str(bm.date()) if bm is not None else None,
                                         schmelzbeginn_modell=str(bo.date()) if bo is not None else None,
                                         korrelation_log_maerz_juni=round(float(np.corrcoef(np.log(mj.q_mess_Ls), np.log(mj.q_modell_Ls))[0, 1]), 2))
axs[0].legend(fontsize=8, loc="upper left")
fig.suptitle("Pegeltest Fundusbach (Fundusalm, 13,1 km², 1580–3080 m): Schneemodell gegen Messung", fontsize=11)
plt.tight_layout(); plt.savefig(D.parent / "pegeltest_fundus.png", dpi=110)
json.dump(kenn, open(D / "fundus_kennzahlen.json", "w"), indent=1)
print(json.dumps(kenn, indent=1))
