import pandas as pd, numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
BG="#0f1420"; FG="#e8edf7"; MUT="#8b97ad"; GRID="#232c40"
RED="#ff4d5e"; ORANGE="#ff9f43"; GREEN="#25c685"; BLUE="#4d9fff"; PUR="#b07cff"; YEL="#ffd93d"
plt.rcParams.update({"figure.facecolor":BG,"axes.facecolor":BG,"savefig.facecolor":BG,"text.color":FG,
 "axes.labelcolor":FG,"xtick.color":MUT,"ytick.color":MUT,"axes.edgecolor":GRID,"grid.color":GRID,
 "font.family":"DejaVu Sans","font.size":11,"axes.titlesize":14,"axes.titleweight":"bold",
 "legend.framealpha":0.0,"legend.labelcolor":FG,"svg.fonttype":"none","path.simplify":True,"path.simplify_threshold":0.3})

# ---------- CHART 3 rebuilt ----------
labs=["2011\nMt.Gox","Apr 2013\nMt.Gox","2013-15\nChina","2017-18\nICO","Mar 2020\nCOVID","2021\nTesla/CN","2021-22\nFTX","2025-26\nTariffs"]
depth=[93.6,70.3,84.7,83.2,53.3,52.7,75.7,53.1]
recov=[20,7,39,36,5.5,6,28,None]
fig,axes=plt.subplots(1,2,figsize=(14.5,5.4),gridspec_kw=dict(wspace=0.22))
a=axes[0]
cols=[RED if x>=75 else ORANGE if x>=60 else YEL for x in depth]
a.bar(range(len(labs)),depth,color=cols,alpha=0.92)
a.set_xticks(range(len(labs))); a.set_xticklabels(labs,fontsize=8.4)
a.set_ylim(0,108); a.set_ylabel("Peak-to-trough decline")
a.yaxis.set_major_formatter(FuncFormatter(lambda v,p:f"{v:.0f}%"))
a.set_title("Depth of each crash")
for i,v in enumerate(depth): a.text(i,v+2.2,f"{v:.1f}%",ha="center",fontsize=8.6,color=FG,fontweight="bold")
a.axhline(53.1,color=GREEN,ls="--",lw=1.3,label="2025-26 crash depth so far (-53.1%)")
a.legend(loc="upper right",fontsize=8.2,bbox_to_anchor=(1.02,1.0))
a.grid(axis="y",alpha=0.3,lw=0.6); a.set_axisbelow(True)
b=axes[1]
rv=[x if x else 0 for x in recov]
b.bar(range(len(labs)),rv,color=[GREEN if x and x<12 else BLUE for x in rv],alpha=0.92)
b.set_xticks(range(len(labs))); b.set_xticklabels(labs,fontsize=8.4)
b.set_ylabel("Months to reclaim the old peak"); b.set_title("How long recovery took")
for i,v in enumerate(recov):
    b.text(i,(v or 0)+0.9, f"{v:.0f} mo" if v else "ongoing",ha="center",fontsize=8.6,color=FG,fontweight="bold")
b.set_ylim(0,46); b.grid(axis="y",alpha=0.3,lw=0.6); b.set_axisbelow(True)
fig.suptitle("The trend: each crash is shallower than the last \u2014 but recovery back to the old high still takes years",
             fontsize=14.5,fontweight="bold",y=1.03)
fig.text(0.5,-0.035,"2011 figure is intraday peak-to-trough (pre-daily-data era); all others are daily closes. 'Ongoing' = has not yet reclaimed the Oct 2025 peak.",
         ha="center",color=MUT,fontsize=8)
fig.savefig("charts/chart3_depth_recovery.svg",bbox_inches="tight"); plt.close(fig)

# ---------- CHART 2 with footnote ----------
btc=pd.read_csv("data/btc_daily_drawdown_2011_2026.csv",parse_dates=["date"])
btc_d=btc.copy()
btc=btc.set_index("date").resample("W").agg({"close":"last","ath":"max","drawdown_pct":"min"}).dropna().reset_index()
CRASHES=[("2011 Mt. Gox hack","2011-06-08","2011-11-18"),("Apr 2013","2013-04-09","2013-04-16"),
 ("2013-15 China","2013-11-30","2015-01-14"),("2017-18 ICO","2017-12-17","2018-12-15"),
 ("Mar 2020","2020-02-14","2020-03-12"),("2021 Tesla","2021-04-14","2021-07-20"),
 ("2021-22 FTX","2021-11-10","2022-11-21"),("2025-26","2025-10-06","2026-06-30")]
fig,ax=plt.subplots(figsize=(13,5.4))
ax.fill_between(btc.date,btc.drawdown_pct,0,color=RED,alpha=0.35,lw=0)
ax.plot(btc.date,btc.drawdown_pct,color=RED,lw=1.1)
for nm,p,t in CRASHES:
    t2=pd.to_datetime(t)
    if t2<btc.date.iloc[0]: continue
    row=btc[btc.date<=t2]
    if len(row)==0: continue
    y=row.drawdown_pct.iloc[-1]
    ax.scatter([t2],[y],color=YEL,s=32,zorder=5,ec=BG,lw=1)
    ax.annotate(f"{y:.0f}%",(t2,y-4),color=YEL,fontsize=9,ha="center",va="top",fontweight="bold")
for th,lab,c in [(-20,"-20%",MUT),(-50,"-50%",ORANGE),(-80,"-80%",RED)]:
    ax.axhline(th,color=c,ls="--",lw=0.8,alpha=0.6)
    ax.text(pd.Timestamp("2011-10-01"),th+2.6,lab,color=c,fontsize=8.5,ha="left",
            bbox=dict(boxstyle="round,pad=0.18",fc=BG,ec="none",alpha=0.75))
ax.set_ylim(-100,6)
ax.set_title("How far Bitcoin sits below its all-time high \u2014 the 'underwater' curve, 2011-2026",pad=14)
ax.yaxis.set_major_formatter(FuncFormatter(lambda v,p:f"{v:.0f}%"))
ax.grid(alpha=0.3,lw=0.6); ax.set_ylabel("Drawdown from all-time high")
ax.text(0.995,0.055,"Bitcoin has spent 43% of its life more than 50% below its ATH, and 74% of it more than 20% below",
        transform=ax.transAxes,ha="right",color=MUT,fontsize=8.5)
ax.text(0.004,-0.155,"Daily data starts 18 Aug 2011, so the first marker (-78%) understates the true June\u2013Nov 2011 collapse of about -94% (intraday).",
        transform=ax.transAxes,ha="left",color=MUT,fontsize=8)
fig.savefig("charts/chart2_underwater.svg",bbox_inches="tight"); plt.close(fig)
print("charts 2 & 3 rebuilt")
