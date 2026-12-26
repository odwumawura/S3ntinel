import pandas as pd, numpy as np
pd.set_option("display.width",200)
btc=pd.read_csv("data/btc_daily_drawdown_2011_2026.csv",parse_dates=["date"]).sort_values("date").reset_index(drop=True)
btc["ret"]=btc.close.pct_change()
NOW=btc.iloc[-1]
print("="*78); print("TEST 1: Could I have called the TOPS ex-ante? (false-positive cost)"); print("="*78)

btc["ma200"]=btc.close.rolling(200).mean()
btc["pct_above"]=(btc.close/btc.ma200-1)*100
btc["ret90"]=(btc.close/btc.close.shift(90)-1)*100
d=btc.dropna(subset=["pct_above"]).reset_index(drop=True)

tops=[("2013-11-30",1119.52),("2017-12-17",18953),("2021-11-10",64921),("2025-10-06",124728)]
print(f"{'Cycle top':<14}{'% above 200DMA':>16}{'90d return into top':>22}")
for dt,p in tops:
    r=d[d.date<=dt]
    if len(r)==0: continue
    print(f"{dt:<14}{r.pct_above.iloc[-1]:>15.1f}%{r.ret90.iloc[-1]:>21.1f}%")
print(f"\n{'TODAY':<14}{NOW_ab if False else d.pct_above.iloc[-1]:>15.1f}%{d.ret90.iloc[-1]:>21.1f}%")

print("\n--- Rule: 'sell when % above 200DMA exceeds X' -- how precise is it? ---")
print(f"{'Threshold':>10}{'# signals':>11}{'# near a top (±3m)':>20}{'precision':>11}{'avg fwd 12m ret':>18}")
def fwd_ret(d, i, days):
    j=min(i+days, len(d)-1)
    if j<=i: return np.nan
    return (d.close.iloc[j]/d.close.iloc[i]-1)*100
for th in [30,40,50,60,70]:
    sig=[]
    above=(d.pct_above>th).values
    for i in range(1,len(d)):
        if above[i] and not above[i-1]: sig.append(i)
    if not sig: 
        print(f"{th:>9}%{0:>11}"); continue
    top_dates=[pd.to_datetime(t) for t,_ in tops]
    near=sum(1 for i in sig if any(abs((d.date.iloc[i]-t).days)<=90 for t in top_dates))
    rets=[fwd_ret(d,i,365) for i in sig]
    rets=[r for r in rets if not np.isnan(r)]
    print(f"{th:>9}%{len(sig):>11}{near:>20}{(near/len(sig)*100):>10.0f}%{np.mean(rets) if rets else float('nan'):>17.1f}%")
print("\n--> A signal loose enough to catch every top also fires many times when NO top follows.")

print("\n"+"="*78); print("TEST 2: 200-week MA break -- does the classic 'buy signal' actually work?"); print("="*78)
btc["ma1400"]=btc.close.rolling(1400).mean()
m=btc.dropna(subset=["ma1400"]).reset_index(drop=True)
below=(m.close<m.ma1400).values
cross=[i for i in range(1,len(m)) if below[i] and not below[i-1]]
print(f"{'First close below 200W MA':<28}{'Price':>10}{'Fwd 3m':>9}{'Fwd 6m':>9}{'Fwd 12m':>9}{'Max extra DD next 12m':>24}")
for i in cross:
    r3=fwd_ret(m,i,90); r6=fwd_ret(m,i,180); r12=fwd_ret(m,i,365)
    seg=m.close.iloc[i:min(i+365,len(m))]
    mdd=(seg.min()/m.close.iloc[i]-1)*100 if len(seg) else np.nan
    print(f"{str(m.date.iloc[i].date()):<28}{m.close.iloc[i]:>10,.0f}{r3:>8.1f}%{r6:>8.1f}%{r12:>8.1f}%{mdd:>23.1f}%")
print(f"\n--> {len(cross)} breaks in 11 years. It is NOT an instant buy: further drawdown was common.")

print("\n"+"="*78); print("TEST 3: How wide is the uncertainty on 'the next crash is shallower'?"); print("="*78)
# cycle-level bear markets only (exclude intra-cycle corrections like Aug 2024)
cyc=np.array([93.6,84.7,83.2,75.7,53.1]); x=np.arange(1,len(cyc)+1)
n=len(cyc); xbar=x.mean()
b=np.sum((x-xbar)*(cyc-cyc.mean()))/np.sum((x-xbar)**2); a=cyc.mean()-b*xbar
resid=cyc-(a+b*x); s=np.sqrt(np.sum(resid**2)/(n-2))
print(f"Cycle bear-market depths (n={n}): {list(cyc)}")
print(f"Linear fit: depth = {a:.1f} {b:+.1f} x cycle number   (R^2 = {1-np.sum(resid**2)/np.sum((cyc-cyc.mean())**2):.3f})")
from scipy import stats as st
tcrit=st.t.ppf(0.975,n-2)
for k in [6,7]:
    pred=a+b*k
    se_pred=s*np.sqrt(1+1/n+(k-xbar)**2/np.sum((x-xbar)**2))
    lo,hi=pred-tcrit*se_pred, pred+tcrit*se_pred
    print(f"  Predicted cycle {k} depth: {pred:.1f}%   95% PREDICTION interval: [{lo:.1f}%, {hi:.1f}%]")
print("\n--> The trend line says ~{:.0f}%, but with n={} the honest range spans roughly {:.0f}-{:.0f}%.".format(a+b*6,n,max(0,a+b*6-tcrit*s*np.sqrt(1+1/n+(6-xbar)**2/np.sum((x-xbar)**2))),min(99,a+b*6+tcrit*s*np.sqrt(1+1/n+(6-xbar)**2/np.sum((x-xbar)**2)))))

print("\n"+"="*78); print("TEST 4: Conditional base rates from a state like TODAY (-31% dd, 11m in)"); print("="*78)
fwd=[]
for i in range(len(btc)):
    dd=btc.drawdown_pct.iloc[i]
    if -38<dd<-24:   # a band around today's -31%
        seg=btc.iloc[i:min(i+365,len(btc))]
        if len(seg)<200: continue
        fwd.append(dict(date=btc.date.iloc[i], dd=dd,
            fwd_max_dd=(seg.close.min()/btc.close.iloc[i]-1)*100,
            fwd_12m=(seg.close.iloc[-1]/btc.close.iloc[i]-1)*100,
            new_ath_1y=bool((seg.close>=seg.ath).any())))
f=pd.DataFrame(fwd)
print(f"Historical days in the -24% to -38% drawdown band: {len(f)}")
print(f"  Further drawdown from that point: median {f.fwd_max_dd.median():.1f}%  |  25th pct {f.fwd_max_dd.quantile(.25):.1f}%  |  5th pct {f.fwd_max_dd.quantile(.05):.1f}%  |  worst {f.fwd_max_dd.min():.1f}%")
print(f"  Share that fell a further 20%+ : {(f.fwd_max_dd<=-20).mean()*100:.0f}%")
print(f"  Share that fell a further 40%+ : {(f.fwd_max_dd<=-40).mean()*100:.0f}%")
print(f"  Forward 12m return: median {f.fwd_12m.median():.1f}%  |  mean {f.fwd_12m.mean():.1f}%  |  worst {f.fwd_12m.min():.1f}%")
print(f"  Share back at a new all-time high within 12m: {f.new_ath_1y.mean()*100:.0f}%")
# distinct episodes
f=f.sort_values("date")
eps=(f.date.diff().dt.days>120).cumsum()
print(f"\n  *** BUT those {len(f)} days come from only {f.groupby(eps).ngroups} distinct market episodes ***")
for g,sub in f.groupby(eps):
    print(f"      {str(sub.date.min().date())} to {str(sub.date.max().date())}  ({len(sub)} days)")
print("\n--> The names: 2015 bear, 2018 bear, 2022 bear, 2024-25 corrections, 2026. Effective n is small.")
