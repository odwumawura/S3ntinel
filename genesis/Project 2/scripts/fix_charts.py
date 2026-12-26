import pandas as pd, numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
from matplotlib.patches import FancyBboxPatch
BG="#0f1420"; FG="#e8edf7"; MUT="#8b97ad"; GRID="#232c40"
RED="#ff4d5e"; ORANGE="#ff9f43"; GREEN="#25c685"; BLUE="#4d9fff"; PUR="#b07cff"; YEL="#ffd93d"
plt.rcParams.update({"figure.facecolor":BG,"axes.facecolor":BG,"savefig.facecolor":BG,"text.color":FG,
 "axes.labelcolor":FG,"xtick.color":MUT,"ytick.color":MUT,"axes.edgecolor":GRID,"grid.color":GRID,
 "font.family":"DejaVu Sans","font.size":11,"axes.titlesize":14,"axes.titleweight":"bold",
 "legend.framealpha":0.0,"legend.labelcolor":FG})
btc=pd.read_csv("data/btc_daily_drawdown_2011_2026.csv",parse_dates=["date"])
NOW=85745

# ================= CHART 4 (rebuilt) =================
fig,ax=plt.subplots(figsize=(13,6.2))
c=btc[btc.date>="2025-08-15"].copy()
ax.plot(c.date,c.close,color=BLUE,lw=2,zorder=3)
pk=pd.to_datetime("2025-10-06"); lo=pd.to_datetime("2026-06-30")
pkv=124728.0; lov=58526.0
ax.axhline(pkv,color=ORANGE,ls="--",lw=1.1,zorder=2)
ax.axhline(lov,color=GREEN,ls="--",lw=1.1,zorder=2)
ax.text(pd.to_datetime("2025-08-20"),pkv*1.012,f"Cycle peak  ${pkv:,.0f}  (6 Oct 2025)",color=ORANGE,fontsize=9.5,fontweight="bold")
ax.text(pd.to_datetime("2025-08-20"),lov*1.012,f"Cycle low  ${lov:,.0f}  (30 Jun 2026)  =  -53.1%",color=GREEN,fontsize=9.5,fontweight="bold")

ev=[("2025-10-10",112000,"1"),("2026-02-05",62795,"2"),("2026-06-30",58526,"3"),
    ("2026-09-16",77000,"4"),("2026-09-23",85745,"5")]
for dt,y,n in ev:
    dt=pd.to_datetime(dt)
    if n=="3": continue
    ax.scatter([dt],[y],color=YEL,s=90,zorder=6,ec=BG,lw=1.2)
    ax.text(dt,y,n,color=BG,fontsize=8,fontweight="bold",ha="center",va="center",zorder=7)
ax.scatter([pd.Timestamp("2026-09-23")],[NOW],color=GREEN,s=150,zorder=6,ec=BG,lw=1.4)
ax.text(pd.Timestamp("2026-09-23"),NOW,"5",color=BG,fontsize=9,fontweight="bold",ha="center",va="center",zorder=7)

box=("\u2460  10 Oct 2025 \u2014 $19B liquidation, the biggest in crypto history;\n"
     "      Trump 100% China tariff + Binance collateral loophole\n"
     "\u2461   5 Feb 2026 \u2014 capitulation low $62,795 after ETF outflows\n"
     "\u2462  30 Jun 2026 \u2014 cycle low $58,526 (-53.1%) on 200-week MA\n"
     "\u2463  16 Sep 2026 \u2014 Fed hikes 25bp, CLARITY Act dies; BTC holds $75k\n"
     "\u2464  21-23 Sep 2026 \u2014 $999M one-day ETF inflow; $87.4k high, now $85.7k")
ax.text(0.295,0.735,box,transform=ax.transAxes,ha="left",va="top",fontsize=8.6,color=FG,
        bbox=dict(boxstyle="round,pad=0.7",fc="#1c2436",ec=GRID,lw=1))
ax.annotate("",xy=(pd.Timestamp("2026-09-24"),NOW),xytext=(pd.Timestamp("2026-10-06"),79500),
            arrowprops=dict(arrowstyle="->",color=GREEN,lw=1.4))
ax.text(pd.Timestamp("2026-10-08"),81200,"NOW\n$85,745\n-31% from peak",color=GREEN,fontsize=9.5,
        fontweight="bold",va="center",ha="left")
ax.set_title("The crash happening right now:  Oct 2025 \u2192 Sep 2026,  and the +46% rebound off the low",pad=16)
ax.yaxis.set_major_formatter(FuncFormatter(lambda v,p:f"${v/1000:.0f}k"))
ax.grid(alpha=0.3,lw=0.6); ax.set_ylim(50000,134000)
ax.set_xlim(pd.to_datetime("2025-08-10"),pd.to_datetime("2026-11-20"))
fig.savefig("charts/chart4_current_cycle.svg",bbox_inches="tight"); plt.close(fig)

# ================= CHART 5 (rebuilt) =================
fig,axes=plt.subplots(1,2,figsize=(14.5,6.4),gridspec_kw=dict(wspace=0.30,width_ratios=[1.25,1]))
a=axes[0]
rows=[(28500,"$28.5k  \u00b7  CryptoCon 'third bear band' \u2014 bottom Nov '26\u2013Jan '27",RED),
      (40000,"$40k  \u00b7  Benjamin Cowen \u2014 '68% drop is still the mildest ever'",RED),
      (44500,"$44.5k  \u00b7  CryptoCon 'second band' \u2014 Aug\u2013Oct '26",RED),
      (52500,"$50\u201355k  \u00b7  cycle-model consensus, 200-week moving average",ORANGE),
      (58526,"$58.5k  \u00b7  Jun 2026 low held so far",YEL),
      (85745,"$85.7k  \u00b7  WHERE WE ARE TODAY (23 Sep 2026)",BLUE),
      (100000,"$100k  \u00b7  Polymarket: 42% chance by year-end",GREEN),
      (120000,"$120k  \u00b7  Polymarket: 13.5%",GREEN),
      (126198,"$126.2k  \u00b7  old all-time high (Oct 2025)",PUR)]
a.axvspan(50000,55000,color=ORANGE,alpha=0.15,zorder=0)
a.axvline(NOW,color=BLUE,lw=1.5,ls="--",zorder=1)
for i,(p,lab,col) in enumerate(rows):
    a.scatter([p],[i],color=col,s=70,zorder=5,ec=BG,lw=1.2)
    a.text(p*1.055,i,lab,color=col,fontsize=9.2,va="center",ha="left",
           fontweight="bold" if "TODAY" in lab or "consensus" in lab else "normal")
a.set_xscale("log"); a.set_yticks([]); a.set_ylim(-1.0,len(rows)-0.1)
for sp in ["top","right","left"]: a.spines[sp].set_visible(False)
a.set_xticks([25000,50000,100000,200000,400000]); a.set_xticklabels(["$25k","$50k","$100k","$200k","$400k"])
a.set_xlim(20000,620000)
a.set_title("Where analysts think the NEXT bottom is\nvs. where we are now",pad=14,fontsize=13.5)
a.grid(axis="x",alpha=0.25,lw=0.6); a.set_axisbelow(True)
a.text(0.0,-0.10,"Analyst targets are opinions, not forecasts. Dashed line = today. Shaded band = most-cited bottom zone.",
       transform=a.transAxes,ha="left",color=MUT,fontsize=8)

b=axes[1]
labs=["<$55k","<$50k","<$45k","<$40k","<$35k","<$15k","ATH by\nYE26","$100k","$110k","$120k"]
vals=[8.5,6.0,4.1,3.5,3.0,1.9,10.0,42.0,22.0,13.5]
cols=[RED]*6+[GREEN]*4
b.bar(labs,vals,color=cols,alpha=0.9)
b.set_ylabel("Implied probability (%)")
b.set_title("What the money says:\nreal-money odds for 2026 (live, 23 Sep)",pad=14,fontsize=13.5)
for i,v in enumerate(vals): b.text(i,v+0.9,f"{v:.1f}%",ha="center",fontsize=8.8,color=FG,fontweight="bold")
b.set_ylim(0,50); b.grid(axis="y",alpha=0.3,lw=0.6); b.set_axisbelow(True)
b.tick_params(axis="x",labelsize=8.0)
b.text(0.5,-0.20,"Real-money odds of another deep leg down are LOW (~6% below $50k)\neven as several analysts keep $28k\u2013$55k targets on the table.",
       transform=b.transAxes,ha="center",va="top",color=MUT,fontsize=8.4)
fig.savefig("charts/chart5_next_crash_outlook.svg",bbox_inches="tight"); plt.close(fig)
print("rebuilt charts 4 & 5")
