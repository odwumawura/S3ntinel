import pandas as pd, numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.ticker import FuncFormatter

BG="#0f1420"; PANEL="#151b29"; FG="#e8edf7"; MUT="#8b97ad"; GRID="#232c40"
RED="#ff4d5e"; ORANGE="#ff9f43"; GREEN="#25c685"; BLUE="#4d9fff"; PUR="#b07cff"; YEL="#ffd93d"
plt.rcParams.update({"figure.facecolor":BG,"axes.facecolor":BG,"savefig.facecolor":BG,
   "text.color":FG,"axes.labelcolor":FG,"xtick.color":MUT,"ytick.color":MUT,
   "axes.edgecolor":GRID,"grid.color":GRID,"font.family":"DejaVu Sans","font.size":11,
   "axes.titlesize":14,"axes.titleweight":"bold","legend.framealpha":0.0,"legend.labelcolor":FG,"svg.fonttype":"none","path.simplify":True,
   "figure.autolayout":False,"svg.fonttype":"none","path.simplify":True,"path.simplify_threshold":0.25})

btc=pd.read_csv("data/btc_daily_drawdown_2011_2026.csv",parse_dates=["date"])
eth=pd.read_csv("data/eth_bitstamp_daily.csv",parse_dates=["date"]).sort_values("date")

CRASHES=[
 ("2011 Mt. Gox hack","2011-06-08","2011-11-18",-93.6),
 ("Apr 2013 Mt. Gox meltdown","2013-04-09","2013-04-16",-70.3),
 ("2013-15 China ban + Mt. Gox","2013-11-30","2015-01-14",-84.7),
 ("2017-18 ICO bubble bust","2017-12-17","2018-12-15",-83.2),
 ("Mar 2020 COVID crash","2020-02-14","2020-03-12",-53.3),
 ("2021 Tesla/China May crash","2021-04-14","2021-07-20",-52.7),
 ("2021-22 Fed/Terra/FTX","2021-11-10","2022-11-21",-75.7),
 ("Oct 2025-26 tariff + leverage","2025-10-06","2026-06-30",-53.1),
]

# ---------------- CHART 1 : log price with crash zones ----------------
fig,ax=plt.subplots(figsize=(13,6.6))
d=btc[btc.date>="2011-06-01"]
ax.semilogy(d.date,d.close,color=BLUE,lw=1.6,zorder=3)
for i,(nm,p,t,dd) in enumerate(CRASHES):
    p2,t2=pd.to_datetime(p),pd.to_datetime(t)
    ax.axvspan(p2,t2,color=RED,alpha=0.13,zorder=1)
    _p=btc[btc.date<=p2]
    if len(_p): ax.scatter([p2],[_p.close.iloc[-1]],color=ORANGE,s=34,zorder=5,ec=BG,lw=1)
    else: ax.scatter([p2],[31.5],color=ORANGE,s=34,zorder=5,ec=BG,lw=1)
    _t=btc[btc.date<=t2]
    if len(_t): ax.scatter([t2],[_t.close.iloc[-1]],color=RED,s=34,zorder=5,ec=BG,lw=1)
    mid=p2+(t2-p2)/2
    yl=btc[btc.date.between(p2,t2)].close.min() if len(btc[btc.date.between(p2,t2)]) else d.close.min()
    ax.annotate(f"{dd:.1f}%",(mid,yl*1.9),color=RED,fontsize=9.5,ha="center",fontweight="bold")
ax.scatter([],[],color=ORANGE,label="Cycle peak"); ax.scatter([],[],color=RED,label="Crash trough")
ax.axvspan(pd.to_datetime("2011-06-08"),pd.to_datetime("2011-08-18"),color=RED,alpha=0.13,hatch="///",ec=RED,lw=0)
ax.set_yscale("log"); ax.set_yticks([1,10,100,1000,10000,100000])
ax.yaxis.set_major_formatter(FuncFormatter(lambda v,p:f"${v:,.0f}"))
ax.set_title("Bitcoin price, log scale — every major crash since 2011 (shaded = crash window)",pad=14)
ax.grid(alpha=0.35,lw=0.6); ax.legend(loc="upper left")
ax.text(0.995,0.03,"Data: Bitstamp BTC/USD daily close · shaded bar on far left = 2011 crash (pre-data peak $31.50 intraday)",
        transform=ax.transAxes,ha="right",color=MUT,fontsize=8)
ax.set_ylim(1,300000); ax.set_xlim(pd.to_datetime("2011-05-01"),pd.to_datetime("2027-03-01"))
fig.savefig("charts/chart1_log_price.svg",bbox_inches="tight"); plt.close(fig)

# ---------------- CHART 2 : underwater / drawdown curve ----------------
fig,ax=plt.subplots(figsize=(13,5.4))
ax.fill_between(btc.date,btc.drawdown_pct,0,color=RED,alpha=0.35,lw=0)
ax.plot(btc.date,btc.drawdown_pct,color=RED,lw=1.1)
for nm,p,t,dd in CRASHES:
    t2=pd.to_datetime(t)
    row=btc[btc.date<=t2]
    if len(row)==0: continue
    y=row.drawdown_pct.iloc[-1]
    if pd.to_datetime(p)<btc.date.iloc[0]: continue
    ax.scatter([t2],[y],color=YEL,s=30,zorder=5,ec=BG,lw=1)
    ax.annotate(f"{y:.0f}%",(t2,y-4),color=YEL,fontsize=9,ha="center",va="top",fontweight="bold")
for th,lab,c in [(-20,"-20%","#8b97ad"),(-50,"-50%",ORANGE),(-80,"-80%",RED)]:
    ax.axhline(th,color=c,ls="--",lw=0.8,alpha=0.55)
    ax.text(btc.date.iloc[5],th+2.5,lab,color=c,fontsize=8.5)
ax.set_ylim(-100,6); ax.set_title("How far Bitcoin sits below its all-time high — the 'underwater' curve, 2011-2026",pad=14)
ax.yaxis.set_major_formatter(FuncFormatter(lambda v,p:f"{v:.0f}%"))
ax.grid(alpha=0.3,lw=0.6); ax.set_ylabel("Drawdown from all-time high")
ax.text(0.995,0.04,"Bitcoin has spent 43% of its life more than 50% below its ATH, and 74% of it more than 20% below",
        transform=ax.transAxes,ha="right",color=MUT,fontsize=8)
fig.savefig("charts/chart2_underwater.svg",bbox_inches="tight"); plt.close(fig)

# ---------------- CHART 3 : depth + recovery trend ----------------
labs=["2011\nMt.Gox","Apr\n2013","2013-15\nChina/Gox","2017-18\nICO bust","Mar\n2020","2021\nTesla/China","2021-22\nFed/FTX","2025-26\nTariffs"]
depth=[93.6,70.3,84.7,83.2,53.3,52.7,75.7,53.1]
recov=[20,7,39,36,5.5,6,28,None]   # months to reclaim prior peak
fig,axes=plt.subplots(1,2,figsize=(13,5.2),gridspec_kw=dict(wspace=0.22))
a=axes[0]; cols=[RED if x>=75 else ORANGE if x>=60 else YEL for x in depth]
b=a.bar(range(len(labs)),depth,color=cols,alpha=0.9)
a.set_xticks(range(len(labs))); a.set_xticklabels(labs,fontsize=8.5)
a.set_ylim(0,105); a.set_ylabel("Peak-to-trough decline")
a.yaxis.set_major_formatter(FuncFormatter(lambda v,p:f"{v:.0f}%"))
a.set_title("Depth of each crash")
for i,v in enumerate(depth): a.text(i,v+2.5,f"{v:.1f}%",ha="center",fontsize=9,color=FG,fontweight="bold")
a.axhline(53.1,color=GREEN,ls="--",lw=1); a.text(3.4,55.6,"2025-26 crash so far",color=GREEN,fontsize=8.5)
a.grid(axis="y",alpha=0.3,lw=0.6); a.set_axisbelow(True)
b=axes[1]
rv=[x if x else 0 for x in recov]
cb=b.bar(range(len(labs)),rv,color=[GREEN if x and x<12 else BLUE for x in rv],alpha=0.9)
b.set_xticks(range(len(labs))); b.set_xticklabels(labs,fontsize=8.5)
b.set_ylabel("Months to reclaim the old peak"); b.set_title("How long recovery took")
for i,v in enumerate(recov):
    b.text(i,(v or 0)+0.8, f"{v:.0f} mo" if v else "ongoing",ha="center",fontsize=9,color=FG,fontweight="bold")
b.set_ylim(0,45); b.grid(axis="y",alpha=0.3,lw=0.6); b.set_axisbelow(True)
fig.suptitle("The trend: crashes are getting shallower — but recovery still takes years",fontsize=15,fontweight="bold",y=1.02)
fig.savefig("charts/chart3_depth_recovery.svg",bbox_inches="tight"); plt.close(fig)

# ---------------- CHART 4 : current cycle ----------------
fig,ax=plt.subplots(figsize=(13,5.8))
c=btc[btc.date>="2025-08-15"]
ax.plot(c.date,c.close,color=BLUE,lw=2)
ax.fill_between(c.date,c.close,c.close.min()*0.97,color=BLUE,alpha=0.08)
pk=pd.to_datetime("2025-10-06"); lo=pd.to_datetime("2026-06-30")
pkv=btc[btc.date<=pk].close.iloc[-1]; lov=btc[btc.date<=lo].close.iloc[-1]
ax.axhline(pkv,color=ORANGE,ls="--",lw=1); ax.text(c.date.iloc[2],pkv*1.012,f"Cycle peak ${pkv:,.0f} (6 Oct 2025)",color=ORANGE,fontsize=9)
ax.axhline(lov,color=GREEN,ls="--",lw=1);  ax.text(c.date.iloc[2],lov*1.012,f"Cycle low ${lov:,.0f} (30 Jun 2026)  -53.1%",color=GREEN,fontsize=9)
events=[("2025-10-10","10/10 liquidation\n$19B wiped, tariffs",0.62),
        ("2026-02-05","Feb low\n$62.8k",0.28),
        ("2026-09-16","Fed hikes 25bp;\nCLARITY Act dies",0.30),
        ("2026-09-21","$999M one-day\nETF inflow -> $87.4k",0.86)]
for dt,txt,yf in events:
    dt=pd.to_datetime(dt); y=btc[btc.date<=dt].close.iloc[-1]
    ax.scatter([dt],[y],color=YEL,s=36,zorder=6,ec=BG,lw=1.2)
    ax.annotate(txt,(dt,y),xytext=(0,26 if yf<0.5 else -40),textcoords="offset points",
                ha="center",fontsize=8.2,color=FG,arrowprops=dict(arrowstyle="-",color=MUT,lw=0.8))
ax.scatter([pd.Timestamp("2026-09-23")],[btc.close.iloc[-1]],color=GREEN,s=60,zorder=7,ec=BG,lw=1.5)
ax.annotate(f"NOW ${btc.close.iloc[-1]:,.0f}\n-31% from peak",(pd.Timestamp("2026-09-23"),btc.close.iloc[-1]),
            xytext=(-8,-58),textcoords="offset points",ha="center",fontsize=9.5,color=GREEN,fontweight="bold")
ax.set_title("The crash happening right now: Oct 2025 → Sep 2026, and the +46% rebound off the low",pad=14)
ax.yaxis.set_major_formatter(FuncFormatter(lambda v,p:f"${v/1000:.0f}k"))
ax.grid(alpha=0.3,lw=0.6); ax.set_ylim(lov*0.94,pkv*1.06)
fig.savefig("charts/chart4_current_cycle.svg",bbox_inches="tight"); plt.close(fig)
print("charts 1-4 done")
