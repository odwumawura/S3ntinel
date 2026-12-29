# ROADMAP — prioritized, with acceptance criteria

> Ordered by risk-adjusted value. P0 = do before anything else of that tier.
> Rule of thumb from the research: paper-validate longer than feels necessary.

## P0 — make the paper run trustworthy
0. ✅ **DYOR gap analysis + improvement backlog** — see **docs/IMPROVEMENTS.md**
   (2026-12-29): Token-2022 extension gate SHIPPED; P1 held-token guard /
   cloud soft deadline / dead-man switch / Telegram receiver; platform
   capacity math for Turso + Vercel free tiers.
1. ✅ **Dev-sell & only-buys emergency exits** — DONE 2026-12-27 (Helius key
   provided): `src/safety/helius.py` + exit engine 1b/1c. At entry (Solana)
   a WATCH WALLET is assigned: token creator (if holding supply) > flagged
   insider > largest holder (RugCheck full report, 1 extra call per entry).
   Every ≤60 s the Helius feed is checked; an outgoing transfer of the mint
   after entry ⇒ full exit "watch wallet sold (dev/whale exit)". Stall exit:
   zero sells in m5+h1 while buys continue and position older than
   `only_buys_no_sells_minutes` ⇒ "possible sell-block". Covered by
   `tests/test_emergency_exits.py` (7 assertions incl. buy-not-sell,
   pre-entry-sell-ignore, failed-tx-ignore).
2. ✅ **24/7 cloud paper run (Path A)** — DONE 2026-12-28: Turso cloud DB
   (`src/db_remote.py` sqlite-compatible HTTP shim + `get_conn()` env
   dispatch), Vercel ONE-Flask-app deployment (`api/app.py` + pyproject
   entrypoint; CRON_SECRET-guarded cycle route, single-flight locks) +
   hosted dashboard, cron-job.org 1-min external trigger. GitHub Actions
   scheduler REJECTED for time-sensitive runs (measured hours-late platform
   delays — see CHANGELOG); scan.yml kept as screening fallback. Cutover
   checklist: docs/DEPLOY.md.
2. ✅ **Slippage realism pass** — DONE 2026-12-26: liquidity-aware model
   (`estimate_slippage_pct`: CPMM impact × multiplier + overhead) used in
   paper fills and the round-trip guard; 2026-12-27 upgraded to REAL Jupiter
   route impact where a route exists.
3. ✅ **Paper-week report generator** — DONE 2026-12-26: `reports/daily.py`
   + shared `src/stats.py` + dashboard `/api/stats`. Telegram delivery live
   since keys were added (2026-12-27).

### First paper-run insight (2026-12-26, 6 trades, small sample)
All 5 closed bonding_curve entries died within ~45 min (liquidity collapse
exits, ~−98% each). Possible responses (do NOT act on n=5 alone): tighten
`bonding_curve.min_buyers_5m` / `min_volume_5m_usd`, raise
`scoring.entry_threshold`, or restrict bonding_curve to post-graduation
tokens only. Collect ≥30 paper trades before tuning.

## P1 — better inputs
4. **PumpPortal/GMGN keyed feeds** for bonding-curve progress + graduation
   events (unofficial endpoints are Cloudflare-blocked — use keyed APIs).
   - Acceptance: migration/bonding_curve strategies use real curve/grad data
     when key present, fall back cleanly when absent.
5. **Holder distribution for Solana** via Helius (top-10 %, single-holder)
   replacing the neutral 0.5 in the holders component.
   - Acceptance: holders component populated for Solana tokens; scorer docs
     updated.
6. **Copy-trade feed** — Helius webhooks for `tracked_wallets`; wires the
   existing `copy_trade` strategy and `extra["smart_buy_usd"]`.
   - Acceptance: a tracked wallet's buy ≥ min_smart_buy_usd produces a BUY
     path with exit-when-wallet-sells honored.

## P2 — intelligence
7. **Alpha ingestion** (X lists, Reddit, Telegram alpha channels) → LLM
   narrative inputs; discordance detection against on-chain stats.
   - Acceptance: narrative prompt receives external signals; discordant
     candidates capped at 0.3 narrative score (already enforced).
8. **Backtester** — replay DB-captured reports through the exit engine for
   fast config iteration.
   - Acceptance: same code path as live exit engine; documented caveats.

## P3 — productization
9. **Live execution wiring** (only on explicit user request):
   Solana Jupiter sign+submit (solders/solana-py), EVM router calls (web3.py).
   - Acceptance: testnet/devnet tx succeeded; guard intact; RUNBOOK §9
     checklist updated; burner-wallet guidance kept.
10. **Dashboard auth + hardening** (token or basic auth; rate limiting).
11. **Docker/Compose** packaging; systemd unit examples.
12. **Multi-strategy allocation caps** (per-strategy risk budgets).

## Explicitly NOT planned
- Latency sniping or MEV — wrong tool, wrong infra, wrong risk profile.
- Auto-loosening safety gates to raise trade count.
- Signals as a service / generalization for other users before the user's own
  paper results justify it (user decision: build for self first).
