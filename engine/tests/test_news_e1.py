import unittest
from datetime import datetime, timezone
from unittest import mock

from s3ntinel.core import collectors

NOW = datetime(2026, 12, 31, 17, 0, tzinfo=timezone.utc).timestamp()


def _rss(items):
    body = "".join(
        f"<item><title>{t}</title><link>{link}</link>"
        f"<description>{d}</description><pubDate>{p}</pubDate></item>"
        for t, link, d, p in items)
    return f'<?xml version="1.0"?><rss version="2.0"><channel>{body}</channel></rss>'.encode()


FRESH = "Thu, 31 Dec 2026 16:00:00 GMT"
STALE = "Wed, 01 Jan 2020 00:00:00 GMT"
FUTURE = "Fri, 01 Jan 2027 17:00:00 GMT"


def _collect(payload_by_feed):
    """payload_by_feed: url -> bytes | Exception. Unknown urls raise."""
    def fake_get(url, raw=False, ttl_key="default", **kw):
        v = payload_by_feed[url]
        if isinstance(v, Exception):
            raise v
        return v
    with mock.patch.object(collectors, "_get", fake_get):
        return collectors.collect_news(now_ts=NOW)


def _by_key(evs):
    return {e.key: e for e in evs}


class TestNewsE1(unittest.TestCase):
    def test_classify_boundaries_and_description(self):
        # Pre-E1 substring matching flagged "second"/"sectors" as SEC.
        tags = collectors.classify_headline("BlackRock inflow amid second thoughts")
        self.assertNotIn("regulation", tags["topics"])
        self.assertIn("etf_flows", tags["topics"])
        tags = collectors.classify_headline("SEC charges exchange", "Bitcoin falls")
        self.assertIn("regulation", tags["topics"])
        self.assertIn("BTC", tags["assets"])
        # Description (not just title) drives comprehension.
        tags = collectors.classify_headline("Markets steady", "Fed rate cut expected")
        self.assertIn("macro_rates", tags["topics"])

    def test_stale_and_future_excluded_undated_kept(self):
        payload = _rss([
            ("Fresh ETF inflow story", "https://x/1", "BlackRock buying", FRESH),
            ("Ancient hack story", "https://x/2", "exchange drained", STALE),
            ("Tomorrow listing story", "https://x/3", "Binance listing", FUTURE),
            ("Undated Solana story", "https://x/4", "Solana upgrade", ""),
        ])
        evs = _by_key(_collect({u: payload for _, u, _ in collectors.FEEDS}))
        summary = evs["news.summary"]
        self.assertEqual(summary.value["etf_flows"], 1)
        self.assertEqual(summary.value["hack/exploit"], 0)
        self.assertEqual(summary.value["exchange"], 0)
        headlines = evs["news.headlines"].value
        self.assertEqual(headlines["fresh_items"], 2)
        self.assertEqual(headlines["stale_excluded"], 5)  # same payload x5 feeds
        undated = [i for i in headlines["items"] if i["title"].startswith("Undated")]
        self.assertEqual(len(undated), 1)
        self.assertIsNone(undated[0]["published_at"])

    def test_dedupe_and_corroboration_across_feeds(self):
        a = _rss([("Bitcoin ETF inflow hits record", "https://x/same", "d", FRESH)])
        b = _rss([("Bitcoin ETF inflow hits record!", "", "d", FRESH)])
        feeds = {collectors.FEEDS[0][1]: a, collectors.FEEDS[1][1]: b}
        for _, u, _t in collectors.FEEDS[2:]:
            feeds[u] = OSError("down")
        evs = _by_key(_collect(feeds))
        items = evs["news.headlines"].value["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["corroboration"], 2)
        self.assertEqual(evs["news.summary"].value["etf_flows"], 1)
        self.assertEqual(evs["news.summary"].confidence, "medium")  # 2/5 feeds

    def test_all_feeds_fail_is_unavailable_not_quiet(self):
        evs = _by_key(_collect({u: OSError("down") for _, u, _ in collectors.FEEDS}))
        for key in ("news.summary", "news.headlines"):
            self.assertIsNone(evs[key].value)
            self.assertEqual(evs[key].display, "unavailable")
            self.assertEqual(evs[key].confidence, "low")

    def test_malformed_and_oversized_feeds_counted_failed(self):
        good = _rss([("Fresh story", "https://x/1", "d", FRESH)])
        feeds = {u: good for _, u, _ in collectors.FEEDS}
        feeds[collectors.FEEDS[0][1]] = b"<rss><channel><item>broken"
        feeds[collectors.FEEDS[1][1]] = b"x" * (collectors.NEWS_MAX_FEED_BYTES + 1)
        evs = _by_key(_collect(feeds))
        stats = evs["news.headlines"].value["feeds"]
        self.assertFalse(stats["CoinDesk"]["ok"])
        self.assertEqual(stats["CoinDesk"]["error"], "ParseError")
        self.assertFalse(stats["Cointelegraph"]["ok"])
        self.assertEqual(stats["Cointelegraph"]["error"], "ValueError")
        self.assertEqual(evs["news.headlines"].value["fresh_items"], 1)

    def test_headlines_sorted_and_capped(self):
        items = [(f"Story {i:02d} bitcoin", f"https://x/{i}", "d", FRESH)
                 for i in range(12)]
        payload = _rss(items)
        evs = _by_key(_collect({u: payload for _, u, _ in collectors.FEEDS}))
        top = evs["news.headlines"].value["items"]
        self.assertEqual(len(top), collectors.NEWS_HEADLINE_LIMIT)
        scores = [i["score"] for i in top]
        self.assertEqual(scores, sorted(scores, reverse=True))

    # --- hardening (reproduce-first audit of the E1 diff) ---
    def test_nan_clock_falls_back_to_wall_time(self):
        payload = _rss([("Fresh bitcoin story", "https://x/1", "d", FRESH)])
        import json as _json
        for bad_clock in (float("nan"), float("inf"), True, "junk"):
            with mock.patch.object(collectors, "_get", lambda u, **kw: payload):
                evs = {e.key: e for e in collectors.collect_news(now_ts=bad_clock)}
            items = evs["news.headlines"].value["items"]
            self.assertEqual(len(items), 1, bad_clock)
            self.assertTrue(items[0]["age_hours"] >= 0, bad_clock)
            # No NaN may leak into evidence values (strict JSON).
            _json.dumps(evs["news.headlines"].value, allow_nan=False)

    def test_dtd_entity_payload_feed_fails_closed(self):
        evil = (b'<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY x "boom">]>'
                b'<rss version="2.0"><channel><item><title>&x; bitcoin</title>'
                b'<link>https://x/1</link></item></channel></rss>')
        with self.assertRaises(ValueError):
            collectors.parse_feed_items(evil, "Src", 0.5)

    def test_symbol_only_titles_do_not_merge(self):
        payload = _rss([
            ("!!!", "https://x/1", "bitcoin", FRESH),
            ("???", "https://x/2", "ethereum", FRESH),
        ])
        evs = _by_key(_collect({u: payload for _, u, _ in collectors.FEEDS}))
        self.assertEqual(evs["news.headlines"].value["fresh_items"], 2)

    def test_parse_feed_items_strips_html_and_dates(self):
        payload = _rss([("A &lt;b&gt;bold&lt;/b&gt; title", "https://x/1",
                         "<p>Fed <b>hike</b> talk</p>", FRESH)])
        items = collectors.parse_feed_items(payload, "Src", 0.5)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["description"], "Fed hike talk")
        self.assertIsNotNone(items[0]["published_at"])
        tags = collectors.classify_headline(items[0]["title"], items[0]["description"])
        self.assertIn("macro_rates", tags["topics"])


if __name__ == "__main__":
    unittest.main()
