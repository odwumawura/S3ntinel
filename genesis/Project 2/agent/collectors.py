"""Data collectors. Each returns a list of Evidence objects and never raises."""
import json, re, socket, urllib.request, urllib.error, os, time, hashlib
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from evidence import Evidence, now_iso

socket.setdefaulttimeout(20)
UA = {"User-Agent":"Mozilla/5.0 (compatible; trader-companion/1.0)"}
CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state", "cache")

# --- TTL cache. Rate limits are a real operational constraint, not an edge case:
#     a production agent must degrade gracefully and never hammer a public API. ---
TTL = {"coingecko": 600, "onchain": 900, "macro": 600, "news": 300, "default": 120}

def _cache_path(url):
    os.makedirs(CACHE_DIR, exist_ok=True)
    return os.path.join(CACHE_DIR, hashlib.sha1(url.encode()).hexdigest()[:16]+".json")

def _cached(url, ttl_key="default"):
    p=_cache_path(url)
    ttl=TTL.get(ttl_key, TTL["default"])
    if os.path.exists(p):
        age=time.time()-os.path.getmtime(p)
        if age<ttl:
            try:
                return json.load(open(p)), age, True
            except Exception: pass
    return None, None, False

def _store(url, data):
    try: json.dump(data, open(_cache_path(url),"w"))
    except Exception: pass

def _get(url, headers=None, raw=False, retries=3, backoff=1.5, ttl_key="default"):
    """Fetch with TTL cache and retry. Falls back to stale cache rather than failing."""
    if not raw:
        hit, age, fresh = _cached(url, ttl_key)
        if fresh: return hit
    last=None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=headers or UA)
            data = urllib.request.urlopen(req).read()
            out = data if raw else json.loads(data)
            if not raw: _store(url, out)
            return out
        except Exception as e:
            last=e
            time.sleep(backoff**i)
    # graceful degradation: serve stale cache if we have it
    if not raw:
        hit, age, fresh = _cached(url, ttl_key)
        if hit is not None:
            print(f"   [warn] serving stale cache ({age:.0f}s old) for {url[:60]}")
            return hit
    raise last

def _ev(key,label,value,display,source,family,note="",confidence="high",as_of=None):
    return Evidence(key=key,label=label,value=value,display=display,source=source,
                    as_of=as_of or now_iso(),family=family,note=note,confidence=confidence)

# ---------------------------------------------------------------- on-chain
def collect_onchain():
    out=[]
    def series(name,label,url,transform,fmt,note_fn,conf="high",caveat=""):
        try:
            d=_get(url, ttl_key="onchain"); v=d["values"]
            cur=v[-1]["y"]; prev30=v[-31]["y"]; prev365=v[0]["y"]
            chg30=(cur/prev30-1)*100 if prev30 else float('nan')
            chg365=(cur/prev365-1)*100 if prev365 else float('nan')
            _note=note_fn(chg30)
            if caveat: _note += f"  [data caveat: {caveat}]"
            out.append(_ev(f"onchain.{name}",label,{"current":cur,"chg30d":chg30,"chg365d":chg365},
                f"{fmt(cur)}  ({chg30:+.1f}% 30d, {chg365:+.1f}% 1y)",url,"onchain",
                confidence=conf, note=_note, as_of=datetime.fromtimestamp(v[-1]["x"],timezone.utc).replace(microsecond=0).isoformat()))
        except Exception as e:
            out.append(_ev(f"onchain.{name}",label,None,"unavailable",url,"onchain",
                note=f"collector failed: {type(e).__name__}",confidence="low"))
    B="https://api.blockchain.info/charts/"
    series("hashrate","Hash rate (network security)",B+"hash-rate?timespan=1year&format=json",
        None,lambda v:f"{v/1e6:,.0f} EH/s",
        lambda c:"Miners expanding — bearish capitulation unlikely" if c>3 else
                 ("Miner capitulation in progress — historically near cycle lows" if c<-8 else "Stable"))
    series("active_addresses","Active addresses (demand proxy)",B+"n-unique-addresses?timespan=1year&format=json",
        None,lambda v:f"{v:,.0f}",
        lambda c:"Network usage expanding" if c>3 else ("Usage contracting — weak organic demand" if c<-8 else "Flat"))
    series("tx_volume","On-chain transfer volume",B+"estimated-transaction-volume-usd?timespan=1year&format=json",
        None,lambda v:f"${v/1e9:,.2f}B/day",
        lambda c:"Settlement demand rising" if c>5 else ("Settlement demand falling" if c<-10 else "Flat"),
        conf="medium", caveat="blockchain.info's USD volume estimate is noisy month-to-month; treat large swings as indicative only")
    series("miners_revenue","Miner revenue",B+"miners-revenue?timespan=1year&format=json",
        None,lambda v:f"${v/1e6:,.1f}M/day",
        lambda c:"Miner economics improving" if c>5 else ("Miner stress — watch for forced selling" if c<-15 else "Stable"))
    series("mempool","Mempool backlog",B+"mempool-size?timespan=1year&format=json",
        None,lambda v:f"{v/1e6:,.1f} MB",
        lambda c:"Congested — high fee pressure" if c>40 else ("Empty — low network demand" if c<-40 else "Normal"))
    try:
        f=_get("https://mempool.space/api/v1/fees/recommended")
        out.append(_ev("onchain.fees","Recommended fee",f,f"{f.get('fastestFee')} sat/vB (fastest)",
            "https://mempool.space/api/v1/fees/recommended","onchain",
            note="Cheap blockspace = low urgency" if f.get('fastestFee',99)<=3 else "Blockspace in demand"))
    except Exception as e:
        out.append(_ev("onchain.fees","Recommended fee",None,"unavailable","mempool.space","onchain",
            note=str(type(e).__name__),confidence="low"))
    try:
        d=_get("https://mempool.space/api/v1/difficulty-adjustment")
        out.append(_ev("onchain.difficulty","Difficulty adjustment",
            d, f"{d.get('difficultyChange',0):+.2f}% at next retarget ({d.get('progressPercent',0):.0f}% through epoch)",
            "https://mempool.space/api/v1/difficulty-adjustment","onchain",
            note="Negative adjustment = hashrate leaving" if d.get('difficultyChange',0)<-2 else "Hashrate stable or growing"))
    except Exception as e:
        out.append(_ev("onchain.difficulty","Difficulty adjustment",None,"unavailable","mempool.space","onchain",confidence="low"))
    return out

# ---------------------------------------------------------------- market
def collect_market():
    out=[]
    try:
        t=_get("https://www.bitstamp.net/api/v2/ticker/btcusd/")
        last=float(t["last"]); out.append(_ev("market.btc_usd","BTC/USD",last,f"${last:,.0f}",
            "https://www.bitstamp.net/api/v2/ticker/btcusd/","market","Bitstamp spot"))
        return out+_market_extras(last)
    except Exception as e:
        out.append(_ev("market.btc_usd","BTC/USD",None,"unavailable","bitstamp","market",confidence="low"))
        return out+_market_extras(None)

def _market_extras(spot):
    out=[]
    # primary source, then fallback provider — redundancy matters because public APIs rate-limit
    got=False
    try:
        d=_get("https://api.coingecko.com/api/v3/global", ttl_key="coingecko", retries=2)["data"]
        out.append(_ev("market.total_mcap","Total crypto market cap",d["total_market_cap"]["usd"],
            f"${d['total_market_cap']['usd']/1e12:.2f}T  ({d['market_cap_change_percentage_24h_usd']:+.2f}% 24h)",
            "https://api.coingecko.com/api/v3/global","market",
            note=f"BTC dominance {d['market_cap_percentage']['btc']:.1f}%"))
        out.append(_ev("market.btc_dominance","BTC dominance",d["market_cap_percentage"]["btc"],
            f"{d['market_cap_percentage']['btc']:.1f}%","https://api.coingecko.com/api/v3/global","market",
            note="Rising dominance = flight to quality within crypto"))
        got=True
    except Exception:
        pass
    if not got:
        try:
            d=_get("https://api.coinpaprika.com/v1/global", ttl_key="coingecko", retries=2)
            out.append(_ev("market.total_mcap","Total crypto market cap",d["market_cap_usd"],
                f"${d['market_cap_usd']/1e12:.2f}T  ({(d.get('market_cap_change_24h') or 0):+.2f}% 24h)",
                "https://api.coinpaprika.com/v1/global","market",
                note=f"BTC dominance {d.get('bitcoin_dominance_percentage',0):.1f}%  [fallback provider: Coinpaprika]",
                confidence="medium"))
            out.append(_ev("market.btc_dominance","BTC dominance",d.get("bitcoin_dominance_percentage"),
                f"{d.get('bitcoin_dominance_percentage',0):.1f}%","https://api.coinpaprika.com/v1/global","market",
                confidence="medium", note="Rising dominance = flight to quality within crypto"))
        except Exception as e:
            out.append(_ev("market.total_mcap","Total crypto market cap",None,"unavailable: both providers failed","coingecko+coinpaprika","market",confidence="low"))
    try:
        d=_get("https://api.llama.fi/v2/historicalChainTvl", ttl_key="onchain")
        cur=d[-1]["tvl"]; wk=d[-8]["tvl"]; mo=d[-31]["tvl"]
        out.append(_ev("market.tvl","DeFi total value locked",cur,
            f"${cur/1e9:.1f}B  ({(cur/wk-1)*100:+.1f}% 7d, {(cur/mo-1)*100:+.1f}% 30d)",
            "https://api.llama.fi/v2/historicalChainTvl","market",
            note="Capital returning on-chain" if cur/mo-1>0.05 else ("Capital leaving DeFi" if cur/mo-1<-0.05 else "Stable")))
    except Exception as e:
        out.append(_ev("market.tvl","DeFi total value locked",None,"unavailable","defillama","market",confidence="low"))
    return out

# ---------------------------------------------------------------- derivatives/sentiment
def collect_sentiment():
    out=[]
    try:
        d=_get("https://api.alternative.me/fng/?limit=30")["data"]
        cur=int(d[0]["value"]); wk=int(d[7]["value"]); mo=int(d[29]["value"])
        out.append(_ev("sentiment.fng","Fear & Greed index",cur,
            f"{cur} ({d[0]['value_classification']})  —  7d {wk}, 30d {mo}",
            "https://api.alternative.me/fng/","sentiment",
            note=("Extreme greed — historically a poor entry point" if cur>=75 else
                  "Greed — complacency risk" if cur>=60 else
                  "Extreme fear — historically a good accumulation zone" if cur<=25 else
                  "Fear — cautious positioning" if cur<=40 else "Neutral positioning")))
    except Exception as e:
        out.append(_ev("sentiment.fng","Fear & Greed index",None,"unavailable","alternative.me","sentiment",confidence="low"))
    try:
        d=_get("https://www.okx.com/api/v5/public/funding-rate?instId=BTC-USD-SWAP")["data"][0]
        f=float(d["fundingRate"])*100
        out.append(_ev("derivative.funding","BTC perp funding rate (OKX)",f,
            f"{f:+.4f}% per 8h  (~{f*3*365:+.0f}% annualised)",
            "https://www.okx.com/api/v5/public/funding-rate?instId=BTC-USD-SWAP","derivative",
            note=("Longs paying shorts — crowded long, squeeze risk" if f>0.02 else
                  "Shorts paying longs — crowded short, squeeze fuel" if f<-0.005 else "Balanced positioning")))
    except Exception as e:
        out.append(_ev("derivative.funding","BTC perp funding rate",None,"unavailable","okx","derivative",confidence="low"))
    try:
        ms=_get("https://gamma-api.polymarket.com/markets?closed=false&limit=100&order=volumeNum&ascending=false")
        hits={}
        for m in ms:
            q=(m.get("question") or "")
            if "bitcoin" in q.lower() or "btc" in q.lower():
                try: p=json.loads(m["outcomePrices"])[0]
                except Exception: continue
                if any(s in q for s in ["dip to $50,000","dip to $40,000","reach $100,000","reach $110,000","all time high"]):
                    hits[q]=round(float(p)*100,1)
        if hits:
            disp=" | ".join(f"{k.split(' by ')[0].replace('Will Bitcoin ','')}: {v}%" for k,v in list(hits.items())[:5])
            out.append(_ev("sentiment.polymarket","Prediction-market odds",hits,disp,
                "https://gamma-api.polymarket.com/","sentiment","Real money at risk — the crowd's calibrated view"))
    except Exception as e:
        out.append(_ev("sentiment.polymarket","Prediction-market odds",None,"unavailable","polymarket","sentiment",confidence="low"))
    return out

# ---------------------------------------------------------------- macro
def collect_macro():
    out=[]; B="https://query1.finance.yahoo.com/v8/finance/chart/"
    for key,label,sym,fmt,note in [
        ("dxy","US Dollar Index","DX-Y.NYB",lambda v:f"{v:.2f}","Strong dollar usually pressures crypto"),
        ("ust10y","US 10-year yield","%5ETNX",lambda v:f"{v:.3f}%","Rising yields raise the bar for non-yielding assets"),
        ("spy","S&P 500 (SPY)","SPY",lambda v:f"${v:.2f}","Risk-asset beta check"),
        ("gold","Gold (GLD)","GLD",lambda v:f"${v:.2f}","Safe-haven comparison"),
    ]:
        try:
            d=_get(B+sym+"?range=3mo&interval=1d", ttl_key="macro")["chart"]["result"][0]
            c=[x for x in d["indicators"]["quote"][0]["close"] if x]
            cur=c[-1]; m=c[-22] if len(c)>22 else c[0]
            chg=(cur/m-1)*100
            out.append(_ev(f"macro.{key}",label,cur,f"{fmt(cur)}  ({chg:+.1f}% 30d)",
                f"https://finance.yahoo.com/quote/{sym}","macro",note=note))
        except Exception as e:
            out.append(_ev(f"macro.{key}",label,None,"unavailable",f"yahoo:{sym}","macro",confidence="low"))
    return out

# ---------------------------------------------------------------- news
FEEDS=[("CoinDesk","https://www.coindesk.com/arc/outboundfeeds/rss/"),
       ("Cointelegraph","https://cointelegraph.com/rss"),
       ("The Block","https://www.theblock.co/rss.xml"),
       ("Decrypt","https://decrypt.co/feed"),
       ("Bitcoin Magazine","https://bitcoinmagazine.com/feed")]
TOPICS={
 "hack/exploit":      ["hack","exploit","drained","stolen","breach","rug"],
 "regulation":        ["sec","cftc","regulat","bill","senate","congress","lawsuit","ban","clarity act","etf approv"],
 "ETF/flows":         ["etf","inflow","outflow","blackrock","fidelity","grayscale"],
 "macro/rates":       ["fed","rate","inflation","cpi","tariff","yield","recession","treasury"],
 "exchange/venue":    ["binance","coinbase","kraken","okx","delist","halt","bankrupt","insolven"],
 "whale/large holder":["whale","satoshi","strategy","microstrategy","treasury","reserve"],
 "protocol/upgrade":  ["halving","upgrade","fork","layer 2","lightning","merge"],
}

def collect_news(max_per_feed=25):
    items=[]
    for name,url in FEEDS:
        try:
            root=ET.fromstring(_get(url, raw=True))
            for it in root.iter("item"):
                title=(it.findtext("title") or "").strip()
                link=(it.findtext("link") or "").strip()
                pub=(it.findtext("pubDate") or "").strip()
                if not title: continue
                items.append({"title":title,"link":link,"published":pub,"feed":name})
        except Exception:
            continue
    # classify
    counts={k:0 for k in TOPICS}; tagged=[]
    for it in items:
        t=it["title"].lower()
        for topic,kws in TOPICS.items():
            if any(k in t for k in kws):
                it.setdefault("topics",[]).append(topic); counts[topic]+=1
        tagged.append(it)
    hot={k:v for k,v in sorted(counts.items(), key=lambda x:-x[1]) if v>0}
    evs=[_ev("news.digest","News flow",{"total":len(items),"by_topic":hot},
             " · ".join(f"{k}: {v}" for k,v in hot.items()) or "no notable themes",
             " + ".join(n for n,_ in FEEDS),"news",
             note=f"{len(items)} headlines scanned across {len(FEEDS)} feeds")]
    return evs, tagged
