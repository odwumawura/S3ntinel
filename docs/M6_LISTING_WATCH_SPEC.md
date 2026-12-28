# M6 — DEX→CEX listing-watch (paper research) — SPEC

**Status: SPEC ONLY — awaiting owner approval. No code in this PR; nothing
is built or enabled until the owner approves this document (and the
pre-registered defaults in §6).**
Branch: `arena/670cf832-s3ntinel`. Intent: `docs/USER_INTENT.md` §2.26
(owner-approved Dec 2026), §2.15 (adversarial), §2.17/§2.18 (paper-first,
expectancy), §2.10 (governed). Plan: `docs/MILESTONE_PLAN.md` M6 +
Strategy Candidate Queue intake protocol. Quality gates (§6): pre-registered
rules, real data only, fail closed, expectancy-first judging.

> Naming note: despite the shorthand "DEX→CEX", M6 is **not** a lead-lag
> price-divergence strategy (that remains a separate QUEUED candidate). It
> is an **event study**: official CEX listing announcements repricing
> tokens that already trade on Solana DEXes.

## 1. Hypothesis and payer

When a major CEX officially announces it will list a token that already
trades on a Solana DEX, buyers who only trade on CEXes chase the listing
pump. The DEX price typically reprices between announcement and listing.
**Payer hypothesis:** late CEX buyers into the listing pump. We paper-test
whether systematically buying the DEX token at the next tick after the
official announcement — and exiting on pre-registered rules — has positive
expectancy **after conservative paper costs**, over many events, with
**every** candidate logged (including never-listed duds). No cherry-picking:
the log is the evidence.

## 2. Owner decisions already taken (2026-12-28)

| Fork | Decision |
|---|---|
| Paper entry venue | **DEX, at announcement** — paper-buy on the Solana DEX at the next watcher tick after detection; exit into the pre-listing/listing repricing. (CEX-at-open was rejected: the pump is already priced in by then. Measure-only was rejected: expectancy must be trade-based.) |
| Announcement sources | **Binance + Bitget + OKX official endpoints only** to start. **Documented expansion path (§10): KuCoin, Bybit, Gate.io and more**, each added only after its own live probe + recorded fixture. |
| Safety gate | **The existing RugCheck/DexScreener audit gates paper entry** (fail-closed, §5). Unverified/honeypot candidates are logged, never entered. |

## 3. Scope and non-goals

- **Paper only.** This module simulates entries/exits in the journal and
  its own candidate log. It has no keys, places no orders, and cannot
  reach the live adapter (none exists; execution ceiling unchanged).
- **Solana DEX tokens only** — the existing fail-closed scanner
  (`scan_onchain_token`, RugCheck+DexScreener) is the audit gate in §5.
  Tokens with no Solana DEX pair are logged as UNMAPPED, recorded as a
  known coverage limitation, never paper-traded.
- **Official sources only.** Telegram groups, X posts, news RSS (incl. the
  existing news collector's "listing" keyword) are **rejected as triggers**
  by construction — detection accepts only allowlisted official-domain
  announcement endpoints (§4). This is the §2.15 adversarial rule.
- Not a signal for Loop A majors, not an approval-flow change for memes,
  no operating-mode coupling (§8).

## 4. Detection design

- **Host:** a watcher thread inside `engine/render_entry.py`, alongside
  the proven meme-worker thread (same lifecycle/health pattern: thread
  liveness + last-success timestamp surfaced in health payloads).
  Rationale: the announcement→repricing window is minutes-scale; the
  GitHub Actions cron cadence (30 min) would miss it. Trade-off recorded:
  if the Render process is down, events are missed — the report exposes
  `last_poll_at` and gap windows honestly (§8), never backfills fiction.
- **Poll cadence:** default 30s per venue, env `LISTING_POLL_INTERVAL`
  validated/clamped to [10, 3600] reusing the meme worker's
  `parse_poll_interval` pattern (garbage ⇒ default; 0 can never busy-loop).
  Final per-venue cadence is set by the M6.0 probe (rate-limit behaviour)
  and recorded in the spec's successor docs, not guessed here.
- **M6.0 probe prerequisite (build phase 0):** before any venue is
  enabled, its official announcement endpoint must pass an M2-style live
  probe — reachable from the GitHub-hosted runner, shape recorded as a
  test fixture, freshness checkable — and get a row in the twice-daily
  `feed_health` probe. An endpoint that cannot be machine-verified
  (login-walled, JS-only, geo-blocked) ⇒ that venue stays **disabled**,
  fail-closed. No venue enters the allowlist on assumption.
- **Idempotency/dedup:** announcement identity = (venue, announcement id
  or URL); re-polls of the same announcement are no-ops. Every *distinct*
  announcement is logged once at detection, before any mapping outcome.
- **Evidence retention:** each candidate record stores the raw payload
  excerpt (or its hash + fetch timestamp) so any entry can be audited
  back to the official announcement that triggered it.

## 5. Candidate lifecycle (state machine, every step logged)

```
DETECTED ──► MAPPED ──► AUDIT_PASS ──► PAPER_ENTERED ──► EXITED (TP/SL/TIME/LISTING)
   │           │            │                                    │
   │           │            └─► AUDIT_BLOCK (reason)             └─► outcome: PnL (numeric, haircut-applied)
   │           └─► UNMAPPED (reason: no Solana pair / ambiguous / no contract)
   └─► (all paths) outcome tracked 30d: LISTED (venue, when) or NOT_LISTED
```

Persistence: append-only JSONL candidate log in the engine state dir
(one JSON object per transition, mirroring the journal's evidence style),
plus `LISTING_*` events through the existing mode-stamped
`ExecutionJournal` (`LISTING_CANDIDATE_DETECTED`, `LISTING_PAPER_ENTERED`,
`LISTING_EXITED`, …) so expectancy tooling sees paper trades alongside
Loop A/meme trades. Alerts reuse the existing dispatcher/Telegram path
with the meme worker's throttle lessons (dedupe per candidate; no spam).

**Mapping (ticker → mint) — the highest-risk step, designed paranoid:**
1. If the announcement body carries a contract address, use it (verify it
   resolves on DexScreener Solana).
2. Else symbol-search DexScreener Solana pairs; select the pair where the
   target token is `baseToken` with the highest `liquidity.usd`.
3. Ambiguity (no Solana pair, tie, symbol matches multiple plausible
   mints) ⇒ `UNMAPPED`, **no entry**. Ticker-squat scams (same symbol,
   worthless mint) are exactly what the audit gate + highest-liquidity
   rule exist to blunt; anything doubtful is logged, not traded.

**Audit gate (entry requires ALL):** reuse `scan_onchain_token(mint)` →
`authorities_verified == True`, `is_honeypot == False`,
`risk_score < 80` (identical to the meme executor's hard block), and
`liquidity_usd >= LISTING_MIN_LIQUIDITY_USD` (proposed default **$10,000**,
§6). Fail ⇒ `AUDIT_BLOCK` with the scanner's red flags preserved verbatim.

## 6. Pre-registered paper rules — PROPOSED defaults for owner approval

These numbers are **proposals**. Approving this spec pre-registers them;
the judge epoch (§7) runs on exactly these rules. Changing any of them
after the epoch starts creates a **new logged variant** (M3 `variant_log`
pattern) with its own epoch — never a silent retune.

| Rule | Proposed default | Basis |
|---|---|---|
| Entry timing | Next watcher tick after AUDIT_PASS (DEX pair price at that tick) | "Next tradable price" (plan §M6) |
| Stake | **$10.00 fixed** (env `LISTING_PAPER_STAKE_USD`) | Parity with meme paper stake; fixed stake = clean per-trade expectancy, no compounding artefacts |
| Entry haircut | slippage **2.5%**, fee **1.0%** (env-tunable) | Identical to M3 meme paper haircut |
| Take-profit | **+50%** (haircut-adjusted) | Listing-pump capture; inside the 2.5%/1% cost drag |
| Stop-loss | **−30%** (haircut-adjusted) | Announcement fades are fast; caps dud/never-listed bleed |
| Time exit | Max hold **7 days**; if a listing time becomes known, exit at **listing + 24h** instead (whichever trigger fires first overall) | Pump decays after listing day; 7d bounds never-listed duds |
| Exit price | DEX pair price at exit tick, haircut applied; PnL always numeric | M3/M5 lesson: no exit without PnL |
| Concurrency | One open paper position per candidate; candidates independent | Fixed-stake research design |

## 7. Judge: report, epoch, kill criteria (binding)

Pure report builder (M5 `gate.py` pattern) + log/journal reader, served at
`GET /api/listing-watch/report` (fail-closed 500-on-error parity with
`/api/meme/gate`), and reflected in the status payload. Fields:
candidates by state (detected / unmapped / audit-blocked / entered /
closed), **listed-hit-rate** (listed ≤30d ÷ entered), expectancy
USD/trade + median (win-rate shown secondary, never headlined),
longest losing streak, detector uptime/gaps, per-venue breakdown.

- **Epoch:** starts at the first `LISTING_PAPER_ENTERED` event (M5 epoch
  lesson — pre-registered, never backdated), under the §6 ruleset version
  recorded in the report.
- **Judgeable at ≥30 closed paper trades** (plan Strategy Queue: "judge
  over ≥30 events"). Phases: `COLLECTING → JUDGEABLE → PASS | KILLED`.
- **Kill criteria (binding):** expectancy ≤ 0 after haircut at ≥30 closed
  trades ⇒ candidate killed, stays in history with its reason
  (intake protocol #5). Re-entry needs new data or a new edge hypothesis.
- **Promotion:** PASS means only "propose micro-live pilot to the owner"
  — separate written approval per §2.5. `pilot_blocked: true` always in
  v1, exactly like the meme gate (§2.24 parity).
- Blocked/unmapped counts are always reported beside expectancy — the
  filter's cost (missed events) is evidence, not embarrassment.

## 8. Gating, modes, health — fail closed everywhere

- **Enable flag:** `LISTING_WATCH_ENABLED` (default **off**). Spec approval
  authorises the *build*; observability starts only when the owner flips
  the flag post-build. Garbage flag values parse to off (validated-parser
  parity), never on.
- **Operating modes:** the tracker is research instrumentation, not a
  trading mode — it runs identically under Co-Pilot/Expert/Autonomous and
  writes no orders in any of them. It respects the global kill switch
  (entries halt when killed, parity with daemon entries).
- **Failure behaviour:** venue endpoint down ⇒ that venue contributes no
  detections and no entries (health row shows it); audit feed down ⇒
  every candidate AUDIT_BLOCKs as unverified (M2.1 semantics); watcher
  thread dead ⇒ health payload degrades and the report shows the gap.
  Missing data never becomes a trade.

## 9. Build plan (each phase evidence-gated, fixtures recorded-shape)

1. **M6.0 — Venue probes.** Live-probe Binance/Bitget/OKX official
   announcement endpoints from the GitHub runner; commit recorded-shape
   fixtures + `feed_health` rows. Unverifiable venue ⇒ disabled, recorded.
2. **M6.1 — Watcher + candidate log (shadow).** Poll/dedupe/map/audit
   state machine + JSONL log + journal events + health stamps. No paper
   entries yet; mapping/audit outcomes reviewed against the live log.
3. **M6.2 — Paper entries/exits + report.** §6 rules executor (reusing
   meme-executor haircut patterns), exit watcher tick, alerts,
   `/api/listing-watch/report`, gate tests (≥30 judge, kill criteria,
   never-listed accounting, unmapped/blocked splits). Epoch starts at
   first entry.
4. **Judge epoch.** Live collection only; daily report review. No rule
   changes mid-epoch except via new logged variant (§6).

Test plan follows house rules: recorded API fixtures per venue (never
live-network tests), mapping-ambiguity cases, audit-gate cases (reuse
sniper scanner fakes incl. M2.1 UNVERIFIED), exit-trigger unit tests,
report-builder tests, fail-closed tests (source down ⇒ zero entries).

## 10. Expansion path (documented now, built later)

Phase 2 venues — **KuCoin, Bybit, Gate.io, and further official sources**
— join only via the same M6.0 gate: official-domain endpoint, live probe
row, recorded fixture, owner-visible venue list in the report. Each
expansion is a config allowlist change + evidence, never a code path that
accepts non-official triggers. Non-Solana ecosystems stay out until a
fail-closed audit exists for them.

## 11. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Fake/scam "announcements" | Official-domain allowlist only; everything else cannot trigger by construction |
| Ticker-squat wrong mint | Contract-address preference → highest-liquidity baseToken pair → ambiguity = UNMAPPED; audit gate |
| Bots front-run the pump; next-tick entry already repriced | Honest measurement: entry is next tick, expectancy after haircut decides; ≤0 ⇒ killed |
| Thin DEX liquidity fiction-fills | 2.5%/1% haircut + $10k liquidity floor; fixed $10 stake |
| Announcement endpoints drift/paywall | M6.0 probes + twice-daily health rows; venue auto-disabled, visibly |
| Survivorship/cherry-picking | Log-everything state machine incl. never-listed outcomes; judge counts blocked/unmapped |
| Detector downtime gaps | `last_poll_at`/gap reporting; no backfilled entries |
| Rug tokens riding announcement hype | M2.1 fail-closed audit gate (unknown ⇒ blocked) |

## 12. Owner approval checklist

Approving this spec means: (1) the §2 decisions stand; (2) the §6 numbers
($10 stake, 2.5%/1% haircut, +50%/−30%, 7d/listing+24h, $10k liquidity
floor) are pre-registered as the judge ruleset v1 — amend any number now,
before the epoch, by reply; (3) build order M6.0 → M6.1 → M6.2 is
approved; (4) the watcher stays dark (`LISTING_WATCH_ENABLED` off) until
you flip it after M6.2 review. Nothing trades, nothing goes live, and the
first paper entry starts the clock in public (§7).
