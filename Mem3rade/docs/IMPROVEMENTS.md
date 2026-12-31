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

## Live-trial graduation plan (decided 2026-12-30 — NOT started)

> User decision: live trading starts **LATER, only when paper trading is
> demonstrably more successful**. Parameters TBD until then. Everything
> below is the pre-agreed design so the trial can launch the day the gate
> passes, with no re-litigating.

**Proposed measurable gate** (user to confirm/tweak): trailing 30 closed
paper trades with **profit factor ≥ 1.15 and net-positive**. Current
standing at decision time: 43 closed, PF 1.01, +$3.48 (break-even — gate
NOT passed).

**Decided by user:**
- Entry mode for the trial: **Hands-Free** (Ask First is unsafe in the
  cloud — it blocks the cycle waiting for a tap and Vercel kills at 120s;
  phone `/pause` is the manual brake instead).
- Bankroll: **<$100 real SOL**, burner wallet funded ONCE, never topped up.
- Sizing: TBD (concentrated 3 × ~$25 vs spread 4 × ~$15).

**Micro-bankroll rescale (REQUIRED — the sizing gotcha):** current config
(risk_per_trade_pct 1.5, max_position_pct 5) produces ~$4 positions at a
$100 bankroll — fee-dominated and meaningless. For the trial set:
`risk_per_trade_pct` ~5-6, `max_position_pct` ~15-20,
`max_open_positions` 3-4. Daily loss limit 8% then pauses after ~one
stop-out; kill switch 25% = ~$25 drawdown = full stop.

**Trial structure (agreed):**
- Paper bot keeps running unchanged as the **control** — live vs paper on
  the same brain measures the true execution gap (pump.fun ~1%/side fees +
  priority tips + slippage; fixed costs bite proportionally harder on
  $15-20 positions than on paper's $50). Expect live PF a few % WORSE than
  paper — that gap is the metric the trial exists to measure.
- **Separate Turso DB** for the trial (clean ledger; trades.mode column
  also distinguishes paper/live).
- Gates: ALLOW_LIVE_TRADING=true via dashboard/Vercel env + redeploy;
  exits stay machine-enforced; success criteria below are written BEFORE
  funding.
- Success criteria (preset): n ≥ 30 closed live trades (~2 days at ~17
  closed/day) → net-positive AND PF ≥ 1.15 = graduate bankroll gradually;
  PF < 1 = back to paper with findings; kill-switch trip = instant stop +
  post-mortem before anything restarts.

**Cadence note (context):** cron confirmed at 1-min on 2026-12-30
(measured completions every 46-75s). The earlier 2-min cron was a
second-order factor only (later stop detection, staler momentum entries) —
both loss and recovery days ran at 2-min, so selection/variance dominated.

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

## Gate status (2026-12-30 afternoon — the numbers)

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

## Trial build SHIPPED (2026-12-31) — brutal costs + $100 ledger + S3ntinel checks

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
4. **TRIAL LEDGER — ONE project, TWO cron jobs** (user: no second Vercel
   project). The SAME deployment serves both ledgers: `/api/cron-run`
   accepts `?ledger=trial` (or X-Ledger header) and flips THAT invocation
   into the trial ledger — env flip + config rebuild + restore in a
   try/finally, so the container stays clean for control invocations. All
   isolation holds: risk_state keys auto-prefixed `trial:`, rows stamped
   `mode='trial'`, separate cycle locks, stats/dashboard/trades filtered.
   Trial NUMBERS live in the `trial:` section of config.yaml (user law:
   tunables in git, env carries identity/secrets only). The control cron
   URL is unchanged and byte-for-byte unaffected.
5. **`scripts/gate_report.py`** — S3ntinel gate.py law instrumented:
   epoch-aware (set `--set-epoch` once the cost stack is live; pre-epoch
   trades don't count), 14-day minimum, 50-100 closed trades, positive
   expectancy AFTER costs, PF ≥ 1.15. Instrumentation ONLY — it can never
   enable live trading; owner approval stays a separate act.

**Deploying the trial (user, ~2 minutes):** NO Vercel changes at all —
pushes auto-deploy the ledger-param code. In cron-job.org add ONE job:
URL `https://mem3rade.vercel.app/api/cron-run?ledger=trial&secret=<SAME
CRON_SECRET>`, every 1 minute. Done. Watch the trial at
`https://mem3rade.vercel.app/?ledger=trial` (the whole dashboard — status,
stats, trades, positions — serves that ledger; the default URL stays the
$1k control). Both bots share the Telegram chat (messages show their
ledger via mode); commands like /pause act on the instance whose cron ran
last — for per-ledger control later, a BotFather second bot remains the
option. Paper runs the trial until the wallet-funding step, which stays a
manual owner act.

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
