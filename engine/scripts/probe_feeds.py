"""Live feed-health probe (M2).

Calls the *production* fetch paths for every wired data source and
records, per feed: ok/fail, latency, and a short detail (row counts,
freshness, evidence keys). This is the evidence behind
docs/FEED_HEALTH.md — the "18 dimensions" claim is only as good as
this report.

Run from engine/:
    python scripts/probe_feeds.py --json-out feed_health.json --md-out FEED_HEALTH.md

Exit code is 0 whenever the probe itself ran (a dead feed is data, not
a probe crash). Probe failures are recorded per-feed in the report.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

BONK_MINT = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"  # well-known public token, already used in code/tests


def _candle_detail(df) -> dict:
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    last_ts = int(df["timestamp"].iloc[-1]) if len(df) else 0
    return {
        "rows": int(len(df)),
        "last_close": float(df["close"].iloc[-1]) if len(df) else None,
        "last_bar_age_min": round((now_ms - last_ts) / 60000.0, 1) if last_ts else None,
    }


def _evidence_detail(ev_list) -> dict:
    return {
        "items": len(ev_list),
        "keys": [e.key for e in ev_list][:40],
        "with_as_of": sum(1 for e in ev_list if getattr(e, "as_of", None)),
        "sources": sorted({str(getattr(e, "source", "")) for e in ev_list})[:8],
    }


def build_probes() -> list[tuple[str, callable]]:
    probes: list[tuple[str, callable]] = []

    def candles_bitget():
        from s3ntinel.core.market_data import fetch_bitget_candles
        return _candle_detail(fetch_bitget_candles(symbol="BTCUSDT", granularity="1h", limit=5))

    def candles_okx():
        # OKX replaced Binance as the second confirmation source in M2.1
        # (api.binance.com geo-blocks hosted runners with HTTP 451).
        from s3ntinel.core.market_data import fetch_okx_candles
        return _candle_detail(fetch_okx_candles(symbol="BTCUSDT", interval="1h", limit=5))

    def candles_confirmed_pair():
        from s3ntinel.core.market_data import fetch_confirmed_candles
        _df, meta = fetch_confirmed_candles(symbol="BTCUSDT", timeframe="1h", limit=20)
        return meta

    def collector(fn_name):
        def _run():
            import importlib
            mod = importlib.import_module("s3ntinel.core.collectors")
            return _evidence_detail(getattr(mod, fn_name)())
        return _run

    def meme_trending():
        from s3ntinel.modes.sniper.hunter import fetch_latest_dex_tokens
        tokens = fetch_latest_dex_tokens(limit=5)
        if len(tokens) == 0:
            raise RuntimeError("dexscreener trending returned 0 tokens (empty/blocked response)")
        return {"tokens": len(tokens)}

    def meme_rugcheck():
        from s3ntinel.modes.sniper.scanner import scan_onchain_token
        rep = scan_onchain_token(BONK_MINT)
        # Healthy = RugCheck's report actually carried both authority
        # fields (renounced-null counts as verified; absent/unreachable
        # does not). The pre-M2.1 probe checked a nonexistent
        # `authority_state` attribute, so it reported FAIL forever
        # regardless of feed health — fixed to the real report field.
        if not getattr(rep, "authorities_verified", False):
            flags = "; ".join((getattr(rep, "red_flags", []) or [])[:2])
            raise RuntimeError(f"rugcheck authorities unverified (fail-closed): {flags or 'no diagnostic flags'}")
        return {
            "symbol": getattr(rep, "symbol", None),
            "risk_score": getattr(rep, "risk_score", None),
            "liquidity_usd": getattr(rep, "liquidity_usd", None),
            "authorities_verified": True,
            "mint_authority": getattr(rep, "mint_authority", None),
            "freeze_authority": getattr(rep, "freeze_authority", None),
        }

    def derivatives_probe(kind):
        # E2 probe-gated feeds: OK only when the production parser
        # reads a live payload. A FAIL row keeps that venue's depth
        # evidence unavailable (fail closed) until the shape is fixed.
        def _probe():
            from s3ntinel.core.collectors import _get
            from s3ntinel.execution.venues import (
                INSTRUMENTS, aggregate_liquidations,
                parse_bitget_v3_liquidations, parse_bitget_v3_open_interest,
                parse_okx_ctval, parse_okx_liquidations,
                parse_okx_open_interest)
            inst = INSTRUMENTS["BTC"]
            if kind == "bitget_open_interest":
                v = parse_bitget_v3_open_interest(_get(
                    "https://api.bitget.com/api/v3/market/open-interest"
                    f"?category=USDT-FUTURES&symbol={inst['bitget']}"))
                if v is None or v <= 0:
                    raise RuntimeError("bitget v3 OI unparseable")
                return {"open_interest_base": v}
            if kind == "okx_open_interest":
                v = parse_okx_open_interest(_get(
                    "https://www.okx.com/api/v5/rubik/stat/contracts/open-interest"
                    f"?instId={inst['okx_perp']}"))
                if v is None or v <= 0:
                    raise RuntimeError("okx OI unparseable")
                return {"open_interest_usd": v}
            if kind == "bitget_liquidations":
                rows, ok = parse_bitget_v3_liquidations(_get(
                    "https://api.bitget.com/api/v3/market/liquidations"
                    f"?category=USDT-FUTURES&symbol={inst['bitget']}&limit=100"))
                if not ok:
                    raise RuntimeError("bitget v3 liquidations shape unparseable")
                return {"rows": len(rows), "aggregate_24h": aggregate_liquidations(rows)}
            if kind == "okx_liquidations":
                ctval = parse_okx_ctval(_get(
                    "https://www.okx.com/api/v5/public/instruments"
                    f"?instType=SWAP&instId={inst['okx_perp']}"), inst["okx_perp"])
                if ctval is None:
                    raise RuntimeError("okx ctVal unparseable")
                rows, ok = parse_okx_liquidations(_get(
                    "https://www.okx.com/api/v5/public/liquidation-orders"
                    f"?instType=SWAP&instId={inst['okx_perp']}&limit=100"), ctval)
                if not ok:
                    raise RuntimeError("okx liquidation-orders shape unparseable")
                return {"rows": len(rows), "aggregate_24h": aggregate_liquidations(rows)}
            raise RuntimeError(f"unknown derivatives probe {kind}")
        return _probe

    def announce_probe(venue):
        # M6.0 venue verification: OK only when an official-domain
        # endpoint returns a parseable announcement list. A FAIL row
        # keeps that venue disabled in the listing watcher (fail closed).
        def _probe():
            from s3ntinel.modes.listing.announcements import probe_venue
            return probe_venue(venue)
        return _probe

    probes += [
        ("announce.binance_official", announce_probe("binance")),
        ("announce.bitget_official", announce_probe("bitget")),
        ("announce.okx_official", announce_probe("okx")),
        ("candles.bitget_spot_1h", candles_bitget),
        ("candles.okx_spot_1h", candles_okx),
        ("candles.confirmed_pair_btc", candles_confirmed_pair),
        ("collectors.market", collector("collect_market")),
        ("collectors.onchain", collector("collect_onchain")),
        ("collectors.sentiment_derivatives", collector("collect_sentiment_and_derivatives")),
        ("collectors.macro", collector("collect_macro")),
        ("collectors.news_rss", collector("collect_news")),
        ("derivatives.bitget_open_interest_btc", derivatives_probe("bitget_open_interest")),
        ("derivatives.okx_open_interest_btc", derivatives_probe("okx_open_interest")),
        ("derivatives.bitget_liquidations_btc", derivatives_probe("bitget_liquidations")),
        ("derivatives.okx_liquidations_btc", derivatives_probe("okx_liquidations")),
        ("meme.dexscreener_trending", meme_trending),
        ("meme.rugcheck_report", meme_rugcheck),
    ]
    return probes


def run_probes() -> list[dict]:
    results: list[dict] = []
    for name, fn in build_probes():
        t0 = time.perf_counter()
        try:
            detail = fn()
            results.append({
                "name": name, "ok": True,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "detail": detail,
            })
        except Exception as e:  # dead feed is data, recorded honestly
            results.append({
                "name": name, "ok": False,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "error": f"{type(e).__name__}: {e}",
            })
    return results


def render_md(report: dict) -> str:
    lines = [
        "# Feed Health Report (M2)",
        "",
        f"Generated: {report['generated_at']} · "
        f"OK {report['ok_count']}/{report['total']} probes",
        "",
        "> Auto-generated by `engine/scripts/probe_feeds.py` via the Feed Health "
        "workflow. Do not hand-edit; re-run the probe instead.",
        "",
        "| Feed | Status | Latency | Detail / Error |",
        "|---|---|---|---|",
    ]
    for r in report["probes"]:
        status = "OK" if r["ok"] else "FAIL"
        detail = r.get("detail") if r["ok"] else r.get("error", "")
        text = json.dumps(detail, default=str)[:220].replace("|", "\\|")
        lines.append(f"| `{r['name']}` | {status} | {r['latency_ms']} ms | {text} |")
    lines.append("")
    lines.append("> Note: collectors run through the production disk cache (per-source TTLs);")
    lines.append("> fresh CI runners start cold, so CI artifacts are the true live check.")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Probe all wired live feeds and report health.")
    ap.add_argument("--json-out", default=None)
    ap.add_argument("--md-out", default=None)
    args = ap.parse_args()

    probes = run_probes()
    report = {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "total": len(probes),
        "ok_count": sum(1 for p in probes if p["ok"]),
        "probes": probes,
    }
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(report, indent=2, default=str))
    md = render_md(report)
    if args.md_out:
        Path(args.md_out).write_text(md)
    print(f"Feed probe: {report['ok_count']}/{report['total']} OK")
    for p in probes:
        print(f"  {'OK ' if p['ok'] else 'FAIL'} {p['name']} ({p['latency_ms']} ms)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
