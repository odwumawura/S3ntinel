# Agentic Trader — Conversation Record & Complete Bot Specification

**Compiled:** 1 December 2026 (Africa/Accra)  
**Purpose:** Preserve the conversation's decisions from the original crypto-profit discussion through the first Agentic Trader build, and record what exists versus what is still planned.  
**Related files:** [Crypto Profit Playbook](../crypto-profit-playbook.md) · [Implementation README](README.md) · [Latest demo report](outputs/report.md)

> **Scope and safety:** This is an educational product/build plan, not financial advice or a promise of profit. The current project is a research and paper-trading prototype. It does not place real exchange orders or hold user funds.

---

## 1. Executive summary

The conversation moved through four stages:

1. Understand how people can profit in volatile crypto markets—and why an AI should be cautious rather than promise easy returns.
2. Record the major crypto profit methods, their payers, requirements, and failure modes in a complete playbook.
3. Match those methods to the user's stated profile: wants to build, has coding skills, has under $500 of potential capital, and prefers a balanced 6–12 month horizon.
4. Start building the recommended **Edge Lab → Scanner** path as a paper-first, multi-strategy, agentic trader.

The agreed system is designed so that **quantitative strategies propose signals, an AI analyst may approve or veto them, and deterministic risk code has the final say**. DeepSeek is the preferred LLM, but the integration is provider-agnostic. The market-data layer is intended to be exchange-agnostic; the current Phase 1 feed is Binance public candles. The first release uses a mock analyst by default so it can run without API credentials.

**Current state:** Phase 1 scaffold exists and has been run. It includes a backtester, three starter strategies, a basic scanner, a mock/compatible-LLM analyst, a risk manager, and a historical paper simulator with a journal. There is no scheduled live paper loop, Telegram bot, public dashboard, live order execution, or verified DeepSeek run yet.

---

## 2. Conversation record, start to finish

### 2.1 Opening: crypto volatility, profits, and AI caution

The first question was about how people make money from volatile crypto and why an AI can seem reluctant to help. The central explanation was that returns do not appear from volatility alone: profit must have a source, while volatility also creates losses, liquidation risk, fees, and execution risk. An AI should not claim certainty or guarantee returns in a market it cannot reliably predict.

The framing we kept throughout the project:

- Look for **who pays and why** before believing a yield or trading strategy.
- Measure **expectancy**, not just win rate:

  `Expectancy = (win rate × average win) − (loss rate × average loss)`

- Include fees, slippage, funding, custody, and operational risk.
- Protect capital; do not use leverage as a shortcut.
- Treat an AI as an analyst and research aid—not an oracle or permission to bypass controls.

### 2.2 The all-methods crypto profit playbook

The user asked for a playbook covering all the ways people try to profit from crypto. That was created at `../crypto-profit-playbook.md` and presented. Its organizing principle is that crypto returns ultimately come from one or more of four sources:

1. Another trader or market participant taking the losing side / paying a premium.
2. Users paying fees for services such as swaps, borrowing, blockspace, or execution.
3. Token issuance/inflation distributing new tokens.
4. Borrowers or leveraged traders paying interest or funding.

The playbook covers these method families:

- **Investing:** spot buy-and-hold, dollar-cost averaging, early-stage/presale/ICO/IDO and small-cap investing, memecoin speculation, and basket/index exposure.
- **Active trading:** swing trading, day trading, scalping, trend following, mean reversion, breakout/momentum trading, shorting/margin/futures/perpetuals, options, grid/DCA bots, and copy trading/signals.
- **Market-neutral and quantitative methods:** cross-exchange and triangular arbitrage, statistical arbitrage/pairs trading, funding-rate arbitrage, cash-and-carry/basis trades, market making, liquidation/keeper bots, MEV, and flash-loan strategies.
- **Yield:** staking, liquid staking, DeFi/CeFi lending, liquidity provision (including impermanent-loss risk), yield farming, restaking, and options vaults/structured products.
- **Infrastructure:** proof-of-work mining and running validators/nodes.
- **Low- or no-capital paths:** airdrop farming, testnets/quests/bounties, bug bounties, learn-to-earn/faucets/play-to-earn, and freelancing paid in crypto.
- **Building and services:** exchange/broker businesses, development, audits, content and referral work, copy-trading leadership, signals/courses/communities, data products/scanners/tools, OTC, marketing, and community services.
- **Shady or harmful activity to recognize rather than copy:** pump-and-dumps, rug pulls, wash trading/fake PnL, guaranteed-return/Ponzi schemes, wallet drainers, and insider trading.

It also includes a comparison table, risk rules, a red-flag checklist, and a glossary. Important cautions include the risks of liquidation, impermanent loss, smart-contract/exchange failure, token inflation, false performance claims, and treating airdrops or memecoins as dependable income.

### 2.3 Personal goal brainstorm and choices

The user answered a short planning questionnaire:

- **Goal type:** build something (bot, product, or business).
- **Capital band:** small, under $500.
- **Timeline/risk:** balanced, about 6–12 months.
- **Skills:** can code.

Four candidate directions were discussed:

- **A — Edge Lab:** build a backtesting and paper-trading research system to find and reject strategies based on evidence.
- **B — Scanner:** turn useful, validated signals into a public scanner/dashboard and alerts product.
- **C — Automation service:** later offer safe automation or monitoring as a service, ideally non-custodial.
- **D — Security on-ramp:** use coding skills to build toward smart-contract security, audits, and bug bounties.

The user expressed interest in all of them but accepted the recommended starting sequence: **Goal A first, then grow it toward Goal B**. Goals C and D remain possible branches, not promised features of the current bot.

The playbook suggested a learning allocation framework of roughly 70% untouched reserve/conservative DCA, 20% potential live-test budget only after validation, and 10% tools. This was a planning framework, not an instruction to invest or a report of the user's actual balance. The bot's `$400` starting equity is a configurable **simulation default**, not confirmation of funds deposited or available.

### 2.4 Bot design choices

The user then asked to build an **agentic trader** with an AI brain, preferably DeepSeek. The following decisions were set:

- **Live trading authority:** follow the paper-first recommendation. Start in simulation/paper trading; no live-from-day-one. Consider tiny live testing only after an adequate record and hard limits.
- **Market scope:** exchange-agnostic architecture first; do not tie the overall design to one venue. Binance public OHLCV is only the initial data source.
- **AI provider:** the user has a DeepSeek API key and prefers DeepSeek, but asked for a provider-agnostic design. The key must be placed in a local `.env` file—not pasted into chat or committed to a repository.
- **Strategy scope:** multiple strategies, initially trend and mean-reversion, with funding-rate and spread scanning in the planned scanner. Momentum breakout was also added as a third Phase 1 strategy. Funding-rate and cross-exchange spread feeds are still future modules.
- **Risk authority:** deterministic code is the law. The AI cannot choose size, loosen limits, or override a veto from the risk layer. Brain errors must fail safe to VETO.

### 2.5 Phase 1 implementation and first run

A Python scaffold was written under `agentic-trader/`. The first run pulled public Binance BTCUSDT hourly candles and exercised the backtests, scanner, and mock-brain paper simulator. Running it exposed several defects and design gaps, which were addressed during the session:

- Daily loss state initially did not reset on a new calendar day; a calendar-day reset was added.
- The risk sizing assumed a 2×ATR stop but the paper simulator did not execute that stop; stop-loss handling was added to the paper simulator.
- A strategy with negative backtest expectancy could still be proposed to the brain; a preliminary gate now lets only strategies with positive measured expectancy enter the paper run.
- Report export depended on optional `tabulate`; it was replaced with a small built-in Markdown table writer.

Those changes made the demo complete and produced a journal and report. They do **not** make the results proof of a profitable edge. Known limitations and a data-timestamp anomaly are recorded in Section 8.

---

## 3. Bot mission, boundaries, and design principles

### Mission

Build an **Edge Lab** that can test strategies honestly, paper-trade promising candidates, record the AI's reasoning, and later power a useful crypto opportunity scanner. The project's stronger early value is the research tool, portfolio piece, and potential product—not an assumption that a small account can be reliably traded into wealth.

### Non-negotiable principles

1. **Paper first.** The current code places no real orders.
2. **Evidence before autonomy.** A backtest or AI approval is not a license to go live.
3. **Risk code outranks the AI.** The LLM is not allowed to size a position or change hard limits.
4. **Fail closed.** Malformed output, provider errors, or ambiguous decisions result in VETO.
5. **Costs matter.** Backtests must include fees and slippage; future derivatives modules must include funding and realistic execution costs.
6. **Reject dead strategies.** A strategy with negative out-of-sample expectancy should not be rescued by persuasive AI text.
7. **Keep secrets local.** API keys belong in a protected local environment file or secret manager, never chat, source control, frontend code, or logs.
8. **Be transparent.** Publish losses, drawdowns, trade counts, assumptions, and limitations alongside any performance claims.
9. **No guaranteed returns.** There is no promise that the bot, a strategy, or an AI provider will make money.

### Explicit non-goals for the current release

- No real order placement, exchange-account connection, wallet custody, or withdrawal permission.
- No claim that the current mock brain is DeepSeek or that a real DeepSeek run has been verified.
- No claim that the current results constitute a validated track record.
- No user-facing dashboard, subscription product, or Telegram service has been built yet.
- No capital allocation recommendation is being made by the software.

---

## 4. Planned system architecture

### Decision flow

```text
Market-data adapter
        ↓
Validated candles / indicators / regime context
        ↓
Quant strategy signals ──→ strategy eligibility gate
        ↓                       (research result, not AI authority)
AI analyst: APPROVE or VETO + brief rationale
        ↓
Hard-coded Risk Manager: limits, sizing, kill-switch, stop rules
        ↓
Paper executor + event journal
        ↓
Backtest / paper report → scanner → (later) dashboard and alerts
```

The AI is an **analyst**, not the trader of record. The final order permission in any future system must be the product of explicit risk rules and, at first, a paper-only executor.

### A. Configuration and secrets

**Built:** `trader/config.py`, `.env.example`.

- Loads settings from environment variables and a simple local `.env` loader.
- Supports `mock`, `deepseek`, and OpenAI-compatible provider settings.
- DeepSeek is configured as the preferred provider; mock mode works with no key.
- If a non-mock provider is selected without a key, configuration warns and falls back to mock.

**To do:** add a repository `.gitignore` that excludes `.env`, add a configuration validation/test suite, and ensure no secrets ever enter logs or browser-side code. The real user key has not been added to the workspace.

### B. Market data and indicators

**Built:** `trader/data.py`.

- Fetches public Binance klines (no exchange key) for the current default `BTCUSDT`, `1h`, up to 1,000 candles.
- Normalizes OHLCV data into a common `time, open, high, low, close, volume` shape.
- Falls back to seeded synthetic data if the public feed cannot be reached, so the demo can still run.
- Adds SMA(10/30), EMA(20), RSI(14), rolling z-score, a simplified ATR proxy, volume-spike ratio, and one-bar return.
- Labels a basic market regime (strong trend, high-volatility chop, or range).

**Planned:** a proper exchange/data-provider adapter interface; source and data-quality metadata; candle close-time checks; stale/future/duplicate/out-of-order candle rejection; caching/retry/rate-limit handling; then additional venues and derivatives data for funding and spreads. Synthetic data must always be visibly marked and must never be confused with live market history.

### C. Quant strategy library

**Built:** `trader/strategies.py`.

- **Trend following:** SMA(10) versus SMA(30) direction.
- **Mean reversion:** enter at z-score extremes (±1.5) with RSI confirmation; exit near the mean.
- **Momentum breakout:** 20-bar high/low breakout with a volume-spike condition; EMA(20) exit.

Strategies output long/flat/short states. They do not call the LLM or execute orders themselves.

**Planned:** keep the strategy library modular; add funding/basis, cross-venue spread, grid or other candidates only when their data, costs, and risk model are available. Every candidate must be compared with a simple benchmark and tested out of sample. The selected Phase 1 strategy list is not a claim that all three have an edge.

### D. Backtesting and strategy research

**Built:** `trader/backtester.py`.

- Uses a next-bar-open execution convention after a signal from the prior bar to reduce look-ahead.
- Includes configured per-side fees and slippage in closed-trade PnL.
- Sizes from a 1%-of-equity risk budget and a 2×ATR distance, with a notional cap.
- Reports return, number of trades, win rate, expectancy, average win/loss, maximum drawdown, and a basic Sharpe estimate; exports trade details to CSV.

**Planned/needed before trusting it:** separate train/validation/test periods; true walk-forward evaluation; explicit benchmark comparison; robustness to fees, slippage, funding, and gap risk; test for parameter sensitivity and multiple-market regimes; correct treatment of any open trade at the end of a test; and a dedicated unit-test suite. Strategy selection and evaluation must not use the same future data window.

### E. Strategy eligibility gate

**Built, preliminary:** `main.py` selects strategies whose measured expectancy is greater than zero and passes those names to the historical paper runner.

**Important limitation:** the current gate calculates expectancy from the same complete candle dataset that is then replayed by paper trading. This is data-selection leakage, not a valid independent paper test. The gate is only a prototype safeguard against obviously negative candidates. Replace it with a chronological process: choose on training data, freeze the rule, evaluate on later unseen candles, then keep collecting genuinely live paper data.

### F. AI analyst brain

**Built:** `trader/brain/provider.py` and `trader/brain/agent.py`.

- `MockProvider`: deterministic cautious rule-based stand-in for free testing.
- `OpenAICompatibleProvider`: sends a compact signal/regime context to an OpenAI-compatible chat-completions API. DeepSeek is the configured preference; other compatible services can be configured.
- The system prompt asks for a skeptical `APPROVE`/`VETO`, confidence, and one-sentence rationale—not a price prediction.
- The agent validates the response and defaults to VETO for malformed output or provider failure.

**Not yet verified:** a real request with the user's DeepSeek key. Provider compatibility is implemented in code, but that does not certify model quality or endpoint behavior. On the first real-LLM test, compare its decisions with mock decisions and log cost, latency, parse failures, and rationale; do not let it place orders.

### G. Risk Manager — “The Law”

**Built:** `trader/risk.py`, with defaults in `trader/config.py`.

Current configurable defaults:

| Control | Default | Meaning / caveat |
|---|---:|---|
| Starting equity | `$400` | Simulation default only; not a statement about actual funds. |
| Risk budget | `1%` per trade | Position is sized from a 2×ATR stop distance; real fills can lose more. |
| Daily loss limit | `3%` | Blocks new entries after the limit is hit; the paper runner resets by calendar day. |
| Maximum open positions | `1` | Current single-slot simulation. |
| Fee assumption | `0.10%` per side | Configured spot-like estimate; real venue/tier differs. |
| Slippage assumption | `0.05%` per side | Used by backtests; paper fills are not yet a realistic order-book simulation. |
| Notional cap | `95%` of equity | Prevents simulated position notional exceeding the cap. |
| Minimum notional | `$10` | Smaller calculated positions are rejected. |
| Stop distance | `max(2×ATR, 0.2% of price)` | Paper mode now records and checks the stop; it does not guarantee a real-world fill at that level. |

The risk manager may reject a signal even after the AI approves it. Future live trading must add independent tests, persistent kill-switch state, gap/slippage handling, position reconciliation, an emergency stop, and strict exchange API permission checks before any real order connector is considered.

### H. Paper executor and journal

**Built:** `trader/paper.py`.

- Replays bars in sequence; strategy signals compete for one simulated position slot.
- Reviews fresh signal edges with the analyst, then submits approved candidates to the risk manager.
- Logs review, open, close, stop-loss, and risk-block events in JSON Lines (`outputs/journal.jsonl`).
- Reports proposed, approved, vetoed, risk-blocked, closed, equity, return, and any open position.

**Planned:** a continuously running paper service consuming newly closed candles, durable state across restarts, duplicate-signal protection, better gap-aware fills and fee/slippage modeling, alerts on service/data failures, a proper trade ledger, and automated reconciliation. Historical replay is not the same as a 90-day live paper record.

### I. Opportunity scanner

**Built:** `trader/scanner.py`.

- Scanner v1 scores historical bars from volume spikes, absolute z-score, trend alignment, and RSI extremes; displays the top five bars.
- It is a basic price/volume screener, not a verified profitable signal and not a streaming alert service.

**Planned:** modular funding-rate extremes and cross-exchange price-spread modules, with fees/transfer constraints and executable liquidity considered; then alert routing (Telegram is the proposed first channel) and a dashboard. Scanner output should say what was observed, when, from which source, and why it scored—not promise a trade.

### J. Reporting and future product surface

**Built:** `main.py`, `outputs/report.md`, per-strategy CSVs, and `outputs/journal.jsonl`.

**Planned:** a transparent public dashboard/track-record page, initially a Vercel deployment candidate; public/free scanner functionality; and only later, if traders validate the need, premium alerts or a non-custodial automation service. No dashboard, Vercel deployment, premium tier, or Telegram integration has been built in Phase 1.

---

## 5. Roadmap and acceptance gates

### Phase 1 — Edge Lab prototype (**scaffold built; validation still in progress**)

Includes the current data fetch, indicators, three strategy prototypes, backtester, mock/compatible-LLM interface, risk manager, historical paper simulation, scanner v1, report, and trade journal.

**Before calling Phase 1 research-ready:** fix/validate timestamps; prevent data leakage in strategy selection; add out-of-sample tests and automated tests; add honest fills/stops and costs; document assumptions; verify the report can be reproduced.

### Phase 2 — Live *paper* operation and scanner modules (**planned; not built**)

- Run on each newly closed candle with persistent paper account state.
- Expand/cross-check market-data adapters; begin with selected liquid markets only.
- Add funding-rate and cross-exchange spread scanners and realistic fee/liquidity checks.
- Add Telegram alerts for events and service/data failures.
- Preserve every event and keep a transparent, tamper-evident-enough paper ledger.
- Compare mock and real DeepSeek analysis; the AI remains approval/veto-only.
- Start accumulating a real-time paper record. The target discussed before any live-money consideration is **at least 90 days**; longer is better.

### Phase 3 — Public Scanner / dashboard (**planned; Vercel is a candidate**)

- Present scanner signals and timestamped paper results with assumptions and drawdowns visible.
- Build a simple web dashboard and a public track-record page.
- Validate the product with actual traders before spending on premium features.
- Consider a free tier and paid alerts only if users demonstrably value the information.
- Use build-in-public updates and conversations with potential users to guide scope.

### Phase 4 — Tiny live test, only if separately approved and proven (**future, gated, not implemented**)

This is not automatic. It must not happen from day one. Before it is even considered:

1. Strategy has positive expectancy on unseen, cost-adjusted backtests across more than one market condition.
2. At least 90 days of clean live paper data (not just a historical replay), with acceptable drawdown and no unresolved safety issue.
3. Risk rules, stop behavior, gap handling, daily kill-switch, alerts, restart recovery, and exchange reconciliation pass tests.
4. Exchange API is trade-only with withdrawals disabled; keys are private and never sent to the browser or LLM.
5. Start with a deliberately tiny, separately approved amount (the playbook discussed at most a small 10–20% learning/test portion of the stack, not the full balance), with 1% risk limits and a manual kill switch.
6. Reassess frequently; stop if live behavior departs materially from paper assumptions.

Even if these gates pass, live trading can lose money. A positive past record does not ensure future returns.

### Optional branches (not committed features of the bot)

- **Goal C:** productize monitoring/automation for users while they retain custody and keys; requires security, legal, and support review.
- **Goal D:** pursue smart-contract security skills, audit contests, and bug bounties as a separate income/career path.

---

## 6. Phase 1 run record (exploratory only)

The last saved report (`outputs/report.md`) records a mock-brain run with 971 indicator-ready BTCUSDT 1h candles. The following numbers are **the program's reported outputs**, not validated performance claims:

| Strategy | Reported return | Trades | Win rate | Expectancy/trade | Max drawdown | Reported Sharpe | Current gate outcome |
|---|---:|---:|---:|---:|---:|---:|---|
| Trend following | +5.87% | 35 | 28.6% | +$0.64 | −14.00% | 1.48 | Eligible in prototype gate |
| Mean reversion | −19.70% | 31 | 41.9% | −$2.44 | −19.96% | Rejected in prototype gate |
| Momentum breakout | +13.65% | 23 | 39.1% | +$2.37 | −13.47% | Eligible in prototype gate |

The final historical paper replay reported:

- Starting simulation equity: `$400`.
- Ending simulation equity: `$398.54` (`−0.36%`).
- 60 candidate proposals; 2 approvals; 58 vetoes; 0 risk blocks; 2 closed trades; no open position at the end.
- Brain: `mock` (rule-based), not DeepSeek.

During debugging, an earlier run reported `−3.96%` and exposed a daily kill-switch that stayed active across multiple calendar days. After the daily reset was added, a run without strategy gating and executed stops reported `−17.89%`. The later run with strategy gating and stop handling reported `−0.36%`. These are successive prototype runs with multiple changes, not a controlled experiment proving those changes improve future results.

### Data integrity warning — resolve before interpreting the report

The CLI log said it fetched public Binance candles and displayed the range **2026-10-31 13:00 UTC through 2026-12-10 23:00 UTC**. The conversation's current date is **2026-12-01**, so the returned end timestamp is in the future relative to the date of this record. This inconsistency must be investigated. Until timestamps are validated against the source and future/incomplete candles are rejected, the reported historical metrics should be treated as **untrusted demo output**. The data window is also only about 40 days, and the strategy gate and paper replay reused the same dataset; it is not a 90-day live record or independent validation.

### Other known research limitations

- Only one symbol and one timeframe were used in the saved run.
- Three strategies and a small number of trades are not enough for statistical confidence.
- The prototype strategy gate uses the same window later replayed by the paper engine (selection leakage).
- The backtester sizes from an ATR stop but does not yet model that stop as a complete, gap-aware exit path; its end-of-window open-position treatment needs explicit testing.
- Paper stop fills assume the stop price and do not yet model adverse gaps or slippage consistently with the backtester.
- The simple ATR proxy, regime labels, Sharpe calculation, and assumptions need review and tests.
- Funding, basis, order-book liquidity, cross-exchange transfers, taxes, and exchange outages are not modeled.
- DeepSeek has not been run with the user's key; the final run used the mock brain.
- There is no automated test suite, persistent scheduled service, dashboard, or live executor yet.

---

## 7. Current project file map

- `main.py` — one-shot runner: fetch data, add indicators, backtest strategies, gate, paper-replay, scan, and write outputs.
- `README.md` — setup, architecture, and safety notes.
- `.env.example` — provider configuration template; contains no real API key.
- `requirements.txt` — Python dependencies.
- `trader/config.py` — defaults and environment loading.
- `trader/data.py` — Binance public klines, synthetic fallback, indicators, regime label.
- `trader/strategies.py` — trend, mean reversion, momentum breakout.
- `trader/backtester.py` — event-style historical simulation and metrics.
- `trader/risk.py` — deterministic risk gate and sizing.
- `trader/brain/provider.py` — mock and OpenAI-compatible provider.
- `trader/brain/agent.py` — skeptical approval/veto analyst; fail-safe veto.
- `trader/paper.py` — historical paper replay and JSONL journal.
- `trader/scanner.py` — price/volume scanner v1.
- `outputs/report.md` — saved summary of the latest run.
- `outputs/trades_*.csv` — per-strategy backtest trade details.
- `outputs/journal.jsonl` — agent review and paper-execution events.

The full method-by-method crypto education and personal roadmap remain in `../crypto-profit-playbook.md`.

---

## 8. Immediate next work, in priority order

1. **Fix and test data validity.** Confirm UTC timestamps, exclude future and unfinished candles, and record source/last-closed-candle time. Re-run and regenerate the report only after this passes.
2. **Make validation honest.** Split history chronologically; never select and score strategies on the same data. Add walk-forward/out-of-sample tests and benchmarks.
3. **Fix simulation realism.** Define stop and end-of-window behavior, adverse gap fills, fees/slippage on every entry/exit, and daily drawdown calculations; test kill-switch reset and boundaries.
4. **Add automated tests and reproducibility.** Unit tests for indicators, signal timing, position sizing, kill-switch, stops, provider parsing, and journal output; fixed synthetic fixtures for deterministic tests.
5. **Secure the project.** Add `.gitignore` for `.env` and generated files before initializing/pushing a repository; do not put the DeepSeek key in chat or commit history.
6. **Optional DeepSeek comparison.** Once the user creates a private local `.env`, compare mock versus DeepSeek decisions in paper-only mode. Do not allow a provider change to alter risk settings.
7. **Then build Phase 2.** Scheduled/live paper loop, durable state, funding/spread data modules, and Telegram alerts.
8. **Only then build Phase 3.** Vercel dashboard and public, transparent scanner product.
9. **Keep Phase 4 gated.** No live order execution until the stated evidence and safety gates are passed and explicitly approved.

---

## 9. Source-of-truth and status note

This document is the consolidated narrative/specification of the discussion and current project plan. The Python files and latest saved report are the source of truth for what is actually implemented; this document distinguishes that from proposed future work. If code and this plan disagree, verify the code and update this record rather than assuming a planned feature already exists.
