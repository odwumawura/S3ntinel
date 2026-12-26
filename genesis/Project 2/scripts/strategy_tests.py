import pandas as pd, numpy as np, sys
sys.path.insert(0,'scripts')
from backtest_engine import Backtest, fmt

btc=pd.read_csv("data/btc_daily_drawdown_2011_2026.csv",parse_dates=["date"]).set_index("date")["close"]
px=btc

def sma(s,n): return s.rolling(n).mean()
def ema(s,n): return s.ewm(span=n,adjust=False).mean()
def rsi(s,n=14):
    d=s.diff(); up=d.clip(lower=0); dn=-d.clip(upper=0)
    au=up.ewm(alpha=1/n,adjust=False).mean(); ad=dn.ewm(alpha=1/n,adjust=False).mean()
    return 100-(100/(1+au/ad.replace(0,np.nan)))

# ---------- strategy definitions: return target position in [-1,1] ----------
def s_buyhold(s): return pd.Series(1.0,index=s.index)

def s_ma_cross(s, fast=20, slow=100):
    f,sl=sma(s,fast),sma(s,slow)
    return ((f>sl).astype(float)).where(sl.notna(),0.0)

def s_tsmom(s, lookback=90):
    """time-series momentum: long if past N-day return > 0"""
    return (s.pct_change(lookback)>0).astype(float).where(s.rolling(lookback).count()>=lookback,0.0)

def s_donchian(s, n=60, exit_n=30):
    hi=s.rolling(n).max(); lo=s.rolling(n).min()
    lo_ex=s.rolling(exit_n).min()
    pos=pd.Series(np.nan,index=s.index); cur=0.0
    h,l,e=s.values,lo.values,lo_ex.values
    out=np.zeros(len(s))
    for i in range(len(s)):
        if np.isnan(hi.iloc[i]) or np.isnan(lo_ex.iloc[i]): out[i]=0; continue
        if cur==0 and s.iloc[i]>=hi.iloc[i]: cur=1.0
        elif cur==1.0 and s.iloc[i]<=e[i]: cur=0.0
        out[i]=cur
    return pd.Series(out,index=s.index)

def s_rsi_meanrev(s, n=2, lo=10, hi=90):
    """classic high-win-rate mean reversion: buy oversold, sell overbought"""
    r=rsi(s,n)
    pos=pd.Series(np.nan,index=s.index)
    cur=0.0; out=np.zeros(len(s)); rv=r.values; sv=s.values
    for i in range(len(s)):
        if np.isnan(rv[i]): out[i]=0; continue
        if cur==0 and rv[i]<lo: cur=1.0
        elif cur==1.0 and rv[i]>hi: cur=0.0
        out[i]=cur
    return pd.Series(out,index=s.index)

def s_bbands(s, n=20, k=2.0):
    """buy lower band, sell mid"""
    m=sma(s,n); sd=s.rolling(n).std()
    lo=m-k*sd
    cur=0.0; out=np.zeros(len(s)); mvv=m.values; lov=lo.values; sv=s.values
    for i in range(len(s)):
        if np.isnan(mvv[i]): out[i]=0; continue
        if cur==0 and sv[i]<lov[i]: cur=1.0
        elif cur==1.0 and sv[i]>mvv[i]: cur=0.0
        out[i]=cur
    return pd.Series(out,index=s.index)

def s_voltarget_tsmom(s, lookback=90, target_vol=0.40, cap=1.0):
    """position sized inversely to realised vol - the risk-managed trend variant"""
    sig=(s.pct_change(lookback)>0).astype(float)
    rv=s.pct_change().rolling(30).std()*np.sqrt(365)
    size=(target_vol/rv).clip(0,cap)
    return (sig*size).fillna(0.0).where(s.rolling(lookback).count()>=lookback,0.0)

STRATS=[("Buy & hold", s_buyhold), ("MA cross 20/100", s_ma_cross),
        ("Time-series momentum 90d", s_tsmom), ("Donchian breakout 60/30", s_donchian),
        ("RSI(2) mean reversion", s_rsi_meanrev), ("Bollinger mean reversion 20/2", s_bbands),
        ("Vol-targeted TSMOM", s_voltarget_tsmom)]

print("="*150)
print("STRATEGY BATTERY on BTC/USD daily closes, 2011-2026, costs 0.08%/side + 0.02% slippage = 0.20% round trip")
print("="*150)
rows=[]
for name,fn in STRATS:
    pos=fn(px)
    r=Backtest(px,0.0008,0.0002,label=name).run(pos)
    rows.append(r); print(fmt(r))
print()
print("="*150)
print("THE HEADLINE NUMBER: WIN RATE vs. ACTUAL PROFITABILITY")
print("="*150)
print(f"{'Strategy':<34}{'Win rate':>10}{'Avg win':>10}{'Avg loss':>10}{'Profit factor':>15}{'CAGR':>9}{'Verdict':>12}")
for r in rows:
    if np.isnan(r['win_rate']) or r['n_trades']<2: continue
    v = "PROFITABLE" if r['cagr']>0.03 and r['sharpe']>0.5 else ("marginal" if r['cagr']>0 else "LOSES")
    print(f"{r['label']:<34}{r['win_rate']*100:>9.1f}%{r['avg_win']*100:>9.2f}%{r['avg_loss']*100:>9.2f}%"
          f"{r['profit_factor']:>15.2f}{r['cagr']*100:>8.1f}%{v:>12}")
print()
print("Look at RSI(2) and Bollinger: the HIGHEST win rates in the table. Also the lowest CAGRs.")
print("Look at TSMOM and Donchian: the LOWEST win rates. Both beat those mean-reversion rules.")
print("Win rate and profitability are close to uncorrelated here - and sometimes inversely related.")

# ---------- cost sensitivity ----------
print("\n"+"="*150); print("COST SENSITIVITY: what happens as fees rise (round-trip cost)"); print("="*150)
print(f"{'Strategy':<34}"+"".join(f"{c:>14}" for c in ["0.04%","0.10%","0.20%","0.40%","0.80%"]))
for name,fn in STRATS:
    pos=fn(px)
    line=f"{name:<34}"
    for c in [0.0002,0.0005,0.0010,0.0020,0.0040]:
        r=Backtest(px,c,0.0,label=name).run(pos)
        line+=f"{r['cagr']*100:>13.1f}%"
    print(line)
print("\n(round-trip cost = 2x per-side. High-win-rate mean reversion trades far more often,")
print(" so it is the most fee-sensitive strategy in the set.)")
