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
    hi=s.rolling(n).max(); le=s.rolling(e).min(); out=np.zeros(len(s)); c=0.0
    for i in range(len(s)):
        if np.isnan(hi.iloc[i]) or np.isnan(le.iloc[i]): out[i]=0; continue
        if c==0 and s.iloc[i]>=hi.iloc[i]: c=1.0
        elif c==1.0 and s.iloc[i]<=le.iloc[i]: c=0.0
        out[i]=c
    return pd.Series(out,index=s.index)
def s_rsi(s,n=2,lo=10,hi=90):
    r=rsi(s,n); out=np.zeros(len(s)); c=0.0
    for i in range(len(s)):
        if np.isnan(r.iloc[i]): out[i]=0; continue
        if c==0 and r.iloc[i]<lo: c=1.0
        elif c==1.0 and r.iloc[i]>hi: c=0.0
        out[i]=c
    return pd.Series(out,index=s.index)
def s_bb(s,n=20,k=2.0):
    m=sma(s,n); lo=m-k*s.rolling(n).std(); out=np.zeros(len(s)); c=0.0
    for i in range(len(s)):
        if np.isnan(m.iloc[i]): out[i]=0; continue
        if c==0 and s.iloc[i]<lo.iloc[i]: c=1.0
        elif c==1.0 and s.iloc[i]>m.iloc[i]: c=0.0
        out[i]=c
    return pd.Series(out,index=s.index)
def s_vt(s,lb=90,tv=0.40):
    sig=(s.pct_change(lb)>0).astype(float); rv=s.pct_change().rolling(30).std()*np.sqrt(365)
    return (sig*(tv/rv).clip(0,1)).fillna(0.0).where(s.rolling(lb).count()>=lb,0.0)

# ============ CHART 1 rebuilt ============
fig,axes=plt.subplots(1,2,figsize=(14.5,5.8),gridspec_kw=dict(wspace=0.26,width_ratios=[1.05,1]))
a=axes[0]
T=300
def path(p,w,l,seed):
    rng=np.random.default_rng(seed); o=rng.random(T)<p
    return np.cumprod(1+np.where(o,w,l))
for seed in range(40):
    a.plot(np.arange(1,T+1),path(0.75,0.015,-0.060,seed)*100,color=RED,lw=0.6,alpha=0.26)
    a.plot(np.arange(1,T+1),path(0.40,0.060,-0.025,seed)*100,color=GREEN,lw=0.6,alpha=0.26)
a.plot(np.arange(1,T+1),np.median([path(0.75,0.015,-0.060,s) for s in range(600)],axis=0)*100,
       color=RED,lw=3.2,label="75% win rate   (+1.5% wins, \u22126% losses)")
a.plot(np.arange(1,T+1),np.median([path(0.40,0.060,-0.025,s) for s in range(600)],axis=0)*100,
       color=GREEN,lw=3.2,label="40% win rate   (+6% wins, \u22122.5% losses)")
a.axhline(100,color=YEL,ls="--",lw=1.2)
a.set_yscale("log"); a.set_ylim(0.8,3000)
a.set_yticks([1,10,100,1000]); a.yaxis.set_major_formatter(FuncFormatter(lambda v,p:f"{v:,.0f}%"))
a.set_xlabel("Trade number"); a.set_ylabel("Account value (100 = start)")
a.set_title("Winning more often can still mean losing money",fontsize=13.5)
a.legend(loc="upper left",fontsize=9.2); a.grid(alpha=0.3,lw=0.6,which="both")
a.text(0.5,-0.215,"Thin lines = 40 individual accounts, thick = median.\nThe 75%-win-rate bot ends down in 99% of simulations; the 40% one ends up in 100%.",
       transform=a.transAxes,ha="center",color=MUT,fontsize=8.4)

b=axes[1]
strats=[("Buy & hold\n(1 trade, 100% win)",s_bh),("MA 20/100",s_ma),("TSMOM 90d",s_ts),
        ("Donchian 60/30",s_don),("RSI(2)",s_rsi),("Bollinger 20/2",s_bb),("Vol-target TSMOM",s_vt)]
wr=[];cg=[]
for nm,fn in strats:
    r=Backtest(px,0.0008,0.0002,label=nm).run(fn(px))
    wr.append(r['win_rate']*100 if not np.isnan(r['win_rate']) else np.nan); cg.append(r['cagr']*100)
wr=np.array(wr); cg=np.array(cg)
cols=[ORANGE,BLUE,RED,RED,PUR,PUR,GREEN]
b.scatter(wr,cg,s=135,c=cols,zorder=5,ec=BG,lw=1.5)
offs={"MA 20/100":(0,13),"TSMOM 90d":(0,13),"Donchian 60/30":(0,13),"RSI(2)":(-6,13),
      "Bollinger 20/2":(-6,-19),"Vol-target TSMOM":(6,13)}
for i,(x,y) in enumerate(zip(wr,cg)):
    nm=strats[i][0]
    dx,dy=offs.get(nm,(0,13))
    b.annotate(nm,(x,y),xytext=(dx,dy),textcoords="offset points",ha="center",fontsize=8.2,color=FG)
b.axhline(0,color=MUT,ls="--",lw=1)
b.set_xlabel("Win rate of the strategy (%)"); b.set_ylabel("CAGR achieved (%)")
b.set_title("Real BTC strategies: win rate explains nothing",fontsize=13.5)
b.grid(alpha=0.3,lw=0.6); b.set_ylim(-18,108); b.set_xlim(33,110)
b.set_xticks([40,50,60,70,80,90,100])
b.text(0.5,-0.215,"The two highest win rates (RSI and Bollinger, ~65%) are the two worst performers.\nThe lowest (38.7%, TSMOM) is one of the best. Buy & hold wins 100% of trades and is still beaten by three.",
       transform=b.transAxes,ha="center",color=MUT,fontsize=8.4)
fig.savefig("charts/bot1_winrate_vs_profit.svg",bbox_inches="tight"); plt.close(fig)

# ============ CHART 3 rebuilt ============
fig,ax=plt.subplots(figsize=(13,6.2))
p=0.55
fs=np.linspace(0.001,0.55,400)
g=(p*np.log(1+fs)+(1-p)*np.log(1-fs))*500
kelly=2*p-1
ax.plot(fs*100,g,color=BLUE,lw=2.8,zorder=4)
ax.axvline(kelly*100,color=GREEN,lw=2,ls="--",zorder=3)
ax.axvline(2*kelly*100,color=RED,lw=2,ls="--",zorder=3)
ax.axhline(0,color=MUT,lw=1.2,zorder=2)
ax.fill_between(fs*100,0,g,where=(fs<=2*kelly),color=GREEN,alpha=0.14,zorder=1)
ax.fill_between(fs*100,g,0,where=(fs>2*kelly),color=RED,alpha=0.18,zorder=1)
ax.set_ylim(-16,5.5); ax.set_xlim(0,55)
yk=g[np.argmin(abs(fs-kelly))]
ax.scatter([kelly*100],[yk],s=160,color=GREEN,zorder=6,ec=BG,lw=1.6)
ax.annotate(f"Kelly optimum: risk {kelly*100:.0f}%\nexpected log-growth +{yk:.1f}\n(\u2248 12x median over 500 trades)",
            xy=(kelly*100,yk),xytext=(15.5,3.0),fontsize=9.4,color=GREEN,fontweight="bold",
            arrowprops=dict(arrowstyle="->",color=GREEN,lw=1.4))
ax.annotate("2\u00d7 Kelly: growth stops here,\neven though the edge is still real",
            xy=(2*kelly*100,0),xytext=(24,-3.2),fontsize=9.4,color=RED,fontweight="bold",
            arrowprops=dict(arrowstyle="->",color=RED,lw=1.4))
ax.annotate("5\u00d7 Kelly: wiped out\nin 100% of simulations",xy=(50,g[np.argmin(abs(fs-0.50))]),
            xytext=(37,-9.5),fontsize=9.4,color=RED,fontweight="bold",
            arrowprops=dict(arrowstyle="->",color=RED,lw=1.4))
ax.set_xlabel("Fraction of capital risked per trade (%)")
ax.set_ylabel("Expected log-growth over 500 trades")
ax.set_title("Same edge, same signals \u2014 only the bet size changes",fontsize=13.5,pad=16)
ax.grid(alpha=0.3,lw=0.6)
ax.text(0.985,0.035,"A genuine 55% edge, bet at 1\u00d7 Kelly, multiplies the account ~12x over 500 trades. The identical edge bet at 5\u00d7 Kelly\n"
        "is destroyed in every simulation. Nothing about the signals changed. Position sizing decides survival, not signal quality.",
        transform=ax.transAxes,ha="right",color=MUT,fontsize=8.5)
fig.savefig("charts/bot3_position_sizing.svg",bbox_inches="tight"); plt.close(fig)
print("charts 1 and 3 rebuilt")
