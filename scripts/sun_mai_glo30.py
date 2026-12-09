"""Compute topographic sun windows (same algorithm as add_new_icefalls.R) from
Copernicus GLO-30 for given dates. Usage: sun_may.py <repo> <demdir> <start> <end> <out.csv>"""
import sys, glob, os, math
import numpy as np, pandas as pd, rasterio
from rasterio.merge import merge
from zoneinfo import ZoneInfo
from datetime import date, datetime, timedelta, timezone

repo, demdir, d0, d1, out = sys.argv[1:6]
VIE = ZoneInfo("Europe/Vienna")
N_AZ, STEP, MAXD = 1440, 10.0, 6000.0

meta = pd.read_csv(os.path.join(repo, "data/Koordinaten_Wasserfaelle/eisklettern_links_entries_diff.csv"), sep=";", dtype=str)
meta["uid"] = meta.uid.astype(int)
files = sorted(glob.glob(os.path.join(repo, "data/suntime/sun_uid_*.csv")))
uids = [int(os.path.basename(f)[8:-4]) for f in files]
only = os.environ.get("UIDS")
if only: uids = [u for u in uids if u in set(map(int, only.split(",")))]

def tile(la, lo):
    E = f"W{-lo:03d}" if lo < 0 else f"E{lo:03d}"
    return os.path.join(demdir, f"Copernicus_DSM_COG_10_N{la}_00_{E}_00_DEM.tif")

def horizon(lat, lon):
    dlat = (MAXD + 200) / 111320.0
    dlon = (MAXD + 200) / (111320.0 * math.cos(math.radians(lat)))
    srcs = set()
    for a in (lat - dlat, lat + dlat):
        for b in (lon - dlon, lon + dlon):
            srcs.add(tile(math.floor(a), math.floor(b)))
    ds = [rasterio.open(s) for s in sorted(srcs) if os.path.exists(s)]
    arr, tr = merge(ds, bounds=(lon - dlon, lat - dlat, lon + dlon, lat + dlat))
    for d in ds: d.close()
    z = arr[0].astype(float)
    def sample(la, lo):
        c = np.floor((lo - tr.c) / tr.a).astype(int); r = np.floor((la - tr.f) / tr.e).astype(int)
        ok = (r >= 0) & (r < z.shape[0]) & (c >= 0) & (c < z.shape[1])
        v = np.full(la.shape, np.nan); v[ok] = z[r[ok], c[ok]]
        v[v < -1000] = np.nan
        return v
    z0 = sample(np.array([lat]), np.array([lon]))[0]
    dirs = np.arange(N_AZ) * 360.0 / N_AZ
    dists = np.arange(STEP, MAXD + 1e-9, STEP)
    rad = np.radians(dirs)[:, None]
    dx = dists[None, :] * np.sin(rad); dy = dists[None, :] * np.cos(rad)
    la = lat + dy / 111320.0
    lo = lon + dx / (111320.0 * math.cos(math.radians(lat)))
    zz = sample(la, lo)
    ang = np.degrees(np.arctan2(zz - z0, dists[None, :]))
    ang = np.where(np.isfinite(ang), np.maximum(ang, 0), -np.inf)
    h = ang.max(axis=1); h[~np.isfinite(h)] = 0
    return np.append(dirs, 360.0), np.append(h, h[0])

def solar(times_local, lat, lon):
    doy = np.array([t.timetuple().tm_yday for t in times_local])
    hr = np.array([t.hour + t.minute / 60 for t in times_local])
    tz = np.array([t.utcoffset().total_seconds() / 3600 for t in times_local])
    g = 2 * np.pi / 365.2422 * (doy - 1 + (hr - 12) / 24)
    eq = 229.18 * (0.000075 + 0.001868 * np.cos(g) - 0.032077 * np.sin(g) - 0.014615 * np.cos(2 * g) - 0.040849 * np.sin(2 * g))
    de = (0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g) - 0.006758 * np.cos(2 * g) + 0.000907 * np.sin(2 * g)
          - 0.002697 * np.cos(3 * g) + 0.00148 * np.sin(3 * g))
    tst = (hr * 60 + eq + 4 * lon - 60 * tz) % 1440
    ha = tst / 4 - 180; ha[ha < -180] += 360
    la = np.radians(lat); har = np.radians(ha)
    cz = np.clip(np.sin(la) * np.sin(de) + np.cos(la) * np.cos(de) * np.cos(har), -1, 1)
    alt = np.degrees(np.arcsin(cz))
    az = (np.degrees(np.arctan2(np.sin(har), np.cos(har) * np.sin(la) - np.tan(de) * np.cos(la))) + 180) % 360
    return alt, az

CAL_END = os.environ.get("CAL_END", "9999-12-31")
def sunfile(u):
    for p in (f"sun_uid_{u:03d}.csv", f"sun_uid_{u}.csv"):
        f = os.path.join(repo, "data/suntime", p)
        if os.path.exists(f): return f

def calibrate(u, lat, lon, hx, hy):
    """Correct the GLO-30 horizon with the horizon seen in the existing table
    (sun altitude at topographic sunrise and sunset, Nov-Apr)."""
    o = pd.read_csv(sunfile(u), dtype=str, keep_default_na=False)
    o = o[(o.date <= CAL_END) & o.sunrise_topo.str.endswith("Z") & o.sunset_topo.str.endswith("Z")]
    ts = []
    for col in ("sunrise_topo", "sunset_topo"):
        ts += [datetime.strptime(v, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).astimezone(VIE) for v in o[col]]
    if not ts: return hy
    alt, az = solar(ts, lat, lon)
    keep = alt > 0.5   # sun rises over a real horizon, not the flat one
    alt, az = alt[keep], az[keep]
    if len(az) < 5: return hy
    diff = alt - np.interp(az, hx, hy)
    # median difference per 2 degree azimuth bin, then interpolated around the circle
    b = np.floor(az / 2).astype(int)
    bx, bd = [], []
    for k in np.unique(b):
        bx.append(k * 2 + 1); bd.append(np.median(diff[b == k]))
    bx, bd = np.array(bx), np.array(bd)
    corr = np.interp(hx, np.r_[bx - 360, bx, bx + 360], np.r_[bd, bd, bd])
    # far from any observation: use the overall median shift
    dist = np.min(np.abs(((hx[:, None] - bx[None, :]) + 180) % 360 - 180), axis=1)
    med = np.median(diff)
    w = np.clip((dist - 10) / 20, 0, 1)
    corr = (1 - w) * corr + w * med
    return np.maximum(hy + corr, 0)

days = pd.date_range(d0, d1).date
rows = []
for u in uids:
    m = meta[meta.uid == u]
    if m.empty: print("no meta", u); continue
    lat = float(m.latitude.iloc[0].replace(",", ".")); lon = float(m.longitude.iloc[0].replace(",", "."))
    name = m.name.iloc[0]
    hx, hy = horizon(lat, lon)
    if not os.environ.get("NOCAL"): hy = calibrate(u, lat, lon, hx, hy)
    for d in days:
        t0 = datetime(d.year, d.month, d.day, tzinfo=VIE)
        tt = [datetime.fromtimestamp(t0.timestamp() + 60 * i, VIE) for i in range(int((datetime(*(d + timedelta(1)).timetuple()[:3], tzinfo=VIE).timestamp() - t0.timestamp()) // 60))]
        alt, az = solar(tt, lat, lon)
        on = alt > np.interp(az, hx, hy)
        f = lambda t: t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        idx = np.flatnonzero(on)
        rows.append(dict(uid=u, name=name, date=d.isoformat(),
                         sunrise_topo=f(tt[idx[0]]) if len(idx) else "",
                         sunset_topo=f(tt[idx[-1]]) if len(idx) else "",
                         sun_hours_topo=len(idx) / 60))
    print(u, flush=True)
pd.DataFrame(rows).to_csv(out, index=False)
