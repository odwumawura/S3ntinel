# Listing-watch build status (M6.0 + M6.1)

Spec: `docs/M6_LISTING_WATCH_SPEC.md` (owner-approved, PR #19).
This document tracks what's built. **Phase: SHADOW (M6.1)** — detection,
mapping and audit logging only. No paper entries yet (M6.2), no order
path exists, watcher thread starts only with `LISTING_WATCH_ENABLED=1`.

## M6.0 — Venue endpoint verification (probe-first)

`engine/scripts/probe_feeds.py` now carries three rows —
`announce.binance_official`, `announce.bitget_official`,
`announce.okx_official` — each OK only when an official-domain endpoint
returns a **parseable announcement list** (detail: endpoint, count,
latest title/date, kind tallies). Anything else is a FAIL row and that
venue stays disabled in the watcher. The twice-daily `feed_health`
workflow on GitHub-hosted runners is the live evidence (restricted
sandboxes can't reach exchanges; locally the probe fails closed with
per-candidate `URLError` diagnostics, which is itself tested behaviour).

Endpoint candidates (`modes/listing/announcements.py`), honestly labelled:

| Venue | Candidate(s) | Confidence |
|---|---|---|
| Binance | `www.binance.com/bapi/composite/v1/public/cms/article/list/query` (POST, fallback GET) — the site's own CMS announcement feed | Known shape (catalogs/articles); parser defensive |
| OKX | `www.okx.com/api/v5/support/announcements`, `/priapi/v1/support/announcements` | **Hypotheses to probe** — unverified until a probe row passes |
| Bitget | `www.bitget.com/api/v2/public/announcements`, `/api/v1/public/announcements` | **Hypotheses to probe** — unverified until a probe row passes |

Unverified hypotheses are not a failure of the milestone — they're the
gate working. A venue joins the watcher only when its row passes with a
committed recorded-shape fixture; until then §10's expansion discipline
applies (KuCoin/Bybit/Gate.io later, same gate).

## M6.1 — Shadow watcher (this build)

- `modes/listing/announcements.py` — endpoint candidates, HTTP fetch,
  parsers (Binance catalogs + defensive generic walk), kind classifier
  (list/delist/other, delist-biased), symbol + contract extraction.
- `modes/listing/mapping.py` — DexScreener symbol-search mapping:
  announced contract must resolve on Solana (lookalikes never override),
  else highest-liquidity Solana baseToken match; no match ⇒ UNMAPPED.
- `modes/listing/watcher.py` — one `run_cycle`: per venue fetch →
  dedupe by candidate id (restart-safe from the log) → append-only
  JSONL candidate log (`engine/s3ntinel/state/listing_candidates.jsonl`)
  + `LISTING_CANDIDATE_*` journal events → kind filter → map → audit
  gate reusing `scan_onchain_token` with executor parity
  (`authorities_verified`, not honeypot, score <80,
  liquidity ≥ `LISTING_MIN_LIQUIDITY_USD`, default $10,000).
  Audit exceptions block (fail closed); venue outages log visible
  consecutive-error status and write nothing.
- Thread wiring in `render_entry.py`: `ListingWatchWorker` starts only
  when `LISTING_WATCH_ENABLED` parses true (garbage ⇒ off), poll via
  validated `LISTING_POLL_INTERVAL` (default 30s, clamp [10, 3600] —
  cadence to be tuned from M6.0 rate-limit evidence).
- `GET /api/listing-watch/status` — config, per-venue runtime
  (last poll/ok, consecutive errors), candidate state tallies.
  Read-only; 500-on-error parity with `/api/meme/gate`.

Config env (all validated, garbage fails safe):
`LISTING_WATCH_ENABLED`, `LISTING_POLL_INTERVAL`, `LISTING_MIN_LIQUIDITY_USD`,
`LISTING_VENUES` (comma list, unknown venues dropped; unknown-only ⇒ none).

## Evidence

- 17 new tests (`test_listing_watch.py`): both parser shapes, kind
  classification, symbol/contract extraction, contract-beats-lookalike
  mapping, BSC-pair rejection, config parsers, happy-path
  DETECTED→MAPPED→AUDIT_PASS, cross-cycle dedupe, UNMAPPED never audits,
  honeypot/audit-outage blocking, delist logging, venue-failure honesty.
  Full suite **213 OK**; critical ruff clean.
- Local live probe attempt (sandbox): all venues `URLError` (egress
  blocked) with clean per-candidate summaries — fail-closed as designed.
  Definitive per-venue verdicts ride the CI/`feed_health` probe rows.

## Known limitation discovered (2026-12-28)

Git-ignored `engine/.env` does **not** survive Arena session resets
(ignored files are excluded from workspace snapshots — by design, since
secrets must never enter patchsets). Keys saved via `/setup` in one
session must be re-pasted in a fresh session. The bot's Render
deployment is unaffected (platform env there is the source of truth).

## Next: M6.2

Paper entries/exits on the §6 pre-registered rules ($10 fixed stake,
2.5%/1% haircut, +50% TP / −30% SL, 7d-or-listing+24h exit), exit
tracking tick, `LISTING_PAPER_ENTERED`/`LISTING_EXITED` journal events,
and the judge report (`GET /api/listing-watch/report`, ≥30-event gate,
binding kill criteria). Epoch starts at the first paper entry — which
requires `LISTING_WATCH_ENABLED=1` on a reachable host (Render or
GitHub-hosted), never in a restricted sandbox.
