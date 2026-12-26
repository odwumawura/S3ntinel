import pandas as pd, numpy as np
btc=pd.read_csv("data/btc_daily_drawdown_2011_2026.csv",parse_dates=["date"]).sort_values("date").reset_index(drop=True)
btc=btc[["date","close"]].copy()
btc["ma200"]=btc.close.rolling(200).mean()
btc["ma1400"]=btc.close.rolling(1400).mean()
d=btc.dropna(subset=["ma1400"]).reset_index(drop=True)   # 2015-06 onwards (200W MA exists)
print(f"Walk-forward window: {d.date.iloc[0].date()} -> {d.date.iloc[-1].date()}  ({len(d)} days)")

def stats(equity, name):
    eq=pd.Series(equity, index=d.date)
    yrs=(d.date.iloc[-1]-d.date.iloc[0]).days/365.25
    cagr=(eq.iloc[-1]/eq.iloc[0])**(1/yrs)-1
    dd=(eq/eq.cummax()-1).min()
    r=eq.pct_change().dropna()
    sharpe=r.mean()/r.std()*np.sqrt(365) if r.std()>0 else 0
    cal=cagr/abs(dd) if dd!=0 else np.nan
    return dict(Rule=name, Total_Return=f"{(eq.iloc[-1]/eq.iloc[0]-1)*100:,.0f}%",
                CAGR=f"{cagr*100:.1f}%", MaxDD=f"{dd*100:.1f}%",
                Sharpe=f"{sharpe:.2f}", Calmar=f"{cal:.2f}")

res=[]
# --- 1 buy & hold ---
res.append(stats((d.close/d.close.iloc[0]).values, "Buy & hold (do nothing)"))
# --- 2 classic 200-week MA rule ---
pos=(d.close>d.ma1400).shift(1).fillna(False).astype(float).values
eq=np.cumprod(1+pos*d.close.pct_change().fillna(0).values)
res.append(stats(eq, "200-week MA (hold above, cash below)"))
# --- 3 200-day MA rule ---
pos=(d.close>d.ma200).shift(1).fillna(False).astype(float).values
eq=np.cumprod(1+pos*d.close.pct_change().fillna(0).values)
res.append(stats(eq, "200-day MA (hold above, cash below)"))
# --- 4 buy only in deep drawdowns (>40% below ATH) ---
dd=(d.close/d.close.cummax()-1)
pos2=(dd<-0.40).shift(1).fillna(False).astype(float).values
eq=np.cumprod(1+pos2*d.close.pct_change().fillna(0).values)
res.append(stats(eq, "Buy only >40% below ATH"))
# --- 5 sell after an 80%+ run-up (momentum/mean-reversion) ---
pos3=(d.close.pct_change(180)<0.80).shift(1).fillna(True).astype(float).values
eq=np.cumprod(1+pos3*d.close.pct_change().fillna(0).values)
res.append(stats(eq, "'Sell after a 180d 80% melt-up'"))
# --- 6 de-risk when >30% above 200DMA ---
pa=(d.close/d.ma200-1)*100
pos4=(pa<30).shift(1).fillna(True).astype(float).values
eq=np.cumprod(1+pos4*d.close.pct_change().fillna(0).values)
res.append(stats(eq, "De-risk when >30% above 200DMA"))
r=pd.DataFrame(res); print(); print(r.to_string(index=False))

print("\n" + "="*78); print("EPISODE-LEVEL base rates (the honest sample, not day-level)"); print("="*78)
btc2=pd.read_csv("data/btc_daily_drawdown_2011_2026.csv",parse_dates=["date"]).sort_values("date").reset_index(drop=True)
f=[]
for i in range(len(btc2)):
    dd=btc2.drawdown_pct.iloc[i]
    if -38<dd<-24:
        f.append(i)
f=sorted(f)
# group into episodes: consecutive-ish runs
groups=[]; cur=[f[0]]
for i in f[1:]:
    if i-cur[-1]<=25: cur.append(i)
    else: groups.append(cur); cur=[i]
groups.append(cur)
print(f"{'Episode (1st day in band)':<26}{'Price':>9}{'Max further DD':>17}{'Fwd 12m':>10}{'New ATH <12m':>15}")
rows=[]
for g in groups:
    i0=g[0]; seg=btc2.iloc[i0:min(i0+365,len(btc2))]
    if len(seg)<150: continue
    mdd=(seg.close.min()/btc2.close.iloc[i0]-1)*100
    r12=(seg.close.iloc[-1]/btc2.close.iloc[i0]-1)*100
    na=bool((seg.close>=seg.ath).any())
    rows.append((mdd,r12,na))
    print(f"{str(btc2.date.iloc[i0].date()):<26}{btc2.close.iloc[i0]:>9,.0f}{mdd:>16.1f}%{r12:>9.1f}%{('yes' if na else 'no'):>15}")
a=np.array([(x[0],x[1]) for x in rows]); nath=sum(x[2] for x in rows)
print(f"\nn = {len(rows)} independent episodes")
print(f"  Fell a further 20%+ : {(a[:,0]<=-20).sum()}/{len(a)}")
print(f"  Fell a further 40%+ : {(a[:,0]<=-40).sum()}/{len(a)}")
print(f"  Made a new ATH within 12m : {nath}/{len(a)}")
print(f"  Median further drawdown: {np.median(a[:,0]):.1f}%   Median fwd 12m return: {np.median(a[:,1]):.1f}%")
print(f"\n  --> At the episode level, day-counting inflated n by ~{498//len(rows)}x. Real evidence base is {len(rows)} cases.")
