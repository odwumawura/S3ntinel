"""Derived signals, regime classification, base rates, contradiction detection, and
change-detection against the previous snapshot."""
import json, os, glob
import pandas as pd, numpy as np
from evidence import Evidence, Alert, now_iso

BASE = os.path.dirname(os.path.abspath(__file__))
HIST = os.path.join(os.path.dirname(BASE), "data", "btc_daily_drawdown_2011_2026.csv")

# ------------------------------------------------------------------ signals
def compute_signals(evidence):
    E={e.key:e for e in evidence}
    px = E.get("market.btc_usd")
    spot = px.value if px and px.value else None
    sig={}
    if spot is None: return sig

    df=pd.read_csv(HIST, parse_dates=["date"])
    df=pd.concat([df, pd.DataFrame([{"date":pd.Timestamp.now().normalize(),"close":spot}])], ignore_index=True)
    df=df.drop_duplicates(subset="date",keep="last").sort_values("date").reset_index(drop=True)
    df["ath"]=df.close.cummax()
    df["dd"]=(df.close/df.ath-1)*100
    df["ma200"]=df.close.rolling(200).mean()
    df["ma1400"]=df.close.rolling(1400).mean()

    sig["price"]=spot
    sig["ath"]=float(df.ath.iloc[-1])
    sig["drawdown_pct"]=round(float(df.dd.iloc[-1]),1)
    sig["above_200dma_pct"]=round(float((df.close.iloc[-1]/df.ma200.iloc[-1]-1)*100),1)
    sig["above_200wma_pct"]=round(float((df.close.iloc[-1]/df.ma1400.iloc[-1]-1)*100),1) if not np.isnan(df.ma1400.iloc[-1]) else None
    sig["ma200"]=round(float(df.ma200.iloc[-1]),0)
    sig["ma1400"]=round(float(df.ma1400.iloc[-1]),0) if not np.isnan(df.ma1400.iloc[-1]) else None
    sig["gain_to_ath_pct"]=round(float((df.ath.iloc[-1]/spot-1)*100),1)
    # realised vol
    r=np.log(df.close).diff().dropna()
    sig["vol_30d_ann"]=round(float(r.tail(30).std()*np.sqrt(365)*100),1)
    sig["vol_90d_ann"]=round(float(r.tail(90).std()*np.sqrt(365)*100),1)
    # cycle position
    pk_idx=df.close.idxmax(); pk_date=df.loc[pk_idx,"date"]
    sig["cycle_peak_date"]=str(pk_date.date()); sig["cycle_peak_price"]=float(df.loc[pk_idx,"close"])
    sig["days_since_peak"]=int((df.date.iloc[-1]-pk_date).days)
    post=df[df.date>=pk_date]
    tr=post.close.idxmin()
    sig["cycle_low_price"]=float(post.loc[tr,"close"]); sig["cycle_low_date"]=str(df.loc[tr,"date"].date())
    sig["above_cycle_low_pct"]=round(float((spot/sig["cycle_low_price"]-1)*100),1)
    # base rates from comparable historical states
    lo,hi=-abs(sig["drawdown_pct"])-8,-abs(sig["drawdown_pct"])+8
    idx=[i for i in range(len(df)) if lo<df.dd.iloc[i]<hi]
    groups=[];cur=[]
    for i in idx:
        if cur and i-cur[-1]>25: groups.append(cur); cur=[i]
        elif not cur: cur=[i]
        else: cur.append(i)
    if cur: groups.append(cur)
    mdd=[];f12=[];ath12=0;n=0
    for g in groups:
        i0=g[0]; seg=df.iloc[i0:i0+366]
        if len(seg)<150: continue
        n+=1
        mdd.append((seg.close.min()/df.close.iloc[i0]-1)*100)
        f12.append((seg.close.iloc[-1]/df.close.iloc[i0]-1)*100)
        ath12+= int((seg.close>=seg.ath).any())
    if n:
        sig["base_n"]=n
        sig["base_median_further_dd"]=round(float(np.median(mdd)),1)
        sig["base_pct_fell_20_more"]=round(float(np.mean(np.array(mdd)<=-20)*100),0)
        sig["base_median_12m"]=round(float(np.median(f12)),1)
        sig["base_pct_negative_12m"]=round(float(np.mean(np.array(f12)<0)*100),0)
        sig["base_pct_new_ath_12m"]=round(ath12/n*100,0)
    return sig

# ------------------------------------------------------------------ regime
def classify_regime(sig):
    if not sig or "drawdown_pct" not in sig: return {"name":"unknown","confidence":"low","why":"insufficient data"}
    dd=sig["drawdown_pct"]; a200=sig.get("above_200dma_pct"); a200w=sig.get("above_200wma_pct")
    if dd>-10 and a200 is not None and a200>0:
        name,why="markup / uptrend","Near all-time high and above the 200-day average."
    elif dd<-20 and a200 is not None and a200<0:
        name,why="markdown / bear","More than 20% below the peak and under the 200-day average."
    elif dd<-20 and a200 is not None and a200>0:
        name,why="recovery / contested","Still deeply below the peak but back above the 200-day average — a repair phase."
    else:
        name,why="range / transition","No clean trend signature."
    below200w = (a200w is not None and a200w<0)
    return {"name":name,"confidence":"medium","why":why,"below_200wma":bool(below200w),
            "days_since_peak":sig.get("days_since_peak")}

# ------------------------------------------------------------------ contradictions
def find_contradictions(evidence, sig):
    E={e.key:e for e in evidence}; out=[]
    def v(k):
        e=E.get(k); return e.value if e and e.value is not None else None
    fng=v("sentiment.fng"); fund=v("derivative.funding")
    aa=v("onchain.active_addresses"); hr=v("onchain.hashrate")
    dd=sig.get("drawdown_pct"); a200=sig.get("above_200dma_pct")
    # 1 greed while price is deep in a drawdown
    if fng is not None and dd is not None and fng>=60 and dd<-25:
        out.append({"pair":"sentiment.fng vs market.drawdown",
          "conflict":f"Fear & Greed reads {fng:.0f} (greed) while BTC sits {dd:.1f}% below its all-time high.",
          "why_it_matters":"Greed in a deep drawdown usually means leverage is rebuilding — that is the precondition for the next liquidation cascade, not a bullish confirmation.",
          "resolution":"Weight positioning data over the sentiment survey. Watch funding and open interest."})
    # 2 funding negative while price rising
    if fund is not None and a200 is not None and fund<-0.005 and a200>5:
        out.append({"pair":"derivative.funding vs price trend",
          "conflict":f"Funding is negative ({fund:+.4f}%) while price is {a200:+.1f}% above its 200-day average.",
          "why_it_matters":"Shorts are paying longs into strength — squeeze fuel, but also a sign a lot of money disagrees with the rally.",
          "resolution":"Both can be true; treat as elevated two-way risk rather than a directional signal."})
    # 3 on-chain usage falling while price recovers
    if aa is not None and a200 is not None and aa.get("chg30d",0)<-10 and a200>0:
        out.append({"pair":"onchain.active_addresses vs price",
          "conflict":f"Active addresses are down {aa['chg30d']:.1f}% over 30 days while price is above its 200-day average.",
          "why_it_matters":"Rallies without network usage have historically been driven by financial flows (ETF, leverage) rather than organic demand — more fragile to a flow reversal.",
          "resolution":"Check ETF flows; if the rally is flow-driven, monitor flow data as the primary risk gauge."})
    # 4 hash rate falling while price strong (miner divergence)
    if hr is not None and hr.get("chg30d",0)<-8 and a200 is not None and a200>0:
        out.append({"pair":"onchain.hashrate vs price",
          "conflict":f"Hash rate down {hr['chg30d']:.1f}% in 30 days while price holds above its 200-day average.",
          "why_it_matters":"Miners shutting off into strength often precedes forced miner selling (they sell inventory to cover costs).",
          "resolution":"Monitor miner revenue and exchange inflows from miner wallets."})
    # 5 macro headwind
    y=v("macro.ust10y"); dxy=v("macro.dxy")
    if y is not None and dxy is not None and sig.get("price"):
        # detect rising yields
        out.append({"pair":"macro.ust10y vs risk assets",
          "conflict":f"US 10-year yield at {y:.3f}% is above the ~5.01% level flagged in earlier analysis as a BTC headwind threshold."
                    if y>5.01 else f"US 10-year yield at {y:.3f}%; below the ~5.01% headwind threshold.",
          "why_it_matters":"Bitcoin pays no yield, so rising risk-free rates compete directly for capital. In Sep 2026 this level coincided with a BTC pullback.",
          "resolution":"Treat a sustained move above ~5.0-5.2% as an active headwind until it reverses."})
    return out

# ------------------------------------------------------------------ change detection
def detect_changes(sig, evidence, state_dir=None):
    if state_dir is None:
        state_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state")
    prev_files=sorted(glob.glob(os.path.join(state_dir,"snapshot_*.json")))
    if not prev_files: return [{"type":"first_run","detail":"No previous snapshot — this is the baseline."}]
    prev=json.load(open(prev_files[-1]))
    ps=prev.get("signals",{}); ch=[]
    def cmp(key,label,fmt="{:+.2f}", thresh=0.0):
        a=ps.get(key); b=sig.get(key)
        if a is None or b is None: return
        if abs(b-a)>(thresh or 1e-9):
            ch.append({"type":"signal_move","detail":f"{label}: {fmt.format(a)} -> {fmt.format(b)}"})
    # suppress sub-0.5% price noise from the change feed
    a=ps.get("price"); b=sig.get("price")
    if a and b and abs(b/a-1)>0.005:
        ch.append({"type":"signal_move","detail":f"Price: ${a:,.0f} -> ${b:,.0f}  ({(b/a-1)*100:+.2f}%)"})
    cmp("drawdown_pct","Drawdown from ATH","{:.1f}%",1.0)
    cmp("above_200dma_pct","Distance above 200DMA","{:+.1f}%",1.5)
    cmp("vol_30d_ann","30-day realised vol","{:.1f}%",3.0)
    pe={e["key"]:e for e in prev.get("evidence",[])}
    ce={e.key:e for e in evidence}
    for k in ["sentiment.fng","derivative.funding","macro.ust10y","macro.dxy","market.tvl"]:
        if k in pe and k in ce:
            a=pe[k].get("value"); b=ce[k].value
            if isinstance(a,(int,float)) and isinstance(b,(int,float)) and abs(b-a)>max(abs(a)*0.02,1e-9):
                ch.append({"type":"evidence_move","detail":f"{ce[k].label}: {a} -> {b}"})
    # threshold crossings
    def cross(key,label,level,direction,msg):
        a=ps.get(key); b=sig.get(key)
        if a is None or b is None: return
        if direction=="below" and a>=level>b: ch.append({"type":"crossing","detail":f"{label} crossed BELOW {level}. {msg}"})
        if direction=="above" and a<=level<b: ch.append({"type":"crossing","detail":f"{label} crossed ABOVE {level}. {msg}"})
    prev_px=ps.get("price")
    if prev_px:
        for lvl in [80000,85000,87500,90000]:
            if prev_px>=lvl>sig["price"]: ch.append({"type":"crossing","detail":f"Price crossed BELOW ${lvl:,} (now ${sig['price']:,.0f})"})
            if prev_px<=lvl<sig["price"]: ch.append({"type":"crossing","detail":f"Price crossed ABOVE ${lvl:,} (now ${sig['price']:,.0f})"})
    if not ch: ch=[{"type":"no_change","detail":"Nothing material changed since the last snapshot."}]
    return ch

# ------------------------------------------------------------------ alerts
def source_health(evidence):
    total=len(evidence); ok=sum(1 for e in evidence if (e.value if hasattr(e,'value') else e['value']) is not None)
    failed=[(e.label if hasattr(e,'label') else e['label']) for e in evidence if (e.value if hasattr(e,'value') else e['value']) is None]
    return {"sources_total":total,"sources_ok":ok,"failed":failed,
            "status":"healthy" if ok==total else ("partial" if ok>=total*0.7 else "degraded")}

def build_alerts(sig, evidence, contradictions):
    E={e.key:e for e in evidence}; alerts=[]
    dd=sig.get("drawdown_pct"); a200=sig.get("above_200dma_pct"); a200w=sig.get("above_200wma_pct")
    if a200 is not None and a200<0:
        alerts.append(Alert("watch","Price below the 200-day moving average",
            f"BTC is {a200:.1f}% below its 200DMA (${sig['ma200']:,.0f}). In the walk-forward tests, holding above this line was worth more than any other single filter.",
            ["market.btc_usd"]))
    if a200w is not None and a200w<0:
        alerts.append(Alert("act","Price below the 200-WEEK moving average",
            f"BTC is {a200w:.1f}% below the 200-week MA (${sig['ma1400']:,.0f}) — the line that has marked every cycle bottom. Historically this is an accumulation zone, but drawdowns from here have reached another 40%+.",
            ["market.btc_usd"]))
    fng=E.get("sentiment.fng")
    if fng and fng.value is not None and fng.value>=75:
        alerts.append(Alert("watch","Sentiment at extreme greed",f"Fear & Greed at {fng.value}. "
            "Extreme greed in the middle of a drawdown is the classic precondition for a leverage flush.",["sentiment.fng"]))
    for c in contradictions:
        if c["pair"].startswith("macro.ust10y") and "above" in c["conflict"]:
            alerts.append(Alert("watch","Macro headwind active",c["conflict"],["macro.ust10y"]))
    if sig.get("base_n"):
        alerts.append(Alert("info","Historical base rate for this state",
            f"BTC has been in a similar drawdown band (roughly {sig['drawdown_pct']:.0f}%) on {sig['base_n']} independent past occasions. "
            f"Median further drawdown was {sig['base_median_further_dd']:.1f}%, {sig['base_pct_fell_20_more']:.0f}% fell another 20%+, "
            f"and {sig['base_pct_negative_12m']:.0f}% were still below entry 12 months later.",["market.btc_usd"]))
    if not alerts:
        alerts.append(Alert("info","No actionable conditions","Nothing in the monitored set crossed a threshold.",[]))
    return alerts
