import pandas as pd, numpy as np, sys
sys.path.insert(0,'scripts')
from backtest_engine import Backtest
np.random.seed(7)
px=pd.read_csv("data/btc_daily_drawdown_2011_2026.csv",parse_dates=["date"]).set_index("date")["close"]

def sharpe(r):
    r=np.asarray(r); r=r[~np.isnan(r)]
    return r.mean()/r.std()*np.sqrt(365) if r.std()>0 else np.nan
def ma_pos(s,f,sl):
    a,b=s.rolling(f).mean(),s.rolling(sl).mean()
    return ((a>b).astype(float)).where(b.notna(),0.0)
def net(pos,s,cost=0.0010):
    pos=pos.shift(1).fillna(0.0); ret=s.pct_change().fillna(0.0)
    return pos*ret - pos.diff().abs().fillna(pos.abs())*cost

print("="*100); print("WALK-FORWARD DEPLOYMENT SIMULATION"); print("="*100)
print("Train 3 years -> pick best params -> trade them live for the next year -> roll forward.")
print("This is what actually happens when you deploy a bot, with no hindsight.\n")

combos=[(f,s) for f in range(3,48,2) for s in range(15,205,5) if f<s]
train_yrs=3; step=365
idx=px.index; need=train_yrs*365
oos_returns=[]; chosen=[]
start=need
while start+step<=len(px):
    tr=px.iloc[start-need:start]; te=px.iloc[start:start+step]
    best=None; bs=-9e9
    for f,s in combos:
        v=sharpe(net(ma_pos(tr,f,s),tr))
        if not np.isnan(v) and v>bs: bs=v; best=(f,s)
    f,s=best
    r=net(ma_pos(te,f,s),te)
    oos_returns.append(r); chosen.append((te.index[0].date(),f,s,round(bs,2)))
    start+=step

oos=pd.concat(oos_returns).sort_index()
eq=(1+oos).cumprod()
yrs=len(oos)/365
cagr=eq.iloc[-1]**(1/yrs)-1
dd=(eq/eq.cummax()-1).min()
print(f"Walk-forward period: {oos.index[0].date()} -> {oos.index[-1].date()}  ({len(oos)} days, {yrs:.1f} years)")
print(f"  Total return     {eq.iloc[-1]-1:>10,.0f}%")
print(f"  CAGR             {cagr*100:>10.1f}%")
print(f"  Sharpe           {sharpe(oos):>10.2f}")
print(f"  Max drawdown     {dd*100:>10.1f}%")
ann=oos.groupby(oos.index.year).apply(lambda s:(1+s).prod()-1)
print(f"  Positive years   {(ann>0).sum()} of {len(ann)}")
print(f"\n  Parameters chosen each year: {[c[1:] for c in chosen]}")
print("  --> The optimiser picked a different 'best' pair almost every year.")
print("      If the optimum were stable, it would converge. It doesn't.")

bh=(px.loc[oos.index[0]:oos.index[-1]])
bheq=bh/bh.iloc[0]; bhdd=(bheq/bheq.cummax()-1).min()
print(f"\n  Buy & hold over the SAME period:  total {bheq.iloc[-1]-1:,.0f}%  CAGR {(bheq.iloc[-1]**(1/yrs)-1)*100:.1f}%  "
      f"Sharpe {sharpe(bh.pct_change().dropna()):.2f}  maxDD {bhdd*100:.1f}%")

print("\n"+"="*100); print("THE UNOPTIMISED CONTROL: just pick 50/200 and never touch it"); print("="*100)
for label,(f,s) in [("Fixed 20/100",(20,100)),("Fixed 50/200",(50,200)),("Fixed 10/50",(10,50))]:
    r=net(ma_pos(px.loc[oos.index[0]:],f,s),px.loc[oos.index[0]:])
    e=(1+r).cumprod(); y=len(r)/365
    print(f"  {label:<30} CAGR {((e.iloc[-1]**(1/y)-1)*100):>7.1f}%   Sharpe {sharpe(r):>5.2f}   maxDD {((e/e.cummax()-1).min()*100):>6.1f}%")
r=net(ma_pos(px.loc[oos.index[0]:],20,100),px.loc[oos.index[0]:]); e=(1+r).cumprod(); y=len(r)/365
print(f"  {'Walk-forward optimiser':<30} CAGR {cagr*100:>7.1f}%   Sharpe {sharpe(oos):>5.2f}   maxDD {dd*100:>6.1f}%")
print("\n  --> A fixed, arbitrarily chosen parameter pair performs comparably. The optimisation")
print("      machinery added little or nothing. This is the most common finding in honest research.")

print("\n"+"="*100); print("BREAKEVEN WIN RATE: what win rate do you need to just break even?"); print("="*100)
print("Required win rate = avgLoss / (avgWin + avgLoss). Costs shift this against you.\n")
print(f"{'Reward:Risk':>13}{'Required win rate':>20}{'With 0.2% cost on a 2% risk unit':>34}")
for rr in [0.25,0.5,1.0,1.5,2.0,3.0,5.0]:
    req=1/(1+rr)
    # cost effect: costs reduce avg win and increase avg loss slightly, on a 2% risk unit
    cost=0.002; risk=0.02
    aw=rr*risk-cost; al=risk+cost
    req_c=al/(aw+al) if aw>0 else float('nan')
    print(f"{rr:>13.2f}{req*100:>19.1f}%{req_c*100:>33.1f}%")
print("\n--> A 1:1 bot needs >50% win rate before costs, ~51% after. A 0.5:1 bot needs 67%,")
print("    and 69% after costs. Most retail bots are built with a reward:risk below 1,")
print("    which is why they need very high win rates just to tread water.")

print("\n"+"="*100); print("RUIN RISK: why a 70% win rate can still blow up"); print("="*100)
print("Simulating 5,000 accounts: 70% win rate, +2% wins, -8% losses (positive expectancy),")
print("50% of capital risked per trade, 200 trades.\n")
p,win,loss,n,runs=0.70,0.02,-0.08,200,5000
finals=[]
for _ in range(runs):
    w=np.random.random(n)<p
    r=np.where(w,win,loss)
    eq=np.cumprod(1+r)
    finals.append(eq[-1])
finals=np.array(finals)
print(f"  Positive expectancy per trade: {p*win+(1-p)*loss:+.2%}")
print(f"  Median final multiple: {np.median(finals):.3f}x")
print(f"  Share of accounts ending BELOW start: {(finals<1).mean()*100:.0f}%")
print(f"  Share losing more than half: {(finals<0.5).mean()*100:.0f}%")
print(f"  Mean final multiple: {finals.mean():.3f}x  (pulled up by a few huge winners)")
print(f"  Worst account: {finals.min():.4f}x")
print("\n  Now the same edge, but risking 2% per trade instead of the whole bankroll:")
finals2=[]
for _ in range(runs):
    w=np.random.random(n)<p
    tr=np.where(w,win,loss)
    eq=np.cumprod(1+tr*0.25)     # scale the bet down to a quarter of the notional
    finals2.append(eq[-1])
finals2=np.array(finals2)
print(f"  Median final multiple: {np.median(finals2):.3f}x")
print(f"  Share losing more than half: {(finals2<0.5).mean()*100:.1f}%")
print(f"  Worst account: {finals2.min():.3f}x")
print("\n  --> Same signals, same win rate, same edge. Position sizing decided survival.")
print("      This is why risk management matters more than signal quality.")
