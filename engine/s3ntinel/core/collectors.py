from __future__ import annotations
import concurrent.futures
import hashlib
import json
import socket
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from s3ntinel.config import settings
from s3ntinel.core.evidence import Evidence, now_iso

socket.setdefaulttimeout(4)
UA = {"User-Agent": "Mozilla/5.0 (compatible; s3ntinel-agent/1.0)"}
CACHE_DIR = settings.state_dir / "cache"

TTL = {
    "coingecko": 600,
    "onchain": 900,
    "macro": 600,
    "news": 300,
    "default": 120,
}


def _cache_path(url: str) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha1(url.encode()).hexdigest()[:16]
    return CACHE_DIR / f"{h}.json"


def _cached(url: str, ttl_key: str = "default") -> tuple[Any, float | None, bool]:
    p = _cache_path(url)
    ttl = TTL.get(ttl_key, TTL["default"])
    if p.exists():
        try:
            age = time.time() - p.stat().st_mtime
            if age < ttl:
                with open(p, "r", encoding="utf-8") as f:
                    return json.load(f), age, True
        except Exception:
            pass
    return None, None, False


def _store(url: str, data: Any) -> None:
    try:
        p = _cache_path(url)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except Exception:
        pass


def _get(url: str, headers: dict | None = None, raw: bool = False, retries: int = 1, ttl_key: str = "default") -> Any:
    """Fetch with TTL disk cache and quick retry. Falls back to stale cache on network error."""
    if not raw:
        hit, age, fresh = _cached(url, ttl_key)
        if fresh:
            return hit

    last_err = None
    for _ in range(retries):
        try:
            req = urllib.request.Request(url, headers=headers or UA)
            with urllib.request.urlopen(req, timeout=4) as resp:
                data = resp.read()
            out = data if raw else json.loads(data.decode("utf-8"))
            if not raw:
                _store(url, out)
            return out
        except Exception as e:
            last_err = e
            time.sleep(0.5)

    # Fallback to stale cache if available
    if not raw:
        hit, age, _ = _cached(url, ttl_key)
        if hit is not None:
            return hit

    raise last_err or RuntimeError(f"Failed to fetch {url}")


def _ev(key: str, label: str, value: Any, display: str, source: str, family: str, note: str = "", confidence: str = "high", as_of: str | None = None) -> Evidence:
    return Evidence(
        key=key,
        label=label,
        value=value,
        display=display,
        source=source,
        as_of=as_of or now_iso(),
        family=family,
        note=note,
        confidence=confidence,
    )


# ---------------------------------------------------------------- On-Chain Collectors
def collect_onchain() -> list[Evidence]:
    out: list[Evidence] = []

    def series(name: str, label: str, url: str, fmt_fn, note_fn, conf: str = "high", caveat: str = ""):
        try:
            d = _get(url, ttl_key="onchain")
            v = d.get("values", [])
            if not v:
                raise ValueError("Empty values in onchain series")
            cur = v[-1]["y"]
            prev30 = v[-31]["y"] if len(v) >= 31 else v[0]["y"]
            prev365 = v[0]["y"]
            chg30 = (cur / prev30 - 1) * 100 if prev30 else 0.0
            chg365 = (cur / prev365 - 1) * 100 if prev365 else 0.0
            note = note_fn(chg30)
            if caveat:
                note += f"  [data caveat: {caveat}]"
            ts = datetime.fromtimestamp(v[-1]["x"], timezone.utc).replace(microsecond=0).isoformat()
            out.append(_ev(
                f"onchain.{name}", label, {"current": cur, "chg30d": chg30, "chg365d": chg365},
                f"{fmt_fn(cur)}  ({chg30:+.1f}% 30d, {chg365:+.1f}% 1y)", url, "onchain",
                confidence=conf, note=note, as_of=ts
            ))
        except Exception as e:
            out.append(_ev(f"onchain.{name}", label, None, "unavailable", url, "onchain", note=f"collector error: {type(e).__name__}", confidence="low"))

    b_url = "https://api.blockchain.info/charts/"
    series("hashrate", "Hash rate (network security)", b_url + "hash-rate?timespan=1year&format=json",
           lambda v: f"{v/1e6:,.0f} EH/s",
           lambda c: "Miners expanding — bearish capitulation unlikely" if c > 3 else ("Miner capitulation in progress" if c < -8 else "Stable"))

    series("active_addresses", "Active addresses (demand proxy)", b_url + "n-unique-addresses?timespan=1year&format=json",
           lambda v: f"{v:,.0f}",
           lambda c: "Network usage expanding" if c > 3 else ("Usage contracting — weak organic demand" if c < -8 else "Flat"))

    series("tx_volume", "On-chain transfer volume", b_url + "estimated-transaction-volume-usd?timespan=1year&format=json",
           lambda v: f"${v/1e9:,.2f}B/day",
           lambda c: "Settlement demand rising" if c > 5 else ("Settlement demand falling" if c < -10 else "Flat"),
           conf="medium", caveat="USD volume estimate is noisy; treat swings as indicative")

    series("miners_revenue", "Miner revenue", b_url + "miners-revenue?timespan=1year&format=json",
           lambda v: f"${v/1e6:,.1f}M/day",
           lambda c: "Miner economics improving" if c > 5 else ("Miner stress — watch for forced selling" if c < -15 else "Stable"))

    series("mempool", "Mempool backlog", b_url + "mempool-size?timespan=1year&format=json",
           lambda v: f"{v/1e6:,.1f} MB",
           lambda c: "Congested — high fee pressure" if c > 40 else ("Empty — low network demand" if c < -40 else "Normal"))

    # Mempool.space fees & difficulty
    try:
        f = _get("https://mempool.space/api/v1/fees/recommended")
        out.append(_ev("onchain.fees", "Recommended fee", f, f"{f.get('fastestFee')} sat/vB (fastest)",
                       "https://mempool.space/api/v1/fees/recommended", "onchain",
                       note="Cheap blockspace = low urgency" if f.get('fastestFee', 99) <= 3 else "Blockspace in demand"))
    except Exception as e:
        out.append(_ev("onchain.fees", "Recommended fee", None, "unavailable", "mempool.space", "onchain", note=str(type(e).__name__), confidence="low"))

    try:
        d = _get("https://mempool.space/api/v1/difficulty-adjustment")
        chg = d.get('difficultyChange', 0)
        out.append(_ev("onchain.difficulty", "Difficulty adjustment", d,
                       f"{chg:+.2f}% at next retarget ({d.get('progressPercent',0):.0f}% through epoch)",
                       "https://mempool.space/api/v1/difficulty-adjustment", "onchain",
                       note="Negative adjustment = hashrate leaving" if chg < -2 else "Hashrate stable or growing"))
    except Exception as e:
        out.append(_ev("onchain.difficulty", "Difficulty adjustment", None, "unavailable", "mempool.space", "onchain", confidence="low"))

    return out


# ---------------------------------------------------------------- Market & Global
def collect_market() -> list[Evidence]:
    out: list[Evidence] = []
    spot = None
    try:
        # Bitstamp spot ticker
        t = _get("https://www.bitstamp.net/api/v2/ticker/btcusd/")
        spot = float(t["last"])
        out.append(_ev("market.btc_usd", "BTC/USD", spot, f"${spot:,.0f}", "https://www.bitstamp.net/api/v2/ticker/btcusd/", "market", "Bitstamp spot"))
    except Exception:
        out.append(_ev("market.btc_usd", "BTC/USD", None, "unavailable", "bitstamp", "market", confidence="low"))

    # CoinGecko Global with Coinpaprika Fallback
    got_mcap = False
    try:
        d = _get("https://api.coingecko.com/api/v3/global", ttl_key="coingecko").get("data", {})
        mcap = d["total_market_cap"]["usd"]
        btc_dom = d["market_cap_percentage"]["btc"]
        chg24 = d.get("market_cap_change_percentage_24h_usd", 0.0)
        out.append(_ev("market.total_mcap", "Total crypto market cap", mcap,
                       f"${mcap/1e12:.2f}T  ({chg24:+.2f}% 24h)",
                       "https://api.coingecko.com/api/v3/global", "market", note=f"BTC dominance {btc_dom:.1f}%"))
        out.append(_ev("market.btc_dominance", "BTC dominance", btc_dom, f"{btc_dom:.1f}%",
                       "https://api.coingecko.com/api/v3/global", "market", note="Flight to quality within crypto"))
        got_mcap = True
    except Exception:
        pass

    if not got_mcap:
        try:
            d = _get("https://api.coinpaprika.com/v1/global", ttl_key="coingecko")
            mcap = d.get("market_cap_usd", 0)
            btc_dom = d.get("bitcoin_dominance_percentage", 0)
            chg24 = d.get("market_cap_change_24h", 0)
            out.append(_ev("market.total_mcap", "Total crypto market cap", mcap,
                           f"${mcap/1e12:.2f}T  ({chg24:+.2f}% 24h)",
                           "https://api.coinpaprika.com/v1/global", "market",
                           note=f"BTC dominance {btc_dom:.1f}% [fallback: Coinpaprika]", confidence="medium"))
            out.append(_ev("market.btc_dominance", "BTC dominance", btc_dom, f"{btc_dom:.1f}%",
                           "https://api.coinpaprika.com/v1/global", "market", confidence="medium"))
        except Exception:
            out.append(_ev("market.total_mcap", "Total crypto market cap", None, "unavailable", "coingecko+coinpaprika", "market", confidence="low"))

    # DeFiLlama TVL
    try:
        d = _get("https://api.llama.fi/v2/historicalChainTvl", ttl_key="onchain")
        cur = d[-1]["tvl"]
        wk = d[-8]["tvl"] if len(d) >= 8 else cur
        mo = d[-31]["tvl"] if len(d) >= 31 else cur
        chg_7d = (cur / wk - 1) * 100 if wk else 0
        chg_30d = (cur / mo - 1) * 100 if mo else 0
        out.append(_ev("market.tvl", "DeFi total value locked", cur,
                       f"${cur/1e9:.1f}B  ({chg_7d:+.1f}% 7d, {chg_30d:+.1f}% 30d)",
                       "https://api.llama.fi/v2/historicalChainTvl", "market",
                       note="Capital returning on-chain" if chg_30d > 5 else ("Capital leaving DeFi" if chg_30d < -5 else "Stable")))
    except Exception:
        out.append(_ev("market.tvl", "DeFi total value locked", None, "unavailable", "defillama", "market", confidence="low"))

    return out


# ---------------------------------------------------------------- Sentiment & Derivatives
def collect_sentiment_and_derivatives() -> list[Evidence]:
    out: list[Evidence] = []
    # Fear & Greed Index
    try:
        d = _get("https://api.alternative.me/fng/?limit=30")["data"]
        cur = int(d[0]["value"])
        wk = int(d[7]["value"])
        mo = int(d[29]["value"])
        cls_name = d[0].get("value_classification", "")
        out.append(_ev("sentiment.fng", "Fear & Greed index", cur,
                       f"{cur} ({cls_name}) — 7d {wk}, 30d {mo}",
                       "https://api.alternative.me/fng/", "sentiment",
                       note=("Extreme greed — risk of leverage flush" if cur >= 75 else
                             "Extreme fear — capitulation zone" if cur <= 25 else "Neutral/moderate positioning")))
    except Exception:
        out.append(_ev("sentiment.fng", "Fear & Greed index", None, "unavailable", "alternative.me", "sentiment", confidence="low"))

    # OKX BTC Perp Funding Rate
    try:
        d = _get("https://www.okx.com/api/v5/public/funding-rate?instId=BTC-USD-SWAP")["data"][0]
        fr = float(d["fundingRate"]) * 100
        out.append(_ev("derivative.funding", "BTC perp funding rate (OKX)", fr,
                       f"{fr:+.4f}% per 8h (~{fr*3*365:+.0f}% ann.)",
                       "https://www.okx.com/api/v5/public/funding-rate?instId=BTC-USD-SWAP", "derivative",
                       note=("Longs paying shorts — crowded long, squeeze risk" if fr > 0.02 else
                             "Shorts paying longs — crowded short, squeeze fuel" if fr < -0.005 else "Balanced positioning")))
    except Exception:
        out.append(_ev("derivative.funding", "BTC perp funding rate", None, "unavailable", "okx", "derivative", confidence="low"))

    # Polymarket Prediction Odds
    try:
        ms = _get("https://gamma-api.polymarket.com/markets?closed=false&limit=100&order=volumeNum&ascending=false")
        hits = {}
        for m in ms:
            q = (m.get("question") or "")
            if "bitcoin" in q.lower() or "btc" in q.lower():
                try:
                    p = json.loads(m["outcomePrices"])[0]
                    if any(s in q.lower() for s in ["100,000", "50,000", "all time high", "reach"]):
                        hits[q] = round(float(p) * 100, 1)
                except Exception:
                    continue
        if hits:
            disp = " | ".join(f"{k[:35]}...: {v}%" for k, v in list(hits.items())[:3])
            out.append(_ev("sentiment.polymarket", "Prediction-market odds", hits, disp,
                           "https://gamma-api.polymarket.com/", "sentiment", "Real money at risk"))
    except Exception:
        pass

    return out


# ---------------------------------------------------------------- Macro Indicators
def collect_macro() -> list[Evidence]:
    out: list[Evidence] = []
    base_url = "https://query1.finance.yahoo.com/v8/finance/chart/"
    items = [
        ("dxy", "US Dollar Index", "DX-Y.NYB", lambda v: f"{v:.2f}", "Strong dollar pressures crypto"),
        ("ust10y", "US 10-year yield", "%5ETNX", lambda v: f"{v:.3f}%", "Rising yields increase risk-free competition"),
        ("spy", "S&P 500 (SPY)", "SPY", lambda v: f"${v:.2f}", "Broader equity risk-on beta"),
        ("gold", "Gold (GLD)", "GLD", lambda v: f"${v:.2f}", "Safe haven comparison"),
    ]
    for key, label, sym, fmt_fn, note in items:
        try:
            d = _get(base_url + sym + "?range=3mo&interval=1d", ttl_key="macro")["chart"]["result"][0]
            closes = [x for x in d["indicators"]["quote"][0]["close"] if x is not None]
            cur = closes[-1]
            prev = closes[-22] if len(closes) > 22 else closes[0]
            chg = (cur / prev - 1) * 100 if prev else 0.0
            out.append(_ev(f"macro.{key}", label, cur, f"{fmt_fn(cur)}  ({chg:+.1f}% 30d)",
                           f"https://finance.yahoo.com/quote/{sym}", "macro", note=note))
        except Exception:
            out.append(_ev(f"macro.{key}", label, None, "unavailable", f"yahoo:{sym}", "macro", confidence="low"))
    return out


# ---------------------------------------------------------------- News & Catalyst Feeds
FEEDS = [
    ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
    ("Cointelegraph", "https://cointelegraph.com/rss"),
    ("The Block", "https://www.theblock.co/rss.xml"),
    ("Decrypt", "https://decrypt.co/feed"),
    ("Bitcoin Magazine", "https://bitcoinmagazine.com/feed"),
]
TOPICS = {
    "hack/exploit": ["hack", "exploit", "drained", "stolen", "breach", "rug"],
    "regulation": ["sec", "cftc", "regulat", "bill", "senate", "congress", "lawsuit", "ban"],
    "etf_flows": ["etf", "inflow", "outflow", "blackrock", "fidelity", "grayscale"],
    "macro_rates": ["fed", "rate", "inflation", "cpi", "yield", "treasury"],
    "exchange": ["binance", "coinbase", "okx", "bitget", "bybit", "listing", "delist"],
}


def collect_news() -> list[Evidence]:
    out: list[Evidence] = []
    category_counts: dict[str, int] = {k: 0 for k in TOPICS}
    total_headlines = 0

    for name, url in FEEDS:
        try:
            raw = _get(url, raw=True, ttl_key="news")
            root = ET.fromstring(raw)
            for item in root.findall(".//item")[:15]:
                title = (item.findtext("title") or "").lower()
                total_headlines += 1
                for cat, keywords in TOPICS.items():
                    if any(kw in title for kw in keywords):
                        category_counts[cat] += 1
        except Exception:
            continue

    summary_str = " · ".join(f"{k}: {v}" for k, v in category_counts.items() if v > 0)
    out.append(_ev(
        "news.summary", "News flow categories", category_counts,
        summary_str or "Quiet flow", "RSS multi-feed", "news",
        note=f"{total_headlines} headlines scanned across 5 feeds",
        confidence="high" if total_headlines > 10 else "medium"
    ))
    return out


# ---------------------------------------------------------------- Concurrent Master Ingestion
def collect_all_evidence() -> list[Evidence]:
    """Runs all 5 collector groups concurrently in worker threads for fast execution."""
    collectors = [
        collect_market,
        collect_onchain,
        collect_sentiment_and_derivatives,
        collect_macro,
        collect_news,
    ]
    all_ev: list[Evidence] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(c) for c in collectors]
        for f in concurrent.futures.as_completed(futures):
            try:
                ev_list = f.result()
                all_ev.extend(ev_list)
            except Exception:
                pass
    return all_ev
