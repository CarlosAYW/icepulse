"""Schritt 3: Abbildungen zur Schmelzwasser-Rechnung.

Aufruf: python 03_abbildungen.py --uid 840
Ausgabe: out/uid_<UID>/fig_karte_einzugsgebiet.png, fig_saisonverlauf.png
"""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from pyproj import Transformer

HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("--uid", type=int, required=True)
a = ap.parse_args()
OUT = HERE / "out" / f"uid_{a.uid}"
info = json.loads((OUT / "catchment_info.json").read_text(encoding="utf-8"))
summ = json.loads((OUT / "summary.json").read_text(encoding="utf-8"))

# ---- Karte ------------------------------------------------------------------------------
with rasterio.open(OUT / "dem_10m.tif") as s:
    z = s.read(1).astype(float); T = s.transform; crs = s.crs; z[z == s.nodata] = np.nan
with rasterio.open(OUT / "catchment_mask.tif") as s:
    m = s.read(1) == 1
r, c = np.nonzero(m)
pad = 60
r0, r1 = max(r.min() - pad, 0), min(r.max() + pad, z.shape[0])
c0, c1 = max(c.min() - pad, 0), min(c.max() + pad, z.shape[1])
zz = z[r0:r1, c0:c1]
gy, gx = np.gradient(zz, 10)
sl = np.arctan(np.hypot(gx, gy)); asp = np.arctan2(-gx, gy)
hs = np.sin(np.radians(45)) * np.cos(sl) + np.cos(np.radians(45)) * np.sin(sl) * np.cos(np.radians(315) - asp)
ext = [T.c + c0 * 10, T.c + c1 * 10, T.f - r1 * 10, T.f - r0 * 10]
fig, ax = plt.subplots(figsize=(8, 8))
ax.imshow(hs, cmap="gray", extent=ext, vmin=-0.2, vmax=1)
cs = ax.contour(np.flipud(zz), levels=np.arange(0, 4000, 50), colors="saddlebrown", linewidths=0.5,
                extent=[ext[0], ext[1], ext[2], ext[3]])
ax.clabel(cs, fmt="%d", fontsize=7)
ax.contour(np.flipud(m[r0:r1, c0:c1].astype(float)), levels=[0.5], colors="deepskyblue", linewidths=2.2,
           extent=[ext[0], ext[1], ext[2], ext[3]])
x0, y0 = Transformer.from_crs(4326, crs, always_xy=True).transform(info["lon"], info["lat"])
ax.plot(x0, y0, "o", color="red", mec="k", ms=9, label="Eisfall-Koordinate")
if info.get("outlet") == "wand":
    ax.add_patch(plt.Circle((x0, y0), info["wand_radius_m"], fill=False, color="red", ls="--",
                            label=f"Wandbereich {info['wand_radius_m']:.0f} m"))
ax.set_title(f"UID {a.uid} {info['name']}\nEinzugsgebiet {summ['area_ha']} ha, "
             f"{summ['z_min']}–{summ['z_max']} m (DGM 10 m)", fontsize=11)
ax.set_xticks([]); ax.set_yticks([]); ax.legend(loc="lower right")
fig.tight_layout(); fig.savefig(OUT / "fig_karte_einzugsgebiet.png", dpi=120); plt.close(fig)

# ---- Saisonverlauf ------------------------------------------------------------------------
d = pd.read_csv(OUT / "daily_catchment.csv", parse_dates=["date"]).set_index("date")
seasons = [("2025/26", "2025-10-01", "2026-05-31"), ("2026/27 bisher", "2026-10-01", str(d.index[-1].date()))]
fig, axes = plt.subplots(3, 2, figsize=(14, 9), sharex="col", gridspec_kw=dict(width_ratios=[8, 2.3]))
for k, (lab, b0, b1) in enumerate(seasons):
    p = d.loc[b0:b1]
    ax = axes[0, k]
    ax.bar(p.index, p.outflow_Ls, color="tab:blue", width=1, label="Schneemodell (B): Wasser frei")
    ax.plot(p.index, p.sg_release_Ls, color="tab:orange", lw=1, label="SNOWGRID (A): SWE-Abnahme")
    ax.axvspan(pd.Timestamp(b0[:4] + "-12-01"), pd.Timestamp(str(int(b0[:4]) + 1) + "-02-28"), color="k", alpha=0.06)
    ax.set_ylabel("L/s (Tagesmittel)"); ax.set_title(lab)
    if k == 0: ax.legend(fontsize=8)
    ax = axes[1, k]
    ax.plot(p.index, p.swe_model_mm, color="tab:blue", label="SWE Modell")
    ax.plot(p.index, p.swe_snowgrid_mm, color="tab:orange", label="SWE SNOWGRID")
    ax.set_ylabel("SWE mm")
    if k == 0: ax.legend(fontsize=8)
    ax = axes[2, k]
    ax.plot(p.index, p.T_mean, color="tab:red", lw=1)
    ax.axhline(0, color="k", lw=0.5)
    ax.set_ylabel("T Gebiet °C")
fig.suptitle(f"UID {a.uid} {info['name']}: Schmelzwasser aus dem Einzugsgebiet ({summ['area_ha']} ha), "
             f"Station {summ['station']}; grau = Dez–Feb", fontsize=11)
fig.autofmt_xdate(); fig.tight_layout(); fig.savefig(OUT / "fig_saisonverlauf.png", dpi=110); plt.close(fig)
print("Abbildungen geschrieben:", OUT)
