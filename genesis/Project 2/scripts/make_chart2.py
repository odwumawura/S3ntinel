import pandas as pd, numpy as np, matplotlib, os
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
BG="#0f1420"; FG="#e8edf7"; MUT="#8b97ad"; GRID="#232c40"
RED="#ff4d5e"; ORANGE="#ff9f43"; GREEN="#25c685"; BLUE="#4d9fff"; YEL="#ffd93d"
plt.rcParams.update({"figure.facecolor":BG,"axes.facecolor":BG,"savefig.facecolor":BG,"text.color":FG,
 "axes.labelcolor":FG,"xtick.color":MUT,"ytick.color":MUT,"axes.edgecolor":GRID,"grid.color":GRID,
 "font.family":"DejaVu Sans","font.size":11,"axes.titlesize":14,"axes.titleweight":"bold",
 "legend.framealpha":0.0,"legend.labelcolor":FG,"svg.fonttype":"none","path.simplify":True,
 "path.simplify_threshold":0.3})

btc=pd.read_csv("data/btc_daily_drawdown_2011_2026.csv",parse_dates=["date"])
w=btc.set_index("date").resample("W").agg({"drawdown_pct":"min"}).dropna().reset_index()

# verified trough dates + drawdowns from the daily analysis (crash_episodes_verified.csv)
MARKS=[("2011-11-18","-78%"),("2013-04-16","-70%"),("2015-01-14","-85%"),
       ("2018-12-15","-83%"),("2020-03-12","-53%"),("2021-07-20","-53%"),
       ("2022-11-21","-76%"),("2026-06-30","-53%")]

fig,ax=plt.subplots(figsize=(13,5.4))
ax.fill_between(w.date,w.drawdown_pct,0,color=RED,alpha=0.35,lw=0)
ax.plot(w.date,w.drawdown_pct,color=RED,lw=1.15)
for d,lab in MARKS:
    t=pd.to_datetime(d)
    y=btc[btc.date<=t].drawdown_pct.iloc[-1]
    ax.scatter([t],[y],color=YEL,s=34,zorder=6,ec=BG,lw=1)
    ax.annotate(lab,(t,y-3.5),color=YEL,fontsize=9,ha="center",va="top",fontweight="bold",zorder=6)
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
print("chart2: %.0f KB"%(os.path.getsize("charts/chart2_underwater.svg")/1024))
