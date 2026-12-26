import pandas as pd, numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
BG="#0f1420"; FG="#e8edf7"; MUT="#8b97ad"; GRID="#232c40"
RED="#ff4d5e"; ORANGE="#ff9f43"; GREEN="#25c685"; BLUE="#4d9fff"; PUR="#b07cff"; YEL="#ffd93d"
plt.rcParams.update({"figure.facecolor":BG,"axes.facecolor":BG,"savefig.facecolor":BG,"text.color":FG,
 "axes.labelcolor":FG,"xtick.color":MUT,"ytick.color":MUT,"axes.edgecolor":GRID,"grid.color":GRID,
 "font.family":"DejaVu Sans","font.size":11,"axes.titlesize":14,"axes.titleweight":"bold","svg.fonttype":"none","path.simplify":True,
 "legend.framealpha":0.0,"legend.labelcolor":FG})
NOW=85745

# ---------------- CHART 5 : next-crash outlook ----------------
fig,axes=plt.subplots(1,2,figsize=(13.5,6),gridspec_kw=dict(wspace=0.42,width_ratios=[1.15,1]))
a=axes[0]
targets=[  # (price, label, who, color)
 (28500,"$28.5k","CryptoCon 3rd bear band\nbottom Nov '26 - Jan '27",RED),
 (40000,"$40k","Benjamin Cowen\n(-68% from peak)",RED),
 (44500,"$44.5k","CryptoCon 2nd band\nAug-Oct '26",RED),
 (52500,"$50-55k","Cycle-model consensus\n200-week MA zone",ORANGE),
 (58526,"$58.5k","Jun 2026 low so far\n(held as support)",YEL),
 (85745,"$85.7k","WHERE WE ARE TODAY",BLUE),
 (100000,"$100k","Polymarket: 42% by year-end",GREEN),
 (120000,"$120k","Polymarket: 13.5%",GREEN),
 (126198,"$126k","Old ATH (Oct 2025)",PUR),
]
a.axvspan(50000,55000,color=ORANGE,alpha=0.13,zorder=0)
a.axvline(NOW,color=BLUE,lw=1.6,ls="--",zorder=1)
for i,(p,lab,who,c) in enumerate(targets):
    a.scatter([p],[i],color=c,s=95,zorder=5,ec=BG,lw=1.4)
    ha="left"; off=1.035
    a.text(p*(1.03 if p>28500 else 1.06),i,f"{lab}  ",color=c,fontsize=9.5,va="center",ha="left",fontweight="bold")
    a.text(a.get_xlim()[0],i,who,color=MUT,fontsize=8,va="center",ha="left")
a.set_xscale("log")
a.set_yticks([]); a.set_ylim(-0.8,len(targets)-0.2)
for sp in ["top","right","left"]: a.spines[sp].set_visible(False)
a.set_xticks([25000,50000,100000,150000]); a.set_xticklabels(["$25k","$50k","$100k","$150k"])
a.set_xlim(22000,300000)
a.set_title("Where analysts think the NEXT bottom is\nvs. where we are now",pad=12,fontsize=13)
a.grid(axis="x",alpha=0.25,lw=0.6); a.set_axisbelow(True)
a.text(0.99,0.02,"Analyst targets are opinions, not forecasts. Shaded band = the most-cited bottom zone.",
       transform=a.transAxes,ha="right",color=MUT,fontsize=7.5)

b=axes[1]
labs=["Dip to\n$55k","Dip to\n$50k","Dip to\n$45k","Dip to\n$40k","Dip to\n$35k","Dip to\n$15k",
      "New ATH\nby YE26","Reach\n$100k","Reach\n$110k","Reach\n$120k"]
vals=[8.5,6.0,4.1,3.5,3.0,1.9,10.0,42.0,22.0,13.5]
cols=[RED]*6+[GREEN]*4
bars=b.bar(labs,vals,color=cols,alpha=0.9)
b.set_ylabel("Implied probability (%)")
b.set_title("What the money says:\nPolymarket odds for 2026 (live, 23 Sep)",pad=12,fontsize=13)
for i,v in enumerate(vals):
    b.text(i,v+0.9,f"{v:.1f}%",ha="center",fontsize=9,color=FG,fontweight="bold")
b.set_ylim(0,50); b.grid(axis="y",alpha=0.3,lw=0.6); b.set_axisbelow(True)
b.tick_params(axis="x",labelsize=8.2)
b.text(0.5,-0.22,"Real-money odds of another deep leg down are currently LOW (~6% for <$50k)\neven as several analysts keep $28k-$55k bottom targets on the table.",
       transform=b.transAxes,ha="center",color=MUT,fontsize=8)
fig.savefig("charts/chart5_next_crash_outlook.svg",bbox_inches="tight"); plt.close(fig)

# ---------------- CHART 6 : market maturity ----------------
v=pd.read_csv("data/btc_annual_volatility.csv")
fig,axes=plt.subplots(1,2,figsize=(13.5,5.0),gridspec_kw=dict(wspace=0.24))
a=axes[0]
a.bar(v.year,v.ann_vol_pct,color=BLUE,alpha=0.85)
z=np.polyfit(v.year,v.ann_vol_pct,1); a.plot(v.year,np.poly1d(z)(v.year),color=ORANGE,lw=2,ls="--",label="trend")
a.set_ylabel("Annualised realised volatility (%)"); a.set_title("Volatility is structurally falling")
for x,y in zip(v.year,v.ann_vol_pct):
    if x in (2011,2013,2017,2021,2025,2026): a.text(x,y+4,f"{y:.0f}%",ha="center",fontsize=8.5,color=FG)
a.legend(loc="upper right"); a.grid(axis="y",alpha=0.3,lw=0.6); a.set_axisbelow(True)
b=axes[1]
b.bar(v.year,v.days_in_20pct_dd,color=RED,alpha=0.85)
b.set_ylabel("Days in the year spent >20% below the peak"); b.set_title("But time spent 'underwater' hasn't fallen")
b.grid(axis="y",alpha=0.3,lw=0.6); b.set_axisbelow(True)
fig.suptitle("Is crypto maturing? Calmer on a daily basis — but the drawdown machine still runs",fontsize=14.5,fontweight="bold",y=1.03)
fig.savefig("charts/chart6_market_maturity.svg",bbox_inches="tight"); plt.close(fig)
print("charts 5-6 done")
