# Crypto Strategy Lab: Project Brief

Last updated: 2026-11-25
Status: planning. This file is the handoff document for future build sessions. No bot code, exchange account integration, trading keys, live deployment, or trades have been created in this workspace.

## 1. Goal and Reality Check

Build a low-touch, testable crypto strategy lab that can discover, evaluate, and paper-trade ideas, then run an approved strategy with tightly bounded risk if the evidence supports it. Automate the repetitive research and monitoring, not the decision to relax safety rules.

The user's example goal is to grow $100 to $500 in about three months. That is a 5x ending balance, a $400 gain, and roughly 71% compounded growth per month. It is an aspiration, not a promised outcome, a reasonable base-case forecast, or a quota the agent may chase. Keeping the $100 rather than trading an unproven strategy is an acceptable result. Report results *after* exchange fees, slippage, hosting, AI API use, and other operating expenses.

This is an engineering plan, not a claim that a profitable trading strategy has been found. Paper results are not real fills. Capital, including all $100, can be lost if the user later elects to trade live.

## 2. Decisions, Defaults, and Open Questions

### Confirmed Intent

- We do intend to write our own code. An existing trading engine can save time, but it cannot supply a profitable strategy for us.
- The initial work is local research and paper/dry-run testing, with no exchange keys required. There is no approval to place live orders or spend money.
- The user is in Ghana, reports that they can access Binance there, also names Bitget and KuCoin as available exchanges, and has **$100 total** for both capital and all operating costs. There is no separate hosting or AI budget.
- The user has a Windows computer with 12 GB RAM that they can leave on. Docker Desktop is not installed yet. The PC can host local research and paper testing without a VPS subscription; uninterrupted live trading on that host is a separate reliability decision.
- The desired experience is mostly unattended monitoring and a concise digest, with immediate alerts for exceptional conditions. It is not a system that nobody ever checks.
- An AI researcher can suggest experiments and summarize evidence. Real-money execution and risk limits must not be controlled by unconstrained LLM output.

### Recommended Starting Defaults (Not Yet User-Approved Configuration)

- Use Bitget's public data for research in this remote workspace, where Binance's public API is blocked. On the user's Windows computer, Binance is a reasonable *candidate for no-key local paper tests* if its public API works there; verify locally rather than assuming that a browser login proves API access. Use one exchange and two or three liquid spot pairs with a static pair list. No venue selection here is a commitment to fund or trade.
- Completed 15-minute or 1-hour candles rather than second-by-second trading. Exact timeframe and markets are hypotheses to test.
- Compare at least one simple chart-based rule with a no-trade baseline and buy-and-hold. Add one FreqAI/LightGBM challenger only after the rule-based baseline works end-to-end.
- No leverage, margin, futures, new-token sniping, or auto-trading directly from headlines in version one.
- Initial example limits *if the full $100 were available to trade*: one position, at most $20 exposed in it, at most $1 planned loss on a trade, pause after $3 lost in a day or $10 peak-to-trough. The actual funded balance would be smaller if the all-in $100 pays for anything else; scale limits to the real balance and verify exchange minimums. These are proposed controls, not guarantees of maximum loss.
- Automatic testing and paper-trading of challengers is allowed; promotion to real-money trading requires a separate explicit user decision.

### Must Resolve Before Live Trading

- Confirm the chosen exchange's Ghana-specific terms, account/KYC status, provider authorisation where applicable, supported spot pairs, account-specific fees, minimum order size, API permissions, and stop-order behavior. The user's stated ability to use a platform does not establish its regulatory status.
- Decide how much of the $100 all-in budget can be spent on any eventual live trading versus GHS-to-USDT conversion, trading costs, electricity, and other expenses. Start with $0 committed to paid infrastructure.
- The actual amount of capital the user is willing to lose, and whether the proposed exposure/drawdown limits are acceptable.
- Install Docker Desktop with the WSL 2 backend on the user's 12 GB Windows PC, then verify Windows version/build, virtualization, container startup, power/sleep settings, and clock reliability. A paid VPS is not recommended within the current $100 total budget; if a dashboard is desired, decide whether the built-in UI suffices.
- Vercel is connected for this conversation but has not been used or deployed to. It is an optional future dashboard host, not a replacement for the persistent trading worker.
- Whether news is a version-one research feature or a later addition. News collected without point-in-time timestamps cannot be backtested honestly.
- Preferred alert channel, AI provider/API budget, and whether the user wants manual approval for *every* live trade or only for strategy promotion and exceptions.

## 3. What Makes Money, and What Does Not

Separate the source of a return from a signal that suggests when to act:

| Potential return mechanism | Examples | Version-one status |
| --- | --- | --- |
| Directional/price-action trading | Trends, breakouts, ranges, reversals, candlesticks, momentum | Research first |
| Mean reversion and relative value | Pairs, rotation, statistical relationships | Research candidate |
| Arbitrage | Cross-exchange, triangular, CEX/DEX | Read-only research later; small capital and two-leg risk |
| Market making | Collect spread while quoting both sides | Later; adverse selection and inventory risk |
| Funding/basis and derivatives | Hedged funding, futures spreads, options/volatility | Out of initial scope; complexity and leverage risk |
| On-chain opportunities | Liquidations, DEX discrepancies | Separate execution and chain-risk stack |
| Liquidity provision/incentives | Pool fees/rewards | Adjacent to trading; not risk-free income |

News, on-chain wallets, social sentiment, token listings, and whale activity are *signals*, not independent sources of profit. A news item might help a directional strategy or tell a market maker to stop quoting. The bot must be able to conclude "no trade."

An always-on bot can beat the user's personal reaction time. That does not mean it beats professional, automated news readers, or that a price available before a headline was still available after our system saw it. For each event record publication time, receipt time, classification time, market price at first actionable observation, and any actual order/fill times.

## 4. Lesson From the Viral Eight-Agent Post

The original post claims an overnight jump from $294 to $36,782 with 104 trades. That story is unverified and should not set requirements or expected returns. It mixes centralized-exchange BTC spread trading with speculative Solana-token screening. These are different strategies, with different venues, accounts, execution engines, and risks. "No withdrawal permission" is useful for a centralized-exchange API key, but is not a universal safety property of a wallet that can sign on-chain transactions. A 2% slippage ceiling is not a profitability check, and a -6% stop cannot guarantee a -6% maximum loss.

Most repos in the post are legitimate libraries assigned fictional agent roles. Some original links are truncated, so the exact Jupiter/Meteora/Plotly/pyfolio destinations cannot be proven from the post:

| Claimed agent | Likely repo | Actual use |
| --- | --- | --- |
| Scanner | https://github.com/kevinheavey/solders | Solana Python primitives and RPC types, not pair discovery |
| Risk | https://github.com/kernc/backtesting.py | Historical OHLCV strategy testing, not honeypot or mint checks |
| Sniper | A `jup-ag/jupiter...` repo, possibly https://github.com/jup-ag/jupiter-swap-api-client | Solana swap client, not centralized-exchange arbitrage. Do not copy old API examples blindly; see current Jupiter Swap V2 docs |
| Whale | https://github.com/MeteoraAg/dlmm-sdk | Meteora pool/position operations, not generalized wallet surveillance |
| Rug | https://github.com/pola-rs/polars | Data analysis, not on-chain rug detection |
| Exit | https://github.com/plotly/plotly.py | Charts, not automatic exit decisions |
| Hype | No linked repo | Requires a defined data source and an evaluated signal |
| Desk manager | https://github.com/quantopian/pyfolio | Historical portfolio analytics, not live alert management; original repo is unmaintained |

Do not clone and run unknown "sniper" bots or paste live keys into LLM prompts or third-party dashboards.

## 5. Architecture and Privileges

```text
One exchange's OHLCV data ----> timestamped research store ---> rule baselines ---+
Official public news ----------> verified event records --------> optional features +--> risk gate --> Freqtrade dry/live --> exchange
                                                    FreqAI model --+                         |
                                                                                              +--> order/trade ledger --> alerts + review

LLM researcher --> proposed hypothesis --> isolated backtest --> paper challenger --> human-reviewed promotion
```

| Component | Responsibility | Permissions |
| --- | --- | --- |
| Data ingestion | Collect completed candles, exchange metadata, and later news with source and receipt timestamps | Public/read-only data |
| Strategy lab | Reproducible datasets, feature generation, baselines, walk-forward experiments, experiment logs | No trading credentials |
| LLM research agent | Propose rules/features and explain experiment results; classify verified news into structured records | Research-only; no exchange keys, live code deployment, or risk-limit changes |
| Statistical model | Estimate a defined outcome using information available at decision time; retrain on a schedule | Prediction only; does not create orders directly |
| Deterministic strategy/risk gate | Check allowed pairs, trade size, total exposure, data freshness, costs, and pause conditions | Explicit, reviewed configuration |
| Freqtrade | Backtest, dry-run, handle orders/positions/fees and trading records for candle-based strategies | No API key in dry-run; restricted trade-only key only after explicit live approval |
| Observer | Reconcile exchange state, audit decisions and rejections, alert user, provide daily/weekly reports | Read-only status; any emergency pause action must be authenticated |

The LLM and external news are untrusted inputs. They cannot instruct the runtime to ignore rules, execute arbitrary code, reveal secrets, or change live settings. The research agent can change a candidate in an isolated test, not production strategy code. The execution service must be able to pause independently of all AI components.

## 6. AI Plan: Three Different Things

1. **Deterministic rules:** Start with simple, explainable price-action ideas. This establishes a benchmark and a working paper-trading loop without AI inference costs.
2. **Supervised ML:** FreqAI can retrain a model such as LightGBM on rolling historical data. Candidate numeric features include completed-candle returns, body/wick/range measures, trend, realized volatility, volume relative to baseline, and market regime. Define a target such as future multi-candle return *after estimated costs*. The future is a training label, never an input feature. Evaluate expected net value and drawdown, not just prediction accuracy.
3. **LLM agent:** Suggest hypotheses, classify public events with a source link and timestamp, summarize bad fills and rejections, and write a daily digest. Call it on events or scheduled research runs, not on every tick or candle. It does not directly decide a live buy/sell.

FreqAI's periodic model retraining is *not* autonomous discovery of better trading rules. Keep a separate champion/challenger process: an agent proposes a new strategy or feature, the lab tests it against untouched data and baselines, and only a successful candidate can enter paper mode. Do not automatically promote a paper result to live. Record dataset cutoff, feature/label definitions, model version, strategy version, assumed costs, and real decision times so results can be reproduced.

Chart screenshots and multimodal recognition may be interesting later, but numeric OHLCV features are cheaper and more reproducible. Reinforcement learning is also later research, not the initial live model: simplified training environments can miss actual exchange behavior.

For news, require an official or otherwise independently verified primary source, the correct asset identity, a deduplicated event, and a valid receive timestamp. Evaluate whether the market had already repriced before receipt. Never backdate information to the article's stated publication time if our system first received it later. Reject ambiguous tickers, rumors, stale events, and illiquid markets.

## 7. Recommended Technology Stack

| Layer | Initial choice | Add only when needed |
| --- | --- | --- |
| Runtime | Python 3.12+ or the official stable Freqtrade Docker image/Compose; use Windows with Docker Desktop/WSL 2 for local tests | A reliable Linux host if unattended live trading is eventually approved; no custom order engine at first |
| Venue connectivity | Freqtrade's supported exchange integration (it uses CCXT) | Additional exchange/market-data adapters after an edge is measured |
| Backtest + execution | Freqtrade, one static spot pair list, built-in dry-run | A different engine if order-book or event-driven strategies become the actual focus |
| ML | Rule baselines first, then FreqAI/LightGBM on CPU | More complex models only if they outperform after costs |
| Records | Freqtrade's SQLite trading records; reproducible research data in Parquet | DuckDB or Polars for larger investigations; no extra database until needed |
| Monitoring | FreqUI plus authenticated Telegram or equivalent alerts | Custom web UI only if the built-in one is insufficient |
| AI | AI-assisted research in interactive sessions, with no separately billed bot API calls | A configurable hosted LLM with a strict spend cap only if later approved and economically justified |
| Deployment | The user's Windows computer for local research and paper tests; leave it on and prevent sleep during test runs | A reliable Linux host if unattended live operation is justified and its costs approved; optional read-only dashboard on Vercel, not the trading worker |

Freqtrade is free and open source, including FreqAI. Freqtrade is candle-oriented: its OHLCV updates occur once per candle, and historical backtesting makes fill assumptions that are too optimistic for fast news or arbitrage. Its historical backtest assumes an order fills at the requested price without slippage when the price is inside the candle range. Use worse-cost scenarios and forward paper testing. A VPS or home machine must run the trading worker continuously; a time-limited serverless function is not a substitute.

If a distinct edge is demonstrated in cross-exchange order books, evaluate https://github.com/bmoscon/cryptofeed for normalized feeds and https://github.com/hummingbot/hummingbot or https://github.com/nautechsystems/nautilus_trader as *alternative* strategy/execution foundations, not as extra "agents" inside Freqtrade. Such trading needs pre-funded inventory on both venues and explicit handling of one-sided/partial fills. If a distinct Solana token strategy is justified later, investigate https://github.com/michaelhly/solana-py, https://github.com/GoPlusSecurity/goplus-sdk-python, and current https://dev.jup.ag/docs/swap/routing; risk APIs are signals, not proof that a token is safe. Do not merge these separate strategies into version one.

### Ghana and Available Exchanges

The Bank of Ghana's February 2026 VASP Act FAQ says individuals trading on their own behalf do not need a VASP licence; service providers do require licensing/registration, with transitional arrangements. This is general information, not a determination that Binance, Bitget, or KuCoin is currently authorised for this user's account. Confirm exchange terms and current Ghana regulator guidance before funding anything.

Freqtrade's spot-exchange documentation lists Binance, Bitget, and KuCoin. For development *in this workspace*, the public Bitget spot candle API returned data without keys; KuCoin's public API responded; Binance's public API returned HTTP 451 from this sandbox. That response is from the sandbox's network location, not from Ghana or the user's Windows computer. The user reports Binance access in Ghana. Browser/app access does not confirm that public market-data or authenticated trading API calls work locally; test the former without keys before choosing a local paper venue. Do not try to work around geo-blocking; use Bitget for initial remote-workspace research and keep the exchange adapter replaceable. Arena has no direct connected-app connector for any of these three exchanges, which does not prevent using their public APIs in ordinary code.

The current sandbox has Python 3.11 and no Docker, while current Freqtrade documentation calls for Python 3.12+ or its Docker setup. A small keyless data/research harness can be tested here, but do not claim that this sandbox can already run the full current Freqtrade engine. Use a supported runtime for that phase rather than silently choosing an outdated release.

Freqtrade recommends Docker Desktop on Windows for experimentation, data download, and backtesting, but warns that Windows/WSL clock drift can break exchange requests; its docs do not recommend Docker on Windows for production. Use the user's Windows PC for paper tests only at first. Check WSL 2, Docker Desktop, sufficient RAM (Docker's Windows requirements list 8 GB), system clock, and sleep/power behavior before promising an unattended run. A truly unattended live bot needs a reliable host and budget decision, not just a computer that can be left on.

Fee assumptions need explicit checking: Bitget's public fee page lists 0.1% maker/taker at VIP0, but the BTC/USDT public symbol metadata returned `makerFeeRate` and `takerFeeRate` of `0.002` (0.2%) during this check. Treat the discrepancy as unresolved, use conservative research assumptions, and verify the rate applied to the actual account and pair before live use. The same public symbol response reported `minTradeUSDT` of `1` for BTC/USDT; this is point-in-time metadata, not approval of a specific $20 order or a guarantee about other pairs.

## 8. Costs and Break-Even

Example prices checked on 2026-11-25; verify before purchasing. **The user's $100 is the entire budget**, not a $100 trading bankroll plus a separate operations fund. Track any eventual trade capital, funding/conversion costs, fees, electricity, hosting, and AI spend against that single envelope.

| Item | Estimated cash cost | Caveat |
| --- | --- | --- |
| Freqtrade and FreqAI licenses | $0 | Self-hosted software, not a paid trading platform |
| Initial public exchange market data | $0 additional subscription | Subject to exchange availability, limits, and terms |
| Paper trades | $0 exchange trading fees | Simulated results are not live fills |
| Existing computer | $0 new hosting subscription | Electricity, internet, maintenance, and outages still matter; cannot monitor while off |
| Persistent VPS | Provider/region dependent | Freqtrade recommends at least 2 GB RAM and 2 vCPU. DigitalOcean lists 2 GB/2 vCPU at $18/month ($54 for 3 months), or 4 GB/2 vCPU at $24/month. Hetzner advertises 4 GB/2 vCPU from EUR 5.99/month before VAT, but the inspected cost-optimized listing was marked unavailable; do not assume that price can be obtained |
| Hosted LLM | Optional and usage-based | Earlier proposed $5/month cap is **not approved** and would consume the $100 budget; keep spend at $0 initially and do AI-assisted research in interactive sessions |
| Custom dashboard | Not needed initially | Vercel Hobby has a $0 tier for a separate web app, but Vercel Functions have invocation limits and cannot host the continuously running worker |
| Live trading | Exchange-specific fees, spread, slippage, and possibly funding/transfer costs | Hypothetical 0.1% on entry and 0.1% on exit costs roughly $0.04 on a $20 round trip before spread/slippage |

At the example $18/month VPS price, the hosting bill alone is $54 across 90 days, leaving $46 of the user's $100 before any funding or trading costs. Do not buy that VPS for the initial experiment. Begin with free public data and no paid AI calls or subscriptions, so the $100 remains intact during paper testing. If the user wants to finish with $500 *after expenses*, trading must earn $400 *plus* those expenses. Paid data, constant LLM calls, a separate GPU server, or a paid dashboard should not be added before evidence shows they can pay for themselves.

## 9. Safety and Operations

- Start dry-run without an exchange key. No live credential or deposit is required to begin building and testing.
- For any later live test, use a dedicated account/subaccount where possible, an exchange key with only the needed trade permissions and no withdrawals, an IP allowlist where supported, and a small balance. Trade-only access can still lose money through trades.
- Keep secrets in protected server configuration, never in prompts, generated code, repository files, logs, or a public dashboard. Install packages only from verified project sources and pin versions before live use.
- Risk checks run outside the LLM: maximum position/exposure, permitted pairs, minimum net edge after costs, daily and drawdown pauses, data freshness, exchange connectivity, and a manual kill switch.
- Record the pre-trade decision and every rejection with reasons. Reconcile intended orders against actual exchange orders, partial fills, fees, balances, and position state. On restart or uncertain status, pause before any new order.
- A stop order can slip or fail to fill. Exchange-native stop *types and availability vary*; test the chosen venue's behavior before live use. The proposed $1 planned trade risk is not a guarantee.
- Send immediate alerts on a paused bot, unexpected order/fill, stale data, API/auth error, reconciliation mismatch, or breach. Send a brief daily digest and expect a human weekly review.
- Respect each exchange's terms, geographic eligibility, and rate limits. Do not attempt to evade access restrictions or assume rate-limit failures mean anyone is targeting our bot.
- There is no evidence that exchanges are targeting Freqtrade users. More plausible failure modes are crowded public strategies, manipulation or poor liquidity in thin markets, stale books, exchange outages, untrusted packages, and exposed keys. Prefer liquid markets and fail closed on bad data.
- Keep a separate expense ledger and distinguish realized, unrealized, paper, and after-expense returns. A high win rate without net positive expectancy is not success.

## 10. Testing and Promotion Gates

- Research with point-in-time data. Features use only completed candles and news received before each decision. Avoid lookahead, survivorship bias, many-parameter selection, and repeatedly peeking at a supposedly untouched holdout.
- Use realistic market rules: quote currency, lot size/precision, minimum notional, both sides' fees, spreads, slippage, timing, order rejections, and incomplete fills. Check Freqtrade's `lookahead-analysis` and `recursive-analysis`; neither proves a strategy is profitable.
- Compare every challenger against no trade, buy-and-hold, and the simple price-only strategy. A news feature must beat the price-only version after costs to justify its latency and LLM expense.
- Use walk-forward/held-out periods, then a fixed, unchanged paper-trading interval. Backtests are hypotheses; paper fills and live fills may differ.
- Before a live proposal, require enough independent trades to evaluate the idea, positive *net* results that survive worse-fee/slippage scenarios, acceptable drawdown, working alerts/reconciliation, and no unresolved data-quality issues. If there are too few observations at day 90, extend paper testing rather than force a launch.
- Any live strategy requires user approval of the exact venue, pairs, code/model version, spend budget, allocation, risk limits, and shutdown procedure. No calendar date or AI score automatically authorizes it.

## 11. Build Sequence

1. Use the confirmed Ghana/$100-all-in/Windows constraints. Confirm venue eligibility, allowed loss, Windows runtime readiness, and whether news belongs in version one. Select pairs and check actual minimum notional and account fees; do not choose an exchange solely because it appeared in the viral post.
2. On the user's PC, install Docker Desktop with WSL 2 and verify `docker --version`, `docker compose version`, and `wsl --status`. Start no-key Bitget public-data research in this workspace if useful, and test Binance's *public* API from the user's Windows computer if desired. Then create the Freqtrade dry-run setup, with static spot pairs, candle ingestion, a versioned config, and a minimal trade/decision journal. Do not paste keys into chat.
3. Implement one or two explainable chart baselines and a research harness that captures costs, holdings, drawdown, and reasons for every trade and rejection. Verify lookahead/recursive issues.
4. Add conservative cost/fill checks, risk pauses, reconciliation, a health alert, and a read-only daily digest. Run an unchanged live-data paper trial.
5. Introduce an isolated research agent that can propose and backtest challengers within a fixed compute/AI budget. Add FreqAI/LightGBM only if the basic pipeline and evaluation are reliable.
6. If news is selected, build timestamped official-source ingestion and structured LLM classification. Test its incremental value; do not let a headline create a direct live order.
7. Review independent after-cost evidence with the user. Consider a bounded, explicitly authorized live test only if the paper and operational gates pass.

Working timeline discussed previously: weeks 1-2 environment and baselines; weeks 3-4 research/news prototype; weeks 5-8 unchanged paper run; weeks 9-10 evaluation; weeks 11-12 optional tiny live test after approval. This is an ordering of work, not a guarantee that enough evidence will exist by week 12.

## 12. Official References and Useful Repos

- Freqtrade overview and minimum hardware: https://www.freqtrade.io/en/stable/
- Freqtrade repository and license: https://github.com/freqtrade/freqtrade
- Freqtrade Docker quickstart: https://www.freqtrade.io/en/stable/docker_quickstart/
- Docker Desktop Windows requirements: https://docs.docker.com/desktop/setup/install/windows-install/
- Freqtrade backtesting assumptions and fees: https://www.freqtrade.io/en/stable/backtesting/
- Freqtrade strategy and common data pitfalls: https://www.freqtrade.io/en/stable/strategy-customization/
- Freqtrade lookahead check: https://www.freqtrade.io/en/stable/lookahead-analysis/
- FreqAI introduction and limitations: https://www.freqtrade.io/en/stable/freqai/
- FreqAI running and periodic retraining: https://www.freqtrade.io/en/stable/freqai-running/
- FreqAI reinforcement-learning cautions: https://www.freqtrade.io/en/stable/freqai-reinforcement-learning/
- Freqtrade exchange-specific notes: https://www.freqtrade.io/en/stable/exchanges/
- Bank of Ghana VASP Act FAQ for personal trading and provider requirements: https://www.bog.gov.gh/wp-content/uploads/2026/03/VASP-Act-FAQs.pdf
- Bitget spot fee schedule: https://www.bitget.com/fee
- Bitget public BTC/USDT symbol metadata (point-in-time values): https://api.bitget.com/api/v2/spot/public/symbols?symbol=BTCUSDT
- Bitget public candle API: https://www.bitget.com/api-doc/spot/market/Get-Candle-Data
- DigitalOcean VM prices: https://www.digitalocean.com/pricing/droplets
- Hetzner cost-optimized VM prices and availability: https://www.hetzner.com/cloud/cost-optimized/
- Vercel pricing and function limits: https://vercel.com/pricing and https://vercel.com/docs/functions/limitations
- Freqtrade scam/key guidance: https://www.freqtrade.io/en/stable/faq/
- CFTC warning about AI bot return claims: https://www.cftc.gov/PressRoom/PressReleases/8854-24

Update this brief as decisions change. Do not treat examples, defaults, or historical platform prices as user-approved live-trading instructions.
