# S3NTINEL_LESSONS.md — what we learned from the sibling project (2026-12-29)

> Source: read-only study of `Odwumawura/S3ntinel` (charter, README, 6 docs,
> engine package, hunt.js). S3ntinel = an asymmetric quant engine for
> majors/perps/memes: 18 market feeds → contradiction engine → breakout
> strategy → **skeptical LLM gate (APPROVE/VETO)** → deterministic risk law
> (1% risk via 2×ATR, 3% daily circuit breaker) → paper execution + journal.
> It runs on Render (worker) + Vercel (dashboard) + Neon Postgres, with
> GitHub-Actions and local/Raspberry-Pi variants. Paper-only today (no
> exchange adapter) — same philosophy as Mem3rade.

## A. Adopt NOW (ops / safety / UX — exempt from the n≥30 tuning freeze)

1. **COPILOT mode: Telegram 1-tap Opportunity Cards.** S3ntinel's tri-mode
   research (Dietvorst 2018 algorithm aversion; Shefrin & Statman
   disposition effect; Kahneman delegated-regret asymmetry; arXiv 2025/26:
   81% of users prefer intermediate checkpoints) shows full-auto bots get
   abandoned after their first losing streak — run-2's −$102 was exactly the
   risk window. Design: Telegram inline keyboard `[ ⚡ Approve ] [ ✕
   Dismiss ]` on each BUY candidate; **human approves the ENTRY, the exit
   law stays 100% machine-enforced** (the psychology doc's key insight:
   human picks entry, software enforces exit → no disposition effect).
   Config: `bot.mode: autopilot | copilot` (autopilot default = current
   behavior; copilot = entries wait N seconds for a tap, timeout ⇒ dismiss).
2. **PR/push quality gate via GitHub Actions** — S3ntinel added
   `pr_checks.yml` (tests+lint on PRs) after M0; its OPS_TRUTH_CHECK
   explicitly distinguishes reliable CI (event-triggered) from the
   unreliable scheduled runner. Adopt: a read-only, secret-free workflow
   running our 7 test suites + compileall + AST scan on every push/PR.
   Actions-as-CI ≠ Actions-as-scheduler (our DYOR stands: scheduling only).
3. **Secrets-pattern scan for DOCS in `git_push.py`.** S3ntinel's ops audit
   found a `postgres://` DSN sitting in committed docs (their tracker) —
   docs leak where code scans don't look. Adopt: extend the push preflight
   with a scan over `*.md`/`*.yaml`/`*.json` for
   `postgres(ql)?://`, `sk-`, `Bot[0-9]{8,}:`, `libsql://.*token=` patterns
   (counts only, values never printed) and FAIL the push on a hit unless
   `--allow-patterns` lists it as reviewed.
4. **Cycle telemetry rows** (`cron_telemetry` analog): write one row per
   cloud cycle (started/finished/latency/evaluated/error) instead of the
   single `last_scan_ts` float. Feeds IMPROVEMENTS P1-3 (dead-man switch:
   "no genuine cycle row in N minutes") and P2-4 (per-source health
   payload). Turso cost: ~1 row/min ≈ 43k rows/mo — inside headroom.
5. **`verify_all.py`** — one command wrapping the AGENTS verification list
   (compileall + 7 suites + AST scan + optional `--once`). Fewer skipped
   steps; the AGENTS list stays the source of truth.
6. **Notification discipline (audit ours against their law):** routine
   ticks SILENT; alerts only for trades, risk events, and ONE daily
   briefing. Mem3rade is already close (trade/risk alerts + midnight UTC
   digest = midnight local for the user in Accra); adopt their richer
   **"Executive Briefing"** digest format later (win rate, R stats, regime
   note) — content-only change, no freeze impact.
7. **AGENTS law: any future LLM gate FAILS CLOSED.** S3ntinel's brain
   returns VETO on every failure mode and defaults unknown decisions to
   VETO ("never trade blind on an exception"). If Mem3rade ever promotes
   the LLM from narrative-only to a gate (user constraint: secondary signal
   only), this law is a precondition.
8. **API honesty convention** (their audit B6/B8): failures must not
   masquerade as 200; ONE canonical copy of any logic (they deleted three
   duplicate hunt.js copies). Already mostly true in Mem3rade (cron-run
   returns 500 on cycle error; single-module conventions) — now an
   explicit AGENTS rule.

## B. Adopt AFTER n≥30 closed trades (strategy-affecting — freeze applies)

- **R-multiple journaling** (S3ntinel journal + "asymmetric 35% win-rate
  standard": cut −1R, ride +4R): store `risk_unit_usd` at entry, report
  stats in R as well as $. Reframes evaluation honestly (a 40% WR system
  with +3R average wins is profitable — the user's own criterion).
- **Volatility-aware sizing** (1% risk via 2×ATR, NaN-safe fallback proxy
  1.5% of price, minimum stop distance floor): Mem3rade sizes fixed $ —
  ATR-aware sizing risks LESS in violent tokens, MORE in calm ones. Needs
  a volatility source per token (DexScreener 1h high/low as proxy).
- **Market-regime capital shield** (the Pionex grid-trap lesson): a bot
  with per-token gates still buys every dip in a chain-wide crash. Adopt:
  regime check before entries (e.g. SOL −X% / 24h + our scan's aggregate
  liquidity trend + blacklist-spike ⇒ pause entries, Telegram note).
- **Contradiction/divergence checks** (18-feed radar idea, scaled to our
  feeds): DexScreener vs Birdeye price divergence, RugCheck-vs-onchain
  holder mismatch ⇒ downgrade to WATCH.
- **JournalLearner pattern** for the post-n≥30 phase: an analyzer that
  PROPOSES rule changes with sample-size gates and human adoption
  (PROPOSED→ADOPTED), never modifies code itself. Pairs with our "no
  tuning before n≥30" freeze as its eventual execution mechanism.

## C. What S3ntinel got wrong that we already handle better

| S3ntinel issue | Mem3rade status |
|---|---|
| Execution-mode toggle was cosmetic (dashboard-only state; audit
  EXECUTION_MODE_ARCHITECTURE) — later redesigned to engine-owned truth | Our mode comes from the same env that gates execution; live is unimplemented (NotImplementedError by design) and cannot be faked on |
| Three byte-identical hunt.js copies + one divergent twin (audit B8) | single-module conventions (AGENTS) + payload builders shared |
| Scheduled GitHub-Actions market runner (30 min) | Actions scheduler DYOR'd REJECTED for timing; cron-job.org 1-min external trigger |
| Duplicate/tracker docs diverged + unresolved merge conflicts | single-source docs rule; CHANGELOG is the only log |
| Neon DSN found in committed docs | push-time docs/secret pattern scan (adopted above, A-3) |

## D. Action item for the OWNER (S3ntinel repo, not Mem3rade)

S3ntinel's own ops audit flags a `postgres://` DSN (Neon password) present
in committed tracker docs and recommends **rotating the Neon password
regardless** of cleanup, then deduping trackers + resolving 5 unresolved
merge-conflict blocks. Mem3rade is unaffected (no Neon use), but the
exposed DSN is a live credential concern in that repo.

## E. Cross-repo sync note

`Odwumawura/S3ntinel/Mem3rade/` is the auto-mirrored snapshot of this
project (both-repos-active decision, 2026-12-29). S3ntinel's own code is
NEVER copied into Mem3rade except by deliberate human decision — the
mirror is one-directional: Mem3rade → S3ntinel/Mem3rade/.
