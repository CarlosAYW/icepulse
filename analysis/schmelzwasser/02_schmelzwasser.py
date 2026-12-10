"""Schritt 2: Schnee, Strahlung und Schmelzwasser im Einzugsgebiet eines Eisfalls.

Verallgemeinert aus dem Zwingenfall-Test (UID 298, Masterarbeit/Test_SNOWGRID_Schmelzwasser).
Antrieb: zugeordnete Wetterstation (Standard) oder, mit --inca, Strahlung und Niederschlag aus INCA
(Vorgabe Carlos: fürs Einzugsgebiet immer INCA). Temperatur aus Stationen (--profil) oder INCA (--temp inca).

(A) SNOWGRID-CL (GeoSphere, 1 km, täglich): SWE am Pixel des Einzugsgebiets.
    Wasserfreisetzung = tägliche SWE-Abnahme (grobe Obergrenze, enthält Sublimation/Verwehung).
(B) Eigenes Schneemodell je 10-m-Zelle, stündlich, angetrieben von der Station (tl, cglo, rr):
    - T mit -6.5 K/km von der Stationshöhe auf die Zellhöhe
    - Globalstrahlung nach Erbs et al. (1982) in Direkt-/Diffusanteil, auf Hangneigung, Exposition,
      Horizont (72 Azimute, 4 km) und Sky-View-Faktor jeder Zelle umgerechnet
    - Schmelze nach Enhanced Temperature Index (Pellicciotti et al. 2005): M = TF*T + SRF*(1-alpha)*G für T > TT
    - Albedo nach Brock et al. (2000), 5 % Wasserhaltekapazität, Wiedergefrieren
    Kein Routing, keine Infiltration/Verdunstung: Obergrenze für den Zufluss zum Eisfall.

Aufruf: python 02_schmelzwasser.py --uid 840
Ausgabe: out/uid_<UID>/daily_catchment.csv, summary.json
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from pyproj import Transformer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

ap = argparse.ArgumentParser()
ap.add_argument("--uid", type=int, required=True)
ap.add_argument("--station", help="Stations-ID (Standard: aus data/AWS/icefalls_nearest_station.csv)")
ap.add_argument("--profil", default="",
                help="Weitere Temperaturstationen für ein Höhenprofil (Inversionen), z. B. "
                     "'lwd_NASS2_LT.csv:1750,lwd_KUET1_LT.csv:2678' (Dateien in data/uid_<UID>/, Spalten time,value, "
                     "Zeit in MEZ wie bei der LWD Tirol). Die Zelltemperatur wird dann je Stunde linear zwischen den "
                     "Stationshöhen interpoliert, außerhalb mit -6.5 K/km.")
ap.add_argument("--rr-gradient", type=float, default=0.0,
                help="Niederschlagszunahme in Prozent je 100 m über der Station (Pegeltest Fundusalm: 3)")
ap.add_argument("--inca", action="store_true",
                help="Strahlung (GL) und Niederschlag (RR) aus INCA statt von der Station "
                     "(data/uid_<UID>/inca_1h.nc aus 00c_inca_holen.py, bilinear je Zelle)")
ap.add_argument("--temp", choices=["station", "inca"], default="station",
                help="Temperatur: Station bzw. --profil, oder INCA-T2M (bilinear, -6.5 K/km von der INCA-Pixelhöhe zur Zelle)")
ap.add_argument("--gl-modus", choices=["unverschattet", "naechster", "bilinear"], default="unverschattet",
                help="INCA-GL enthält den Geländeschatten des 1-km-Gitters. 'unverschattet' (Standard): je Stunde "
                     "Median der besonnten Pixel (GL > 60 %% des Maximums im Ausschnitt); den Schatten rechnet das "
                     "Modell selbst auf 10 m. 'naechster'/'bilinear': INCA-GL unverändert, mit 1-km-Schatten.")
ap.add_argument("--rr-faktor", type=float, default=1.0, help="Faktor auf den Niederschlag (Sensitivität)")
ap.add_argument("--maske", default="", help="Anderes Einzugsgebiets-Raster (gleiches Gitter wie dem_10m.tif)")
ap.add_argument("--tag", default="", help="Zusatz für die Ausgabedateien, z. B. '_profil'")
a = ap.parse_args()
OUT = HERE / "out" / f"uid_{a.uid}"
DATA = HERE / "data" / f"uid_{a.uid}"

# ---- Parameter (Literaturwerte, nicht kalibriert; wie beim Zwingenfall) -----------
LAPSE = -0.0065      # K/m
TT = 1.0             # degC Schwelle für Schmelze (Pellicciotti et al. 2005)
TF = 0.05            # mm h-1 K-1
SRF = 0.0094         # mm h-1 (W m-2)-1
T_SNOW, T_RAIN = 0.5, 2.5
ALB_MAX, ALB_MIN = 0.86, 0.50
BROCK_P1, BROCK_P2 = 0.86, 0.155
LWC_MAX = 0.05
GROUND_ALB = 0.6
LF = 0.334           # MJ/kg

info = json.loads((OUT / "catchment_info.json").read_text(encoding="utf-8"))
st_map = pd.read_csv(ROOT / "data/AWS/icefalls_nearest_station.csv", dtype={"station_id": str})
station = a.station or st_map.loc[st_map.uid == a.uid, "station_id"].iloc[0]
st_all = pd.read_csv(ROOT / "data/AWS/stations_all.csv", dtype={"station_id": str})
st = st_all[st_all.station_id == station].iloc[0]
Z_ST = float(st.altitude_m)
print(f"{info['name']} (UID {a.uid}), Station {station} {st['name']} ({Z_ST:.0f} m)")

# ---- Gelände -----------------------------------------------------------------------
with rasterio.open(OUT / "dem_10m.tif") as s:
    z = s.read(1).astype(float); T = s.transform; res = s.res[0]; crs = s.crs
    z[z == s.nodata] = np.nan
with rasterio.open(a.maske or OUT / "catchment_mask.tif") as s:
    mask = s.read(1) == 1
ny, nx = z.shape
gy, gx = np.gradient(z, res)
slope = np.arctan(np.hypot(gx, gy))
aspect = np.radians((np.degrees(np.arctan2(-gx, gy)) + 360) % 360)
ii, jj = np.nonzero(mask)
nc = len(ii)
xc, yc = rasterio.transform.xy(T, ii, jj)
xc, yc = np.array(xc), np.array(yc)
zc, sc, ac = z[ii, jj], slope[ii, jj], aspect[ii, jj]
A = nc * res * res
print(f"{nc} Zellen, {A/1e4:.2f} ha, {zc.min():.0f}-{zc.max():.0f} m, mittl. Neigung {np.degrees(sc).mean():.0f} Grad, "
      f"mittl. Exposition {np.degrees(np.angle(np.exp(1j*ac).mean())) % 360:.0f} Grad")

# ---- Horizont & Sky-View (DGM-Lücken zählen nicht als Horizont) -------------------------
NAZ = 72
az = np.radians(np.arange(NAZ) * 360 / NAZ)
dists = np.concatenate([np.arange(10, 500, 10), np.arange(500, 4000, 25)])
hor = np.zeros((nc, NAZ))
for k, aa in enumerate(az):
    best = np.full(nc, -np.pi / 2)
    for d in dists:
        r = np.round(ii - d * np.cos(aa) / res).astype(int)
        c = np.round(jj + d * np.sin(aa) / res).astype(int)
        ok = (r >= 0) & (r < ny) & (c >= 0) & (c < nx)
        zz = np.where(ok, z[np.clip(r, 0, ny - 1), np.clip(c, 0, nx - 1)], np.nan)
        best = np.fmax(best, np.arctan((zz - zc) / d))
    hor[:, k] = np.maximum(best, 0)
svf = (np.cos(hor) ** 2).mean(axis=1)
print(f"Horizont mittel {np.degrees(hor).mean():.1f} Grad, max {np.degrees(hor).max():.1f} Grad, SVF {svf.mean():.2f}")

lon_c, lat_c = Transformer.from_crs(crs, 4326, always_xy=True).transform(xc.mean(), yc.mean())
LAT = np.radians(lat_c)


def sun(times_utc):
    t = pd.DatetimeIndex(times_utc)
    doy = t.day_of_year.values; hr = t.hour.values + t.minute.values / 60
    g = 2 * np.pi / 365 * (doy - 1 + (hr - 12) / 24)
    eot = 229.18 * (0.000075 + 0.001868 * np.cos(g) - 0.032077 * np.sin(g)
                    - 0.014615 * np.cos(2 * g) - 0.040849 * np.sin(2 * g))
    dec = (0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g) - 0.006758 * np.cos(2 * g)
           + 0.000907 * np.sin(2 * g) - 0.002697 * np.cos(3 * g) + 0.00148 * np.sin(3 * g))
    tst = hr * 60 + eot + 4 * lon_c
    ha = np.radians(tst / 4 - 180)
    cz = np.sin(LAT) * np.sin(dec) + np.cos(LAT) * np.cos(dec) * np.cos(ha)
    zen = np.arccos(np.clip(cz, -1, 1))
    saz = np.arctan2(np.sin(ha), np.cos(ha) * np.sin(LAT) - np.tan(dec) * np.cos(LAT)) + np.pi
    e0 = 1 + 0.033 * np.cos(2 * np.pi * doy / 365)
    return zen, saz % (2 * np.pi), e0


# ---- Station einlesen ---------------------------------------------------------------------
met = pd.read_csv(DATA / f"station_{station}_1h.csv", parse_dates=["time"]).set_index("time").sort_index()
met.index = met.index.tz_convert("UTC").tz_localize(None)
full = pd.date_range(met.index[0], met.index[-1], freq="h")
n_missing = int(len(full) - len(met)) + int(met[["tl", "cglo", "rr"]].isna().any(axis=1).sum())
met = met.reindex(full)
met["tl"] = met["tl"].interpolate(limit_direction="both")
met["cglo"] = met["cglo"].interpolate(limit_direction="both")
met["rr"] = met["rr"].fillna(0)
print(f"Station: {len(met)} Stunden {met.index[0]} - {met.index[-1]}, Lücken interpoliert: {n_missing}")
times = met.index
inca = None
if a.inca or a.temp == "inca":
    import xarray as xr
    from scipy.interpolate import RegularGridInterpolator
    inca = xr.open_dataset(DATA / "inca_1h.nc").load().sortby("y")
    ti = inca.time.to_index()
    times = pd.date_range(max(times[0], ti[0]), min(times[-1], ti[-1]), freq="h")   # gemeinsamer Zeitraum
    met = met.reindex(times)
    inca = inca.reindex(time=times)
    print(f"INCA: {inca.sizes['y']}x{inca.sizes['x']} Pixel, {len(times)} Stunden bis {times[-1]}, "
          f"fehlend T2M/GL/RR: {[int(np.isnan(inca[v].values[:, 0, 0]).sum()) for v in ('T2M', 'GL', 'RR')]}")
    t2 = inca["T2M"].values
    inca["T2M"] = (inca["T2M"].dims, pd.DataFrame(t2.reshape(len(times), -1)).interpolate(
        limit_direction="both").values.reshape(t2.shape))
    # GL-Lücken: gleiche Stunde der Nachbartage, damit keine Nacht-/Tagwerte vermischt werden
    g_ = inca["GL"].values.copy()
    for t_ in np.nonzero(np.isnan(g_).any(axis=(1, 2)))[0]:
        nb = [k for k in (t_ - 24, t_ + 24, t_ - 48, t_ + 48) if 0 <= k < len(g_) and np.isfinite(g_[k]).all()]
        g_[t_] = g_[nb[:2]].mean(0) if nb else 0.0
    inca["GL"] = (inca["GL"].dims, g_.clip(0))
    inca["RR"] = inca["RR"].fillna(0).clip(min=0)
    xi, yi = Transformer.from_crs(crs, 31287, always_xy=True).transform(xc, yc)

    def auf_zellen(feld, method="linear"):        # (t, y, x) -> (t, Zelle)
        f = RegularGridInterpolator((inca.y.values.astype(float), inca.x.values.astype(float)),
                                    np.moveaxis(feld, 0, -1), method=method)
        return f(np.column_stack([yi, xi])).T
nt = len(times)
Tcell = met["tl"].values[:, None] + LAPSE * (zc[None, :] - Z_ST)
if a.profil:
    prof = [(times, met["tl"].values, Z_ST)]
    for item in a.profil.split(","):
        fn, zz_ = item.rsplit(":", 1)
        sp = pd.read_csv(DATA / fn, parse_dates=["time"]).set_index("time")["value"]
        sp.index = sp.index - pd.Timedelta(hours=1)          # MEZ -> UTC
        sp = sp[~sp.index.duplicated()].reindex(times).interpolate(limit=3)
        prof.append((times, sp.values, float(zz_)))
        print(f"Profilstation {fn} ({zz_} m): {np.isfinite(sp.values).mean():.1%} der Stunden vorhanden")
    zs = np.array([p_[2] for p_ in prof])
    order_z = np.argsort(zs); zs = zs[order_z]
    Ts = np.stack([prof[k][1] for k in order_z], axis=1)          # (t, n_st)
    n_prof = 0
    for t_ in range(len(times)):
        ok = np.isfinite(Ts[t_])
        if ok.sum() < 2:
            continue
        zz_, tt_ = zs[ok], Ts[t_, ok]
        v = np.interp(zc, zz_, tt_)
        v = np.where(zc < zz_[0], tt_[0] + LAPSE * (zc - zz_[0]), v)
        v = np.where(zc > zz_[-1], tt_[-1] + LAPSE * (zc - zz_[-1]), v)
        Tcell[t_] = v; n_prof += 1
    print(f"Temperatur aus Höhenprofil in {n_prof} von {len(times)} Stunden")
if a.temp == "inca":
    with rasterio.open(ROOT / "data/DEM/DEM_Tirol_INCAgrid_1km_epsg4326.tif") as s:
        zpx = np.array([v[0] for v in s.sample(zip(inca.lon.values.ravel(), inca.lat.values.ravel()))], float)
    zpx = zpx.reshape(inca.lat.shape)
    z0 = auf_zellen(zpx[None])[0]
    Tcell = auf_zellen(inca["T2M"].values) + LAPSE * (zc - z0)[None, :]
    print(f"Temperatur: INCA-T2M, INCA-Höhe am Einzugsgebiet {z0.mean():.0f} m, Zellen {zc.mean():.0f} m")
# Gh und Rc: (Stunde, Zelle) oder (Stunde, 1)
if a.inca:
    gl = inca["GL"].values
    if a.gl_modus == "unverschattet":
        mx_ = gl.max(axis=(1, 2), keepdims=True)
        Gh = np.nanmedian(np.where(gl >= 0.6 * mx_, gl, np.nan), axis=(1, 2))[:, None]
    else:
        Gh = auf_zellen(gl, "nearest" if a.gl_modus == "naechster" else "linear")
    Rc = auf_zellen(inca["RR"].values)
    print(f"INCA: GL-Mittel {Gh.mean():.0f} W/m2 ({a.gl_modus}), RR-Summe {Rc.mean(1).sum():.0f} mm "
          f"(Station: {np.nanmean(met['cglo']):.0f} W/m2, {met['rr'].sum():.0f} mm)")
else:
    Gh = met["cglo"].values.clip(0)[:, None]
    Rc = met["rr"].values.clip(0)[:, None]
Rc = Rc * a.rr_faktor
RR_FAC = np.clip(1 + a.rr_gradient / 100 * (zc - Z_ST) / 100, 0, None)   # je Zelle
if a.rr_gradient:
    print(f"Niederschlag +{a.rr_gradient:g} %/100 m: Faktor im Einzugsgebiet {RR_FAC.mean():.2f}")

# ---- Strahlung auf jede Zelle -------------------------------------------------------------
# GeoSphere klima-v2-1h: Zeitstempel = Stundenbeginn? Mittelwert der Stunde -> Sonnenstand zur Stundenmitte
# INCA-GL ist ein Momentanwert zum Zeitstempel: Tagesschwerpunkt an klaren Tagen = Sonnenmittag (gegen 11:17 UTC)
zen, saz, e0 = sun(times + pd.Timedelta(minutes=0 if a.inca else 30))
cz = np.cos(zen)
G0h = (1361 * e0 * np.clip(cz, 0, None))[:, None]
kt = np.where(G0h > 20, np.clip(Gh / np.maximum(G0h, 1e-6), 0, 1), 1.0)
kd = np.where(kt <= 0.22, 1 - 0.09 * kt,
     np.where(kt <= 0.8, 0.9511 - 0.1604 * kt + 4.388 * kt**2 - 16.638 * kt**3 + 12.336 * kt**4, 0.165))
Dif = Gh * kd
Dirh = Gh - Dif
elev = np.pi / 2 - zen
kaz = np.round(saz / (2 * np.pi / NAZ)).astype(int) % NAZ
sunlit = elev[:, None] > hor[:, kaz].T
cosi = (np.cos(sc)[None, :] * cz[:, None]
        + np.sin(sc)[None, :] * np.sin(zen)[:, None] * np.cos(saz[:, None] - ac[None, :]))
beam = np.where((elev[:, None] > np.radians(2)) & sunlit,
                Dirh / np.maximum(cz[:, None], 0.035) * np.clip(cosi, 0, None), 0.0)
Gcell = beam + Dif * svf[None, :] + GROUND_ALB * Gh * (1 - svf[None, :])
print(f"Strahlung: horizontal (Station) {Gh.mean():.0f} W/m2, Einzugsgebiet {Gcell.mean():.0f} W/m2 "
      f"(Verhältnis {Gcell.mean()/max(Gh.mean(), 1e-6):.2f}); direkt besonnt bei Sonne über Horizont: {sunlit[elev > 0].mean():.2f}")

# ---- SNOWGRID ------------------------------------------------------------------------------
if (DATA / "snowgrid_pixel.csv").exists():
    sg = pd.read_csv(DATA / "snowgrid_pixel.csv", parse_dates=["date"]).set_index("date")["swe_mm"]
else:   # ohne SNOWGRID: Start ohne Schnee am 1.10., keine Vergleichswerte
    print("Kein snowgrid_pixel.csv: Start mit SWE 0, ohne SNOWGRID-Vergleich")
    sg = pd.Series([0.0, 0.0], index=pd.to_datetime(["1990-09-01", "1990-09-02"]), name="swe_mm")


def season_of(ts):
    return ts.year + (ts.month >= 9)   # Saison 2026 = Sept 2025 - Aug 2026


# ---- Schneemodell (B), je Saison neu gestartet am 1. Oktober mit SNOWGRID-SWE -------------
cols = {k: np.zeros(nt) for k in ["snow", "rain", "melt", "out", "swe", "absSW", "snowcov"]}
SWE = LWC = Tacc = tmax_day = None
day = None
for t in range(nt):
    ts = times[t]
    if t == 0 or (ts.month == 10 and ts.day == 1 and ts.hour == 0):
        swe0 = float(sg.asof(ts.normalize())) if sg.index[0] <= ts.normalize() <= sg.index[-1] + pd.Timedelta(days=1) else 0.0
        SWE = np.full(nc, swe0); LWC = np.zeros(nc); Tacc = np.zeros(nc); tmax_day = np.full(nc, -99.)
        day = ts.date()
    if ts.date() != day:
        Tacc += np.maximum(tmax_day, 0); tmax_day[:] = -99.; day = ts.date()
    Tt = Tcell[t]; tmax_day = np.maximum(tmax_day, Tt)
    fs = np.clip((T_RAIN - Tt) / (T_RAIN - T_SNOW), 0, 1)
    snow = Rc[t] * RR_FAC * fs; rain = Rc[t] * RR_FAC * (1 - fs)
    SWE += snow
    Tacc = np.where(snow > 0.5, 0.0, Tacc)
    alb = np.clip(BROCK_P1 - BROCK_P2 * np.log10(np.maximum(Tacc, 1.0)), ALB_MIN, ALB_MAX)
    has = SWE > 0.1
    M = np.where((Tt > TT) & has, TF * Tt + SRF * (1 - alb) * Gcell[t], 0.0).clip(0)
    M = np.minimum(M, SWE)
    SWE -= M
    LWC += M + np.where(has, rain, 0)
    refr = np.where(Tt < 0, np.minimum(LWC, -Tt * TF), 0)
    LWC -= refr; SWE += refr
    cap = LWC_MAX * SWE
    out = np.maximum(LWC - cap, 0); LWC -= out
    out += np.where(has, 0, rain)
    cols["snow"][t] = snow.mean(); cols["rain"][t] = rain.mean(); cols["melt"][t] = M.mean()
    cols["out"][t] = out.mean(); cols["swe"][t] = (SWE + LWC).mean()
    cols["absSW"][t] = (np.where(has, 1 - alb, 0.8) * Gcell[t]).mean()
    cols["snowcov"][t] = has.mean()

h = pd.DataFrame(cols, index=times)
h["T_mean"] = Tcell.mean(1); h["G_h"] = Gh.mean(1); h["G_cell"] = Gcell.mean(1)
daily = pd.DataFrame({
    "T_mean": h.T_mean.resample("D").mean(),
    "G_h_Wm2": h.G_h.resample("D").mean(), "G_cell_Wm2": h.G_cell.resample("D").mean(),
    "absSW_MJm2": h.absSW.resample("D").sum() * 3600 / 1e6,
    "snow_mm": h["snow"].resample("D").sum(), "rain_mm": h["rain"].resample("D").sum(),
    "melt_mm": h["melt"].resample("D").sum(), "outflow_mm": h["out"].resample("D").sum(),
    "swe_model_mm": h["swe"].resample("D").last(), "snowcover": h.snowcov.resample("D").mean(),
})
daily["swe_snowgrid_mm"] = sg.reindex(daily.index)
daily["sg_release_mm"] = (-sg.diff()).clip(lower=0).reindex(daily.index)
for c in ["melt", "outflow", "sg_release"]:
    daily[c + "_m3"] = daily[c + "_mm"] / 1000 * A
    daily[c + "_Ls"] = daily[c + "_m3"] * 1000 / 86400
daily["absSW_MJ_total"] = daily.absSW_MJm2 * A
daily["melt_potential_SW_mm"] = daily.absSW_MJm2 / LF
daily.to_csv(OUT / f"daily_catchment{a.tag}.csv", float_format="%.4f", index_label="date")

summ = {"uid": a.uid, "name": info["name"], "station": f"{station} {st['name']} ({Z_ST:.0f} m)",
        "strahlung_niederschlag": f"INCA (GL {a.gl_modus}, RR bilinear)" if a.inca else "Station",
        "temperatur": "INCA-T2M" if a.temp == "inca" else ("Stationsprofil" if a.profil else "Station"),
        "rr_faktor": a.rr_faktor, "ende": str(times[-1]),
        "temperatur_profil": a.profil or None, "rr_gradient_prozent_100m": a.rr_gradient,
        "area_ha": round(A / 1e4, 2), "n_cells": int(nc), "z_min": round(float(zc.min())), "z_max": round(float(zc.max())),
        "svf_mean": round(float(svf.mean()), 3),
        "radiation_ratio_cell_vs_horizontal": round(float(Gcell.mean() / max(Gh.mean(), 1e-6)), 3),
        "params": dict(TF=TF, SRF=SRF, TT=TT, LAPSE=LAPSE, LWC_MAX=LWC_MAX)}
last = daily.index[-1]
periods = [("2025/26 Dez-Feb (Eiswachstum)", "2025-12-01", "2026-02-28"), ("2025/26 Nov-Maerz", "2025-11-01", "2026-03-31"),
           ("2025/26 Okt-Mai", "2025-10-01", "2026-05-31"), ("2025/26 April-Mai", "2026-04-01", "2026-05-31"),
           (f"2026/27 bisher (Okt bis {last:%d.%m.})", "2026-10-01", str(last.date())),
           ("2026/27 Frostphase ab 22.11.", "2026-11-22", str(last.date())),
           ("2026/27 Sonnige Inversion 29.11.-08.12.", "2026-11-29", "2026-12-08")]
for name, b0, b1 in periods:
    p = daily.loc[b0:b1]
    if p.empty:
        continue
    summ[name] = {
        "Schmelze_ETI_m3": round(float(p.melt_m3.sum()), 1),
        "Abfluss_ETI_m3": round(float(p.outflow_m3.sum()), 1),
        "Abfluss_ETI_mittel_Ls": round(float(p.outflow_Ls.mean()), 3),
        "Abfluss_ETI_max_Tag_Ls": round(float(p.outflow_Ls.max()), 2),
        "Tage_mit_Abfluss>0.01Ls": int((p.outflow_Ls > 0.01).sum()),
        "SNOWGRID_SWE_Abnahme_m3": round(float(p.sg_release_m3.sum()), 1),
        "SNOWGRID_SWE_max_mm": round(float(p.swe_snowgrid_mm.max()), 0),
        "Modell_SWE_max_mm": round(float(p.swe_model_mm.max()), 0),
        "Einstrahlung_Hang_MJ_m2": round(float((p.G_cell_Wm2 * 0.0864).sum()), 1),
        "Einstrahlung_Hang_GJ": round(float((p.G_cell_Wm2 * 0.0864).sum() * A / 1000), 1),
        "absorbierte_SW_Energie_GJ": round(float(p.absSW_MJ_total.sum() / 1000), 1),
        "SW_Schmelzpotenzial_m3": round(float((p.melt_potential_SW_mm / 1000 * A).sum()), 1),
        "Schneefall_mm": round(float(p.snow_mm.sum()), 0), "Regen_mm": round(float(p.rain_mm.sum()), 0),
        "T_mittel": round(float(p.T_mean.mean()), 1),
    }

# ---- SNOWGRID-Klimatologie am Pixel ---------------------------------------------------------
sgd = sg.to_frame("swe")
sgd["rel"] = (-sgd.swe.diff()).clip(lower=0)
sgd["season"] = [season_of(d) for d in sgd.index]
djf = sgd[sgd.index.month.isin([12, 1, 2])].groupby("season").rel.sum()
mx = sgd.groupby("season").swe.max()
full_seasons = [s for s in mx.index if s >= 1992 and s <= 2026]
if len(full_seasons) == 0:
    (OUT / f"summary{a.tag}.json").write_text(json.dumps(summ, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summ, indent=2, ensure_ascii=False)); raise SystemExit
summ["SNOWGRID_Klimatologie"] = {
    "Saisons": f"{min(full_seasons)-1}/{str(min(full_seasons))[2:]} bis {max(full_seasons)-1}/{str(max(full_seasons))[2:]}",
    "SWE_max_Median_mm": round(float(mx.loc[full_seasons].median()), 0),
    "SWE_max_2025_26_mm": round(float(mx.get(2026, np.nan)), 0),
    "Freisetzung_DezFeb_Median_mm": round(float(djf.loc[full_seasons].median()), 1),
    "Freisetzung_DezFeb_Median_Ls": round(float(djf.loc[full_seasons].median() / 1000 * A * 1000 / (90 * 86400)), 3),
    "Freisetzung_DezFeb_2025_26_mm": round(float(djf.get(2026, np.nan)), 1),
}
pd.DataFrame({"swe_max_mm": mx, "release_DJF_mm": djf}).to_csv(OUT / "snowgrid_klimatologie_pixel.csv", index_label="saison_ende")
(OUT / f"summary{a.tag}.json").write_text(json.dumps(summ, indent=2, ensure_ascii=False), encoding="utf-8")
print(json.dumps(summ, indent=2, ensure_ascii=False))
