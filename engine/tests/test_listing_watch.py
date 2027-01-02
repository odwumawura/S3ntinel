"""M6.0/M6.1 listing-watch tests: parsers, mapping, audit gate, shadow cycle.

All payloads are recorded-shape fixtures (Binance CMS catalogs/articles;
DexScreener search pairs; scanner reports via fakes). No live network:
the feed-health probe on GitHub-hosted runners is the live verification.
"""
import tempfile
import types
import unittest
from pathlib import Path

from s3ntinel.modes.listing.announcements import (
    Announcement,
    classify_kind,
    extract_contract,
    extract_symbol,
    parse_announcements,
)
from s3ntinel.modes.listing.mapping import select_pair
from s3ntinel.modes.listing.watcher import (
    CandidateLog,
    parse_listing_enabled,
    parse_min_liquidity,
    parse_poll_interval,
    parse_venues,
    run_cycle,
)

BONK_MINT = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"


def _binance_payload():
    return {
        "code": "000000", "success": True,
        "data": {"catalogs": [
            {"catalogId": 48, "articles": [
                {"code": "abc123", "title": "Binance Will List Bonk (BONK)",
                 "releaseDate": 1735689600000},
                {"code": "def456", "title": "Binance Will Delist XYZ Token",
                 "releaseDate": 1735600000000},
            ]},
        ]},
    }


def _pair(symbol, address, liquidity, chain="solana"):
    return {
        "chainId": chain, "priceUsd": "0.00002", "pairAddress": f"pair-{address[:6]}",
        "baseToken": {"name": symbol.title(), "symbol": symbol, "address": address},
        "quoteToken": {"name": "Wrapped SOL", "symbol": "SOL", "address": "So111"},
        "liquidity": {"usd": liquidity}, "dexId": "raydium",
    }


class _FakeJournal:
    def __init__(self):
        self.events = []

    def log(self, event_type, data):
        self.events.append((event_type, data))


def _report(**kw):
    base = dict(authorities_verified=True, is_honeypot=False, risk_score=10,
                liquidity_usd=50000.0, red_flags=[], green_flags=[])
    base.update(kw)
    return types.SimpleNamespace(**base)


class TestParsers(unittest.TestCase):
    def test_binance_catalogs_shape(self):
        anns = parse_announcements("binance", _binance_payload())
        self.assertEqual(len(anns), 2)
        self.assertEqual(anns[0].announcement_id, "abc123")
        self.assertIn("support/announcement/abc123", anns[0].url)
        self.assertIsNotNone(anns[0].published_at)

    def test_generic_nested_shape(self):
        payload = {"data": [{"announcementId": 7, "subject": "OKX will list FSV",
                             "publishTime": "2026-01-01T00:00:00Z"}]}
        anns = parse_announcements("okx", payload)
        self.assertEqual(len(anns), 1)
        self.assertEqual(anns[0].announcement_id, "7")

    def test_classify_kind(self):
        self.assertEqual(classify_kind("Binance Will List Bonk (BONK)"), "list")
        self.assertEqual(classify_kind("Binance Will Delist XYZ Token"), "delist")
        self.assertEqual(classify_kind("Scheduled System Maintenance"), "other")

    def test_classify_help_articles_are_other(self):
        # Owner screenshot (2027-01-02): OKX support/help articles were
        # classified "list" because body prose contains "now available"
        # / "listing". Kind must be decided on the title (+ short venue
        # metadata), never article-body words.
        help_body = ("This feature is now available. Learn how listing "
                     "works and how lists are curated.")
        for title in (
            "How to take part in OKX's Season of Giving campaign",
            "OKX to support ZIL crypto migration",
            "How Deposit Bonuses work: from deposit to payout",
            "How to use Spot DCA bots on OKX",
            "How to use Recurring Buy Bots on OKX",
            "How to start your crypto journey on OKX in Europe",
            "How to buy your first Bitcoin on OKX in Europe",
        ):
            self.assertEqual(classify_kind(title, help_body), "other", title)
            self.assertEqual(classify_kind(title), "other", title)
        # Real announcements still classify by title.
        self.assertEqual(classify_kind("OKX Will List FOO (FOO/USDT)", help_body), "list")
        self.assertEqual(classify_kind("FOO/USDT Now Available for Trading"), "list")
        self.assertEqual(classify_kind("Binance to delist ABC", help_body), "delist")

    def test_extract_symbol(self):
        self.assertEqual(extract_symbol("Binance Will List Bonk (BONK)"), "Bonk")
        self.assertEqual(extract_symbol("New listing: FOO/USDT pair"), "FOO")
        self.assertIsNone(extract_symbol("Scheduled System Maintenance"))

    def test_extract_contract(self):
        found = extract_contract("Listing update", f"Contract: {BONK_MINT} end")
        self.assertEqual(found, BONK_MINT)
        self.assertIsNone(extract_contract("Binance Will List Bonk"))


class TestMapping(unittest.TestCase):
    def test_contract_match_beats_higher_liquidity_lookalike(self):
        pairs = [_pair("BONK", "FakeMint111", 9_000_000),
                 _pair("BONK", BONK_MINT, 500_000)]
        sel = select_pair(pairs, symbol="BONK", contract=BONK_MINT)
        self.assertEqual(sel["mint"], BONK_MINT)

    def test_symbol_match_picks_highest_liquidity_solana(self):
        pairs = [_pair("WIF", "MintA111", 100_000),
                 _pair("WIF", "MintB222", 900_000),
                 _pair("WIF", "MintC333", 5_000_000, chain="bsc")]
        sel = select_pair(pairs, symbol="wif")
        self.assertEqual(sel["mint"], "MintB222")  # BSC pair ignored

    def test_no_match_returns_none(self):
        self.assertIsNone(select_pair([], symbol="NOPE"))
        self.assertIsNone(select_pair([_pair("SOL", "So111", 1)], contract=BONK_MINT))


class TestConfigParsers(unittest.TestCase):
    def test_enabled_garbage_is_off(self):
        self.assertTrue(parse_listing_enabled("1"))
        self.assertFalse(parse_listing_enabled("maybe"))
        self.assertFalse(parse_listing_enabled(None))

    def test_poll_interval_clamped(self):
        self.assertEqual(parse_poll_interval("0"), 10)
        self.assertEqual(parse_poll_interval("99999"), 3600)
        self.assertEqual(parse_poll_interval("garbage"), 30)

    def test_min_liquidity_fallback(self):
        self.assertEqual(parse_min_liquidity("-5"), 10_000.0)
        self.assertEqual(parse_min_liquidity("25000"), 25_000.0)

    def test_venues_filtered_to_known(self):
        self.assertEqual(parse_venues("binance,kucoin,okx"), ["binance", "okx"])
        self.assertEqual(parse_venues("kucoin"), [])          # unknown-only ⇒ none (fail closed)
        self.assertEqual(parse_venues(None), ["binance", "bitget", "okx"])

    def test_venues_intent_tokens_and_blank(self):
        all_known = ["binance", "bitget", "okx"]
        self.assertEqual(parse_venues(""), all_known)         # blank ⇒ auto-pull defaults
        self.assertEqual(parse_venues("   "), all_known)      # whitespace-only ⇒ defaults
        self.assertEqual(parse_venues("all"), all_known)      # explicit intent token
        self.assertEqual(parse_venues("default"), all_known)
        self.assertEqual(parse_venues("*"), all_known)
        self.assertEqual(parse_venues("bitget, ALL"), all_known)


class TestShadowCycle(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.log = CandidateLog(Path(self.dir.name) / "candidates.jsonl")
        self.journal = _FakeJournal()
        self.cfg = {"enabled": True, "poll_interval_seconds": 30,
                    "min_liquidity_usd": 10_000.0, "venues": ["binance"]}

    def tearDown(self):
        self.dir.cleanup()

    def _cycle(self, anns, pairs, audit):
        return run_cycle(
            announce_fetch=lambda venue: (anns, "https://example.test/x"),
            pair_fetch=lambda q: pairs, audit=audit,
            log=self.log, journal_obj=self.journal, config=self.cfg)

    def test_happy_path_detect_map_audit_pass_and_dedupe(self):
        anns = [Announcement("binance", "abc123", "Binance Will List Bonk (BONK)")]
        audit_calls = []

        def audit(mint):
            audit_calls.append(mint)
            return _report()

        summary = self._cycle(anns, [_pair("BONK", BONK_MINT, 800_000)], audit)
        self.assertEqual(summary["detected"], 1)
        self.assertEqual(summary["audit_pass"], 1)
        events = [r["event"] for r in self.log.records()]
        self.assertEqual(events, ["DETECTED", "MAPPED", "AUDIT_PASS"])
        self.assertEqual(audit_calls, [BONK_MINT])
        self.assertIn("LISTING_CANDIDATE_DETECTED", [e for e, _ in self.journal.events])

        summary2 = self._cycle(anns, [_pair("BONK", BONK_MINT, 800_000)], audit)
        self.assertEqual(summary2["detected"], 0)  # dedupe across cycles
        self.assertEqual(len(self.log.records()), 3)

    def test_unmapped_never_audits(self):
        anns = [Announcement("binance", "x1", "Binance Will List Nope (NOPE)")]
        def audit(mint):  # pragma: no cover - must not be called
            raise AssertionError("audit called for unmapped candidate")
        summary = self._cycle(anns, [], audit)
        self.assertEqual(summary["unmapped"], 1)
        self.assertEqual([r["event"] for r in self.log.records()], ["DETECTED", "UNMAPPED"])

    def test_audit_blocks_honeypot_and_failures(self):
        anns = [Announcement("binance", "x2", "Binance Will List Evil (EVIL)")]
        summary = self._cycle(anns, [_pair("EVIL", "MintEvil111", 500_000)],
                              lambda mint: _report(is_honeypot=True, risk_score=90))
        self.assertEqual(summary["audit_block"], 1)
        last = self.log.records()[-1]
        self.assertEqual(last["event"], "AUDIT_BLOCK")
        self.assertIn("honeypot", last["reasons"])

        self.log = CandidateLog(Path(self.dir.name) / "c2.jsonl")
        def boom(mint):
            raise OSError("rugcheck down")
        summary = self._cycle(anns, [_pair("EVIL", "MintEvil111", 500_000)], boom)
        self.assertEqual(summary["audit_block"], 1)
        self.assertTrue(self.log.records()[-1]["reasons"][0].startswith("audit_failed"))

    def test_delist_logged_not_mapped(self):
        anns = [Announcement("binance", "d1", "Binance Will Delist Old (OLD)")]
        def pair_fetch(q):  # pragma: no cover - must not be called
            raise AssertionError("pair fetch called for delist")
        summary = run_cycle(
            announce_fetch=lambda v: (anns, "https://example.test/x"),
            pair_fetch=pair_fetch, audit=lambda m: _report(),
            log=self.log, journal_obj=self.journal, config=self.cfg)
        self.assertEqual(summary["ignored_kind"], 1)
        self.assertEqual([r["event"] for r in self.log.records()], ["DETECTED", "IGNORED_KIND"])

    def test_other_kind_never_journaled(self):
        # Hardening: "other" announcements (help articles) stay in the
        # candidate log only — journaling them rendered in the Journal
        # UI as "New listing announcement detected" (owner screenshot).
        anns = [Announcement("okx", "help1", "How to use Spot DCA bots on OKX",
                             excerpt="This feature is now available. Learn how listing works.")]
        summary = run_cycle(
            announce_fetch=lambda v: (anns, "https://example.test/x"),
            pair_fetch=lambda q: (_ for _ in ()).throw(AssertionError("pair fetch called")),
            audit=lambda m: _report(),
            log=self.log, journal_obj=self.journal,
            config={**self.cfg, "venues": ["okx"]})
        self.assertEqual(summary["detected"], 1)
        self.assertEqual(summary["ignored_kind"], 1)
        self.assertEqual(self.journal.events, [])
        self.assertEqual([r["event"] for r in self.log.records()],
                         ["DETECTED", "IGNORED_KIND"])

    def test_delist_is_journaled(self):
        anns = [Announcement("binance", "d2", "Binance Will Delist Old (OLD)")]
        run_cycle(
            announce_fetch=lambda v: (anns, "https://example.test/x"),
            pair_fetch=lambda q: (_ for _ in ()).throw(AssertionError("pair fetch called")),
            audit=lambda m: _report(),
            log=self.log, journal_obj=self.journal, config=self.cfg)
        kinds = [d.get("kind") for e, d in self.journal.events
                 if e == "LISTING_CANDIDATE_DETECTED"]
        self.assertEqual(kinds, ["delist"])

    def test_journal_seed_suppresses_restart_redetection(self):
        # After a redeploy the candidate log is empty (ephemeral disk)
        # but the journal is restored from Neon: ids already journaled
        # in a previous lifetime must not be re-detected/re-journaled.
        from s3ntinel.modes.listing import watcher as _watcher
        anns = [Announcement("binance", "abc123", "Binance Will List Bonk (BONK)")]
        with _mock.patch.object(_watcher, "_journal_seen_ids",
                                return_value={"binance:abc123"}):
            summary = run_cycle(
                announce_fetch=lambda v: (anns, "https://example.test/x"),
                pair_fetch=lambda q: [_pair("BONK", BONK_MINT, 800_000)],
                audit=lambda m: _report(),
                log=self.log, journal_obj=self.journal, config=self.cfg,
                seed_from_journal=True)
        self.assertEqual(summary["detected"], 0)
        self.assertEqual(self.journal.events, [])
        self.assertEqual(self.log.records(), [])

    def test_venue_failure_is_visible_and_writes_nothing(self):
        def bad_fetch(venue):
            raise RuntimeError("endpoint unverified")
        summary = run_cycle(announce_fetch=bad_fetch, pair_fetch=lambda q: [],
                            audit=lambda m: _report(), log=self.log,
                            journal_obj=self.journal, config=self.cfg)
        self.assertEqual(summary["venues_failed"], 1)
        self.assertEqual(summary["detected"], 0)
        self.assertEqual(self.log.records(), [])



import urllib.error as _urllib_error
from unittest import mock as _mock

from s3ntinel.modes.listing import announcements as _ann_mod
from s3ntinel.modes.listing.announcements import fetch_venue_announcements


def _bitget_payload():
    """Real Bitget v3 shape (live-fetched 2026-12-29, data.list schema)."""
    return {
        "code": "00000", "msg": "success", "requestTime": 1798549655402,
        "data": {"list": [
            {"annId": "12560603904558", "annDesc": "coin_listings",
             "annTitle": "Bitget spot copy trade now supports rBHE/USDT",
             "annType": "coin_listings", "annSubType": "copy_trading",
             "createdTime": "1798515660081", "language": "en_US",
             "annUrl": "https://www.bitget.com/en/support/articles/12560603904558"},
            {"annId": "12560603999999", "annDesc": "coin_listings",
             "annTitle": "Bitget Will List XYZ (XYZUSDT)",
             "annType": "coin_listings", "annSubType": "spot",
             "createdTime": "1798540000000", "language": "en_US",
             "annUrl": "https://www.bitget.com/en/support/articles/12560603999999"},
            {"annId": "12560603988888", "annDesc": "symbol_delisting",
             "annTitle": "Bitget to delist ABC/USDT trading pair",
             "annType": "symbol_delisting", "annSubType": "trading_pair_delisting",
             "createdTime": "1798530000000", "language": "en_US",
             "annUrl": "https://www.bitget.com/en/support/articles/12560603988888"},
        ], "cursor": "12560603904558"},
    }


class TestBitgetParser(unittest.TestCase):
    def test_official_v3_shape_and_kinds(self):
        anns = parse_announcements("bitget", _bitget_payload())
        self.assertEqual(len(anns), 3)
        self.assertEqual(anns[0].announcement_id, "12560603904558")
        self.assertIn("support/articles/12560603904558", anns[0].url)
        self.assertIsNotNone(anns[0].published_at)
        # copy-trading enablement is NOT a listing (real-feed trap)
        self.assertEqual(classify_kind(anns[0].title, anns[0].excerpt), "other")
        self.assertEqual(classify_kind(anns[1].title, anns[1].excerpt), "list")
        self.assertEqual(classify_kind(anns[2].title, anns[2].excerpt), "delist")
        self.assertEqual(extract_symbol(anns[1].title, anns[1].excerpt), "XYZ")

    def test_legacy_data_list_shape(self):
        payload = {"code": "00000", "data": [_bitget_payload()["data"]["list"][1]]}
        anns = parse_announcements("bitget", payload)
        self.assertEqual(len(anns), 1)
        self.assertEqual(anns[0].announcement_id, "12560603999999")

    def test_primary_candidate_is_official_docs_endpoint(self):
        first = _ann_mod.VENUE_ENDPOINTS["bitget"][0]
        self.assertIn("api.bitget.com/api/v3/public/annoucements", first["url"])
        self.assertIn("annType=coin_listings", first["url"])

    def test_fetch_falls_back_to_second_candidate(self):
        err = _urllib_error.HTTPError("https://api.bitget.com/x", 404, "Not Found", {}, None)
        with _mock.patch.object(_ann_mod, "_http_json",
                                side_effect=[err, _bitget_payload()]) as mock_http:
            anns, endpoint = fetch_venue_announcements("bitget")
        self.assertEqual(len(anns), 3)
        self.assertEqual(endpoint, _ann_mod.VENUE_ENDPOINTS["bitget"][1]["url"])
        self.assertEqual(mock_http.call_count, 2)

class TestListingNotifications(unittest.TestCase):
    def test_other_kind_rows_never_render_as_listing(self):
        # Historical flood rows (kind=other help articles) already in
        # the journal must not surface as "New listing detected".
        from s3ntinel.execution.notifications import build_notifications

        def row(kind, title):
            return {"timestamp": "2027-01-02T00:18:00Z",
                    "event": "LISTING_CANDIDATE_DETECTED",
                    "data": {"kind": kind, "venue": "okx", "title": title,
                             "symbol": "FOO", "candidate_id": f"okx:{title[:4]}"}}

        entries = [
            row("other", "How to use Spot DCA bots on OKX"),
            row("list", "OKX Will List FOO (FOO/USDT)"),
            row("delist", "OKX Will Delist BAR (BAR/USDT)"),
        ]
        notes = build_notifications(entries, set())
        titles = [n["title"] for n in notes]
        self.assertEqual(len(notes), 2)
        self.assertTrue(any(t.startswith("New listing detected") for t in titles))
        self.assertTrue(any(t.startswith("Delisting detected") for t in titles))
        self.assertFalse(any("DCA" in t for t in titles))


class TestCandidateLogHardening(unittest.TestCase):
    def test_records_tolerate_invalid_utf8(self):
        # A torn multibyte char (concurrent append) must degrade that
        # line, not raise UnicodeDecodeError (not an OSError) and
        # wedge every status read.
        import json as _json
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.jsonl"
            good = _json.dumps({"event": "DETECTED",
                                "candidate_id": "binance:x"})
            p.write_bytes(b"\xff\xfe torn\n" + good.encode() + b"\n")
            recs = CandidateLog(p).records()
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["candidate_id"], "binance:x")


class TestStatusPayloadListingWatch(unittest.TestCase):
    """Regression (owner screenshots, 2026-12-31): the dashboard reads
    listing_watch from /api/status, but that payload never carried a
    live block — the Listing page showed 'No venues configured' /
    'none recorded yet' forever while /api/listing-watch/status
    (probed live) was perfectly healthy."""

    def setUp(self):
        import json
        import os
        import threading
        import urllib.request
        from http.server import HTTPServer
        from unittest import mock

        from s3ntinel import api as _api
        from s3ntinel.config import settings as _settings
        from s3ntinel.modes.listing import watcher as _watcher

        self._json = json
        self._urllib_request = urllib.request
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.log_path = root / "candidates.jsonl"
        CandidateLog(self.log_path).append({
            "event": "DETECTED", "candidate_id": "binance:abc123",
            "venue": "binance", "kind": "list",
            "title": "Binance Will List X (X)", "url": "https://x.example/a",
            "published_at": None, "symbol": "X", "contract": None,
        })
        env = dict(os.environ)
        env.pop("EXECUTION_MODE", None)
        env["LISTING_VENUES"] = "binance,bitget,okx"
        env["LISTING_WATCH_ENABLED"] = "true"
        self._patches = [
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch.object(_settings, "output_dir", root),
            mock.patch.object(_watcher, "DEFAULT_LOG_PATH", self.log_path),
            mock.patch("s3ntinel.execution.operating_mode._state_path",
                       return_value=root / "op.json"),
            mock.patch.object(_api, "get_engine_state",
                              return_value={"kill_switch": False}),
        ]
        for p in self._patches:
            p.start()
        self.addCleanup(self._stop_patches)
        self.server = HTTPServer(("127.0.0.1", 0), _api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)
        self.thread.start()
        self.addCleanup(self._stop_server)

    def _stop_patches(self):
        for p in self._patches:
            p.stop()

    def _stop_server(self):
        self.server.shutdown()
        self.server.server_close()

    def _get(self, path):
        with self._urllib_request.urlopen(
                f"http://127.0.0.1:{self.port}{path}") as resp:
            return self._json.loads(resp.read().decode("utf-8"))

    def test_status_carries_live_listing_watch(self):
        body = self._get("/api/status")
        lw = body.get("listing_watch") or {}
        self.assertEqual(lw.get("venues"), ["binance", "bitget", "okx"])
        self.assertTrue(lw.get("enabled"))
        recent = lw.get("recent_candidates") or []
        self.assertEqual(len(recent), 1)
        self.assertEqual(recent[0]["candidate_id"], "binance:abc123")
        self.assertIn("paper_positions", lw)

    def test_health_carries_recent_candidates(self):
        body = self._get("/api/system/health")
        lw = body.get("listing_watch") or {}
        self.assertEqual(lw.get("venues"), ["binance", "bitget", "okx"])
        self.assertEqual(len(lw.get("recent_candidates") or []), 1)


if __name__ == "__main__":
    unittest.main()
