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
