import pandas as pd, numpy as np, matplotlib, os
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
BG="#0f1420"; FG="#e8edf7"; MUT="#8b97ad"; GRID="#232c40"
RED="#ff4d5e"; ORANGE="#ff9f43"; GREEN="#25c685"; BLUE="#4d9fff"; PUR="#b07cff"; YEL="#ffd93d"
plt.rcParams.update({"figure.facecolor":BG,"axes.facecolor":BG,"savefig.facecolor":BG,"text.color":FG,
 "axes.labelcolor":FG,"xtick.color":MUT,"ytick.color":MUT,"axes.edgecolor":GRID,"grid.color":GRID,
 "font.family":"DejaVu Sans","font.size":11,"axes.titlesize":14,"axes.titleweight":"bold",
 "legend.framealpha":0.0,"legend.labelcolor":FG,"svg.fonttype":"none","path.simplify":True,
 "path.simplify_threshold":0.3})

btc=pd.read_csv("data/btc_daily_drawdown_2011_2026.csv",parse_dates=["date"]).sort_values("date").reset_index(drop=True)
btc["ma200"]=btc.close.rolling(200).mean(); btc["ma1400"]=btc.close.rolling(1400).mean()
d=btc.dropna(subset=["ma1400"]).reset_index(drop=True)

# ============ CHART A : walk-forward, does any rule beat doing nothing? ============
def curve(pos): return np.cumprod(1+pos*d.close.pct_change().fillna(0).values)
bh=(d.close/d.close.iloc[0]).values
pos_w=(d.close>d.ma1400).shift(1).fillna(False).astype(float).values.astype(bool)
pos_2=(d.close>d.ma200).shift(1).fillna(False).astype(float).values.astype(bool)
dd=(d.close/d.close.cummax()-1); pos_d=(dd<-0.40).shift(1).fillna(False).astype(float).values.astype(bool)
pa=(d.close/d.ma200-1)*100; pos_o=(pa<30).shift(1).fillna(True).astype(float).values.astype(bool)

fig,ax=plt.subplots(figsize=(13,6))
ax.semilogy(d.date,bh,color=FG,lw=2.4,label="Buy & hold (do nothing)   +34,508%")
ax.semilogy(d.date,curve(pos_2),color=GREEN,lw=1.9,label="200-day MA filter   +28,284%  (better risk-adj.)")
ax.semilogy(d.date,curve(pos_w),color=ORANGE,lw=1.9,label="200-week MA filter   +8,954%  (worst of all)")
ax.semilogy(d.date,curve(pos_d),color=RED,lw=1.5,label="Buy only >40% below ATH   +439%")
ax.semilogy(d.date,curve(pos_o),color=PUR,lw=1.5,label="De-risk when >30% overbought   +1,108%")
ax.set_ylabel("$1 invested, log scale"); ax.yaxis.set_major_formatter(FuncFormatter(lambda v,p:f"{v:,.0f}x"))
ax.set_title("Testing 11 years of 'crash-timing' rules against simply doing nothing  (Jun 2015 \u2013 Sep 2026)",pad=14)
ax.grid(alpha=0.3,lw=0.6,which="both"); ax.legend(loc="upper left",fontsize=10)
ax.text(0.99,0.04,"No rule beat buy-and-hold on return. The single most-cited crypto rule (200-week MA) matched buy-and-hold's\n"
        "drawdown of -83% while giving up two thirds of the return. Timing crypto crashes has been a value-destroying activity.",
        transform=ax.transAxes,ha="right",color=MUT,fontsize=8.4)
fig.savefig("charts/qa_chartA_no_rule_beats_hold.png",bbox_inches="tight"); plt.close(fig)

# ============ CHART B : forecast fan from a state like today, n=27 episodes ============
idx=[btc.index[i] for i in range(len(btc)) if -38<btc.drawdown_pct.iloc[i]<-24]
groups=[]; cur=[idx[0]]
for i in idx[1:]:
    if i-cur[-1]<=25: cur.append(i)
    else: groups.append(cur); cur=[i]
groups.append(cur)
paths=[]; 
for g in groups:
    i0=g[0]; seg=btc.iloc[i0:i0+366]
    if len(seg)<150: continue
    p=(seg.close/btc.close.iloc[i0]).values
    if len(p)<366: p=np.concatenate([p,np.full(366-len(p),p[-1])])
    paths.append(p)
P=np.array(paths)
fig,ax=plt.subplots(figsize=(13,6.2))
x=np.arange(366)
for p in P: ax.plot(x,p*100,color=MUT,lw=0.9,alpha=0.42)
ax.plot(x,np.median(P,axis=0)*100,color=FG,lw=3,label="Median path")
ax.fill_between(x,np.percentile(P,25,axis=0)*100,np.percentile(P,75,axis=0)*100,color=BLUE,alpha=0.16,label="25th\u201375th percentile")
ax.fill_between(x,np.percentile(P,10,axis=0)*100,np.percentile(P,90,axis=0)*100,color=BLUE,alpha=0.09,label="10th\u201390th percentile")
ax.axhline(100,color=YEL,ls="--",lw=1.1,label="Today's price")
ax.set_yscale("log"); ax.set_yticks([25,50,100,200,400,800,1600])
ax.yaxis.set_major_formatter(FuncFormatter(lambda v,p:f"{v:,.0f}%"))
ax.set_xlabel("Trading days after a state matching today (-24% to -38% below the all-time high)")
ax.set_ylabel("Price relative to that day (100 = entry)")
ax.set_title(f"From a state like today: 27 historical outcomes over the following 12 months",pad=14)
ax.grid(alpha=0.3,lw=0.6,which="both"); ax.legend(loc="upper left",fontsize=10)
neg=(P[:,-1]<1).mean()*100
ax.text(0.99,0.045,f"Outcome at 12 months: {neg:.0f}% of cases below entry, {100-neg:.0f}% above.\n"
        "Median +101%, worst -73%, best +1,766%.  The middle is empty \u2014 it is a coin flip with fat tails,\n"
        "not a drift you can forecast. n = 27 independent episodes, not 27 clean experiments.",
        transform=ax.transAxes,ha="right",color=MUT,fontsize=8.6)
fig.savefig("charts/qa_chartB_forecast_cone.png",bbox_inches="tight"); plt.close(fig)

# ============ CHART C : the n=5 problem ============
cyc=np.array([93.6,84.7,83.2,75.7,53.1]); xx=np.arange(1,6)
n=len(cyc); xb=xx.mean()
b=np.sum((xx-xb)*(cyc-cyc.mean()))/np.sum((xx-xb)**2); a=cyc.mean()-b*xb
resid=cyc-(a+b*xx); s=np.sqrt(np.sum(resid**2)/(n-2))
from scipy import stats as st
tc=st.t.ppf(0.975,n-2)
kx=np.array([1,2,3,4,5,6,7]); py=a+b*kx
se=s*np.sqrt(1+1/n+(kx-xb)**2/np.sum((xx-xb)**2))
lo,hi=py-tc*se,py+tc*se
fig,ax=plt.subplots(figsize=(12.5,6))
ax.fill_between(kx,np.clip(lo,0,100),np.clip(hi,0,100),color=ORANGE,alpha=0.16,label="95% prediction interval")
ax.plot(kx[:5],cyc,"o",color=BLUE,ms=9,label="Actual bear-market depths (n = 5)",zorder=5)
ax.plot(kx,py,color=ORANGE,lw=2.2,ls="--",label=f"Trend: \u22129.0 pts per cycle (R\u00b2=0.86)")
ax.plot(kx[5:],py[5:],"o",color=RED,ms=10,zorder=5,label="Predicted next cycles")
ax.annotate(f"trend says {py[5]:.0f}%\nbut the honest\nrange is {lo[5]:.0f}\u2013{hi[5]:.0f}%",
            xy=(6,py[5]),xytext=(5.35,22),color=RED,fontsize=10.5,fontweight="bold",
            arrowprops=dict(arrowstyle="->",color=RED,lw=1.4))
ax.axhline(53.1,color=GREEN,ls=":",lw=1.2); ax.text(1.05,55,"current crash: -53.1%",color=GREEN,fontsize=9)
ax.set_xticks(kx); ax.set_xticklabels([f"Cycle {i}" for i in kx])
ax.set_ylim(0,100); ax.set_ylabel("Peak-to-trough decline")
ax.yaxis.set_major_formatter(FuncFormatter(lambda v,p:f"{v:.0f}%"))
ax.set_title("\u2018Crashes keep getting shallower\u2019 \u2014 true, and almost useless for forecasting",pad=14)
ax.grid(alpha=0.3,lw=0.6); ax.legend(loc="lower left",fontsize=9.5)
ax.text(0.99,0.05,"Five observations cannot pin down the next one. The interval spans 61 percentage points \u2014\n"
        "from a mild -21% correction to a -81% wipeout. Both remain consistent with the data.",
        transform=ax.transAxes,ha="right",color=MUT,fontsize=8.6)
fig.savefig("charts/qa_chartC_n_equals_5.png",bbox_inches="tight"); plt.close(fig)
for f in ["chartA_no_rule_beats_hold","chartB_forecast_cone","chartC_n_equals_5"]:
    print(f, "%.0f KB"%(os.path.getsize(f"charts/{f}.png")/1024))
