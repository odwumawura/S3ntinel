# Feed reliability — M2.1 fixes

**Why this exists:** the first scheduled feed-health run (2026-12-27,
`docs/FEED_HEALTH.md` on `main`: 8/10 probes OK) surfaced two failures worth
fixing before any new research (M6): Binance candles HTTP 451 from the
GitHub-hosted runner, and the RugCheck probe FAIL. Diagnosis showed one
environment problem and two code bugs — including a fail-open in the meme
scanner. All three are fixed here. No trading behaviour changes beyond
*refusing* more honestly: majors confirmation now uses a reachable second
source, and unknown RugCheck authorities block instead of passing.

## 1. Majors candles: OKX replaces Binance as confirmation source

- `api.binance.com` geo-blocks hosted runners (HTTP 451 "restricted
  location"). On GitHub Actions / cloud hosts the confirmed pair therefore
  degraded to single-source Bitget — display-only majors, even though
  Bitget itself was healthy.
- `engine/s3ntinel/core/market_data.py` now fetches OKX public candles
  (`fetch_okx_candles`): `instId` mapping (`BTCUSDT` → `BTC-USDT`), bar
  names (`1h` → `1H`, etc.), newest-first string rows sorted ascending,
  exchange `code` checked, per-request 300-bar cap respected.
- Fallback chain in `get_market_candles`: **Bitget → OKX → Binance**.
  Binance is retained only as last-resort single-source (it still works
  from non-blocked networks, e.g. the owner's PC).
- Cross-confirmation in `fetch_confirmed_candles`: pair is now
  **Bitget + OKX**; same M2 rules unchanged (latest-close deviation
  ≤0.5%, skew ≤2 intervals, `confirmed=True` required for signal use;
  otherwise display-only with sources named).

## 2. RugCheck scanner: unknown authorities no longer count as renounced

`engine/s3ntinel/modes/sniper/scanner.py` read authorities from
`rug_data["token"]`, but RugCheck's report carries them under `tokenInfo`.
The lookup therefore always missed, both authorities parsed as `None`,
and `None` is scored as *renounced* — a **fail-open**: a token whose
RugCheck report lacked authority data (or drifted shape) was scored
`SAFE` and could pass the meme approval flow instead of blocking.

Fixes:

- Authorities are read from `tokenInfo` first, then legacy `token`, then
  top-level — covering RugCheck's current and older shapes.
- "Key present, value null" (renounced) is now distinguished from "key
  absent" (unknown). Absent ⇒ `authorities_verified=False`, +70 points,
  red flag `RugCheck report missing mint/freeze authority fields —
  UNVERIFIED` — exactly the executor's ≥80 hard block, same as
  unreachable.
- `TokenAuditReport.authorities_verified` records which case occurred;
  risk scoring itself is unchanged for the verified cases.
- HTTP errors now surface their status in the red flag
  (`RugCheck unavailable (HTTP 429) — … UNVERIFIED`) so rate-limiting is
  visible in alerts instead of a generic outage.

## 3. Feed probe: honest RugCheck verdict

`engine/scripts/probe_feeds.py` checked `rep.authority_state`, an
attribute `TokenAuditReport` never defined — the probe reported FAIL
forever regardless of RugCheck's health (masking the real scanner bug
above). The probe now:

- checks `authorities_verified` (renounced-null counts as verified;
  absent/unreachable FAILs with the scanner's diagnostic flags), and
- probes `candles.okx_spot_1h` in place of the geo-blocked Binance probe.

## Verification

- 182 engine tests OK (was 175): +2 OKX parser tests against the recorded
  API shape (URL mapping, 300-bar cap, ascending sort, error code), +5
  RugCheck parsing regressions (both-renounced verified at score 10;
  freeze-active honeypot at 50; absent keys block ≥80 with no
  "renounced" green flags; legacy/top-level shapes still parse; HTTP 429
  surfaces as unavailable-with-diagnostic). Existing sniper fixtures
  migrated to the real `tokenInfo` shape.
- Critical ruff (`E9,F63,F7,F82`) clean.
- Live re-verification: the twice-daily `feed_health` workflow
  (GitHub-hosted runners, superset of sandbox egress) republishes
  `docs/FEED_HEALTH.md`; the sandbox in which this was developed cannot
  reach OKX/RugCheck directly, so first live OKX evidence is that next
  scheduled run. The parser tests use recorded-shape fixtures so CI
  proves behaviour without network.

## What did not change

- Confirmation thresholds, fail-closed semantics, risk law, execution
  modes, and the meme gate (M5) are untouched.
- Binance code is retained (last-resort fallback + probe-free), so
  nothing breaks where Binance is reachable; it is simply no longer the
  source cloud environments depend on.

## Next

M6 (DEX→CEX paper research spec) follows, now that both majors and meme
feeds fail closed on reachable sources. The on-chain collector's 23.6s
latency noted in the first feed-health run remains an open watch item,
not a correctness issue.
