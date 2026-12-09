"""Delta method: May = old table level at end of April + GLO-30 change since then.
extend.py <glo.csv> <base_start> <base_end> <pred_start> <pred_end> <suntime_dir> [--write]"""
import sys, glob, os
import pandas as pd, numpy as np
gl, b0, b1, p0, p1, sdir = sys.argv[1:7]; write = '--write' in sys.argv
g = pd.read_csv(gl, dtype={'sunrise_topo': str, 'sunset_topo': str})
def mins(s):  # minutes since local-independent UTC midnight of that date
    t = pd.to_datetime(s, utc=True, errors='coerce')
    return (t - t.dt.normalize()).dt.total_seconds() / 60
g['rise'] = mins(g.sunrise_topo); g['set'] = mins(g.sunset_topo)
errs = []
for f in sorted(glob.glob(os.path.join(sdir, 'sun_uid_*.csv'))):
    o = pd.read_csv(f, dtype=str, keep_default_na=False)
    u = int(o.uid.iloc[0]); name = o.name.iloc[0]
    gu = g[g.uid == u].set_index('date')
    if gu.empty: print('no glo', u); continue
    ob = o[(o.date >= b0) & (o.date <= b1)].set_index('date')
    h_old = pd.to_numeric(ob.sun_hours_topo, errors='coerce').fillna(0)
    off_h = h_old.mean() - gu.loc[ob.index, 'sun_hours_topo'].mean()
    r_old = mins(ob.sunrise_topo.where(ob.sunrise_topo.str.endswith('Z'))); s_old = mins(ob.sunset_topo.where(ob.sunset_topo.str.endswith('Z')))
    off_r = (r_old.values - gu.loc[ob.index, 'rise'].values); off_s = (s_old.values - gu.loc[ob.index, 'set'].values)
    off_r = np.nanmedian(off_r) if np.isfinite(off_r).any() else 0.0
    off_s = np.nanmedian(off_s) if np.isfinite(off_s).any() else 0.0
    pr = gu[(gu.index >= p0) & (gu.index <= p1)]
    rows = []
    for d, x in pr.iterrows():
        h = max(0.0, x.sun_hours_topo + off_h)
        rise, sett = x.rise + off_r, x.set + off_s
        if h < 1/60 or not np.isfinite(rise) or not np.isfinite(sett):
            h = 0.0 if not (np.isfinite(x.rise) and h >= 1/60) else h
        if h >= 1/60:
            if not np.isfinite(rise): rise, sett = x.rise, x.set
            if sett - rise < h * 60:   # window must hold the sun hours
                mid = (rise + sett) / 2; rise, sett = mid - h * 30, mid + h * 30
            rise, sett = round(rise), round(sett)
            fmt = lambda m: (pd.Timestamp(d, tz='UTC') + pd.Timedelta(minutes=m)).strftime('%Y-%m-%dT%H:%M:%SZ')
            rows.append(dict(uid=str(u), name=name, date=d, sunrise_topo=fmt(rise), sunset_topo=fmt(sett), sun_hours_topo=repr(round(float(h), 4))))
        else:
            rows.append(dict(uid=str(u), name=name, date=d, sunrise_topo='', sunset_topo='', sun_hours_topo='0'))
    new = pd.DataFrame(rows)
    if write:
        o = o[o.date < p0]
        pd.concat([o, new]).to_csv(f, index=False)
    else:
        ref = o.set_index('date').loc[new.date]
        eh = np.abs(new.sun_hours_topo.astype(float).values - pd.to_numeric(ref.sun_hours_topo, errors='coerce').fillna(0).values).mean()
        er = np.nanmean(np.abs(mins(new.sunrise_topo.replace('', None)).values - mins(ref.sunrise_topo.where(ref.sunrise_topo.str.endswith('Z'))).values))
        es = np.nanmean(np.abs(mins(new.sunset_topo.replace('', None)).values - mins(ref.sunset_topo.where(ref.sunset_topo.str.endswith('Z'))).values))
        errs.append((u, eh, er, es))
if errs:
    e = pd.DataFrame(errs, columns=['uid', 'h', 'rise_min', 'set_min'])
    print(e.describe(percentiles=[.5, .9]).round(2))
