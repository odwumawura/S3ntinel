# Meme gate tracker (M5) — the paper evidence clock

Intent: `docs/USER_INTENT.md` §2.24. **Instrumentation only** — this
milestone builds the scoreboard. It enables no live trading (no live
adapter exists), and the micro-live pilot stays **blocked** until the
criteria below are met *and* the owner gives separate written approval
(§2.5). No scoreboard result can self-approve a pilot.

## The gate, in order

1. **7-day mechanics shakedown** — from the first dashboard-approved
   paper snipe, prove the machinery end-to-end:
   - approval flow exercised (`MEME_APPROVAL_GRANTED` + approved open),
   - Moonbag 2× half-sale fires (`MOONBAG_CAPITAL_RECOVERED`),
   - trailing-stop exit managed (`MOONBAG_EXITED`),
   - every exit journalled with a numeric `net_profit_usd`.
2. **14–30 day clean-paper window** (starts when shakedown time ends),
   with **50–100 closed paper trades** and **positive expectancy after
   costs** (mean `net_profit_usd` over closes; paper slippage/fees are
   already haircut into those numbers since M3).
3. **Written owner approval** — separate decision, never automatic.

## When the clock starts (epoch rule)

The epoch is the timestamp of the **first approval-token-era open**
(`MOONBAG_SNIPE_OPENED` with `approval_source=USER_APPROVAL_TOKEN` —
the M4 two-step flow). Older journal history does not count: the
Dec-2026 manual entries used pre-haircut accounting that overstated
recovery, and including them would flatter expectancy with stale
numbers. The derivation is printed in every report (`epoch_source`),
so the start of the clock is auditable, never quietly resettable.

Until that first approved snipe, the report is `NOT_STARTED` with the
instruction to run one — which is the current state of the repo
journal as of M5 (verified live; five Dec-22 test-era trades exist
and correctly do not count).

## Reading the report

`GET /api/meme/gate` on the serving process (Render) returns JSON:

- `phase`: `NOT_STARTED` → `SHAKEDOWN` → `GATE_IN_PROGRESS` →
  `CRITERIA_MET` (pilot *still* blocked — see `pilot.reason`).
- `days_since_epoch`, `gate_days_elapsed` (after shakedown),
  `shakedown_complete`, `checklist{...}` + `shakedown_checklist_complete`.
- `counters`: approvals, opens, half-sales, closes (with/without PnL).
- `expectancy`: expectancy USD/trade (headlined), total PnL, avg
  win/loss, win/loss counts (win rate deliberately not headlined, §2.18).
- `criteria{gate_days_ok, closed_trades_ok, expectancy_ok, all_met}`
  and human-readable `blockers` — an empty blockers list plus
  `CRITERIA_MET` is the only "go" signal, and even then the pilot
  needs the owner's written approval.

Counts come from the journal file of the serving process. The journal
also mirrors to Neon (one-way analytics sync); the gate reads the
operational journal, which on Render is the complete record.

## The wiring fix that came with M5

Inventory found `update_moonbag()` (2× sale + trailing exit) had **no
production caller** — snipes opened and journalled, but exits never
fired outside tests. The meme worker now drives the stored position
each cycle (`_update_active_moonbag`: fresh scan price, fail-closed on
any error, persisted back to state; the executor journals transitions
itself). Management runs regardless of operating mode / meme
enablement — disabling new entries never orphans an open position.

Known limits, stated plainly:

- Dashboard state tracks **one** `active_moonbag` at a time (pre-existing);
  the journal remains the full record the gate counts from.
- One price scan per cycle for the stored moonbag (DexScreener/RugCheck
  via the existing scanner) — acceptable at worker poll intervals.
- The daily-loss breaker's start-of-day memory still resets per cloud
  tick (majors side; noted in `docs/OPERATING_MODES.md` as follow-up).

## Owner actions that move the gate

1. Run one dashboard-approved paper snipe → clock starts (shakedown day 0).
2. Let the worker manage it; watch `GET /api/meme/gate` checklist items
   turn true as the 2× sale / exit fire.
3. Accumulate closed trades; expectancy must be positive *after* the
   haircut costs already inside the numbers. Nothing to tune mid-gate —
   changing strategy/risk mid-window invalidates the evidence, which is
   the point of pre-registering the test (§2 Strat Candidate Queue).
