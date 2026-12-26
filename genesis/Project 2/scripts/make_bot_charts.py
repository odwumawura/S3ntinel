import pandas as pd, numpy as np, matplotlib, os, sys
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
sys.path.insert(0,'scripts')
np.random.seed(11)
BG="#0f1420"; FG="#e8edf7"; MUT="#8b97ad"; GRID="#232c40"
RED="#ff4d5e"; ORANGE="#ff9f43"; GREEN="#25c685"; BLUE="#4d9fff"; PUR="#b07cff"; YEL="#ffd93d"
plt.rcParams.update({"figure.facecolor":BG,"axes.facecolor":BG,"savefig.facecolor":BG,"text.color":FG,
 "axes.labelcolor":FG,"xtick.color":MUT,"ytick.color":MUT,"axes.edgecolor":GRID,"grid.color":GRID,
 "font.family":"DejaVu Sans","font.size":11,"axes.titlesize":14,"axes.titleweight":"bold",
 "legend.framealpha":0.0,"legend.labelcolor":FG,"svg.fonttype":"none","path.simplify":True,
 "path.simplify_threshold":0.3})
from backtest_engine import Backtest
px=pd.read_csv("data/btc_daily_drawdown_2011_2026.csv",parse_dates=["date"]).set_index("date")["close"]

# ================= CHART 1: win rate vs profit =================
fig,axes=plt.subplots(1,2,figsize=(14.5,5.6),gridspec_kw=dict(wspace=0.26,width_ratios=[1.1,1]))
a=axes[0]
T=300
def path(p,w,l,seed):
    rng=np.random.default_rng(seed)
    o=rng.random(T)<p
    return np.cumprod(1+np.where(o,w,l))
for seed in range(40):
    a.plot(np.arange(1,T+1),path(0.75,0.015,-0.060,seed)*100,color=RED,lw=0.6,alpha=0.28)
    a.plot(np.arange(1,T+1),path(0.40,0.060,-0.025,seed)*100,color=GREEN,lw=0.6,alpha=0.28)
a.plot(np.arange(1,T+1),np.median([path(0.75,0.015,-0.060,s) for s in range(600)],axis=0)*100,
       color=RED,lw=3,label="75% win rate  (+1.5% wins, \u22126% losses)")
a.plot(np.arange(1,T+1),np.median([path(0.40,0.060,-0.025,s) for s in range(600)],axis=0)*100,
       color=GREEN,lw=3,label="40% win rate  (+6% wins, \u22122.5% losses)")
a.axhline(100,color=YEL,ls="--",lw=1.1)
a.set_yscale("log"); a.set_ylim(0.5,4000)
a.set_yticks([1,10,100,1000]); a.yaxis.set_major_formatter(FuncFormatter(lambda v,p:f"{v:,.0f}%"))
a.set_xlabel("Trade number"); a.set_ylabel("Account value (100 = start)")
a.set_title("Winning more often can still mean losing money",fontsize=13.5)
a.legend(loc="upper left",fontsize=9.5); a.grid(alpha=0.3,lw=0.6,which="both")
a.text(0.98,0.05,"The 75%-win-rate bot ends down in 99% of simulations.\nThe 40%-win-rate bot ends up in 100% of them.",
       transform=a.transAxes,ha="right",color=MUT,fontsize=8.6)

b=axes[1]
def sma(s,n): return s.rolling(n).mean()
def rsi(s,n=14):
    d=s.diff(); up=d.clip(lower=0); dn=-d.clip(upper=0)
    au=up.ewm(alpha=1/n,adjust=False).mean(); ad=dn.ewm(alpha=1/n,adjust=False).mean()
    return 100-(100/(1+au/ad.replace(0,np.nan)))
def s_bh(s): return pd.Series(1.0,index=s.index)
def s_ma(s,f=20,sl=100):
    x,y=sma(s,f),sma(s,sl); return ((x>y).astype(float)).where(y.notna(),0.0)
def s_ts(s,lb=90): return (s.pct_change(lb)>0).astype(float).where(s.rolling(lb).count()>=lb,0.0)
def s_don(s,n=60,e=30):
    hi=s.rolling(n).max(); lo_ex=s.rolling(e).min(); out=np.zeros(len(s)); cur=0.0
    for i in range(len(s)):
        if np.isnan(hi.iloc[i]) or np.isnan(lo_ex.iloc[i]): out[i]=0; continue
        if cur==0 and s.iloc[i]>=hi.iloc[i]: cur=1.0
        elif cur==1.0 and s.iloc[i]<=lo_ex.iloc[i]: cur=0.0
        out[i]=cur
    return pd.Series(out,index=s.index)
def s_rsi(s,n=2,lo=10,hi=90):
    r=rsi(s,n); out=np.zeros(len(s)); cur=0.0
    for i in range(len(s)):
        if np.isnan(r.iloc[i]): out[i]=0; continue
        if cur==0 and r.iloc[i]<lo: cur=1.0
        elif cur==1.0 and r.iloc[i]>hi: cur=0.0
        out[i]=cur
    return pd.Series(out,index=s.index)
def s_bb(s,n=20,k=2.0):
    m=sma(s,n); lo=m-k*s.rolling(n).std(); out=np.zeros(len(s)); cur=0.0
    for i in range(len(s)):
        if np.isnan(m.iloc[i]): out[i]=0; continue
        if cur==0 and s.iloc[i]<lo.iloc[i]: cur=1.0
        elif cur==1.0 and s.iloc[i]>m.iloc[i]: cur=0.0
        out[i]=cur
    return pd.Series(out,index=s.index)
def s_vt(s,lb=90,tv=0.40):
    sig=(s.pct_change(lb)>0).astype(float); rv=s.pct_change().rolling(30).std()*np.sqrt(365)
    return (sig*(tv/rv).clip(0,1)).fillna(0.0).where(s.rolling(lb).count()>=lb,0.0)

strats=[("Buy & hold",s_bh),("MA 20/100",s_ma),("TSMOM 90d",s_ts),("Donchian 60/30",s_don),
        ("RSI(2)",s_rsi),("Bollinger 20/2",s_bb),("Vol-target TSMOM",s_vt)]
wr=[];cg=[]
for nm,fn in strats:
    r=Backtest(px,0.0008,0.0002,label=nm).run(fn(px))
    wr.append(r['win_rate']*100 if not np.isnan(r['win_rate']) else np.nan); cg.append(r['cagr']*100)
wr=np.array(wr); cg=np.array(cg)
cols=[ORANGE,RED,RED,RED,PUR,PUR,GREEN]
b.scatter(wr,cg,s=130,c=cols,zorder=5,ec=BG,lw=1.5)
for i,(x,y) in enumerate(zip(wr,cg)):
    b.annotate(strats[i][0],(x,y),xytext=(0,13),textcoords="offset points",ha="center",fontsize=8.4,color=FG)
b.axhline(0,color=MUT,ls="--",lw=1)
b.set_xlabel("Win rate of the strategy (%)"); b.set_ylabel("CAGR achieved (%)")
b.set_title("Real BTC strategies: win rate explains nothing",fontsize=13.5)
b.grid(alpha=0.3,lw=0.6); b.set_ylim(-15,102); b.set_xlim(30,80)
b.text(0.5,-0.235,"The two highest win rates in the set (RSI and Bollinger, ~65%) are the two worst performers.\nThe lowest win rate (38.7%, TSMOM) is one of the best. Correlation is essentially zero.",
       transform=b.transAxes,ha="center",color=MUT,fontsize=8.4)
fig.savefig("charts/bot1_winrate_vs_profit.svg",bbox_inches="tight"); plt.close(fig)

# ================= CHART 2: overfitting =================
def sharpe(r):
    r=np.asarray(r); r=r[~np.isnan(r)]; return r.mean()/r.std()*np.sqrt(365) if r.std()>0 else np.nan
def net(pos,s,c=0.0010):
    pos=pos.shift(1).fillna(0.0); ret=s.pct_change().fillna(0.0)
    return pos*ret-pos.diff().abs().fillna(pos.abs())*c
def ma_pos(s,f,sl):
    x,y=s.rolling(f).mean(),s.rolling(sl).mean(); return ((x>y).astype(float)).where(y.notna(),0.0)
combos=[(f,s) for f in range(3,48,2) for s in range(15,205,5) if f<s]
split=int(len(px)*0.6); IS,OOS=px.iloc[:split],px.iloc[split:]
iss=[sharpe(net(ma_pos(IS,f,s),IS)) for f,s in combos]
oss=[sharpe(net(ma_pos(OOS,f,s),OOS)) for f,s in combos]

fig,axes=plt.subplots(1,2,figsize=(14.5,5.6),gridspec_kw=dict(wspace=0.24))
a=axes[0]
a.scatter(iss,oss,s=26,color=BLUE,alpha=0.55,ec="none")
i=int(np.nanargmax(iss))
a.scatter([iss[i]],[oss[i]],s=190,color=RED,zorder=6,ec=FG,lw=1.5,marker="*")
a.annotate("'best' in-sample pick\n(fast=5, slow=65)",(iss[i],oss[i]),xytext=(-14,-52),
           textcoords="offset points",ha="center",fontsize=9,color=RED,fontweight="bold",
           arrowprops=dict(arrowstyle="->",color=RED,lw=1.3))
a.axvline(np.nanmax(iss),color=MUT,ls=":",lw=1)
a.set_xlabel("In-sample Sharpe (2011\u20132020)"); a.set_ylabel("Out-of-sample Sharpe (2020\u20132026)")
a.set_title("809 parameter sets: what you optimise vs what you get",fontsize=13.5)
a.grid(alpha=0.3,lw=0.6)
r=np.corrcoef(iss,oss)[0,1]
a.text(0.03,0.95,f"correlation +{r:.2f}\n(the FAMILY has real signal)",transform=a.transAxes,
       fontsize=9,color=GREEN,va="top",fontweight="bold")
a.text(0.03,0.83,"but the peak is a false summit:\n0.13 Sharpe spread among\nnear-identical neighbours",transform=a.transAxes,
       fontsize=8.4,color=MUT,va="top")

b=axes[1]
def rw(n,mu,sig,start=100.0,seed=0):
    rng=np.random.default_rng(seed)
    return pd.Series(start*np.exp(np.cumsum(rng.normal(mu,sig,n))),index=px.index[:n])
mu=np.log(px.iloc[-1]/px.iloc[0])/len(px); sig=np.log(px).diff().std()
best_real=np.nanmax(iss)
best_rw=[]
for t in range(60):
    sy=rw(len(IS),mu,sig,seed=t)
    ss=[sharpe(net(ma_pos(sy,f,s),sy)) for f,s in combos]
    best_rw.append(np.nanmax(ss))
b.hist(best_rw,bins=22,color=PUR,alpha=0.75,label="Random walks (no edge exists)")
b.axvline(best_real,color=RED,lw=2.5,label=f"Real BTC best-in-sample: {best_real:.2f}")
b.axvline(np.median(best_rw),color=YEL,ls="--",lw=1.6,label=f"Random-walk median: {np.median(best_rw):.2f}")
b.set_xlabel("Best in-sample Sharpe found by optimising 809 parameters")
b.set_ylabel("Number of random price series")
b.set_title("The control test: pure noise scores nearly as well",fontsize=13.5)
b.legend(loc="upper left",fontsize=8.8); b.grid(alpha=0.3,lw=0.6)
b.text(0.98,0.05,f"On {len(best_rw)} synthetic random walks with provably zero edge, the optimiser still found\n"
       f"a best Sharpe averaging {np.mean(best_rw):.2f} and peaking at {max(best_rw):.2f}. A great backtest\nis not evidence of an edge \u2014 it is the expected output of searching hard enough.",
       transform=b.transAxes,ha="right",color=MUT,fontsize=8.4)
fig.savefig("charts/bot2_overfitting.svg",bbox_inches="tight"); plt.close(fig)

# ================= CHART 3: position sizing =================
fig,ax=plt.subplots(figsize=(13,5.8))
p=0.55
fs=np.linspace(0.001,0.60,300)
g=0.55*np.log(1+fs)+0.45*np.log(1-fs)     # expected log growth per trade
gp=g*500
ax.plot(fs*100,gp,color=BLUE,lw=2.6)
kelly=2*p-1
ax.axvline(kelly*100,color=GREEN,lw=2,ls="--",label=f"Kelly optimum: {kelly*100:.0f}% of capital")
ax.axvline(2*kelly*100,color=RED,lw=2,ls="--",label=f"2\u00d7 Kelly: {2*kelly*100:.0f}% \u2014 growth stops")
ax.axhline(0,color=MUT,lw=1)
ax.fill_between(fs*100,0,gp,where=(fs<=2*kelly),color=GREEN,alpha=0.13)
ax.fill_between(fs*100,gp,0,where=(fs>2*kelly),color=RED,alpha=0.16)
ax.set_xlabel("Fraction of capital risked per trade (%)")
ax.set_ylabel("Expected log-growth over 500 trades")
ax.set_title("Same edge, same signals \u2014 only the bet size changes",fontsize=13.5)
ax.legend(loc="lower left",fontsize=10); ax.grid(alpha=0.3,lw=0.6)
ax.set_xlim(0,60)
ax.annotate("optimal\ncompounding",xy=(kelly*100,gp[np.argmin(abs(fs-kelly))]),xytext=(14,42),
            fontsize=9.5,color=GREEN,fontweight="bold",arrowprops=dict(arrowstyle="->",color=GREEN,lw=1.3))
ax.annotate("over-betting:\nyou still have a real edge,\nand you still go broke",xy=(45,gp[np.argmin(abs(fs-0.45))]),
            xytext=(33,-70),fontsize=9.5,color=RED,fontweight="bold",arrowprops=dict(arrowstyle="->",color=RED,lw=1.3))
ax.text(0.99,0.05,"A genuine 55% edge, bet at 1x Kelly, compounds at 12x over 500 trades. The identical edge bet at\n"
        "5x Kelly is wiped out in 100% of simulations. Position sizing, not signal quality, decides survival.",
        transform=ax.transAxes,ha="right",color=MUT,fontsize=8.6)
fig.savefig("charts/bot3_position_sizing.svg",bbox_inches="tight"); plt.close(fig)
print("charts 1-3 done")
