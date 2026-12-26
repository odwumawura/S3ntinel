import pandas as pd, numpy as np, matplotlib, os
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle
from matplotlib.ticker import FuncFormatter
BG="#0f1420"; FG="#e8edf7"; MUT="#8b97ad"; GRID="#232c40"
RED="#ff4d5e"; ORANGE="#ff9f43"; GREEN="#25c685"; BLUE="#4d9fff"; PUR="#b07cff"; YEL="#ffd93d"
plt.rcParams.update({"figure.facecolor":BG,"axes.facecolor":BG,"savefig.facecolor":BG,"text.color":FG,
 "axes.labelcolor":FG,"xtick.color":MUT,"ytick.color":MUT,"axes.edgecolor":GRID,"grid.color":GRID,
 "font.family":"DejaVu Sans","font.size":11,"axes.titlesize":14,"axes.titleweight":"bold",
 "legend.framealpha":0.0,"legend.labelcolor":FG,"svg.fonttype":"none","path.simplify":True,
 "path.simplify_threshold":0.3})

# ---------------- instrument panel: where price sits vs the levels that matter ----------------
btc=pd.read_csv("data/btc_daily_drawdown_2011_2026.csv",parse_dates=["date"]).sort_values("date").reset_index(drop=True)
btc["ma200"]=btc.close.rolling(200).mean(); btc["ma1400"]=btc.close.rolling(1400).mean()
d=btc[btc.date>="2025-06-01"].reset_index(drop=True)
NOW=83358.0

fig,ax=plt.subplots(figsize=(14,6.6))
ax.plot(d.date,d.close,color=BLUE,lw=2.1,zorder=4,label="BTC/USD")
ax.plot(d.date,d.ma200,color=ORANGE,lw=1.6,ls="--",zorder=3,label=f"200-day MA ({d.ma200.iloc[-1]:,.0f})")
ax.plot(d.date,d.ma1400,color=GREEN,lw=1.8,ls="--",zorder=3,label=f"200-week MA ({d.ma1400.iloc[-1]:,.0f})")

for lvl,lab,col in [(124728,"Cycle peak $124,728",PUR),(87500,"Breakout confirm $87,500",YEL),
                    (58526,"June 2026 low $58,526",RED)]:
    ax.axhline(lvl,color=col,ls=":",lw=1.2,alpha=0.85)
    ax.text(d.date.iloc[2],lvl*1.012,lab,color=col,fontsize=8.8,fontweight="bold")

# the June WMA break-and-reclaim
br=pd.to_datetime("2026-06-24"); rc=pd.to_datetime("2026-08-17")
ax.axvspan(br,rc,color=RED,alpha=0.10,zorder=1)
ax.annotate("price broke BELOW the 200-week MA\nin June 2026 — then reclaimed it.\nThe 'untested bottom' thesis was wrong.",
            xy=(pd.to_datetime("2026-07-05"),60000),xytext=(pd.to_datetime("2025-12-20"),64000),
            color=RED,fontsize=9,fontweight="bold",
            arrowprops=dict(arrowstyle="->",color=RED,lw=1.3))
ax.scatter([d.date.iloc[-1]],[NOW],s=170,color=GREEN,zorder=6,ec=BG,lw=1.6)
ax.annotate(f"NOW  ${NOW:,.0f}\n-33.2% from ATH",(d.date.iloc[-1],NOW),xytext=(-96,26),
            textcoords="offset points",color=GREEN,fontsize=9.6,fontweight="bold",
            arrowprops=dict(arrowstyle="->",color=GREEN,lw=1.3))
ax.set_title("The agent's instrument panel: price against the levels that actually changed the story",pad=14)
ax.yaxis.set_major_formatter(FuncFormatter(lambda v,p:f"${v/1000:.0f}k"))
ax.grid(alpha=0.3,lw=0.6); ax.legend(loc="lower left",fontsize=9.5)
ax.set_ylim(52000,132000)
fig.savefig("charts/agent1_levels.svg",bbox_inches="tight"); plt.close(fig)

# ---------------- architecture diagram ----------------
fig,ax=plt.subplots(figsize=(14,7.2))
ax.set_xlim(0,100); ax.set_ylim(0,100); ax.axis("off")
def box(x,y,w,h,title,lines,col,fs=9.4,tfs=10.6):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle="round,pad=0.6,rounding_size=1.6",
        fc="#18203180",ec=col,lw=1.6,zorder=2))
    ax.text(x+1.6,y+h-2.4,title,color=col,fontsize=tfs,fontweight="bold",va="top",zorder=3)
    for i,l in enumerate(lines):
        ax.text(x+1.6,y+h-6.0-i*3.35,l,color="#c9d5e8",fontsize=fs,va="top",zorder=3)
def arrow(x1,y1,x2,y2,col=MUT,lw=1.3,style="->",rad=0.0):
    ax.add_patch(FancyArrowPatch((x1,y1),(x2,y2),arrowstyle=style,color=col,lw=lw,
        mutation_scale=13,zorder=4,connectionstyle=f"arc3,rad={rad}"))

ax.text(50,97.5,"How the agent is wired",color=FG,fontsize=16,fontweight="bold",ha="center")
ax.text(50,93.6,"five layers, each one only allowed to do one job",color=MUT,fontsize=10.5,ha="center")

box(2,66,29,23,"1 · COLLECT",[
 "17 public sources, no paid feed:",
 "  • on-chain: blockchain.info, mempool.space",
 "  • market: Bitstamp, CoinGecko, DefiLlama",
 "  • derivatives: OKX funding",
 "  • sentiment: Fear&Greed, Polymarket",
 "  • macro: DXY, 10y yield, SPY, gold",
 "  • news: 5 RSS feeds, 122 headlines/run",
 "TTL cache + retry + fallback provider"],BLUE)
box(35.5,66,29,23,"2 · NORMALISE",[
 "Every fact becomes an Evidence object:",
 "  key · label · value · display",
 "  source URL  ·  timestamp",
 "  family  ·  confidence  ·  note",
 "",
 "No fact enters the system without",
 "provenance. A claim you can't trace",
 "is a claim you can't check."],PUR)
box(69,66,29,23,"3 · SYNTHESISE",[
 "  • signals: drawdown, MA distances,",
 "     realised vol, cycle position",
 "  • regime classifier (4 states)",
 "  • base rates from 5,516 days",
 "  • CONTRADICTION ENGINE",
 "  • change detection vs last run",
 "  • severity-ranked alerts"],GREEN)

box(2,33,29,25,"4 · BRIEF",[
 "One page, fixed structure:",
 "  • headline state",
 "  • what changed since last run",
 "  • alerts by severity",
 "  • key levels (computed live)",
 "  • conflicts + resolution",
 "  • base rates for this state",
 "  • evidence table w/ sources",
 "  • source health",
 "Default output: NO ACTION."],ORANGE)
box(35.5,33,29,25,"5 · HUMAN",[
 "The trader decides. Always.",
 "",
 "The agent never:",
 "  ✗ places orders",
 "  ✗ holds keys or funds",
 "  ✗ issues buy/sell signals",
 "  ✗ predicts price",
 "",
 "It prepares. You decide.",
 "That boundary is the design."],YEL)
box(69,33,29,25,"THE JOURNAL",[
 "Every decision gets written down",
 "BEFORE it is acted on:",
 "",
 "  • the decision",
 "  • the reasoning",
 "  • confidence (1-10)",
 "  • the invalidation condition",
 "  • the snapshot it was based on",
 "",
 "Scored later against outcomes."],RED)

arrow(31,77.5,35.5,77.5); arrow(64.5,77.5,69,77.5)
arrow(83.5,66,83.5,58, col=GREEN); arrow(16.5,66,16.5,58, col=ORANGE)
arrow(31,45.5,35.5,45.5); arrow(64.5,45.5,69,45.5)
arrow(50,33,50,29, col=RED)
ax.text(50,25.5,"AUTONOMY LADDER — where to stop",color=RED,fontsize=13,fontweight="bold",ha="center")
lv=[("L0  Observer","collects + displays","safe",GREEN),
    ("L1  Briefer","adds synthesis + conflicts","← we are here",GREEN),
    ("L2  Alerter","pushes only threshold crossings","safe, high value",BLUE),
    ("L3  Paper trader","signals logged, no money","the only honest test",ORANGE),
    ("L4  Live execution","real size, real ruin","where it breaks",RED)]
for i,(a,b,c,col) in enumerate(lv):
    x=3+i*19.4
    ax.add_patch(Rectangle((x,17.5),18,6.2,fc="#18203180",ec=col,lw=1.5,zorder=2))
    ax.text(x+1,21.9,a,color=col,fontsize=9.6,fontweight="bold",zorder=3)
    ax.text(x+1,19.4,b,color="#c9d5e8",fontsize=8.2,zorder=3)
    ax.text(x+1,17.9,c,color=col,fontsize=8,style="italic",zorder=3)
ax.text(50,13.4,"L0-L2 make you faster and better-informed with no new failure modes. L3 is the only way to test honestly.\n"
        "L4 is where position sizing, slippage and fat tails decide your outcome — not the signal. Build backwards from L1.",
        color=MUT,fontsize=9.4,ha="center")
fig.savefig("charts/agent2_architecture.svg",bbox_inches="tight"); plt.close(fig)
print("agent charts done")
