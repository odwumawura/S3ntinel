# S3ntinel: Master Future Feature Roadmap & Research Pipeline
**Institutional Expansions, Machine Learning Systems & Historical Blueprint Modules**

---

## 1. Master Feature Priority Matrix

This roadmap unifies all planned quantitative expansions, machine-learning loops, and foundational modules from previous project discovery logs into a single prioritized execution schedule.

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                          FEATURE PRIORITY MATRIX                            │
├─────────────────────────┬──────────────┬──────────────┬─────────────────────┤
│ FEATURE                 │ VALUE ADD    │ COMPLEXITY   │ PREREQUISITE        │
├─────────────────────────┼──────────────┼──────────────┼─────────────────────┤
│ 1. Journal Self-Scorer  │ Very High    │ Low-Medium   │ Journal.jsonl (Done)│
│ 2. Strategy Sandbox UI  │ Very High    │ Medium       │ REST API (Done)     │
│ 3. Funding Carry Engine │ High         │ Low-Medium   │ Perps Engine (Done) │
│ 4. ML Candlestick Model │ Very High    │ High         │ Event Engine (Done) │
│ 5. Cross-Exchange Arb   │ Medium-High  │ Medium       │ Multi-Exchange Feeds│
│ 6. ETF Netflow Radar    │ High         │ Low-Medium   │ 18-Source Radar     │
│ 7. Base-Rate Sizing     │ High         │ Low          │ Base Rates (Done)   │
│ 8. Whale Inflow Radar   │ High         │ Medium       │ On-Chain Feeds      │
│ 9. Multi-Agent Council  │ High         │ Low          │ DeepSeek Brain      │
│ 10. Liquidation Sweeps  │ Very High    │ High         │ Order-book Depth    │
│ 11. Spot Lead-Lag Delta │ High         │ Medium       │ Multi-Exchange Ticker│
│ 12. Vol Squeeze Detector│ High         │ Low          │ ATR / Bollinger Math│
│ 13. Beta Auto-Shield    │ High         │ Medium       │ Futures Module (Done)│
│ 14. Anti-Tilt Lock      │ High         │ Low          │ Risk Manager (Done) │
│ 15. Strategy Drift Mon. │ Very High    │ Medium       │ 30-Day Trade Ledger │
│ 16. Public Vercel Page  │ Very High    │ Medium       │ Dashboard (Done)    │
└─────────────────────────┴──────────────┴──────────────┴─────────────────────┘
```

---

## 2. The Machine Learning & Adaptive Learning Engine
*(Answering the core question: "How does S3ntinel learn from charts and its own past mistakes?")*

### Feature 1: Decision Journal Self-Scoring & Post-Mortem Reflection
* **The Concept:** A true self-improving feedback loop based on S3ntinel's own history.
* **How It Works:**
  * Every 30 days (or after every 20 closed trades), S3ntinel's reflection agent reads `outputs/journal.jsonl`.
  * It correlates DeepSeek approval decisions with actual trade outcomes:
    * *"DeepSeek approved 12 breakout trades. 4 stopped out at -1R. What did those 4 losing trades have in common?"*
    * *Finding: All 4 occurred when US 10-year yields were above 4.90% and RSI was above 68.*
  * S3ntinel automatically updates the DeepSeek system prompt and contradiction rules with empirical lessons learned from real execution!
* **Why It’s Powerful:** The bot literally learns from its own scars without modifying hard-coded risk rules.

---

### Feature 2: Candlestick Geometry Learner (Supervised Walk-Forward LightGBM)
* **The Concept:** Machine learning on candlestick features rather than subjective human chart patterns.
* **Input Features:**
  * Upper wick ratio, lower wick ratio, candle body-to-range ratio.
  * Volume surge z-score over 20 and 50 periods.
  * Distance from 200-day and 200-week moving averages.
  * Volatility compression ratio (current ATR vs. 30-day baseline).
* **The Target:** Future net return over the next 4 bars after deducting 0.1% fees and 0.05% slippage.
* **Execution:** A rolling walk-forward LightGBM model retrains monthly on newly closed candles, outputting an objective probability score before breakout entries are approved.

---

### Feature 3: Champion vs. Challenger Autonomous Evolution Lab
* **The Concept:** The AI proposes improvements; quantitative backtesting validates them before live deployment.
* **Mechanics:**
  1. An automated research agent proposes a hypothesis (e.g., *"Tightening the breakout volume threshold from 1.2x to 1.4x should eliminate false snaps in high-volatility chop"*).
  2. S3ntinel clones the strategy as a **Challenger** and backtests it across out-of-sample data.
  3. If the Challenger achieves higher profit factor and lower max drawdown than the **Champion**, it enters forward paper trading.
  4. Only after outperforming the Champion in paper trading is it proposed to the human trader for promotion.

---

## 3. Missing Historical Blueprint Modules (From Playbook & Discovery)

### Feature 4: Delta-Neutral Funding Rate Harvester (Cash & Carry)
* **Source:** `crypto-profit-playbook.md` (Part 3.4).
* **How It Works:**
  * In bull and neutral regimes, leveraged traders pay funding payments every 8 hours (historically 15%–40% annualized).
  * S3ntinel executes market-neutral cash-and-carry:
    1. Buys $10 of spot BTC.
    2. Opens a 1x Short Perpetual contract on the same BTC.
    3. **Net directional price risk is exactly zero** ($0.00).
    4. Collects the funding payments deposited into the account every 8 hours.
  * Closes both legs when the 8-hour funding rate falls below +0.001%.

---

### Feature 5: Cross-Exchange Price Spread & Arbitrage Scanner
* **Source:** Original multi-exchange concept & Playbook (Part 3.1).
* **How It Works:**
  * Ingests real-time order books across Binance, Bitget, and KuCoin.
  * Calculates executable net spreads after subtracting:
    * Maker/taker fees on both exchanges.
    * Estimated slippage for trade size.
    * Network transfer costs.
  * Surfaces genuine cross-exchange arbitrage opportunities on the dashboard or triggers alerts when executable spread exceeds 0.40%.

---

### Feature 6: Institutional Bitcoin ETF Netflow Ingestion
* **Source:** `trader_companion_agent.html` (Identified as the #1 missing data feed).
* **How It Works:**
  * Ingests daily net inflow/outflow numbers from US Spot Bitcoin ETFs (BlackRock IBIT, Fidelity FBTC, Grayscale GBTC).
  * Directly informs the Contradiction Engine:
    * If BTC spot price surges but ETF flows are negative $\rightarrow$ Flagged as **fragile retail leverage pump**.
    * If price consolidates while ETF inflows exceed $200M/day $\rightarrow$ Flagged as **institutional accumulation**.

---

### Feature 7: Dynamic Historical Base-Rate Risk Sizing
* **Source:** `project_decision_record.md` (29 Historical Bitcoin Cycles).
* **How It Works:**
  * Uses S3ntinel's 5,500-day Bitstamp dataset to dynamically scale conviction based on historical base rates:
    * When BTC is in a deep -60% to -75% cycle drawdown (the historical 200WMA accumulation band): Allow full 1.5% to 2.0% risk sizing.
    * When BTC is extended >80% above its 200-day moving average: Automatically dial risk back to 0.5% (protecting against cycle top exhaustion).

---

### Feature 8: Public Track-Record & Verification Page (Goal B — Vercel)
* **Source:** `crypto-profit-playbook.md` (Goal B: The Scanner Product).
* **How It Works:**
  * A public, read-only dashboard on Vercel displaying S3ntinel’s live paper-trading equity curve, audited trade journal, and 18-source market posture.
  * Every closed trade is cryptographically verified from `outputs/journal.jsonl`.
  * Serves as the primary conversion funnel for turning viewers into paying Copilot signal subscribers ($15–$25/month).

---

## 4. Advanced Microstructure & Risk Engineering

### Feature 9: Interactive Strategy Sandbox & Customizer (Web Terminal)
* Real-time in-browser parameter tuning: adjust lookback (10–50 bars), volume surge threshold (1.2x–2.0x), and ATR trailing multiplier (1.8x–3.2x) with instant backtest simulation on port 3000.

### Feature 10: Smart Money & Whale Wallet Radar
* Tracks on-chain exchange netflows (>2,000 BTC movements) and top-tier smart money wallet clusters.

### Feature 11: Multi-Agent "Council Debate" (Bull vs. Bear vs. Risk Officer)
* Replaces single-agent review with an adversarial debate between an affirmative Bull agent and a skeptical Bear agent, arbitrated by the Risk Officer.

### Feature 12: Liquidation Sweep & Cascade Hunter
* Detects aggressive stop runs into support/resistance and enters on high-volume V-bottom reclamation wicks.

### Feature 13: Spot Lead-Lag Indicator (Institutional vs. Retail Delta)
* Uses US institutional spot flow (Coinbase/Bitstamp) to front-run and confirm offshore retail derivatives moves.

### Feature 14: Volatility Compression Squeeze Detector
* Measures Bollinger Bandwidth vs. 30-day historical volatility to predict explosive breakouts 24–48 hours before expansion.

### Feature 15: Automatic Portfolio Beta Hedging (Crash Auto-Shield)
* Automatically opens a 1x Short hedge on BTC-PERP during severe macro headwinds to protect spot altcoin holdings without selling.

### Feature 16: Behavioral "Anti-Tilt" Circuit Breaker
* Enforces a mandatory 2-hour cooling-off lock after 2 consecutive stop-outs to prevent emotional revenge trading.

### Feature 17: Strategy Decay & Drift Monitor
* Automatically halves position sizing when rolling 30-day expectancy indicates unfavorable market chop.
