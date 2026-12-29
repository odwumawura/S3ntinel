# AUDIT.md — auditor guide

> What this system claims, where the evidence lives, how to re-verify every
> claim yourself, what is intentionally NOT done, and what to scrutinize.
> Written for someone reviewing with fresh eyes (human or AI).

## 0. How to audit this repo (30-minute pass)

```bash
python -m compileall -q src dashboard bot.py tests      # compiles
python tests/test_offline.py                             # offline E2E, no network
python bot.py --once                                     # live-API scan, paper fills
python -m dashboard.server &  curl -s localhost:8787/api/status | head   # dashboard JSON
```
Then read §1 (invariants) and grep the cited functions. Every claim below
names the file/function that implements it and the evidence that it held at
v0.1.0.

## 1. Core claims → implementation → evidence

### C1. "Honeypots / unsellable tokens are rejected"
- **Impl**: `src/safety/honeypot.py` (Jupiter SOL→token→SOL round-trip; sell
  fails or returns <50% ⇒ honeypot) · `src/safety/goplus.py` (`is_honeypot`,
  `cannot_sell` — GoPlus simulates on-chain for EVM) · enforced in
  `src/safety/checker.py::_check_solana/_check_evm` under
  `safety.reject_on_honeypot`.
- **Evidence**: Jupiter round-trip live-verified during v0.1.0 scans
  (`honeypot_sim: pass` on real mints). Offline test asserts the check path.
- **Scrutinize**: time/amount-gated traps that pass a 0.01-SOL sim but block
  larger sells (documented limitation, §5). DexScreener-fallback heuristic
  (buys-only) can misclassify a legit brand-new token as honeypot — it FAILs
  closed, which is the intended direction of error.

### C2. "LP/authority/holder/tax checks run before any buy"
- **Impl**: `src/safety/checker.py` (LP lock ≥80%, mint/freeze authority,
  top10 ≤35%, single ≤20%, dev ≤10%, taxes ≤10% — all from config `safety:`).
- **Evidence**: cross-verified against raw RugCheck on a live-scanned token
  (`lpLockedPct: 100`, `score_normalised: 1`, `risks: []` — our checks
  matched exactly). Log: `REJECT <sym> (...)` on failures.
- **Scrutinize**: thresholds live in `config.yaml` — confirm the deployed
  file hasn't been loosened.

### C3. "Unverifiable tokens are never bought"
- **Impl**: checker sets `c.extra["safety_data_ok"]=False` when RugCheck/GoPlus
  has no data; `Engine._evaluate` forces WATCH.
- **How to re-verify**: scan a brand-new RugCheck-unknown mint and read the
  report row (`decision='WATCH'`, reason "safety data incomplete").

### C4. "Each trade risks exactly risk_per_trade% at the stop"
- **Impl**: `RiskManager.position_size` = bankroll×1.5% ÷ |−30%|, capped 5%
  bankroll; `PaperBroker.buy` fills with slippage+fee.
- **Evidence**: offline test — $1000 bankroll ⇒ $50 position.
- **Scrutinize**: paper slippage is now liquidity-aware
  (`estimate_slippage_pct`: CPMM impact × 1.5 + 0.3% overhead, fixed 1.5%
  fallback when liquidity unknown) — still a MODEL, not measured depth;
  live fills must be compared against paper (see §5).

### C5. "Kill switch, daily cap, streak cooldown work"
- **Impl**: `RiskManager.can_enter` (drawdown ≥25% ⇒ block + set
  `kill_switch_tripped`; daily pnl ≤ −8%; cooldown until timestamp; max 6
  open), `record_close` (streak ≥5 ⇒ 120-min cooldown; sets flag; emits
  events). State persists in `risk_state` across restarts.
- **Evidence** (offline test, verbatim tail):
  ```
  risk: bankroll = 1122.94 streak = 0.0
  risk: loss streak 5 → cooldown until 02:27
  risk: KILL SWITCH — drawdown 26.7%
  gate after heavy losses: False - KILL SWITCH: drawdown 26.7% >= 25% — all trading halted
  ```
  Live evidence: 7th concurrent entry blocked — "risk gate blocked entry on
  3DDAMIEN: max open positions (6) reached".
- **Scrutinize**: `daily_day` rolls at UTC midnight; `drawdown` uses realized
  pnl only (open losses appear via current_price in dashboard, not in the
  kill-switch math) — a violent unrealized drawdown does NOT trip the kill
  switch until positions close. Known accepted gap; see §5.

### C6. "TP ladder + moon bag behave as documented"
- **Impl**: `Engine._manage_one` — cumulative targets 50%@2x / 75%@4x /
  100%@8x; trailing 25% on peak after any TP; break-even armed in the same
  cycle as the first TP; time stop 180 min @ <1.10x; liquidity-collapse exit.
- **Evidence** (offline test trace): 2.2x ⇒ 50% sold + break-even armed;
  6x ⇒ 75% sold; fade to 4x ⇒ moon bag trailed out, position closed,
  realized +$126.16 on a $50 entry (with the liquidity-aware slippage model;
  was +$122.94 under the old fixed model).
- **Scrutinize**: `sold_fraction` is of-ORIGINAL and maintained by
  `PaperBroker.sell` (fraction-of-remaining semantics converted). A mismatch
  here previously caused a negative-size sell — covered by the offline test.

### C7. "Live execution cannot happen by accident"
- **Impl**: `LiveGuard` requires env `ALLOW_LIVE_TRADING=true` AND CLI
  `--i-understand-live` AND chain private key; `LiveExecutor` stubs raise
  `NotImplementedError` at signing; `Engine._enter` catches and demotes to
  WATCH.
- **How to re-verify**: `grep -n assert_live src/execution/live.py` (4 call
  sites: buy/sell × solana/evm) and try `python bot.py --live` without .env flags.

### C8. "Dev/whale sells trigger an emergency exit"
- **Impl**: at ENTRY (Solana) `Engine._assign_watch_wallet` picks the watch
  wallet from RugCheck's full report (creator holding supply > insider-flagged
  holder > largest holder) and stores it on the position (1 extra RugCheck
  call per entry). `Engine._manage_one` check 1b polls Helius
  (`src/safety/helius.py::wallet_sold_token`) at most every 60 s per position;
  an outgoing transfer of the held mint after entry ⇒ full exit. Check 1c:
  zero sells (m5+h1) while buys continue and position older than
  `only_buys_no_sells_minutes` ⇒ exit ("possible sell-block").
- **Evidence**: `tests/test_emergency_exits.py` — dev-sell closes with the
  right reason; stall closes; healthy flow does NOT trigger; parser ignores
  incoming transfers (buys), pre-entry sells, and failed txs. Live Helius
  parse validated 2026-12-27 with the operator's key.
- **Scrutinize**: the Helius free feed is polled (60 s granularity) — a dev
  can sell inside that window before detection; largest-holder fallback can
  watch a non-dev whale (intentional: whales matter too).

### C9. "Secrets stay out of logs and code"
- **Impl**: secrets only via `Config.secrets` (env); `src/log.py` has no
  secret-logging call sites; `.gitignore` excludes `.env`, DBs, pycache.
- **Scrutinize**: grep `logger.` for variable content that could contain
  keys; check any future live code does not log the private key (a classic
  leak).

## 2. Invariant checklist (assert on every release)

- [ ] `python tests/test_offline.py` passes unchanged or updated intentionally
- [ ] AST scan for `Config.get` positional defaults prints nothing (AGENTS.md §5)
- [ ] `grep -n "safety_data_ok" src/` — set False on every no-data path,
      consulted before BUY
- [ ] safety FAIL cap (≤25) still present in `checker.safety_score`
- [ ] `can_enter` still the ONLY entry gate bypassed by nothing
      (`grep -n "can_enter" src/engine.py`)
- [ ] guard call sites intact in `src/execution/live.py`
- [ ] no new dependencies without justification in `requirements.txt`
- [ ] config keys added in code exist in `config.yaml` (and vice versa:
      RESERVED keys documented in `docs/ROADMAP.md`)

## 3. Data provenance

Free public APIs, no keys: DexScreener (prices/liquidity/volumes/discovery),
RugCheck (Solana risk reports), GoPlus (EVM risk data), Jupiter (route
simulations). Response shapes captured in `docs/ARCHITECTURE.md` §9 were
verified against live responses in December 2026; if a provider changes its
schema, expect parse-level degradation to WATCH (safe direction), not crashes.

## 4. Known gaps that are DECLARED (config exists, enforcement doesn't)

These are marked RESERVED in `config.yaml` and tracked in `docs/ROADMAP.md`:
`discovery.require_socials` · `safety.min_holder_count` ·
`safety.min_unique_buyers_1h`.
An auditor should treat "config knob exists" as NOT a claim of enforcement.
Formerly-declared gaps now ENFORCED (since 2026-12-27, Helius-backed):
`exits.emergency_exit_on.dev_sells` (watch wallet = creator > insider >
largest holder; outgoing mint transfer ⇒ exit) and
`exits.emergency_exit_on.only_buys_no_sells_minutes` (stall detection).
Evidence: `tests/test_emergency_exits.py` (7 assertions) + live Helius parse
validation.

## 5. Honest limitations & risk disclosures

1. **Paper slippage is modeled, not measured end-to-end.** Since
   2026-12-26 Solana fills use REAL Jupiter route impact for the traded
   amount when a route exists (sells: value-equivalent route — symmetry
   approximation); EVM and route-less tokens use the CPMM estimate
   (0.3% + 1.5×size/(liquidity/2)) + 0.5% fee. Real fills can still be
   worse (rugs mid-fill, MEV, FAILED FILLS — paper always fills, reality
   sometimes doesn't); paper P&L remains an optimistic ceiling on costs.
   Jupiter hosts change over time (v6 → lite-api); the client tries both.
2. **Kill switch sees realized P&L only** (see C5) — a basket of deeply
   underwater positions does not trip it until they close.
3. **Free-data blind spots**: no wallet-level intel (dev sells, bundler
   clusters beyond RugCheck's flags, smart-money flows); Solana holder
   distribution comes from RugCheck risk flags, not raw holder lists.
4. **Sim size bias**: honeypot sim uses 0.01 SOL; time/amount-gated traps can
   pass small sims (fail-closed direction for the buys-only heuristic).
5. **Single-process, single-region**: API latency/geo matters for sniping;
   this bot is deliberately NOT a latency sniper.
6. **LLM is advisory**: narrative score only nudges the social component
   (≤10% of alpha weight); discordance caps at 0.3; absence degrades cleanly.
7. **Dashboard has no auth** — bind it to localhost/VPN or put a reverse
   proxy with auth in front before exposing; it is read-only (plus scan
   trigger) but leaks your P&L.
8. **SQLite is fine for one bot**, not for horizontal scale; risk_state is
   hand-editable (protect the file like money).
9. **Backtesting is absent**; paper-on-live is the only validation so far.
   Weeks of paper ≠ proof of edge. Nothing here is financial advice; meme
   coins can go to zero; position sizing exists because individual positions
   WILL go to zero.

## 6. Incident playbook (for whoever inherits this)

- Runaway buys / weird decisions: stop the process, `cp data/bot.db
  data/bot.db.snap`, inspect `reports`/`trades` tables, reset with fresh DB.
- Suspected honeypot held in paper: `positions.closed=0` row + manually sell
  via dashboard data or wait for stop; check `checks` JSON in `reports`.
- API outage: engine logs exceptions and continues; verify with
  `LOG_LEVEL=DEBUG python bot.py --once`.
- Telegram token leaked: revoke via BotFather (`/revoke`), rotate `.env`.
