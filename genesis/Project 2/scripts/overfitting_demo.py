import pandas as pd, numpy as np, sys
sys.path.insert(0,'scripts')
from backtest_engine import Backtest
from scipy import stats as st
np.random.seed(42)

px=pd.read_csv("data/btc_daily_drawdown_2011_2026.csv",parse_dates=["date"]).set_index("date")["close"]

def sharpe(r): 
    r=np.asarray(r); r=r[~np.isnan(r)]
    return r.mean()/r.std()*np.sqrt(365) if r.std()>0 else np.nan
def totret(r): 
    r=np.asarray(r); return np.prod(1+r)-1

# =====================================================================
print("="*100)
print("EXP 1: PARAMETER SWEEP. 'I optimised my bot and it's great.' — 460 MA-crossover parameter sets")
print("="*100)
fasts=range(3,48,2); slows=range(15,205,5)
combos=[(f,s) for f in fasts for s in slows if f<s]
print(f"testing {len(combos)} parameter combinations (fast MA x slow MA) ...")

def ma_pos(s,f,sl):
    a,b=s.rolling(f).mean(),s.rolling(sl).mean()
    return ((a>b).astype(float)).where(b.notna(),0.0)

def net_returns(pos,px,cost=0.0010):
    pos=pos.shift(1).fillna(0.0); ret=px.pct_change().fillna(0.0)
    return (pos*ret - pos.diff().abs().fillna(pos.abs())*cost).values

res=[]
for f,s in combos:
    nr=net_returns(ma_pos(px,f,s),px)
    res.append((f,s,sharpe(nr),totret(nr)))
R=pd.DataFrame(res,columns=["fast","slow","sharpe","total"])
print(f"\nIn-sample Sharpe across {len(R)} combos:  mean {R.sharpe.mean():.2f}  median {R.sharpe.median():.2f}  "
      f"max {R.sharpe.max():.2f}  min {R.sharpe.min():.2f}")
print(f"Combos with Sharpe > 1.0: {(R.sharpe>1).sum()} of {len(R)} ({(R.sharpe>1).mean()*100:.0f}%)")
best=R.loc[R.sharpe.idxmax()]
print(f"\nBEST combo: fast={int(best.fast)}, slow={int(best.slow)}  ->  Sharpe {best.sharpe:.2f}, total return {best.total*100:,.0f}%")
print("A builder stops here and calls it a bot. Let's check the neighbours:")

# neighbourhood stability - a real edge should be robust to small param changes
near=R[(R.fast.between(best.fast-4,best.fast+4))&(R.slow.between(best.slow-10,best.slow+10))]
print(f"  Same rule, nearby parameters ({len(near)} combos): mean Sharpe {near.sharpe.mean():.2f}, "
      f"min {near.sharpe.min():.2f}, max {near.sharpe.max():.2f}")
print(f"  --> spread of {near.sharpe.max()-near.sharpe.min():.2f} Sharpe points across essentially the same rule.")
print("     A robust edge looks like a plateau. This looks like noise with one lucky peak.")

# =====================================================================
print("\n"+"="*100)
print("EXP 2: THE CONTROL TEST. Same optimisation, but on RANDOM WALKS with zero real edge.")
print("="*100)
def random_walk(n, mu=0.0005, sig=0.035, start=100.0):
    r=np.random.normal(mu,sig,n); return pd.Series(start*np.exp(np.cumsum(r)),index=px.index[:n])

N_TRIALS=30
best_sharpes=[]; best_oos=[]
for t in range(N_TRIALS):
    synth=random_walk(len(px), mu=np.log(px.iloc[-1]/px.iloc[0])/len(px), sig=np.log(px).diff().std())
    ss=[sharpe(net_returns(ma_pos(synth,f,s),synth)) for f,s in combos]
    i=int(np.nanargmax(ss))
    best_sharpes.append(ss[i])
print(f"On {N_TRIALS} synthetic random-walk price series (no real edge exists by construction),")
print(f"optimising the SAME {len(combos)} parameters produced a 'best in-sample Sharpe' of:")
print(f"  mean {np.mean(best_sharpes):.2f}   median {np.median(best_sharpes):.2f}   max {max(best_sharpes):.2f}")
print(f"  Share of random series where the best combo hit Sharpe > 1.0: {np.mean(np.array(best_sharpes)>1)*100:.0f}%")
print(f"  Share where the best combo hit Sharpe > 2.0: {np.mean(np.array(best_sharpes)>2)*100:.0f}%")
real_best=best.sharpe
print(f"\n  Your 'best' strategy on REAL BTC scored Sharpe {real_best:.2f}.")
print(f"  Random walks with provably zero edge scored up to {max(best_sharpes):.2f}.")
print("  --> If pure noise can produce this, then a good backtest is NOT evidence of an edge.")

# =====================================================================
print("\n"+"="*100)
print("EXP 3: IN-SAMPLE vs OUT-OF-SAMPLE. The only test that matters.")
print("="*100)
split=int(len(px)*0.6)
IS, OOS = px.iloc[:split], px.iloc[split:]
print(f"In-sample:  {IS.index[0].date()} -> {IS.index[-1].date()}  ({len(IS)} bars)")
print(f"Out-of-sample: {OOS.index[0].date()} -> {OOS.index[-1].date()}  ({len(OOS)} bars, never touched during optimisation)")

is_sh=[]; oos_sh=[]
for f,s in combos:
    is_sh.append(sharpe(net_returns(ma_pos(IS,f,s),IS)))
    oos_sh.append(sharpe(net_returns(ma_pos(OOS,f,s),OOS)))
Q=pd.DataFrame({"fast":[c[0] for c in combos],"slow":[c[1] for c in combos],"sharpe_is":is_sh,"sharpe_oos":oos_sh})
ic=Q.sharpe_is.corr(Q.sharpe_oos)
print(f"\nCorrelation between in-sample and out-of-sample Sharpe across all {len(Q)} combos: {ic:+.3f}")
top=Q.nlargest(20,"sharpe_is")
print(f"Top-20 in-sample combos -> out-of-sample Sharpe: mean {top.sharpe_oos.mean():.2f}, median {top.sharpe_oos.median():.2f}, "
      f"min {top.sharpe_oos.min():.2f}, max {top.sharpe_oos.max():.2f}")
print(f"  Of those 20 'best' strategies, {(top.sharpe_oos<0).sum()} had NEGATIVE out-of-sample Sharpe.")
allmean=Q.sharpe_oos.mean()
print(f"\nOut-of-sample Sharpe, ALL combos: mean {allmean:.2f}   |   Top-20 in-sample picks: mean {top.sharpe_oos.mean():.2f}")
if top.sharpe_oos.mean() < allmean:
    print("  --> The strategies selected as 'best' performed WORSE out-of-sample than a random pick.")
    print("      This is selection bias, and it is the single most common way backtests lie.")

# PBO approximation
med_oos=Q.sharpe_oos.median()
pbo=(top.sharpe_oos<med_oos).mean()
print(f"\nPROBABILITY OF BACKTEST OVERFITTING (PBO) = {pbo*100:.0f}%")
print("  (fraction of in-sample 'winners' that land below the out-of-sample median.")

# =====================================================================
print("\n"+"="*100)
print("EXP 4: MULTIPLE TESTING. 'My bot is significant at p<0.05.' Try enough and everything is.")
print("="*100)
n_sig=0; Nrand=2000
for i in range(Nrand):
    rng=np.random.default_rng(i)
    sig=rng.normal(0,1,300)             # PURE NOISE, zero true edge
    t,p=st.ttest_1samp(sig,0)
    if p<0.05: n_sig+=1
print(f"Ran {Nrand} strategies on pure random noise with zero true edge.")
print(f"  'Statistically significant' at p<0.05: {n_sig} ({n_sig/Nrand*100:.1f}%)")
print(f"  Significant at p<0.01: expected ~{Nrand*0.01:.0f}  -> the null is rejected by chance at exactly the rate advertised.")
print("  --> A single p-value from one backtest is meaningless without knowing how many you ran.")

# =====================================================================
print("\n"+"="*100)
print("EXP 5: DEFLATED SHARPE RATIO (Bailey & Lopez de Prado) — penalising the number of tries")
print("="*100)
GAMMA=0.5772156649
def dsr(sr, T, skew, kurt, n_trials, var_sr):
    """sr: observed annualised Sharpe of the selected strategy (convert to per-period inside)"""
    sr=sr/np.sqrt(365)                     # to per-period
    z1=st.norm.ppf(1-1/n_trials); z2=st.norm.ppf(1-1/(n_trials*np.e))
    sr0=np.sqrt(var_sr/365)*((1-GAMMA)*z1+GAMMA*z2)
    num=(sr-sr0)*np.sqrt(T-1)
    den=np.sqrt(1-skew*sr+((kurt-1)/4)*sr**2)
    return st.norm.cdf(num/den), sr0*np.sqrt(365)

nr_best=net_returns(ma_pos(px,int(best.fast),int(best.slow)),px)
sk=st.skew(nr_best); ku=st.kurtosis(nr_best,fisher=False)
var_sr=Q.sharpe_is.var(ddof=1)
T=len(px)
dsr_val,sr0=dsr(best.sharpe,T,sk,ku,len(combos),var_sr)
print(f"Selected strategy: fast={int(best.fast)} slow={int(best.slow)}, observed (raw) Sharpe {best.sharpe:.2f}")
print(f"Number of trials: {len(combos)}   Variance of trial Sharpes: {var_sr:.3f}")
print(f"Expected MAX Sharpe from {len(combos)} random trials alone: {sr0:.2f}   <-- the 'haircut' threshold")
print(f"Skew {sk:.2f}, kurtosis {ku:.2f}, T={T}")
print(f"\nDEFLATED SHARPE RATIO: {dsr_val:.3f}")
if dsr_val<0.95:
    print(f"  --> {dsr_val*100:.0f}% confidence the edge is real. Below the 95% bar.")
    print(f"      The Sharpe of {best.sharpe:.2f} is NOT distinguishable from what {len(combos)} random tries would produce.")
else:
    print("  --> Above the 95% bar after multiple-testing adjustment.")

print("\n"+"="*100)
print("EXP 6: HOW LONG A TRACK RECORD DO YOU ACTUALLY NEED?")
print("="*100)
print(f"{'True Sharpe (annual)':>20}{'Trades/years needed for 95% confidence':>45}")
for s in [0.5,1.0,1.5,2.0]:
    # t = SR * sqrt(T); need t>1.96
    T_need=(1.96/s)**2
    print(f"{s:>20.1f}{T_need:>45.1f} years")
print("\n--> A genuinely good bot (Sharpe 1.0) needs ~4 YEARS of live results before you can")
print("    statistically distinguish it from luck. Almost nobody waits. That is why bots get")
print("    deployed on 3 months of paper trading and then fail.")
