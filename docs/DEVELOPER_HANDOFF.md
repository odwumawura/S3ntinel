# Developer Handoff: Crypto Strategy Lab

**Document type:** Product + technical handoff for an independent developer  
**Current phase:** Planning / pre-development  
**Current status:** No production code, no exchange API keys, no funded trading account, and no live trading approval

---

## 1. Executive summary

We want to build a small, testable crypto trading research system that can:

1. Download and validate historical crypto market data.
2. Test simple chart-based strategies honestly, after fees and realistic costs.
3. Run the most credible strategy in paper/dry-run mode against live market data.
4. Later test whether machine learning or verified news improves the simple baseline.
5. Only consider a tiny live deployment after separate written approval from the project owner.

The inspiration came from a viral post describing eight AI trading agents. We are **not** trying to recreate the post's claimed overnight returns or build eight autonomous LLM traders. We are extracting the useful parts: specialized components, separation of duties, risk checks, audit logs, and alerts.

The real product is a **strategy laboratory with a controlled paper-trading bot**, not a “money printer.”

---

## 2. What success looks like

### Phase 1 success

A developer should be able to deliver a system that:

- Runs locally on the owner's Windows PC using Docker Desktop/WSL 2.
- Uses Freqtrade in dry-run mode with **no real exchange keys**.
- Downloads historical OHLCV data for a small static list of liquid spot pairs.
- Runs at least two explainable baseline strategies.
- Produces a reproducible backtest report including fees, drawdown, trade count, exposure, and benchmark comparisons.
- Passes Freqtrade lookahead and recursive-bias checks.
- Can run forward in dry-run mode and produce a readable trade/decision journal.

### What success does **not** mean

- It does not mean the strategy is profitable.
- It does not mean paper profits will become live profits.
- It does not mean the bot should be connected to real money.
- It does not mean the system must hit a target such as turning $100 into $500.

The owner's aspirational example is $100 to $500 in roughly three months. That is a 5x result and must **not** be treated as an engineering target, promise, or optimization quota. A system that correctly rejects weak strategies and preserves capital is behaving correctly.

---

## 3. Fixed constraints

| Area | Constraint |
|---|---|
| Total project budget | **$100 total**, including any eventual trading capital, hosting, conversion costs, fees, and AI/API costs |
| Initial external spend | Target **$0**. Do not buy a VPS, paid data feed, GPU, dashboard, or LLM API plan without owner approval |
| Owner location | Ghana |
| Candidate exchanges | Binance, Bitget, KuCoin |
| Initial exchange direction | Binance is the preferred local test candidate if public API access works from the owner's PC; Bitget is the practical fallback for remote research because its public API worked from our sandbox |
| Owner hardware | Windows PC, **12 GB RAM**, can be left on |
| Docker status | Docker Desktop is **not installed yet** |
| Initial trading mode | Backtest + dry-run/paper only |
| Markets | Spot only |
| Leverage/futures | Out of scope for v1 |
| Token sniping/new memecoins | Out of scope for v1 |
| News-driven instant buying | Out of scope for v1 |
| API keys | Do not request, generate, store, or use real trading keys during Phase 1 |

### Important environment note

Binance's public API returned HTTP 451 from the remote Arena sandbox. That was caused by the sandbox network location, **not** by the owner's PC in Ghana. Binance may work normally from the owner's Windows machine. This must be tested locally using a public, no-key endpoint before selecting the local paper-trading exchange.

Freqtrade documentation lists Binance, Bitget, and KuCoin as supported spot exchanges. Docker on Windows is acceptable for development, data download, backtesting, and paper testing. Freqtrade warns that Windows/WSL clock drift can affect exchange requests, so this Windows setup should not automatically be treated as the final unattended live-trading host.

---

## 4. Core design principle

Separate these responsibilities:

```text
Market data ──> Research lab ──> Strategy candidates ──> Backtest / paper test
                                                        │
                                                        v
                                              Deterministic risk gate
                                                        │
                                                        v
                                               Freqtrade dry-run
                                                        │
                                                        v
                                        Trade journal, reports, alerts

LLM researcher ──> Written hypothesis ──> Isolated test ──> Paper challenger
                         │
                         └── Cannot deploy itself to live trading
```

### Rules that must not be broken

1. An LLM must never hold exchange keys.
2. An LLM must never directly place a live order.
3. An LLM must never change live risk limits.
4. External news and web content are untrusted input.
5. The execution layer must be able to stop independently of all AI components.
6. Every accepted and rejected decision should leave an auditable reason.
7. “No trade” is a valid and often correct output.
8. No strategy is promoted because an AI sounds confident. It is promoted only if evidence improves after realistic costs.

---

## 5. Recommended stack

| Layer | Recommended choice | Reason |
|---|---|---|
| Language | Python 3.12+ | Matches Freqtrade ecosystem |
| Trading/backtest engine | Freqtrade stable via Docker | Free, open source, includes backtesting, dry-run, persistence, FreqUI, and exchange integrations |
| Local runtime | Docker Desktop with WSL 2 on Windows | Owner already has a suitable PC; avoids adding VPS cost |
| Exchange access | Freqtrade/CCXT integration | Avoids building a custom exchange/order engine |
| Initial ML | FreqAI + LightGBM, Phase 3 only | CPU-friendly and designed for rolling retraining |
| Research data | Freqtrade data files first; Parquet where useful | Simple and reproducible |
| Trading records | Freqtrade SQLite database | Built in; do not add another database initially |
| Analysis | pandas/polars as needed | No separate analytics platform required |
| Monitoring | FreqUI first | Avoid paying for or building a dashboard prematurely |
| Alerts | To be decided later; Telegram is an option | Must be authenticated and must not expose secrets |
| LLM | No paid bot API initially | Use interactive research sessions first; add a capped API only if justified |
| Optional dashboard later | Vercel may host a read-only web UI | Vercel must **not** host the continuously running trading worker |

### Why Freqtrade?

Freqtrade already handles much of the dangerous and tedious plumbing:

- Exchange connectivity through CCXT
- Historical data download
- Backtesting
- Dry-run/paper trading
- Order and trade persistence
- Strategy callbacks
- Web UI
- Optional FreqAI machine learning

Our custom work should focus on strategies, evaluation quality, risk rules, experiment tracking, reporting, and later research-agent workflows. We should not rebuild an exchange execution engine unless evidence later shows Freqtrade is the wrong tool for a different strategy class.

### Known Freqtrade limitations

- It is primarily candle-based, not a high-frequency order-book engine.
- Standard backtests can be too optimistic because they may assume fills at the requested price without slippage.
- It is suitable for the first chart-strategy experiment, not for proving second-by-second news trading or cross-exchange arbitrage.
- Backtests never replace forward dry-run testing.

---

## 6. Scope by phase

## Phase 0 — Local environment and project scaffold

### Deliverables

- Git repository initialized with a clear README.
- Docker Compose setup using the official stable Freqtrade image.
- Example configuration with no secrets.
- `.gitignore` covering databases, logs, downloaded data where appropriate, models, and local environment files.
- Windows setup guide for Docker Desktop/WSL 2.
- Smoke test proving Freqtrade starts in dry-run mode.

### Acceptance criteria

- `docker compose` can start the Freqtrade container successfully.
- No exchange API key is required.
- A new developer can follow the README and reproduce the setup.
- The system clock/timezone issue on Windows is documented.

---

## Phase 1 — Data and baseline strategy lab

### Initial market defaults to test

These are starting defaults, not final trading decisions:

- Exchange: Binance if local public API works; otherwise Bitget
- Market type: Spot
- Quote currency: USDT
- Candidate pairs: BTC/USDT and ETH/USDT first; optionally add SOL/USDT after the pipeline works
- Primary timeframe: 1h completed candles
- Secondary experiment: 15m only after 1h pipeline is reliable
- Pair list: Static whitelist; no dynamic pair rotation initially

### Data requirements

The system should:

- Download historical OHLCV data for the selected pairs/timeframes.
- Record exchange, pair, timeframe, requested range, actual range, download timestamp, and data source.
- Detect missing candles, duplicate timestamps, non-monotonic timestamps, and obvious invalid OHLCV rows.
- Refuse to silently backtest on a dataset known to be incomplete.
- Make the dataset/config used for each run identifiable.

### Baseline strategies

Implement at least two simple, explainable strategies. Exact parameters can be proposed by the developer, but they must be fixed before evaluating the main result and must not use future data.

#### Baseline A — Trend / breakout

Example concept:

- Enter when a completed candle closes above a rolling prior high.
- Require price to be above a longer moving average.
- Optionally require volume above its rolling baseline.
- Exit on trend failure, trailing stop, time stop, or predefined risk exit.

#### Baseline B — Mean reversion

Example concept:

- Identify an oversold deviation using RSI, Bollinger Bands, or distance from a moving average.
- Enter only when the broader market is not in a strong breakdown, if that filter is defined in advance.
- Exit when price returns toward the mean, after a time stop, or on risk exit.

#### Benchmarks

Every report must compare against:

- No trade / cash
- Buy-and-hold for the same period
- The other baseline strategy

### Evaluation requirements

Reports must include, at minimum:

- Starting and ending paper balance
- Net return after fees
- Maximum drawdown
- Number of trades
- Win rate
- Average win and average loss
- Profit factor where meaningful
- Total exposure/time in market
- Longest losing streak
- Monthly or period breakdown
- Trades list with entry/exit reason
- Rejected-signal count and reasons where available

Performance must be shown under more than one cost assumption. Until the owner's actual account fee is verified, test conservative scenarios rather than assuming the lowest advertised fee. Include slippage sensitivity even if the Freqtrade backtest itself assumes ideal fills.

### Bias controls

The implementation must:

- Use only completed candles for decisions.
- Avoid negative shifts or any future-data leakage.
- Run `freqtrade lookahead-analysis`.
- Run `freqtrade recursive-analysis`.
- Use walk-forward or clearly separated train/test periods for any parameter or model selection.
- Record how many strategy variants were tried, not only the winner.

### Phase 1 acceptance criteria

- Historical data can be downloaded and validated with one documented command.
- Both baselines can be backtested with one documented command each.
- A report is generated in a human-readable format.
- Re-running the same code/config/data produces the same result.
- Lookahead and recursive checks have been run and their outputs saved.
- No live keys, deposits, or paid services are used.

---

## Phase 2 — Forward dry-run/paper operation

### Deliverables

- Dry-run configuration using live market data but simulated orders.
- Static pair whitelist.
- Simulated starting wallet aligned to the research scenario, initially $100 unless the owner approves a different test amount.
- Conservative proposed paper risk settings:
  - Maximum open trades: 1
  - Maximum paper stake per position: $20 equivalent, subject to exchange minimums in simulation assumptions
  - Daily/weekly pause rules to be tested
- Trade and decision journal.
- Health checks for stale data, container restart, and failed data downloads.
- Daily summary and weekly review report.

### Acceptance criteria

- Dry-run operates for an agreed test window without manual babysitting.
- The strategy version and configuration do not change silently during the test.
- Restarts do not create duplicate paper trades.
- Reports distinguish paper results from real fills.
- Any simulated trade can be traced to a candle, strategy version, and reason.

---

## Phase 3 — FreqAI challenger

Only start this phase after Phase 1 and Phase 2 are reliable.

### Goal

Test whether a supervised ML model improves on the simple rule baseline after costs. FreqAI model retraining is not the same as autonomous strategy invention. The model must have a fixed prediction task.

### Candidate features

Use numeric features available at decision time, for example:

- Candle returns over multiple completed periods
- Candle body, upper wick, lower wick, and range ratios
- Distance from moving averages
- Rolling volatility / ATR
- Relative volume
- RSI or similar bounded indicators
- Trend strength
- Broader BTC market context when the traded pair is not BTC

### Candidate target

Define the label before training, for example:

- Future return over the next N completed candles after estimated transaction costs
- Classification into positive / neutral / negative outcome buckets

The future values used as labels must never be available as input features.

### Promotion rule

A FreqAI challenger may replace a baseline in paper mode only if it:

- Beats the simple baseline on unseen data
- Remains positive under worse fee/slippage assumptions
- Does not create unacceptable drawdown
- Produces enough trades to evaluate
- Is reproducible from recorded code, config, data range, and model identifier

Do not start with reinforcement learning. It may be researched later, but it is not the first model to trust.

---

## Phase 4 — LLM research agent prototype

This is a research assistant, not a trader.

### Allowed jobs

- Propose a written trading hypothesis.
- Suggest a new feature or strategy variant.
- Explain backtest weaknesses.
- Summarize rejected trades and paper-trading behaviour.
- Classify verified news into structured records.
- Produce a daily/weekly research digest.

### Not allowed

- Holding or requesting exchange keys
- Placing orders
- Changing live strategy code automatically
- Changing risk limits
- Declaring a strategy “safe” or “profitable”
- Treating social-media hype as verified fact

### Required hypothesis format

Every agent proposal should be stored in a structured form:

```json
{
  "hypothesis_id": "H-001",
  "title": "Short description",
  "market_mechanism": "Why this might work",
  "proposed_change": "Exact rule or feature change",
  "expected_effect": "What should improve",
  "failure_modes": ["How this could be wrong"],
  "evaluation_plan": "Datasets, periods, baselines, and cost assumptions",
  "promotion_criteria": "What result would justify paper testing"
}
```

The agent may create challengers in isolated experiments. A human reviews promotion from backtest to paper, and separately from paper to any live test.

---

## Phase 5 — News research, only if justified

News is a signal, not a source of profit by itself.

If news is added, each event must store:

- Source name and URL
- Source type: official / regulator / exchange / reputable secondary source
- Published timestamp if provided
- **Received timestamp from our system**
- Classification timestamp
- Asset identity, with ambiguity resolved explicitly
- Event type
- Duplicate/superseded status
- Market price and liquidity at first actionable observation
- Final decision: trade considered, rejected, or ignored, with reason

Never backtest as if the system knew the news at publication time if it actually received it later. Never let a headline directly trigger a live order in v1.

---

## 7. Explicitly out of scope for v1

Do not build these unless the owner creates a separate approved project:

- Eight autonomous LLM trading agents
- Custom exchange execution engine
- High-frequency trading
- Cross-exchange arbitrage
- CEX/DEX arbitrage
- Market making
- Futures, margin, leverage, or shorting
- Options strategies
- Solana token sniping
- Memecoin/new-token bots
- Wallet-copy trading
- Social-media signal scraping as a primary strategy
- Paid signal groups
- Custom public dashboard
- Paid VPS deployment
- Reinforcement learning as the primary live strategy
- Any system that promises returns

These may be researched later, but they are different products with different risks and infrastructure.

---

## 8. Risk and safety requirements

These requirements apply even in paper mode so the habits are correct before real money is ever discussed.

### Secrets

- Never commit API keys, secrets, passwords, seed phrases, or private keys.
- Never paste secrets into chat, prompts, tickets, screenshots, or logs.
- Use local environment files or Docker secrets where appropriate.
- Provide `.env.example` with placeholder names only.

### Future live-trading prerequisites

No developer is authorized to enable live trading under this handoff. If a later phase is approved, it must use:

- A dedicated exchange account or subaccount where practical
- Trade-only API permissions
- Withdrawals disabled on the API key
- IP allowlisting where supported
- Small isolated balance
- Explicit written approval of exchange, pairs, strategy version, capital, risk limits, and shutdown procedure

A trade-only key can still lose money through bad trades. “No withdrawals” does not make a bot safe.

### Operational fail-safes

The design should eventually include:

- Manual kill switch / pause
- Maximum position and total exposure limits
- Daily loss and drawdown pauses
- Stale-data detection
- Exchange/API error pause
- Unknown-order-status pause
- Restart reconciliation against actual exchange state
- Immediate alerts for unexpected fills, balance mismatch, or risk breach

Stop-loss orders can slip, fail, or behave differently by exchange. Do not describe a planned stop as a guaranteed maximum loss.

---

## 9. Proposed repository structure

The developer may adjust this, but the repository should remain simple:

```text
crypto-strategy-lab/
├── README.md
├── docker-compose.yml
├── .gitignore
├── .env.example
├── docs/
│   ├── WINDOWS_SETUP.md
│   ├── OPERATIONS.md
│   ├── DECISIONS.md
│   └── EXPERIMENT_LOG.md
├── user_data/
│   ├── config.example.json
│   ├── strategies/
│   │   ├── BaselineBreakout.py
│   │   └── BaselineMeanReversion.py
│   ├── data/
│   ├── logs/
│   └── notebooks/
├── research/
│   ├── validate_data.py
│   ├── generate_report.py
│   └── templates/
└── tests/
    ├── test_indicators.py
    ├── test_no_lookahead.py
    └── test_report_generation.py
```

Requirements:

- Pin the Freqtrade image/version used for the project.
- Record strategy and config versions for every run.
- Do not mix research notebooks with live execution code.
- Keep generated reports out of source control unless they are intentional samples.

---

## 10. Suggested development tickets

### Ticket 1 — Repository and Docker scaffold

- Official Freqtrade Docker Compose setup
- Dry-run-only example config
- Windows setup documentation
- Smoke test

### Ticket 2 — Market data pipeline

- Download BTC/USDT and ETH/USDT OHLCV data
- Validate completeness and timestamp ordering
- Save dataset metadata

### Ticket 3 — Baseline strategies

- Implement trend/breakout strategy
- Implement mean-reversion strategy
- Add reason codes for entries, exits, and rejections where practical

### Ticket 4 — Evaluation report

- Backtest both baselines
- Compare against cash and buy-and-hold
- Add fee/slippage sensitivity tables
- Save trades and summary metrics

### Ticket 5 — Bias and reproducibility checks

- Run lookahead analysis
- Run recursive analysis
- Add no-lookahead tests
- Document dataset splits and tried variants

### Ticket 6 — Forward dry-run

- Configure unchanged dry-run bot
- Add health/status checks
- Generate daily and weekly summaries

### Ticket 7 — FreqAI challenger, after owner review

- Implement LightGBM challenger
- Compare against the best simple baseline
- Produce promotion/rejection recommendation

### Ticket 8 — Research agent prototype, after owner review

- Structured hypothesis generation
- Isolated experiment runner
- Human approval workflow

---

## 11. Questions the developer should answer before coding Phase 1

Please respond with a short technical plan covering:

1. Which Freqtrade version/image will you pin, and why?
2. Will you start with Binance or Bitget for local dry-run, and how will you test public API access from the owner's Windows PC?
3. Which exact baseline rules do you propose?
4. How will you prevent lookahead bias?
5. Which fee and slippage scenarios will you include?
6. How will reports be generated and reproduced?
7. What tests will prove the dry-run system is working?
8. What blockers do you see with Windows, Docker, WSL 2, or the 12 GB RAM limit?
9. What is your estimated time for Phase 0 and Phase 1?
10. What paid service, if any, do you think is necessary? Default answer should be none.

Do not proceed to FreqAI, news trading, or live trading without owner review of the Phase 1 result.

---

## 12. Open decisions for the project owner

These are not blockers for Phase 0/Phase 1 research, but they block any live deployment:

- Which exchange account will eventually be used?
- What are the actual account-specific spot fees?
- What are the actual minimum order sizes for selected pairs?
- How much of the $100 total budget may be exposed to trading if live trading is ever approved?
- What daily and total drawdown should pause the bot?
- Must every live trade be manually approved, or only strategy promotion and exceptions?
- Which alert channel should be used?
- Is the Windows PC reliable enough for the intended dry-run window?
- Will a Linux VPS ever be justified, given it would consume much of the $100 budget?
- How long must a strategy remain in paper mode before it can even be proposed for live testing?

---

## 13. Background on the viral “8-agent” post

The post claimed an account grew from $294 to $36,782 overnight using agents named Scanner, Risk, Sniper, Whale, Rug, Exit, Hype, and Desk Manager. We treat that story as unverified marketing-style content, not as evidence.

It also mixed two different businesses:

- BTC spread/arbitrage across centralized exchanges such as Binance, Bitget, and HTX
- Speculative Solana token screening for mint authority, liquidity locks, and honeypot risk

Those require different data, execution systems, accounts, and risk controls.

The linked repositories were mostly real libraries, but they did not perform the roles claimed:

| Claimed role | Repository actually provides |
|---|---|
| Scanner / solders | Solana Python/RPC primitives, not token discovery |
| Risk / backtesting.py | Historical strategy backtesting, not honeypot checks |
| Sniper / Jupiter tools | Solana swap tooling, not Binance/Bitget/HTX arbitrage |
| Whale / Meteora DLMM SDK | Meteora liquidity-pool operations, not general whale tracking |
| Rug / Polars | Data analysis, not rug detection |
| Exit / Plotly | Charts, not exit execution |
| Desk Manager / pyfolio | Portfolio analytics, not live bot management; original project is unmaintained |

The useful lesson is architectural: separate discovery, risk checks, execution, monitoring, and reporting. The bad lesson would be copying the claimed returns or wiring random repositories together and calling them agents.

---

## 14. Useful references

- Freqtrade: https://github.com/freqtrade/freqtrade
- Freqtrade documentation: https://www.freqtrade.io/en/stable/
- Freqtrade Docker quickstart: https://www.freqtrade.io/en/stable/docker_quickstart/
- Freqtrade exchange notes: https://www.freqtrade.io/en/stable/exchanges/
- Freqtrade backtesting: https://www.freqtrade.io/en/stable/backtesting/
- Freqtrade lookahead analysis: https://www.freqtrade.io/en/stable/lookahead-analysis/
- FreqAI: https://www.freqtrade.io/en/stable/freqai/
- Docker Desktop on Windows: https://docs.docker.com/desktop/setup/install/windows-install/
- Bank of Ghana VASP Act FAQ: https://www.bog.gov.gh/wp-content/uploads/2026/03/VASP-Act-FAQs.pdf
- Bitget fee schedule: https://www.bitget.com/fee

Future research only, not v1 dependencies:

- Cryptofeed: https://github.com/bmoscon/cryptofeed
- Hummingbot: https://github.com/hummingbot/hummingbot
- NautilusTrader: https://github.com/nautechsystems/nautilus_trader

---

## 15. Handoff instruction to the developer

Start with **Phase 0 and Phase 1 only**.

Before writing a large amount of code, send back:

1. A short implementation plan
2. Your proposed Freqtrade version and exchange choice
3. Your exact baseline strategy definitions
4. Your testing and anti-lookahead approach
5. Your Phase 0/Phase 1 estimate
6. Any blockers or assumptions

Do not connect real funds. Do not ask the owner to create trading API keys yet. Do not purchase infrastructure. The first milestone is a reproducible, no-key research and paper-trading system that can tell us whether any simple strategy deserves further work.
