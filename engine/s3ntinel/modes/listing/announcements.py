"""Official CEX announcement sources: endpoint candidates + parsers.

M6.0 discipline (spec §4): only official-domain endpoints may trigger.
Each venue's candidate list is probed live by the feed-health probe
(``probe_venue``); a venue whose candidates all fail stays disabled —
the watcher fails closed per venue and never guesses a trigger from
social/news sources (adversarial rule, spec §3).

Endpoint knowledge, honestly labelled:
- Binance: the public CMS article-list endpoint on www.binance.com
  (``/bapi/composite/v1/public/cms/article/list/query``) is the site's
  own announcement feed; parser targets its catalogs/articles shape
  defensively (also accepts flatter list shapes).
- OKX: verified live 2026-12-28 (feed probe OK, /api/v5/support/announcements).
- Bitget: official API-docs endpoint found 2026-12-29 —
  GET https://api.bitget.com/api/v3/public/annoucements (the docs'
  own spelling) with annType=coin_listings; live response shape
  confirmed (data.list[] of annId/annTitle/annUrl/annType/createdTime).
  The probe row re-verifies it from GitHub-hosted runners post-merge.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

UA = {"User-Agent": "S3ntinel-ListingWatch/1.0 (feed probe)"}
KNOWN_VENUES = ("binance", "bitget", "okx")

# Candidate endpoints per venue, tried in order. Public read-only calls
# on official exchange domains only.
VENUE_ENDPOINTS: dict[str, list[dict[str, Any]]] = {
    "binance": [
        {"url": "https://www.binance.com/bapi/composite/v1/public/cms/article/list/query",
         "method": "POST",
         "json": {"type": 1, "pageNo": 1, "pageSize": 20, "keyword": ""}},
        {"url": "https://www.binance.com/bapi/composite/v1/public/cms/article/list/query?type=1&pageNo=1&pageSize=20",
         "method": "GET", "json": None},
    ],
    "okx": [
        {"url": "https://www.okx.com/api/v5/support/announcements?locale=en_US",
         "method": "GET", "json": None},
        {"url": "https://www.okx.com/priapi/v1/support/announcements?locale=en_US",
         "method": "GET", "json": None},
    ],
    "bitget": [
        # Official docs endpoint (note Bitget's own "annoucements"
        # spelling in the v3 path). annType=coin_listings is the
        # purpose-built listings feed; subtypes: spot/futures/margin/
        # copy_trading (copy-trading items classify as "other").
        {"url": "https://api.bitget.com/api/v3/public/annoucements?language=en_US&annType=coin_listings&limit=10",
         "method": "GET", "json": None},
        {"url": "https://api.bitget.com/api/v3/public/announcements?language=en_US&limit=10",
         "method": "GET", "json": None},
    ],
}


@dataclass
class Announcement:
    venue: str
    announcement_id: str
    title: str
    url: str = ""
    published_at: str | None = None
    excerpt: str = ""


def _http_json(url: str, method: str = "GET", payload: Any = None,
               timeout: float = 10.0) -> Any:
    data = None
    headers = dict(UA)
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _norm_ts(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        ts = float(value)
        if ts > 1e12:  # milliseconds
            ts /= 1000.0
        try:
            return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
        except (OSError, OverflowError, ValueError):
            return None
    text = str(value).strip()
    return text or None


_TITLE_KEYS = ("title", "name", "subject", "headline", "annTitle")
_ID_KEYS = ("code", "articleId", "announcementId", "id", "annId")
_URL_KEYS = ("url", "link", "href", "annUrl")
_DATE_KEYS = ("releaseDate", "publishTime", "publishedAt", "ctime", "createdAt", "date", "createdTime")


def _first(d: dict, keys: tuple[str, ...]) -> Any:
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return None


def parse_binance_payload(payload: Any, venue: str = "binance") -> list[Announcement]:
    """Binance CMS shape: data.catalogs[].articles[] (defensive variants)."""
    out: list[Announcement] = []
    containers: list[dict] = []
    data = payload.get("data") if isinstance(payload, dict) else None
    if isinstance(data, dict):
        for cat in data.get("catalogs") or []:
            if isinstance(cat, dict):
                containers.extend(a for a in (cat.get("articles") or []) if isinstance(a, dict))
        containers.extend(a for a in (data.get("articles") or []) if isinstance(a, dict))
    elif isinstance(data, list):
        containers.extend(a for a in data if isinstance(a, dict))
    elif isinstance(payload, list):
        containers.extend(a for a in payload if isinstance(a, dict))
    for art in containers:
        title = str(_first(art, _TITLE_KEYS) or "").strip()
        code = _first(art, _ID_KEYS)
        if not title or code is None:
            continue
        url = str(_first(art, _URL_KEYS) or "")
        if not url and code:
            url = f"https://www.binance.com/en/support/announcement/{code}"
        out.append(Announcement(
            venue=venue, announcement_id=str(code), title=title, url=url,
            published_at=_norm_ts(_first(art, _DATE_KEYS)),
            excerpt=str(art.get("desc") or art.get("summary") or "")[:500],
        ))
    return out


def parse_generic_payload(payload: Any, venue: str) -> list[Announcement]:
    """Defensive extraction for venues without a confirmed shape.

    Walks nested lists/dicts collecting objects that carry a title-ish
    field plus an id or URL. Deterministic order, deduped by id.
    """
    found: list[Announcement] = []
    seen: set[str] = set()

    def walk(node: Any, depth: int = 0) -> None:
        if depth > 6:
            return
        if isinstance(node, list):
            for item in node:
                walk(item, depth + 1)
        elif isinstance(node, dict):
            title = _first(node, _TITLE_KEYS)
            ident = _first(node, _ID_KEYS)
            url = _first(node, _URL_KEYS)
            if isinstance(title, str) and title.strip() and (ident is not None or url):
                ann_id = str(ident if ident is not None else url)
                if ann_id not in seen:
                    seen.add(ann_id)
                    found.append(Announcement(
                        venue=venue, announcement_id=ann_id, title=title.strip(),
                        url=str(url or ""),
                        published_at=_norm_ts(_first(node, _DATE_KEYS)),
                        excerpt=str(node.get("desc") or node.get("summary")
                                    or node.get("content") or "")[:500],
                    ))
                return  # do not descend into an announcement object
            for value in node.values():
                walk(value, depth + 1)

    walk(payload)
    return found[:50]


def parse_bitget_payload(payload: Any, venue: str = "bitget") -> list[Announcement]:
    """Bitget v3 shape: data.list[] (Dec-2026 corrected schema; the
    legacy data[] list shape is also accepted). Excerpt carries
    annType/annSubType so classify_kind can route copy_trading items
    to "other" instead of treating them as listings."""
    out: list[Announcement] = []
    data = payload.get("data") if isinstance(payload, dict) else None
    items: list = []
    if isinstance(data, dict):
        items = [x for x in (data.get("list") or []) if isinstance(x, dict)]
    elif isinstance(data, list):
        items = [x for x in data if isinstance(x, dict)]
    elif isinstance(payload, list):
        items = [x for x in payload if isinstance(x, dict)]
    for art in items:
        title = str(art.get("annTitle") or "").strip()
        ann_id = art.get("annId") or art.get("annUrl")
        if not title or ann_id is None:
            continue
        excerpt = " ".join(str(art.get(k) or "") for k in ("annType", "annSubType")).strip()
        out.append(Announcement(
            venue=venue, announcement_id=str(ann_id), title=title,
            url=str(art.get("annUrl") or ""),
            published_at=_norm_ts(art.get("createdTime")),
            excerpt=excerpt[:500],
        ))
    return out


def parse_announcements(venue: str, payload: Any) -> list[Announcement]:
    if venue == "binance":
        anns = parse_binance_payload(payload, venue)
        return anns or parse_generic_payload(payload, venue)
    if venue == "bitget":
        anns = parse_bitget_payload(payload, venue)
        return anns or parse_generic_payload(payload, venue)
    return parse_generic_payload(payload, venue)


def fetch_venue_announcements(venue: str, timeout: float = 10.0) -> tuple[list[Announcement], str]:
    """Try the venue's candidate endpoints; first parseable list wins.

    Raises RuntimeError summarising per-candidate failures when none
    verify (venue disabled downstream — fail closed, never fabricate).
    """
    errors: list[str] = []
    for cand in VENUE_ENDPOINTS.get(venue, []):
        try:
            payload = _http_json(cand["url"], method=cand.get("method", "GET"),
                                 payload=cand.get("json"), timeout=timeout)
            anns = parse_announcements(venue, payload)
            if anns:
                return anns, cand["url"]
            errors.append(f"{cand['method']} {urllib.parse.urlparse(cand['url']).path}: empty/unparseable")
        except urllib.error.HTTPError as e:
            errors.append(f"{cand['method']} {urllib.parse.urlparse(cand['url']).path}: HTTP {e.code}")
        except Exception as e:
            errors.append(f"{cand['method']} {urllib.parse.urlparse(cand['url']).path}: {type(e).__name__}")
    raise RuntimeError(f"{venue} announcements unverified: " + "; ".join(errors)[:300])


def probe_venue(venue: str, timeout: float = 10.0) -> dict[str, Any]:
    """Feed-probe entry point: verified detail or RuntimeError (FAIL row)."""
    anns, endpoint = fetch_venue_announcements(venue, timeout=timeout)
    parsed = urllib.parse.urlparse(endpoint)
    latest = anns[0]
    return {
        "venue": venue,
        "endpoint": f"{parsed.scheme}://{parsed.netloc}{parsed.path}",
        "count": len(anns),
        "latest_title": latest.title[:160],
        "latest_published": latest.published_at,
        "kinds": {k: sum(1 for a in anns if classify_kind(a.title, a.excerpt) == k)
                  for k in ("list", "delist", "other")},
    }


_DELIST_WORDS = ("delist", "will remove", "ceasing", "suspend trading", "discontinue")
# Kind is decided on the TITLE (plus short venue metadata in excerpt,
# e.g. Bitget's annType strings). The previous implementation matched
# words like "now available"/"listing" anywhere in title+excerpt —
# help-article bodies contain those words constantly, so OKX support
# articles ("How to use Spot DCA bots…") classified as listings and
# flooded the journal (owner screenshot, 2027-01-02). Title-only list
# patterns keep real announcements ("will list", "listing of X",
# "now available for trading") while prose can't flip a title.
_LIST_TITLE_RE = re.compile(
    r"\b(will\s+list|to\s+list|listing|lists|listed|will\s+be\s+listed)\b"
    r"|\bnow\s+available\s+for\s+trading\b", re.IGNORECASE)
# Tutorial/help titles are never listing announcements, whatever
# words the body contains.
_HELP_TITLE_RE = re.compile(
    r"^\s*how\b|\bhow\s+to\b|\btutorial\b|\bbeginner'?s\s+guide\b", re.IGNORECASE)


def _short_meta(excerpt: str) -> str:
    """Venue metadata strings (Bitget annType/annSubType) are short;
    article-body excerpts are long prose. Only short excerpts count
    as metadata for kind routing."""
    text = str(excerpt or "")
    return text.lower() if len(text) <= 80 else ""


def classify_kind(title: str, excerpt: str = "") -> str:
    """list | delist | other — copy-trading notices first (they are
    enablements for already-listed tokens, not listings), then the
    tutorial/help guard, then delist (safety bias), then list.
    Decisions use the title plus short venue metadata only."""
    title_l = str(title or "").lower()
    meta = _short_meta(excerpt)
    if "copy trade" in title_l or "copy_trading" in title_l or "copy_trading" in meta:
        return "other"
    if _HELP_TITLE_RE.search(title_l):
        return "other"
    if any(w in title_l for w in _DELIST_WORDS) or "delist" in meta:
        return "delist"
    if _LIST_TITLE_RE.search(title_l):
        return "list"
    return "other"


_SYMBOL_PATTERNS = (
    re.compile(r"will list\s+([A-Za-z0-9]{2,20})", re.IGNORECASE),
    re.compile(r"to list\s+([A-Za-z0-9]{2,20})", re.IGNORECASE),
    re.compile(r"listing of\s+([A-Za-z0-9]{2,20})", re.IGNORECASE),
    re.compile(r"\(([A-Z0-9]{2,15})/(?:USDT|USDC|USD)\)"),
    re.compile(r"\b([A-Z0-9]{2,15})/(?:USDT|USDC|USD)\b"),
    re.compile(r"\blists?\s+([A-Za-z0-9]{2,20})", re.IGNORECASE),
)


def extract_symbol(title: str, excerpt: str = "") -> str | None:
    for text in (title or "", excerpt or ""):
        for pat in _SYMBOL_PATTERNS:
            m = pat.search(text)
            if m:
                return m.group(1).strip()
    return None


_BASE58_RE = re.compile(r"\b[1-9A-HJ-NP-Za-km-z]{32,44}\b")


def extract_contract(title: str, excerpt: str = "") -> str | None:
    """First Solana-shaped base58 string (verified later on DexScreener)."""
    for text in (title or "", excerpt or ""):
        m = _BASE58_RE.search(text)
        if m:
            return m.group(0)
    return None


# --- Listing-outcome tracking (M6.2): is the symbol actually listed yet? ---
_LISTED_URLS = {
    "binance": "https://api.binance.com/api/v3/exchangeInfo",
    "okx": "https://www.okx.com/api/v5/public/instruments?instType=SPOT",
    "bitget": "https://api.bitget.com/api/v2/spot/market/tickers",
}


def _strip_quote(symbol: str) -> str:
    sym = symbol.strip().upper()
    for quote in ("USDT", "USDC", "USD"):
        if sym.endswith(quote) and len(sym) > len(quote):
            return sym[: -len(quote)]
    return sym


def parse_listed_symbols(venue: str, payload: Any) -> set[str]:
    """Base symbols with a spot USDT/USDC pair on the venue (upper-case).

    Naive base extraction is documented in docs/LISTING_WATCH.md
    (e.g. Binance 1000X-style tickers keep their prefix — outcome
    tracking is approximate for those, never a trade trigger).
    """
    out: set[str] = set()
    if venue == "okx":
        for row in (payload or {}).get("data") or []:
            if isinstance(row, dict) and isinstance(row.get("instId"), str):
                out.add(row["instId"].split("-")[0].upper())
    elif venue == "binance":
        for row in (payload or {}).get("symbols") or []:
            if isinstance(row, dict) and isinstance(row.get("symbol"), str):
                out.add(_strip_quote(row["symbol"]))
    elif venue == "bitget":
        for row in (payload or {}).get("data") or []:
            if isinstance(row, dict) and isinstance(row.get("symbol"), str):
                out.add(_strip_quote(row["symbol"]))
    return out


def fetch_venue_listed_symbols(venue: str, timeout: float = 10.0) -> set[str]:
    url = _LISTED_URLS.get(venue)
    if not url:
        raise RuntimeError(f"no listed-symbols endpoint for venue {venue!r}")
    return parse_listed_symbols(venue, _http_json(url, timeout=timeout))
