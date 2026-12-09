"""Pegeltest: Schneemodell der Schmelzwasser-Rechnung an einem gemessenen Einzugsgebiet.

Gleiches Modell wie analysis/schmelzwasser/02_schmelzwasser.py (ETI nach Pellicciotti et al. 2005,
Albedo nach Brock et al. 2000, Strahlung auf Neigung/Exposition/Horizont, Literaturparameter, NICHT
kalibriert), hier auf den Pegel Fundusalm (Fundusbach, HZB 230383, 13,1 km², eHYD) angewandt und
mit der Station Umhausen (GeoSphere 136, 1035 m) angetrieben.

Was geprüft wird: Kommt aus Niederschlag + Schneeschmelze ungefähr die gemessene Wassermenge heraus,
und stimmt der Zeitpunkt der Schmelze? Dafür wird der Wasseraustrag aus der Schneedecke über zwei
Speicher (schnell 2 Tage, langsam 60 Tage, je halb) zum Pegel geleitet. Die Speicher sind gesetzt,
nicht angepasst. Gelände: Copernicus DEM 30 m (BEV-Mosaik hat dort Lücken), 25 m, EPSG:3035.

Aufruf: python 02_pegeltest_schnee.py [--pkorr 1.0] [--pgrad 0.0]
  --pkorr  Faktor auf den Stationsniederschlag (Messfehler bei Schnee)
  --pgrad  Zunahme des Niederschlags je 100 m über der Station (Anteil, z. B. 0.05)
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from pyproj import Transformer

HERE = Path(__file__).resolve().parent
D = HERE / "daten"
ap = argparse.ArgumentParser()
ap.add_argument("--pkorr", type=float, default=1.0)
ap.add_argument("--pgrad", type=float, default=0.0)
ap.add_argument("--tag", default="")
a = ap.parse_args()

LAPSE, TT, TF, SRF = -0.0065, 1.0, 0.05, 0.0094
T_SNOW, T_RAIN = 0.5, 2.5
ALB_MAX, ALB_MIN, P1, P2 = 0.86, 0.50, 0.86, 0.155
LWC_MAX, GROUND_ALB = 0.05, 0.6
Z_ST, A_PEGEL = 1035.0, 13.1e6

with rasterio.open(D / "fundus_dem25.tif") as s:
    z = s.read(1).astype(float); T = s.transform; res = s.res[0]; crs = s.crs
    z[z == s.nodata] = np.nan
with rasterio.open(D / "fundus_mask25.tif") as s:
    mask = s.read(1) == 1
ny, nx = z.shape
gy, gx = np.gradient(z, res)
slope = np.arctan(np.hypot(gx, gy)); aspect = np.radians((np.degrees(np.arctan2(-gx, gy)) + 360) % 360)
ii, jj = np.nonzero(mask); nc = len(ii)
zc, sc, ac = z[ii, jj], slope[ii, jj], aspect[ii, jj]
A = nc * res * res
print(f"{nc} Zellen, {A/1e6:.2f} km², {zc.min():.0f}-{zc.max():.0f} m (Mittel {zc.mean():.0f})")

NAZ = 36
az = np.radians(np.arange(NAZ) * 360 / NAZ)
dists = np.concatenate([np.arange(25, 1000, 25), np.arange(1000, 6000, 50)])
hor = np.zeros((nc, NAZ))
for k, aa in enumerate(az):
    best = np.full(nc, -np.pi / 2)
    for dd in dists:
        r = np.round(ii - dd * np.cos(aa) / res).astype(int); c = np.round(jj + dd * np.sin(aa) / res).astype(int)
        ok = (r >= 0) & (r < ny) & (c >= 0) & (c < nx)
        zz = np.where(ok, z[np.clip(r, 0, ny - 1), np.clip(c, 0, nx - 1)], np.nan)
        best = np.fmax(best, np.arctan((zz - zc) / dd))
    hor[:, k] = np.maximum(best, 0)
svf = (np.cos(hor) ** 2).mean(axis=1)
xm, ym = rasterio.transform.xy(T, ii.mean(), jj.mean())
lon_c, lat_c = Transformer.from_crs(crs, 4326, always_xy=True).transform(xm, ym)
LAT = np.radians(lat_c)

met = pd.read_csv(D / "umhausen_1h.csv", parse_dates=["time"]).set_index("time")
met.index = met.index.tz_convert("UTC").tz_localize(None)
met = met[~met.index.duplicated()]
full = pd.date_range(met.index[0], met.index[-1], freq="h")
met = met.reindex(full)
met["tl"] = met.tl.interpolate(limit_direction="both"); met["cglo"] = met.cglo.interpolate(limit_direction="both")
met["rr"] = met.rr.fillna(0)
times = met.index; nt = len(times)

t = pd.DatetimeIndex(times + pd.Timedelta(minutes=30))
doy = t.day_of_year.values; hr = t.hour.values + t.minute.values / 60
g = 2 * np.pi / 365 * (doy - 1 + (hr - 12) / 24)
eot = 229.18 * (0.000075 + 0.001868 * np.cos(g) - 0.032077 * np.sin(g) - 0.014615 * np.cos(2 * g) - 0.040849 * np.sin(2 * g))
dec = (0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g) - 0.006758 * np.cos(2 * g)
       + 0.000907 * np.sin(2 * g) - 0.002697 * np.cos(3 * g) + 0.00148 * np.sin(3 * g))
ha = np.radians((hr * 60 + eot + 4 * lon_c) / 4 - 180)
cz = np.sin(LAT) * np.sin(dec) + np.cos(LAT) * np.cos(dec) * np.cos(ha)
zen = np.arccos(np.clip(cz, -1, 1))
saz = (np.arctan2(np.sin(ha), np.cos(ha) * np.sin(LAT) - np.tan(dec) * np.cos(LAT)) + np.pi) % (2 * np.pi)
e0 = 1 + 0.033 * np.cos(2 * np.pi * doy / 365)
Gh = met.cglo.values.clip(0)
G0h = 1361 * e0 * np.clip(cz, 0, None)
kt = np.where(G0h > 20, np.clip(Gh / np.maximum(G0h, 1e-6), 0, 1), 1.0)
kd = np.where(kt <= 0.22, 1 - 0.09 * kt, np.where(kt <= 0.8, 0.9511 - 0.1604 * kt + 4.388 * kt**2 - 16.638 * kt**3 + 12.336 * kt**4, 0.165))
Dif = Gh * kd; Dirh = Gh - Dif; elev = np.pi / 2 - zen
kaz = np.round(saz / (2 * np.pi / NAZ)).astype(int) % NAZ
pfac = a.pkorr * (1 + a.pgrad * (zc - Z_ST) / 100)
Rr = met.rr.values.clip(0)
Tst = met.tl.values

out_d = {}
SWE = LWC = Tacc = tmax = None; day = None
acc = {k: 0.0 for k in ("out", "melt", "snow", "rain")}
rows = []
for k in range(nt):
    ts = times[k]
    if k == 0 or (ts.month == 10 and ts.day == 1 and ts.hour == 0):
        SWE = np.zeros(nc); LWC = np.zeros(nc); Tacc = np.zeros(nc); tmax = np.full(nc, -99.)
    if day is None or ts.date() != day:
        if day is not None:
            rows.append((pd.Timestamp(day), acc["out"], acc["melt"], acc["snow"], acc["rain"], float((SWE + LWC).mean()), float((SWE > 0.1).mean())))
        acc = {kk: 0.0 for kk in acc}
        Tacc += np.maximum(tmax, 0); tmax[:] = -99.; day = ts.date()
    Tt = Tst[k] + LAPSE * (zc - Z_ST); tmax = np.maximum(tmax, Tt)
    if Gh[k] > 0:
        sunlit = elev[k] > hor[:, kaz[k]]
        cosi = np.cos(sc) * cz[k] + np.sin(sc) * np.sin(zen[k]) * np.cos(saz[k] - ac)
        beam = np.where((elev[k] > np.radians(2)) & sunlit, Dirh[k] / max(cz[k], 0.035) * np.clip(cosi, 0, None), 0.0)
        G = beam + Dif[k] * svf + GROUND_ALB * Gh[k] * (1 - svf)
    else:
        G = 0.0
    P = Rr[k] * pfac
    fs = np.clip((T_RAIN - Tt) / (T_RAIN - T_SNOW), 0, 1)
    snow = P * fs; rain = P * (1 - fs)
    SWE += snow; Tacc = np.where(snow > 0.5, 0.0, Tacc)
    alb = np.clip(P1 - P2 * np.log10(np.maximum(Tacc, 1.0)), ALB_MIN, ALB_MAX)
    has = SWE > 0.1
    M = np.minimum(np.where((Tt > TT) & has, TF * Tt + SRF * (1 - alb) * G, 0.0).clip(0), SWE)
    SWE -= M; LWC += M + np.where(has, rain, 0)
    refr = np.where(Tt < 0, np.minimum(LWC, -Tt * TF), 0); LWC -= refr; SWE += refr
    o = np.maximum(LWC - LWC_MAX * SWE, 0); LWC -= o; o += np.where(has, 0, rain)
    acc["out"] += o.mean(); acc["melt"] += M.mean(); acc["snow"] += snow.mean(); acc["rain"] += rain.mean()
d = pd.DataFrame(rows, columns=["date", "out_mm", "melt_mm", "snow_mm", "rain_mm", "swe_mm", "schneebedeckt"]).set_index("date")

# Abfluss am Pegel: zwei lineare Speicher, je Saison mit gemessenem Abfluss am 1.10. gestartet
q = pd.read_csv(D / "fundus_q.csv", parse_dates=["date"]).set_index("date").q
d["q_mess_Ls"] = q.reindex(d.index) * 1000
KF, KS, FF = 2.0, 60.0, 0.5
Sf = Ss = 0.0; qm = []
for dt, r in d.iterrows():
    if dt.month == 10 and dt.day == 1:
        q0 = r.q_mess_Ls / 1000 * 86400 / A_PEGEL * 1000  # mm/Tag
        Ss = q0 * KS if np.isfinite(q0) else 0.0; Sf = 0.0
    inp = r.out_mm
    Sf += FF * inp; Ss += (1 - FF) * inp
    of, os_ = Sf / KF, Ss / KS; Sf -= of; Ss -= os_
    qm.append((of + os_) / 1000 * A_PEGEL / 86400 * 1000)
d["q_modell_Ls"] = qm
d.to_csv(D / f"fundus_modell{a.tag}.csv", float_format="%.4f")

res_ = {}
for y in range(2019, 2024):
    for name, m0, m1 in (("Dez-Feb", f"{y-1}-12-01", f"{y}-02-28"), ("Maerz-Juni", f"{y}-03-01", f"{y}-06-30"), ("Okt-Juni", f"{y-1}-10-01", f"{y}-06-30")):
        p = d.loc[m0:m1]
        res_[f"{y-1}/{y % 100:02d} {name}"] = dict(mess_m3=round(p.q_mess_Ls.sum() * 86.4), modell_m3=round(p.q_modell_Ls.sum() * 86.4),
                                                   wasser_aus_schnee_mm=round(p.out_mm.sum()), mess_mm=round(p.q_mess_Ls.sum() * 86.4 / A_PEGEL * 1000))
json.dump(dict(pkorr=a.pkorr, pgrad=a.pgrad, flaeche_km2=round(A / 1e6, 2), ergebnis=res_), open(D / f"fundus_summary{a.tag}.json", "w"), indent=1, ensure_ascii=False)
for k_, v in res_.items():
    if "Okt" in k_:
        print(k_, v)
