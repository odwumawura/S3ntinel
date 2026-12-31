# IMPROVEMENTS.md — DYOR gap analysis (2026-12-29) + improvement backlog

> Sources: memecentral.fun rug-pull guide (Aug 2026), dev.to Token-2022 trap
> analyses (Jun/Dec 2026), rugguard-style watch-signal designs (GitHub),
> Turso pricing/limits (turso.tech, checked Dec 2026), Vercel Functions
> limits & Fluid pricing docs (Dec 2026). Research-backed items only; every
> item states WHY, with the evidence.

## Shipped in this pass (2026-12-29)

1. **Token-2022 dangerous-extension gate** — `reject_token_2022_danger`
   (default ON). RugCheck risk names are scanned for transfer fee / transfer
   hook / permanent delegate / pausable / non-transferable / default-frozen.
   WHY: Token-2022 mints can carry extensions with creator powers a normal
   SPL token never had — permanentDelegate can move or burn tokens out of ANY
   holder's wallet, transferHook/pausable can block sells at will,
   transferFee is a MUTABLE hidden tax. None of this is visible on a chart;
   RugCheck surfaces it as named risks. (dev.to "Token-2022 Traps…", Dec 2026)
2. **Ops hygiene for the 1-min cloud cadence** (both free-plan limits):
   - `vercel.json` maxDuration 30s → **120s** (Hobby allows 300s max; a slow
     source previously could kill the cycle mid-run — we measured a 496 s
     scan locally once). Cron stays 1/min.
   - dashboard auto-refresh 10s → **30s**. WHY: Vercel Hobby Active CPU
     allowance is 4 CPU-hrs/month; the dashboard's polling invocations are
     pure CPU, and cutting refresh 3× removes ~⅔ of that overhead while the
     1-min cron keeps trading.
3. Capacity math recorded (see below) — both platforms fit the free tier
   comfortably at current write/read rates.

## Shipped later (2026-12-29, night) — P1-1, P1-4, P2-1

1. **Held-token guard (P1-1) ✅** — `engine._manage_one` stage 1d: Solana-held
   positions get a periodic RugCheck re-parse (throttled
   `held_guard_recheck_seconds`, default 300s, per trade_id). Exit triggers:
   LP-locked drop ≥ `held_guard_lp_drop_pts` (20) vs the first observation,
   `has_rugged_flag` (name contains "rugged"; creator rug *history* stays a
   pre-entry-only signal), mint/freeze authority newly active, Token-2022
   danger. Missing/failed RugCheck data is NOT evidence — position held.
   Every guard exit notifies via `risk_event` with reason "guard: …".
2. **Telegram command receiver (P1-4) ✅** — `Notifier.poll_commands` +
   shared `_poll_updates` (ONE getUpdates offset for approval-waiter and
   command drain; `allowed_updates` now includes `message`). Commands:
   `/status /positions /pause /resume /help`, owner-only (strict chat+from
   == configured chat id). `/pause` blocks ENTRIES only — exits keep
   running (deliberately NOT kill-switch-equivalent: safer, reversible via
   `/resume`; kill switch stays dashboard/emergency-only). Latency: instant
   locally (loop sleeps in ~5s chunks, draining commands); ≤ ~1 cycle in the
   cloud (each cron invocation polls briefly).
3. **Reports retention pruning (P2-1) ✅** — `engine._prune_old_reports` on
   the UTC day roll: DELETE reports older than `bot.report_retention_days`
   (default 14, 0=off). trades/positions/risk_state NEVER pruned (the
   experiment of record).
   Tests: tests/test_held_guard.py (7), tests/test_telegram_commands.py (6),
   tests/test_retention.py (5) — suites now 13.

## TRIAL RUN 1 — ONE bot, fresh $100 start (decided 2026-12-31, user law)

> User decision, final: **no second engine, no second Vercel project, no
> ledger switching.** The SAME bot (same cron job URL, untouched) simply
> gets a new brain: the $100 disciplined profile. "Trial" is the NAME of
> this run, not a mode. The dual-ledger machinery built earlier today
> (BOT_TRIAL_MODE, ?ledger=trial, trial:-prefixed state) was REVERTED the
> same day — codebase back to ONE engine. What survives from that work:
> the brutal cost stack, the S3ntinel checks, gate_report, min-order law.

**Frozen control baseline ($1,000 run, 2026-12-28 → 12-31, RETIRED):**

| Metric | Value |
|---|---|
| Closed trades | 72 |
| Win rate | 36% (26W/46L) |
| Realized PnL | **+$15.18** (bankroll $1,000 → $1,015.18) |
| Profit factor | 1.03 |
| Peak bankroll | $1,049.69 (max drawdown from peak ≈ 3.3%) |
| Note | PF was polluted to 1.06-1.11 in earlier reads by accidental test rows (scrubbed 2026-12-31; DB hygiene law below) |

Its 3 "open positions" at retirement were fake test-mint rows (scrubbed) —
the control was genuinely flat. Entries were paused, state zeroed, and the
same cron job now drives the fresh run (old rows stay in the DB for the
restraining-vs-discipline comparison; stats are epoch-filtered via
`risk_state.run_epoch_ts`).

**TRIAL RUN 1 config (the "how I would set it" profile, all in config.yaml):**
$100 bankroll · 6% risk/trade · 20% position cap (~$20) · max 3 open ·
min order $10 · daily loss limit 8% ($8) · kill switch 25% ($25) · 5-loss
cooldown 120min · Hands-Free · brutal cost stack ON (tx fees, ATA rent,
failed-tx allowance, MEV extra, venue fees) · S3ntinel holder gates ON ·
`require_sell_route: warn` (block would kill bonding_curve entries —
Jupiter cannot quote pre-graduation mints; documented in config.yaml).

**Verdict criteria (frozen 2026-12-31, no goalpost-moving):** run ends
**Jan 14** (14 days from epoch 2026-12-31 11:11 UTC). PASS = net-positive
expectancy AFTER costs AND PF ≥ 1.15 with ≥ 30 closed trades (50-100
ideal per gate law). Kill-switch trip = instant stop + post-mortem.
`scripts/gate_report.py` is the single scoreboard. Expectation honesty:
cost drag on $20 positions is ~8-11% round trip — PF will look worse than
the $1k era BY DESIGN; that gap is the realism being measured.

**DB hygiene law (earned 2026-12-31):** test suites that leak into the
cloud DB poison the record (42 fake trades discovered + scrubbed; they
inflated PF and the trade count). Every `get_conn(path)` with an explicit
path is now hard-pinned local; `BOT_DB_LOCAL=1` pins a whole process;
audit after any test run that predates a dispatch fix.

## Exit forensics (2026-12-30, n=60 exits — DexScreener "what happened after we exited")

> Method: our DB keeps no post-exit price tape (exited tokens leave the scan
> universe → zero report rows after close), so each exit was priced against
> DexScreener's current price (batched /tokens/v1 lookup). Verdicts compare
> post-exit move vs our exit price.

1. **STOP LOSS — 12/13 validated, 0 premature.** Median move since exit:
   **−82%** (e.g. Max −99%, 20267 −94%, gln −82%). Every stop-out was a real
   collapse in progress. **DO NOT widen stops** — the leak is not placement.
   Real leak: stops GAP THROUGH between checks (exits land −32%…−64% below
   entry vs the ~15-20% stop distance) because memecoin dumps are instant.
   Mitigations: smaller positions, faster manage cadence, earlier wallet
   signals — never wider stops.
2. **WATCH-WALLET EXIT — 41/47 validated (median −98% since exit), only 4
   premature.** This is the crown-jewel signal (it self-corrected the run-2
   net-negative pattern). The 4 rips (faucet +272%, PEPEF +93%, GLORP +86%,
   mimbo +45% ≈ 8.5% of exits) are exactly the P3-2 partial-exit upside —
   keep full-exit as default.
3. **TP/TRAILING — winners keep running after we sell** (median +217%;
   AINN +356…616% after its 3 ladder exits). The ladder + moon bag captured
   $114 on AINN but left a lot on the table. P3 experiment (n=6, survivorship
   caveat): larger moon-bag fraction or wider TP2.
4. **Report-tape gap:** P2-2 replay snapshots remain important — today we
   cannot answer "why did we enter this loser?" from stored data; DexScreener
   post-hoc pricing is the stopgap.

## Gate status (2026-12-30 afternoon — the numbers — SUPERSEDED by TRIAL RUN 1: the $1k run was retired 12-31 instead of graduating)

| Window | Closed | Win rate | Realized | Profit factor |
|---|---|---|---|---|
| All time (69 trades) | 69 | 38% | **+$47.51** | 1.11 |
| **Trailing 30 (the proposed gate)** | 30 | 43% | **+$70.49** | **1.50** |
| Last 24h | 39 | 41% | +$48.20 | 1.24 |

**Proposed graduation gate (trailing 30: PF ≥ 1.15 AND net-positive) is
objectively PASSED** as of 2026-12-30. User holds the trigger — stated
condition: "later when I find the paper trading more successful." Caveats
recorded honestly: n=30 is bare minimum; AINN alone contributed ~$115 of
the trailing window; one token's run ≠ sustained edge. Recommendation:
let it keep printing at 1-min; if the gate still holds after AINN stops
dominating the trailing window, start the <$100 trial per the plan above.

## Build record (2026-12-31) — brutal costs + S3ntinel checks (ledger machinery built then REVERTED same day)

User directive: "give it 100 dollars and add more checks… add gas fees,
slippage and all other money eating factors… let's see if it will blow the
money or be profitable." Built same day:

1. **Brutal cost stack** (`paper_costs:` block + `paper.py`) — fills now
   charge what the swap route NEVER includes: chain tx fee per fill
   (Solana $0.25 incl. priority tip; base $0.10 / eth $3 / bsc $0.20),
   ATA rent on every Solana buy ($0.30, charged though theoretically
   recoverable), failed-tx allowance (5% of txs pay for nothing),
   buy-side MEV extra impact (+0.30% beyond the quoted route), venue-aware
   fallback fees (bonding_curve/migration 1%, default 0.5%). Entry costs
   are stored on the position (`entry_costs_usd`) and allocated
   proportionally across partial exits; every sell pays its own tx fee.
   ALL of it flows into `pnl_usd` → the bankroll bleeds like real money.
2. **Min-order law** (S3ntinel Project-1): entries below
   `risk.min_order_usd` ($10) are refused — "fees would eat it".
3. **S3ntinel-derived checks** (`safety:` + checker):
   - holder/creator concentration evidence from RugCheck topHolders
     (fraction-shaped values scaled; top10 ≥ `top10_block_pct` 75 → FAIL,
     ≥ 55 or top1 ≥ 20 → WARN, unavailable → WARN);
   - **"unverified blocks" law**: an unknown exit route (no Jupiter quote)
     is no longer heuristically passable — `safety.require_sell_route`:
     off | warn (control default) | **block** (trial sets via
     TRIAL_STRICT_CHECKS=1).
4. **Dual-ledger machinery: built, then REVERTED same day (user law: ONE
   engine).** BOT_TRIAL_MODE / ?ledger=trial / trial:-prefixed state /
   mode-filtered reads were all removed; the ONE bot just gets a new
   config (see TRIAL RUN 1). Only the correctness fixes from that work
   survive: explicit-path + BOT_DB_LOCAL DB pinning, and the CI suite-list
   indentation bug (3 suites had silently never run in CI — fixed).
5. **`scripts/gate_report.py`** — S3ntinel gate.py law instrumented:
   epoch-aware (set `--set-epoch` once the cost stack is live; pre-epoch
   trades don't count), 14-day minimum, 50-100 closed trades, positive
   expectancy AFTER costs, PF ≥ 1.15. Instrumentation ONLY — it can never
   enable live trading; owner approval stays a separate act.

**Deploying TRIAL RUN 1: nothing to deploy manually.** Same repo, same
Vercel project, same cron-job.org job and URL — the push auto-deploys the
new config and the next 1-min cycle IS the $100 bot. (If a
`?ledger=trial` cron job was added during the brief two-cron design:
DELETE it — the plain original URL is the only job.)


## Platform capacity (free tier, measured assumptions)

| Resource | Limit | Our use | Verdict |
|---|---|---|---|
| Turso row writes | 10M/mo (~330k/day) | ~1-min cycle: ~5-15 report rows + ~10 risk_state updates + trades ≈ 30-60k/day | ✅ ~10-20× headroom; **overages are DISABLED on free → DB gets BLOCKED if exceeded**, so watch usage monthly |
| Turso row reads | 500M/mo | all hot queries indexed (reports by created_at, positions closed=0); reports pruned >14d automatically (P2-1 shipped) | ✅ |
| Vercel invocations | 1M/mo | 43k cron + ~1.4k dashboard refresh/mo | ✅ |
| Vercel Active CPU | 4 CPU-hrs/mo | ~10-25 CPU-min/day (JSON + glue; network waits don't count) after the 30s refresh change | ✅ keep an eye monthly |

## Backlog — prioritized

> 2026-12-29: sibling-project study added **docs/S3NTINEL_LESSONS.md** —
> its A-list merges into P1/P2 below (Copilot cards, CI gate, docs-secret
> scan, cycle telemetry, verify_all, fail-closed law); its B-list
> (R-multiples, ATR sizing, regime shield, JournalLearner) joins P3.

### P1 — risk & safety (build next; qualitative gates, exempt from the n≥30 tuning freeze)
- **P1-1 Held-token guard ✅ SHIPPED (2026-12-29 night — see "Shipped later").**
- **P1-2 Cloud-cycle soft deadline.** Per-source HTTP timeouts are up to 15s;
  a slow chain of sources can push a cycle past 120s → Vercel kills it
  (FUNCTION_INVOCATION_TIMEOUT, cycle_lock self-heals in 90s). ADD a cycle
  deadline (~100s): finish the current candidate, mark the rest
  "deferred", release the lock cleanly. WHY: no half-finished cycles, no
  lock churn under cloud latency.
- **P1-3 Dead-man switch.** cron-job.org alerts on HTTP failure, but NOT on
  "200 with skipped:true forever" or "cron alive, cycles erroring". ADD a
  free healthchecks.io ping INSIDE the cycle route (only after a real cycle
  runs); alerts us if no genuine cycle in N minutes.
- **P1-4 Telegram command receiver ✅ SHIPPED (2026-12-29 night — see
  "Shipped later"). Follow-ups (ideas, not yet built): `/buy <sym>` manual
  paper entry, `/fla<tab>`-style full position report with live marks,
  group-chat allowlist (currently owner's private chat only).**

### P2 — quality of data & ops
- **P2-1 Reports retention pruning ✅ SHIPPED (2026-12-29 night — see
  "Shipped later").**
- **P2-2 Record replay-able snapshots.** Add `vol_5m`, `buys_5m`, `sells_5m`,
  `liq_change_1h_pct` columns to `reports` (ALTER fallback pattern) so a
  future backtester can replay scoring decisions — earlier replay attempts
  died because volume_5m wasn't persisted.
- **P2-3 Dashboard auth.** The public dashboard shows your open positions +
  performance (paper, low risk, but visible). ADD optional `DASH_TOKEN`
  env: when set, / and /api/* require `?t=` token (Vercel env var only).
- **P2-4 Cycle health payload.** Extend the cron-run JSON with per-source
  error counts so the dashboard can show "scan degraded: dexscreener 2
  timeouts" instead of silent retries.

### P3 — strategy research (ONLY after n≥30 closed trades; tuning freeze)
- **P3-1 Smart-wallet desk (learn our own).** No free trustworthy smart-money
  list for Solana (research consensus). Build it from OUR closed trades:
  wallets whose sells preceded our losses / buys preceded our wins; assign
  score weight once ≥10 wallets. (Dani-gh1 six-agent desk design)
- **P3-2 Partial exits on dev movement.** Scale out 50% on first
  watch-wallet sell instead of full exit (dev sells are often partial
  profit-taking; we currently flat-exit). Needs n≥30 evidence that full
  exits cost us winners.
- **P3-3 Per-strategy daily budgets.** bonding_curve currently dominates
  entries; give each strategy its own daily entry cap + loss budget.
- **P3-4 Narrative cross-validation upgrades.** LLM narrative is a secondary
  signal; add "no socials found ⇒ cap alpha" style hard rules where the LLM
  currently can't help.

## Deliberately NOT doing (unchanged policy)
- Live trading on shared/free infra; secrets outside secret stores.
- Paid APIs/DEX data feeds while the paper experiment hasn't proven PnL.
- Replacing the external cron with platform crons (Vercel Hobby cron is
  daily-only; GitHub Actions scheduler measured hours-late — see DEPLOY.md).
