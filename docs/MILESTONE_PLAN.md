# S3ntinel — Milestone Plan (Draft for Owner Approval)

**Basis:** `docs/USER_INTENT.md` v4 (owner decisions §2). Every milestone cites
the intent it serves. **Cost: $0** — free-tier-first (§2.25) until the bot
proves useful and the owner approves spend. No milestone certifies itself:
each closes only with the evidence listed (quality gates, USER_INTENT §6).

**Order:** M0 → M1 → M2 → M3 → M4 → M4.1 → M5 → M2.1 → M6. M7 needs owner
answers (§4.2). M8 after M3. M9 before any sharing/live. M10 last, trigger-based.

---

## M0 — Governance & gates setup
*Intent: §2.5, §2.16, §2.25; Quality gates 1, 8.*

- Owner approves `USER_INTENT.md` v4 + this plan; both committed via PR.
- Verify/add PR CI: full Python test suite + JS tests + lint must pass on every
  PR. No direct-to-main merges from here on.
- Ops truth-check (free tier): exactly **one** Render worker instance; Neon
  `DATABASE_URL` actually set; Vercel `VITE_API_URL` correct; GH Actions cron
  healthy. Record findings.
- **Owner decision needed:** cleanup scope for the duplicated brief files and
  the tracker copies (conflict markers + sensitive-looking values). Tree-only
  scrub vs history purge is the owner's call.
- **Acceptance/evidence:** merged docs PR; CI green; ops checklist recorded.

## M1 — Real-data law compliance
*Intent: §2.17; Quality gate 5. Fixes known violations.*

- Remove the synthetic-data fallback in `core/market_data.py` — missing/failed
  data ⇒ explicit "unknown", signal withheld (fail-closed).
- Remove hardcoded seed state from `dashboard/src/App.jsx` (watchlist/journal
  seeds) — honest loading/empty/offline states instead.
- Repo-wide audit for other invented market values in production paths.
- Tests use **recorded real API responses** as fixtures; add fail-closed tests
  (source down ⇒ no signal, no fake price).
- **Evidence:** before/after grep report; new tests green; dashboard shown
  offline vs live with honest states.

## M2 — Feed verification: the "18 dimensions" reality check
*Intent: §2.9, §2.15; Quality gates 3, 7.*

- Probe every wired source live and timestamp it: Binance, Bitget, OKX,
  CoinGecko + collectors; DexScreener, RugCheck (memes). Report per feed:
  alive?, freshness, latency, failure behaviour, source-health score.
- Fix or formally retire dead/unreliable feeds; the dimension list is then
  amended to what is **verified**, and improved/extended per §1 allowance.
- Cross-confirmation on the majors path: a signal needs agreement from ≥2
  independent sources (or an explicit, logged override rule); contradictions
  surfaced to the user, never silently averaged away.
- **Evidence:** timestamped feed-health report attached to PR; fixture tests
  per source.


## M2.1 — Feed reliability fixes (completed)
*Intent: §2.9, §2.15; Quality gates 3, 7. Triggered by the first scheduled
feed-health run (2026-12-27, 8/10 OK): Binance candles HTTP 451 and the
RugCheck probe FAIL. Owner chose M2.1 before the M6 spec.*

- OKX wired as the majors confirmation source: fallback chain
  Bitget → OKX → Binance; confirmed pair Bitget+OKX (Binance retained only
  as last-resort single-source). OKX public candles coped with the
  `BTCUSDT`→`BTC-USDT` mapping, 1H bar names and the 300-bar cap.
- RugCheck scanner now parses the real `tokenInfo` shape (with legacy
  `token`/top-level fallbacks) and treats absent authority keys as
  UNVERIFIED (fail-closed ≥80 block) — previously missing authorities
  parsed as `None` and were scored as renounced (fail-open).
- Feed probe checks the real `authorities_verified` report field (the old
  `authority_state` check could never pass) and probes OKX candles.
- Evidence: `docs/FEED_RELIABILITY.md`; 182 tests OK (2 OKX parser + 5
  RugCheck parsing regression tests added). Live re-verification rides the
  twice-daily feed-health workflow on GitHub-hosted runners.

## M3 — Honest backtest & paper trading
*Intent: §2.5, §2.17, §2.18; Quality gate 4.*

- Enforce out-of-sample evaluation always (fix the path where the backtester
  can evaluate on the full frame); fees + slippage scenarios in every report;
  variants-tried log; lookahead/recursive checks recorded.
- Meme paper executor: verify/add conservative **slippage + fee haircut** so
  paper results approximate real fills (this is what makes the §2.24 gate
  meaningful).
- Expectancy-first reporting from the journal: trade count, avg win/loss,
  expectancy/trade, max drawdown, longest losing streak — win rate shown but
  never headlined.
- **Evidence:** sample report with costs; no-leakage test; paper-fill model
  documented.

## M4 — Modes & trading types, enforced server-side
*Intent: §2.11, §2.12, §2.23; Quality gate 6. Paper only — the execution-mode
ceiling (paper until a live adapter exists and is owner-approved) is unchanged.*

- Autonomy levels become engine state (persisted, audited): **Autonomous**
  (bot acts within rules), **Co-Pilot** (human approves), **Expert** (full
  control). Existing UI levels mapped/renamed to owner names.
- Type gating by mode + user setting: spot / futures / meme enablement;
  **meme execution always requires user approval** (incl. Autonomous);
  Co-Pilot user selects type per trade idea.
- LLM structurally cannot hold keys, place orders directly, or change risk
  settings — proven by test, not assertion.
- **Evidence:** mode×type test matrix (API + engine); approval-flow walkthrough.

## M5 — Meme gate instrumentation
*Intent: §2.24 (owner-approved gate).*

- Gate tracker: 7-day shakedown checklist (mechanics), then counters for
  **days elapsed, paper-trade count, expectancy after costs**; gate report
  (go/no-go) generated from real journal data.
- Micro-live pilot stays **blocked** until gate criteria met + separate
  written owner approval (§2.5) — instrumentation only in this milestone.
- **Evidence:** live gate report from real paper trades; checklist signed off.

## M6 — DEX→CEX listing-watch (paper research)
*Intent: §2.26 (owner-approved), §2.15, §2.17.*

- Spec first (owner-approved): official CEX announcement sources only;
  candidate log (every token, incl. never-listed); paper entry at next
  tradable price + slippage haircut; exit rules (% TP/SL, max hold time).
- Build watcher + paper tracker reusing existing paper-executor patterns;
  daily hit-rate/expectancy report. Fake-announcement sources explicitly
  rejected (adversarial rule).
- **Evidence:** event log report over first live events — no cherry-picking;
  missed/dud candidates visible.
- **Spec (2026-12-28, awaiting owner approval):** `docs/M6_LISTING_WATCH_SPEC.md`.
  Owner decisions recorded: paper entry on the **DEX at announcement**;
  official sources **Binance/Bitget/OKX** first (KuCoin/Bybit/Gate.io +
  more documented as probe-gated phase-2 expansion); **RugCheck audit
  gates entry** (fail-closed). Judge: ≥30 closed paper trades, expectancy
  after haircut, kill ≤0. Spec approved (PR #19); **M6.0+M6.1 built**
  (shadow watcher: official-source detection, DexScreener mapping,
  fail-closed audit gate, candidate log; `docs/LISTING_WATCH.md`).
  Venue endpoints verify via `announce.*` feed-probe rows — disabled
  until a row passes. **M6.2 built:** paper entries/exits (§6 rules) +
  judge report (≥30 gate, binding kill); live epoch pending a passing
  venue row + `LISTING_WATCH_ENABLED=1` on a reachable host.

## M7 — Futures paper loop
*Intent: §2.12. **Blocked on owner §4.2 answers** (venue, leverage caps).*

- Verify futures data (price, funding, open interest) on real feeds.
- Paper simulator with funding, fees, and liquidation-distance guardrails;
  default 1× in paper until owner sets caps. No live leverage without the
  full §2.5/§5 live prerequisites.
- **Evidence:** funding-costed paper report; guardrail tests.

## M8 — Governed learning loop
*Intent: §2.10.*

- Journal lessons → written proposals (hypothesis format: mechanism, rule
  change, expected effect, evaluation plan, promotion criteria) → owner
  approve/reject queue → applied changes recorded in a changelog.
- Test-enforced: the bot cannot apply its own proposals or alter risk
  settings (approval flag + settings integrity check).
- **Evidence:** end-to-end demo: lesson → proposal → approval → applied,
  with a rejected proposal shown blocked.

## M9 — Adversarial & security hardening
*Intent: §2.15; Quality gate 7. Required before sharing or any live pilot.*

- Majors manipulation defences: outlier/wick filters, stale-data halts,
  source-disagreement halts, rate-limit backoff; meme side already fail-closed
  on rug checks — extend with wash-volume/liquidity sanity checks.
- API authentication (Phase 2 of `EXECUTION_MODE_ARCHITECTURE.md`) before any
  externally reachable write endpoint is exposed to other users.
- Secrets audit incl. the M0 tracker-cleanup decision.
- **Evidence:** hardening checklist + tests for each halt condition.

## M10 — Share-readiness (~1,000 users)
*Intent: §2.14, §2.22, §2.23. Trigger: bot proven useful + owner spend decision.*

- Design (not yet build): accounts/auth, per-user customizable settings
  (modes, types, risk within hard ceilings), isolation between users,
  support/ops runbook, Ghana VASP advice checkpoint (§2.7).
- Infra spend only at this trigger, from revenue — never before.
- **Evidence:** owner-approved design doc; spending plan with real prices.

---

## Standing rules for all milestones

- Plan-before-code per milestone (short spec attached to the PR; owner
  approves M5-next-step and M6-spec explicitly).
- Evidence rule: test output + timestamped real-data run in every PR.
- $0 spend without written owner approval (§2.16/§2.20/§2.25).
- Remaining USER_INTENT §4 opens block only their milestones (futures caps →
  M7; autonomous stake caps → M4 defaults confirmation; meme approval screen
  → M4/M5 UX detail).

---

## Strategy Candidate Queue

Every strategy — existing or future — is judged by the same protocol, so new
ideas enter disciplined instead of drifting in (USER_INTENT §2.18 expectancy,
§2.15 adversarial, §2.10 governed learning).

**Intake protocol**

1. **Payer first:** the proposer (owner, developer, or the bot via M8) must
   state who pays and why. No payer hypothesis ⇒ not a candidate.
2. **Real data only:** sources must pass an M2-style live verification probe.
   Unverifiable data ⇒ candidate parked, not papered-over with simulations.
3. **Pre-registered paper test:** entry/exit rules, fees + slippage
   assumptions, and minimum sample size fixed *before* the test. Every
   candidate and variant is logged, including failures — no cherry-picking.
4. **Promotion path:** Candidate → Paper test → Gate review (expectancy after
   costs, trade count, drawdown) → micro-live proposal → owner's written
   approval (§2.5). The bot may propose; it never promotes itself.
5. **Kill criteria are binding:** a killed candidate stays in this history
   with its reason. Re-entry needs new data or a new edge hypothesis.

| Candidate | Who pays | Real data needed | Paper test | Kill criteria | Status |
|---|---|---|---|---|---|
| Spot trend / breakout | Persistent directional flow; late movers | Bitget/OKX OHLCV (verified M2, repaired M2.1) | M3 honest backtest + paper; ≥100 trades out-of-sample | Expectancy ≤ 0 after costs | **ACTIVE** (Loop A) |
| Mean reversion | Overreactors, panic sellers | OHLCV + RSI/Bollinger (verified M2) | Same M3 protocol, regime-tagged separately | Expectancy ≤ 0 after costs | **ACTIVE** baseline |
| Meme momentum (tight rules) | FOMO chain buyers | DexScreener + RugCheck, fail-closed | M5 gate: 7d shakedown → 14–30d + 50–100 trades, slippage haircut | Gate fail, or expectancy ≤ 0 after costs | **ACTIVE paper** (approval-gated, §2.24) |
| Funding carry | Leveraged perp traders paying funding | OKX/Bitget funding, OI, spot+perp prices | Delta-neutral paper over ≥30–90d funding data, fees + rebalance costs | Net expectancy ≤ 0, or hedge-break losses breach threshold | CANDIDATE — verify existing module (M2/M3) |
| DEX→CEX listing-watch | Late buyers into listing pump | Official CEX announcements only + DEX price/liquidity | M6 spec (`docs/M6_LISTING_WATCH_SPEC.md`): log every candidate, DEX entry at announcement + slippage, defined exits; judge over ≥30 events | Expectancy ≤ 0 after slippage | **M6.2 BUILT** — live epoch pending venue verification + host enable (M6, §2.26) |
| Liquidation-cascade alerts | Forced sellers/buyers at liquidation prices | Funding/OI extremes; liquidation feeds if freely available (verify M2) | Alert log + paper entries vs no-trade baseline | No edge vs baseline in logged sample | CANDIDATE (alerts first) |
| Token-unlock events | Late holders before unlock supply | Unlock calendars (source reliability verified M2) | Event log measuring pre/post-unlock drift; paper only | No measurable drift net of costs | CANDIDATE (research) |
| Basis / cash-and-carry | Futures–spot basis gap | Futures + spot prices, funding (M7 venue) | Delta-neutral paper incl. fees and roll costs | Net expectancy ≤ 0 after costs | QUEUED (M7) |
| Lead-lag / cross-venue alerts | Slow venue repricing | Multi-venue prices (Binance/Bitget/OKX) | Alert-latency paper log incl. fees + slippage at realistic size | Edge erased by latency/fees | QUEUED research |
| Whale-move alerts | Whale accumulation/distribution footprints | On-chain flows (collectors, verified M2) | Alert log; following only with cross-confirmation (§2.9) | Follow-expectancy ≤ 0 | QUEUED (alerts only) |
| Grid / DCA automation | Range chop (grid); savings discipline (DCA) | OHLCV | User-feature paper sims; judged on user outcomes | Poor user outcomes/comprehension | QUEUED product (M10) |
| LP fees / market making | Swappers and takers | DEX pool data, order-book depth | Paper sim including impermanent-loss estimates | IL + losses exceed fees earned | FUTURE (capital stage) |
| Options / volatility premium | Option buyers | Options chains/pricing (access TBD) | Paper only when data + capital stage fit | — | FUTURE |
| Staking / yield features | Protocols and borrowers | Verified real rates | User feature; amounts trivial at current capital | — | FUTURE feature |
| Airdrop / testnet tracking | Protocols distributing tokens | Official task/eligibility sources | Tracking usefulness only; no sybil automation | ToS/sybil risk ⇒ exclude | WATCH / caution |
