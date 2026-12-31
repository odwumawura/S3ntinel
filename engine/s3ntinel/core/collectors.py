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

    # E2 derivatives depth: open interest + liquidations (evidence
    # only -- probe-gated, never wired into signal/risk law here).
    try:
        out.extend(_derivatives_depth_evidence())
    except Exception:
        pass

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


# ---------------------------------------------------------------- Derivatives Depth (E2)
def _fmt_usd(v: Any) -> str:
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return "—"
    if abs(v) >= 1e9:
        return f"${v / 1e9:.2f}B"
    if abs(v) >= 1e6:
        return f"${v / 1e6:.1f}M"
    return f"${v:,.0f}"


def _depth_oi_evidence(base: str):
    from s3ntinel.execution.venues import (
        INSTRUMENTS, parse_bitget_v3_open_interest, parse_okx_last,
        parse_okx_open_interest)
    key = f"derivative.open_interest_{base.lower()}"
    label = f"{base} open interest"
    okx_usd = bitget_usd = None
    inst = INSTRUMENTS[base]
    try:
        okx_usd = parse_okx_open_interest(_get(
            "https://www.okx.com/api/v5/rubik/stat/contracts/open-interest"
            f"?instId={inst['okx_perp']}"))
    except Exception:
        okx_usd = None
    # Negative/zero OI is a malformed payload, not data (hardening).
    if okx_usd is not None and not (okx_usd > 0):
        okx_usd = None
    try:
        base_oi = parse_bitget_v3_open_interest(_get(
            "https://api.bitget.com/api/v3/market/open-interest"
            f"?category=USDT-FUTURES&symbol={inst['bitget']}"))
        if base_oi is not None:
            px = parse_okx_last(_get(
                "https://www.okx.com/api/v5/market/ticker"
                f"?instId={inst['okx_perp']}"))
            if px is not None and px > 0:
                converted = base_oi * px
                if _math.isfinite(converted) and converted > 0:
                    bitget_usd = round(converted, 2)
    except Exception:
        bitget_usd = None
    if okx_usd is None and bitget_usd is None:
        return _ev(key, label, None, "unavailable", "okx+bitget", "derivative",
                   note="open interest unparseable on both venues", confidence="low")
    value = {"okx_usd": okx_usd, "bitget_usd": bitget_usd,
             "unit": "USD notional, per venue (not summed)"}
    display = f"OKX {_fmt_usd(okx_usd)} · Bitget {_fmt_usd(bitget_usd)}"
    return _ev(key, label, value, display, "okx+bitget", "derivative",
               note="Per-venue OI (venues differ); Bitget base-coin OI "
                    "converted at OKX perp last",
               confidence="high" if (okx_usd is not None and bitget_usd is not None) else "medium")


def _depth_liquidations_evidence(base: str):
    from s3ntinel.execution.venues import (
        INSTRUMENTS, aggregate_liquidations, parse_bitget_v3_liquidations,
        parse_okx_ctval, parse_okx_liquidations)
    key = f"derivative.liquidations_{base.lower()}"
    label = f"{base} liquidations (24h sampled)"
    inst = INSTRUMENTS[base]
    bitget_agg = okx_agg = None
    try:
        rows, ok = parse_bitget_v3_liquidations(_get(
            "https://api.bitget.com/api/v3/market/liquidations"
            f"?category=USDT-FUTURES&symbol={inst['bitget']}&limit=100"))
        if ok:
            bitget_agg = aggregate_liquidations(rows)
    except Exception:
        bitget_agg = None
    try:
        ctval = parse_okx_ctval(_get(
            "https://www.okx.com/api/v5/public/instruments"
            f"?instType=SWAP&instId={inst['okx_perp']}"), inst["okx_perp"])
        rows, ok = parse_okx_liquidations(_get(
            "https://www.okx.com/api/v5/public/liquidation-orders"
            f"?instType=SWAP&instId={inst['okx_perp']}&limit=100"), ctval)
        if ok:
            okx_agg = aggregate_liquidations(rows)
    except Exception:
        okx_agg = None
    if bitget_agg is None and okx_agg is None:
        return _ev(key, label, None, "unavailable", "bitget+okx", "derivative",
                   note="liquidations unparseable on both venues", confidence="low")
    value = {"window_hours": 24, "bitget": bitget_agg, "okx": okx_agg,
             "side_semantics": "Bitget side=position (buy=long liq, docs); "
                               "OKX side=forced order (sell=long liq)"}
    primary_name, primary = (("Bitget", bitget_agg) if bitget_agg is not None
                             else ("OKX", okx_agg))
    display = (f"{primary_name} {_fmt_usd(primary['total_usd'])} sampled 24h "
               f"(L {_fmt_usd(primary['long_usd'])} / S {_fmt_usd(primary['short_usd'])}, "
               f"{primary['count']} events)")
    return _ev(key, label, value, display, "bitget+okx", "derivative",
               note="Sampled newest-first window anchored at newest event; "
                    "cascade signature input, evidence only",
               confidence="high" if bitget_agg is not None else "medium")


def _derivatives_depth_evidence() -> list[Evidence]:
    out: list[Evidence] = []
    for base in ("BTC", "ETH"):
        for helper in (_depth_oi_evidence, _depth_liquidations_evidence):
            try:
                out.append(helper(base))
            except Exception as e:
                out.append(_ev(f"derivative.depth_{base.lower()}", f"{base} derivatives depth",
                               None, "unavailable", "okx+bitget", "derivative",
                               note=type(e).__name__, confidence="low"))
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
# Phase E1 (vision §14): comprehension over title+description with a
# freshness window, cross-feed dedupe/corroboration, and per-source
# trust priors. Honest labelling: the trust prior per feed is an
# EDITORIAL prior (source type/reputation), not a measured accuracy
# score; corroboration (same story on independent feeds) is measured
# live. Fail-closed: if no feed parses, news is unavailable (value
# None, confidence low) -- never "quiet flow" invented from zero feeds.
import html as _html
import math as _math
import re as _re
from email.utils import parsedate_to_datetime as _parsedate

# (name, url, trust_prior 0..1 -- editorial prior, see above)
FEEDS = [
    ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/", 0.80),
    ("Cointelegraph", "https://cointelegraph.com/rss", 0.65),
    ("The Block", "https://www.theblock.co/rss.xml", 0.85),
    ("Decrypt", "https://decrypt.co/feed", 0.70),
    ("Bitcoin Magazine", "https://bitcoinmagazine.com/feed", 0.70),
]
# Topic patterns are boundary-aware regexes over title+description.
# (The pre-E1 substring match flagged "second"/"sectors" as SEC
# regulation and ignored descriptions entirely.)
TOPIC_PATTERNS = {
    "hack/exploit": [r"\bhack\w*", r"\bexploit\w*", r"\bdrained\b", r"\bstolen\b",
                     r"\bbreach\w*", r"\brug\b", r"\brugged\b"],
    "regulation": [r"\bsec\b", r"\bcftc\b", r"\bregulat\w*", r"\bbill\b",
                   r"\bsenate\b", r"\bcongress\w*", r"\blawsuit\w*", r"\bban(s|ned)?\b"],
    "etf_flows": [r"\betf\b", r"\binflows?\b", r"\boutflows?\b", r"\bblackrock\b",
                  r"\bfidelity\b", r"\bgrayscale\b"],
    "macro_rates": [r"\bfed\b", r"\bfederal reserve\b", r"\binflation\b", r"\bcpi\b",
                    r"\brate (cut|hike|decision)\b", r"\byield\w*", r"\btreasury\b",
                    r"\bpowell\b"],
    "exchange": [r"\bbinance\b", r"\bcoinbase\b", r"\bokx\b", r"\bbitget\b",
                 r"\bbybit\b", r"\blisting\b", r"\bdelist\w*"],
}
_TOPIC_RES = {k: [_re.compile(p) for p in ps] for k, ps in TOPIC_PATTERNS.items()}
ASSET_PATTERNS = {
    "BTC": r"\b(bitcoin|btc)\b",
    "ETH": r"\b(ethereum|ether|eth)\b",
    "SOL": r"\b(solana|sol)\b",
}
_ASSET_RES = {k: _re.compile(p) for k, p in ASSET_PATTERNS.items()}
TOPICS = {k: [p.strip(r"\b") for p in ps] for k, ps in TOPIC_PATTERNS.items()}

NEWS_FRESH_WINDOW_SECONDS = 72 * 3600
NEWS_MAX_FUTURE_SKEW_SECONDS = 3600
NEWS_PER_FEED_LIMIT = 25
NEWS_HEADLINE_LIMIT = 8
NEWS_MAX_FEED_BYTES = 2_000_000


def _news_text(raw):
    if not isinstance(raw, str):
        return ""
    txt = _re.sub(r"<[^>]+>", " ", raw)
    return _re.sub(r"\s+", " ", _html.unescape(txt)).strip()


def _news_pubdate(raw):
    if not isinstance(raw, str) or not raw.strip():
        return None
    txt = raw.strip()
    try:
        dt = _parsedate(txt)
    except (TypeError, ValueError):
        dt = None
    if dt is None:
        try:
            dt = datetime.fromisoformat(txt.replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _title_key(title):
    return _re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


def classify_headline(title, description=""):
    """Topic/asset tags for one headline (title + description)."""
    text = f"{title} {description}".lower()
    topics = [cat for cat, res in _TOPIC_RES.items()
              if any(r.search(text) for r in res)]
    assets = [a for a, r in _ASSET_RES.items() if r.search(text)]
    return {"topics": topics, "assets": assets}


def parse_feed_items(raw, source, trust_prior):
    """Parse one RSS payload into raw items. Raises on malformed XML
    or oversized payloads (caller counts the feed as failed)."""
    if isinstance(raw, str):
        raw = raw.encode("utf-8", "ignore")
    if not isinstance(raw, (bytes, bytearray)):
        raise ValueError("rss_not_bytes")
    if len(raw) > NEWS_MAX_FEED_BYTES:
        raise ValueError("rss_oversized")
    # DTD entity definitions enable expansion attacks from hostile
    # feeds; legitimate RSS never needs them -- fail the feed closed.
    if b"<!entity" in bytes(raw).lower():
        raise ValueError("rss_dtd_entity")
    root = ET.fromstring(bytes(raw))
    items = []

    def _elem_text(elem, tag):
        child = elem.find(tag)
        return "".join(child.itertext()) if child is not None else ""

    for item in root.findall(".//item")[:NEWS_PER_FEED_LIMIT]:
        title = _news_text(_elem_text(item, "title"))
        if not title:
            continue
        link = _elem_text(item, "link").strip()
        desc = _news_text(_elem_text(item, "description"))[:300]
        items.append({
            "title": title[:200],
            "link": link[:500],
            "description": desc,
            "source": source,
            "trust_prior": trust_prior,
            "published_at": _news_pubdate(item.findtext("pubDate")),
        })
    return items


def _news_score(item, corroboration, now_ts):
    score = float(item["trust_prior"])
    score += min(0.30, 0.15 * max(0, corroboration - 1))
    pub = item.get("published_at")
    if pub is None:
        score += 0.05  # undated: usable, freshness unknown
    else:
        age_h = max(0.0, (now_ts - pub.timestamp()) / 3600.0)
        score += 0.5 * (0.5 ** (age_h / 12.0))  # 12h half-life recency
    return round(score, 3)


def collect_news(now_ts=None):
    # Clock hygiene (D2 lesson): a NaN/bool/garbage now_ts poisons
    # every age comparison (NaN ages leak into JSON-illegal values).
    # Invalid clocks fall back to wall time rather than stamping.
    now = time.time()
    if now_ts is not None and not isinstance(now_ts, bool):
        try:
            candidate = float(now_ts)
        except (TypeError, ValueError, OverflowError):
            candidate = None
        if candidate is not None and _math.isfinite(candidate):
            now = candidate
    raw_items = []
    feed_stats = {}
    feeds_ok = 0
    for name, url, trust in FEEDS:
        try:
            items = parse_feed_items(_get(url, raw=True, ttl_key="news"), name, trust)
        except Exception as e:
            feed_stats[name] = {"ok": False, "trust_prior": trust, "items": 0,
                                "error": type(e).__name__}
            continue
        feeds_ok += 1
        feed_stats[name] = {"ok": True, "trust_prior": trust, "items": len(items)}
        raw_items.extend(items)

    if feeds_ok == 0:
        return [
            _ev("news.summary", "News flow categories", None, "unavailable",
                "RSS multi-feed", "news",
                note=f"0/{len(FEEDS)} feeds parsed -- news unknown, not quiet",
                confidence="low"),
            _ev("news.headlines", "Top headlines", None, "unavailable",
                "RSS multi-feed", "news",
                note="0 feeds parsed -- no headlines claimed", confidence="low"),
        ]

    # Freshness gate + dedupe (same link or same normalized title merges;
    # distinct sources on one story count as corroboration).
    fresh = []
    stale = future_skew = undated = 0
    by_key = {}
    for it in raw_items:
        pub = it["published_at"]
        if pub is None:
            undated += 1
        else:
            age_s = now - pub.timestamp()
            if age_s > NEWS_FRESH_WINDOW_SECONDS:
                stale += 1
                continue
            if age_s < -NEWS_MAX_FUTURE_SKEW_SECONDS:
                future_skew += 1
                continue
        link_key = ("link:" + it["link"].rstrip("/")) if it["link"] else ""
        _norm_title = _title_key(it["title"])
        title_key = ("title:" + _norm_title) if _norm_title else ""
        hit = by_key.get(link_key) if link_key else None
        if hit is None and title_key:
            hit = by_key.get(title_key)
        if hit is not None:
            hit["_sources"].add(it["source"])
            hit["_dup"] = hit.get("_dup", 0) + 1
            continue
        rec = dict(it)
        rec["_sources"] = {it["source"]}
        rec["_dup"] = 0
        # Titles with no alphanumerics ("!!!") must not all merge
        # into one phantom story -- give them unique keys.
        by_key[link_key or title_key or f"idx:{len(fresh)}"] = rec
        if link_key and title_key:
            by_key.setdefault(title_key, rec)
        fresh.append(rec)

    duplicates = sum(r.get("_dup", 0) for r in fresh)
    category_counts = {k: 0 for k in TOPICS}
    enriched = []
    for rec in fresh:
        tags = classify_headline(rec["title"], rec["description"])
        for topic in tags["topics"]:
            category_counts[topic] += 1
        pub = rec["published_at"]
        enriched.append({
            "title": rec["title"][:160],
            "link": rec["link"],
            "source": rec["source"],
            "trust_prior": rec["trust_prior"],
            "published_at": pub.replace(microsecond=0).isoformat() if pub else None,
            "age_hours": round((now - pub.timestamp()) / 3600.0, 1) if pub else None,
            "topics": tags["topics"],
            "assets": tags["assets"],
            "corroboration": len(rec["_sources"]),
            "score": _news_score(rec, len(rec["_sources"]), now),
        })
    enriched.sort(key=lambda r: (-r["score"], r["title"]))
    top = enriched[:NEWS_HEADLINE_LIMIT]
    newest = max((r["published_at"] for r in enriched if r["published_at"]),
                 default=None)

    if feeds_ok >= 4 and len(fresh) >= 10:
        confidence = "high"
    elif feeds_ok >= 2:
        confidence = "medium"
    else:
        confidence = "low"

    summary_str = " · ".join(f"{k}: {v}" for k, v in category_counts.items() if v > 0)
    note = (f"{feeds_ok}/{len(FEEDS)} feeds OK · {len(fresh)} fresh items "
            f"({stale} stale, {future_skew} future-dated excluded; "
            f"{duplicates} duplicates merged; {undated} undated) · "
            "trust priors are editorial, corroboration measured live")
    return [
        _ev("news.summary", "News flow categories", category_counts,
            summary_str or "Quiet flow", "RSS multi-feed", "news",
            note=note, confidence=confidence, as_of=newest),
        _ev("news.headlines", "Top headlines",
            {"items": top, "feeds": feed_stats,
             "fresh_items": len(fresh), "stale_excluded": stale},
            (top[0]["title"][:80] if top else "Quiet flow"),
            "RSS multi-feed", "news",
            note=f"Top {len(top)} of {len(fresh)} fresh items by trust x "
                 "recency x corroboration",
            confidence=confidence, as_of=newest),
    ]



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
