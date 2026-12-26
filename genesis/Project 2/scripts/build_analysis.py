import pandas as pd, numpy as np, json, datetime

btc = pd.read_csv("data/btc_bitstamp_daily.csv", parse_dates=["date"]).sort_values("date").reset_index(drop=True)
btc["close"] = pd.to_numeric(btc["close"])
btc = btc[btc.close>0].reset_index(drop=True)
btc["ath"] = btc.close.cummax()
btc["drawdown_pct"] = (btc.close/btc.ath-1)*100

# ---------- systematic episode detector ----------
def detect(px, dd_thresh=0.20, rally_sep=0.20):
    eps=[]; i=0; n=len(px)
    while i<n:
        peak=px[i]; pi=i
        while i<n and px[i] > peak*(1-dd_thresh):
            if px[i]>peak: peak=px[i]; pi=i
            i+=1
        if i>=n: break
        trough=px[i]; ti=i
        while i<n:
            if px[i]<trough: trough=px[i]; ti=i
            if px[i]>=trough*(1+rally_sep): break
            i+=1
        eps.append((pi,ti,peak,trough))
    return eps

pxv = btc.close.values
out=[]
for th in [0.20,0.30,0.50]:
    e = detect(pxv, th)
    # keep only episodes actually reaching the threshold
    e = [x for x in e if x[3]/x[2]-1 <= -th]
    print(f"Episodes >= {int(th*100)}%: {len(e)}")
    if th==0.20:
        print("   recent 8:", [(str(btc.date.iloc[a].date()), str(btc.date.iloc[b].date()), round(c,0), round(d,0)) for a,b,c,d in e[-8:]])
    if th==0.30:
        df30=pd.DataFrame([dict(start=str(btc.date.iloc[a].date()), peak_date=str(btc.date.iloc[a].date()),
             end=str(btc.date.iloc[b].date()), trough_date=str(btc.date.iloc[b].date()),
             peak=round(c,0), trough=round(d,0), drawdown=round((d/c-1)*100,1)) for a,b,c,d in e])
        df30.to_csv("data/btc_drawdown_episodes_30pct.csv", index=False)
        print(df30.to_string(index=False))
print()

# ---------- era stats ----------
btc["year"]=btc.date.dt.year
print("=== BY YEAR: annualized realised vol & max drawdown within year ===")
rows=[]
for y,g in btc.groupby("year"):
    r = np.log(g.close).diff().dropna()
    vol = r.std()*np.sqrt(365)*100
    ymax = (g.close/g.close.cummax()).min()
    rows.append(dict(year=y, close_year_end=round(g.close.iloc[-1],0), ann_vol_pct=round(vol,0),
                     max_dd_in_year=round((g.close/g.close.cummax()-1).min()*100,1),
                     days_in_20pct_dd=int((g.close/g.close.cummax()-1<=-0.2).sum())))
vol_df=pd.DataFrame(rows)
print(vol_df.to_string(index=False))
vol_df.to_csv("data/btc_annual_volatility.csv", index=False)
print()

# ---------- current cycle ----------
pk = btc.close.max(); pkd = btc.loc[btc.close.idxmax(),"date"]
post = btc[btc.date>=pkd]
lo = post.close.min(); lod = post.loc[post.close.idxmin(),"date"]
print("=== CURRENT CYCLE (2025-26) ===")
print(f"peak ${pk:,.0f} {pkd.date()}  trough ${lo:,.0f} {lod.date()}  dd {(lo/pk-1)*100:.1f}%  days {(lod-pkd).days}")
print(f"now ${btc.close.iloc[-1]:,.0f} on {btc.date.iloc[-1].date()} ({btc.drawdown_pct.iloc[-1]:.1f}% from ATH)")
print(f"2026 YTD: from ${btc[btc.date.dt.year==2026].close.iloc[0]:,.0f} to ${btc.close.iloc[-1]:,.0f} = {(btc.close.iloc[-1]/btc[btc.date.dt.year==2026].close.iloc[0]-1)*100:+.1f}%")
print(f"gain to reclaim ATH: {(pk/btc.close.iloc[-1]-1)*100:.1f}%")
print(f"rally off June low: {(btc.close.iloc[-1]/lo-1)*100:+.1f}%")

# ---------- ETH comparison ----------
eth = pd.read_csv("data/eth_bitstamp_daily.csv", parse_dates=["date"]).sort_values("date").reset_index(drop=True)
eth["close"]=pd.to_numeric(eth["close"]); eth=eth[eth.close>0].reset_index(drop=True)
epk=eth.close.max(); epkd=eth.loc[eth.close.idxmax(),"date"]
epost=eth[eth.date>=epkd]; elo=epost.close.min(); elod=epost.loc[epost.close.idxmin(),"date"]
print()
print("=== ETH CURRENT CYCLE ===")
print(f"peak ${epk:,.0f} {epkd.date()} -> low ${elo:,.0f} {elod.date()} ({(elo/epk-1)*100:.1f}%), now ${eth.close.iloc[-1]:,.0f} ({(eth.close.iloc[-1]/epk-1)*100:.1f}% from peak)")
print(f"ETH 2021-22 bear: peak ${eth[eth.date<='2021-11-11'].close.iloc[-1]:,.0f} trough ${eth[eth.date<='2022-12-31'].close.min():,.0f}")

btc[["date","close","ath","drawdown_pct"]].to_csv("data/btc_daily_drawdown_2011_2026.csv", index=False)
print("\nsaved data files")
