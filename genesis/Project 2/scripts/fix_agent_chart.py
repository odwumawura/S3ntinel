import matplotlib, os
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle
BG="#0f1420"; FG="#e8edf7"; MUT="#8b97ad"
RED="#ff4d5e"; ORANGE="#ff9f43"; GREEN="#25c685"; BLUE="#4d9fff"; PUR="#b07cff"; YEL="#ffd93d"
plt.rcParams.update({"figure.facecolor":BG,"axes.facecolor":BG,"savefig.facecolor":BG,"text.color":FG,
 "font.family":"DejaVu Sans","svg.fonttype":"none"})

fig,ax=plt.subplots(figsize=(14.5,11.0))
ax.set_xlim(0,100); ax.set_ylim(0,100); ax.axis("off")

H=27.5; SP=2.30; TOPOFF=6.8; TITLEOFF=3.0
def box(x,y,w,title,lines,col):
    ax.add_patch(FancyBboxPatch((x,y),w,H,boxstyle="round,pad=0.55,rounding_size=1.5",
        fc="#18203180",ec=col,lw=1.6,zorder=2))
    ax.text(x+1.8,y+H-TITLEOFF,title,color=col,fontsize=11.0,fontweight="bold",va="top",zorder=3)
    for i,l in enumerate(lines):
        ax.text(x+1.8,y+H-TOPOFF-i*SP,l,color="#c9d5e8",fontsize=9.2,va="top",zorder=3)
def arrow(x1,y1,x2,y2,col=MUT):
    ax.add_patch(FancyArrowPatch((x1,y1),(x2,y2),arrowstyle="-|>",color=col,lw=1.4,
        mutation_scale=14,zorder=4))

ax.text(50,98.0,"How the agent is wired",color=FG,fontsize=17,fontweight="bold",ha="center")
ax.text(50,94.9,"five layers, each one only allowed to do one job",color=MUT,fontsize=10.8,ha="center")

Y1=64.0; Y2=34.0; W=30.5
box(1.5,Y1,W,"1 · COLLECT",[
 "18 public sources, no paid feed:",
 "  • on-chain: blockchain.info, mempool.space",
 "  • market: Bitstamp, CoinGecko, DefiLlama",
 "  • derivatives: OKX funding rate",
 "  • sentiment: Fear & Greed, Polymarket odds",
 "  • macro: DXY, 10y yield, SPY, gold",
 "  • news: 5 RSS feeds, ~122 headlines / run",
 "  • prediction markets: live implied odds",
 "TTL cache · retry · fallback provider"],BLUE)

box(34.75,Y1,W,"2 · NORMALISE",[
 "Every fact becomes an Evidence object:",
 "",
 "   key  ·  label  ·  value  ·  display",
 "   source URL  ·  timestamp",
 "   family  ·  confidence  ·  note",
 "",
 "No fact enters without provenance.",
 "A claim you cannot trace is a claim",
 "you cannot check. Provenance is",
 "the whole point of this layer.",
 ""],PUR)

box(68.0,Y1,W,"3 · SYNTHESISE",[
 "  • signals: drawdown, distance to 200d and",
 "     200w MA, realised vol, cycle position",
 "  • regime classifier (4 states)",
 "  • base rates recomputed on 5,516 days",
 "  • CONTRADICTION ENGINE — flags where",
 "     two sources disagree with each other",
 "  • change detection vs the last run",
 "  • severity-ranked alerts (act/watch/info)",
 "  • source-health check on every run"],GREEN)

box(1.5,Y2,W,"4 · BRIEF",[
 "One page, fixed structure:",
 "  • headline state",
 "  • what changed since last run",
 "  • alerts by severity",
 "  • key levels (computed live)",
 "  • conflicts + proposed resolution",
 "  • base rates for this exact state",
 "  • evidence table with sources",
 "DEFAULT OUTPUT: \"NO ACTION.\""],ORANGE)

box(34.75,Y2,W,"5 · HUMAN",[
 "The trader decides. Always.",
 "",
 "The agent never:",
 "   ✗ places an order",
 "   ✗ holds keys or funds",
 "   ✗ issues buy / sell signals",
 "   ✗ predicts price",
 "",
 "It prepares the ground. You decide.",
 "That boundary is the design.",
 ""],YEL)

box(68.0,Y2,W,"THE JOURNAL",[
 "Every decision written down BEFORE",
 "it is acted on:",
 "   • the decision",
 "   • the reasoning",
 "   • confidence (1–10)",
 "   • the invalidation condition",
 "   • the snapshot it was based on",
 "",
 "Scored later against what happened.",
 "This is the part that compounds."],RED)

arrow(32.0,Y1+H/2,34.75,Y1+H/2); arrow(65.25,Y1+H/2,68.0,Y1+H/2)
arrow(32.0,Y2+H/2,34.75,Y2+H/2); arrow(65.25,Y2+H/2,68.0,Y2+H/2)
arrow(83.0,Y1,83.0,Y2+H+4.5, col=GREEN)
arrow(16.5,Y1,16.5,Y2+H+4.5, col=ORANGE)

ax.text(50,27.9,"THE AUTONOMY LADDER — and where to stop",color=RED,fontsize=13.5,fontweight="bold",ha="center")
lv=[("L0 · Observer","collects, displays","no new failure modes",GREEN),
    ("L1 · Briefer","adds synthesis + conflicts","← BUILT HERE",GREEN),
    ("L2 · Alerter","pushes crossings only","best value per hour",BLUE),
    ("L3 · Paper trader","signals logged, no money","the only honest test",ORANGE),
    ("L4 · Live execution","real size, real ruin","where it actually breaks",RED)]
for i,(a,b,c,col) in enumerate(lv):
    x=1.5+i*19.7
    ax.add_patch(Rectangle((x,19.4),18.6,6.8,fc="#18203180",ec=col,lw=1.5,zorder=2))
    ax.text(x+0.9,24.1,a,color=col,fontsize=9.6,fontweight="bold",zorder=3)
    ax.text(x+0.9,21.7,b,color="#c9d5e8",fontsize=8.2,zorder=3)
    ax.text(x+0.9,19.9,c,color=col,fontsize=7.8,style="italic",zorder=3)
ax.text(50,14.2,"L0–L2 make you faster and better informed without introducing new ways to lose money. L3 is the only honest way to test an idea.\n"
        "L4 is where position sizing, slippage and fat tails decide the outcome — not signal quality. Build backwards from L1, never forward from L4.",
        color=MUT,fontsize=9.5,ha="center",linespacing=1.8)
ax.text(50,7.6,"Everything above L0 was built and run in this project. The L1 briefing collected all 18 sources live — and it found a real\n"
        "error in my own earlier analysis on its first run. That is the actual argument for building it.",
        color=GREEN,fontsize=9.6,ha="center",linespacing=1.8)
fig.savefig("charts/agent2_architecture.svg",bbox_inches="tight"); plt.close(fig)
print("rebuilt: %.0f KB"%(os.path.getsize("charts/agent2_architecture.svg")/1024))
