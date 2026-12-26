import pandas as pd, numpy as np, json

df = pd.read_csv("data/btc_bitstamp_daily.csv", parse_dates=["date"]).sort_values("date").reset_index(drop=True)
df["close"] = pd.to_numeric(df["close"])
df = df[df["close"]>0].reset_index(drop=True)

# running all-time high drawdown
df["ath"] = df["close"].cummax()
df["dd"] = df["close"]/df["ath"]-1

print("=== DATA RANGE ===", df.date.iloc[0].date(), "->", df.date.iloc[-1].date(), "| last close $%.0f"%df.close.iloc[-1])
print("All-time high close since 2011: $%.0f on %s" % (df.close.max(), df.loc[df.close.idxmax(),'date'].date()))
print("Current drawdown from ATH: %.1f%%" % (df.dd.iloc[-1]*100))
print()

# ---- Curated major episodes: (name, peak_date, trough_date_or_None) ----
episodes = [
    ("2011 Mt. Gox hack bubble",        "2011-06-08", "2011-11-18"),
    ("2013 April Mt. Gox meltdown",     "2013-04-09", "2013-04-16"),
    ("2013 China ban / Mt. Gox crisis", "2013-11-30", "2015-01-14"),
    ("2017-18 ICO bubble bust",         "2017-12-17", "2018-12-15"),
    ("2020 COVID Black Thursday",       "2020-02-14", "2020-03-16"),
    ("2021 Tesla/China + May crash",    "2021-04-14", "2021-07-20"),
    ("2021-22 Fed hikes/Terra/FTX",     "2021-11-10", "2022-11-21"),
    ("2024 yen carry unwind",           "2024-03-13", "2024-08-05"),
    ("2025-26 macro + Oct 10 unwind",   None,        None),
]
rows=[]
for name,p,t in episodes:
    if p is None: continue
    pdt = pd.to_datetime(p)
    if pdt < df.date.iloc[0]:
        # pre-data peak: use literature value
        rows.append(dict(event=name, peak_date=p, peak=np.nan, trough_date=t, trough=np.nan, dd_pct=np.nan, note="pre-Bitstamp"))
        continue
    pk = df[df.date<=pdt]["close"].iloc[-1]
    pdt_actual = df[df.date<=pdt]["date"].iloc[-1]
    end = pd.to_datetime(t)+pd.Timedelta(days=25)   # allow confirmation window
    win = df[(df.date>pdt_actual)&(df.date<=end)]
    if len(win)==0: continue
    i_tr = win["close"].idxmin()
    tr = df.loc[i_tr,"close"]; tdt = df.loc[i_tr,"date"]
    # recovery date = first close back at/above peak
    rec = df[(df.date>tdt)&(df.close>=pk)]
    rdt = rec["date"].iloc[0] if len(rec) else pd.NaT
    rows.append(dict(event=name, peak_date=str(pdt_actual.date()), peak=round(pk,2),
        trough_date=str(tdt.date()), trough=round(tr,2), dd_pct=round((tr/pk-1)*100,1),
        days_to_trough=(tdt-pdt_actual).days,
        recovery_date=(str(rdt.date()) if pd.notna(rdt) else "not yet"),
        days_to_recover=((rdt-pdt_actual).days if pd.notna(rdt) else None)))
ev = pd.DataFrame(rows)
print("=== CURATED MAJOR EPISODES (BTC-USD, Bitstamp daily close) ===")
print(ev.to_string(index=False))
ev.to_csv("crash_episodes_verified.csv", index=False)
print()

# ---- Current cycle ----
peak_row = df.loc[df.close.idxmax()]
print("=== CURRENT CYCLE ===")
print("Cycle peak: $%.0f on %s" % (peak_row.close, peak_row.date.date()))
post = df[df.date>=peak_row.date]
tr_i = post["close"].idxmin()
print("Cycle low so far: $%.0f on %s (%.1f%% from peak, %d days)" % (df.loc[tr_i,'close'], df.loc[tr_i,'date'].date(), (df.loc[tr_i,'close']/peak_row.close-1)*100, (df.loc[tr_i,'date']-peak_row.date).days))
print("Now: $%.0f (%.1f%% below peak) on %s" % (df.close.iloc[-1], df.dd.iloc[-1]*100, df.date.iloc[-1].date()))
print()
# recovery % needed to get back to ATH
print("Gain needed to reclaim ATH: %.1f%%" % ((peak_row.close/df.close.iloc[-1]-1)*100))
print()

# ---- Frequency: how many >=20% / >=30% / >=50% drawdowns from rolling ATH ----
print("=== DRAWDOWN DEPTH FREQUENCY (from all-time high, 2011-2026) ===")
dd = df.dd
for th in [10,20,30,40,50,60,70,80]:
    pct = (dd<=-th/100).mean()*100
    # count distinct crossings
    below = (dd<=-th/100).astype(int)
    crossings = ((below.diff()==1).sum())
    print(f"  Below -{th}%: {pct:5.1f}% of all days | {crossings} distinct episodes")
print()
# monthly/annual volatility context
print("=== CORRECTIONS >=20% (episodes from rolling 1-yr high) ===")
roll = df.close.rolling(365, min_periods=60).max()
r_dd = df.close/roll-1
below = (r_dd<=-0.20).astype(int)
grp = (below.diff()==1).cumsum()*below
grp = grp[grp>0]
summ=[]
for g,sub in df.assign(g=grp).dropna(subset=['g']).groupby('g'):
    i0, i1 = sub.index[0], sub.index[-1]
    seg = df.loc[i0:i1]
    pk = roll.loc[i0-1] if i0-1 in roll.index else np.nan
    tr_i2 = seg.close.idxmin()
    summ.append(dict(start=str(df.loc[i0,'date'].date()), end=str(df.loc[i1,'date'].date()),
        peak_near=round(pk,0) if not np.isnan(pk) else None, trough=round(seg.loc[tr_i2,'close'],0),
        depth=round((seg.close.iloc[-1]/pk-1)*100,1), trough_date=str(df.loc[tr_i2,'date'].date()),
        min_dd=round(r_dd.loc[i0:i1].min()*100,1)))
s=pd.DataFrame(summ)
print(s.to_string(index=False))
s.to_csv("corrections_20pct_episodes.csv", index=False)
