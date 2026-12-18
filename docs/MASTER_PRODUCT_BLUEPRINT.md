# PROJECT SENTINEL: Autonomous Multi-Source Trading Engine & Intelligence Desk
## Master Product Blueprint & Technical Architecture Specification

**Version:** 1.0 (Master Blueprint)  
**Status:** Architecture Complete — Pre-Implementation  
**Target Evolution:** Local Solo Bot ($100 Cap) ➔ Closed Alpha (5–20 Users) ➔ 1,000-User Platform ➔ Enterprise Desk

---

## 1. Executive Summary & Philosophy

Most crypto trading bots fail because they optimize for the wrong metric: **Win Rate**. They employ scalping, grid, or Martingale mechanics that win 80–90% of the time by taking tiny profits while leaving tail-risk unprotected. When a liquidity cascade or black swan hits, a single loss wipes out months of compounding.

**Project Sentinel** reverses this paradigm:
1. **Asymmetric Trend Following:** It targets a **30% to 40% win rate** with an average **3:1 to 5:1 Profit-to-Loss ratio**. Losses are small, mechanical cuts (-1R); winners run via dynamic volatility trailing stops (+3R to +8R).
2. **Context-Aware Trading:** It does not trade in a vacuum. It merges **price action** with **on-chain metrics**, **derivatives positioning**, **macro headwinds**, and **verified catalysts**.
3. **The Contradiction Engine:** The bot's primary edge is detecting when market prices disagree with underlying network and positioning health. If signals conflict, it parks 100% of capital in stablecoins.
4. **Zero-Honeypot Security:** To protect against external attacks and competitive malice as the platform scales, the central infrastructure **never holds user API keys or custodial funds**.

---

## 2. The 18-Source Intelligence Engine

The core brain continuously ingests and normalizes five dimensions of market reality to calculate market regime and signal validity.

```text
┌────────────────────────────────────────────────────────────────────────┐
│                         5-DIMENSIONAL RADAR                            │
├───────────────┬────────────────┬───────────────┬───────────────┬───────┤
│ 1. TECHNICAL  │ 2. ON-CHAIN    │ 3. DERIVATIVES│ 4. MACRO      │5. NEWS│
│ Price vs 200d │ Hashrate       │ Funding Rates │ US 10Y Yield  │ Regs  │
│ Price vs 200w │ Active Addr    │ Open Interest │ DXY (Dollar)  │ Hacks │
│ Drawdown %    │ Tx Volume (USD)│ Liq Cascades  │ S&P 500 (SPY) │ Flow  │
│ ATR Volatility│ Miner Revenue  │ Long/Short    │ Gold (GLD)    │ Feeds │
│ Volume Delta  │ Mempool Depth  │ Basis Spread  │ Fed Liquidity │ Tech  │
└───────┬───────┴────────┬───────┴───────┬───────┴───────┬───────┴───┬───┘
        │                │               │               │           │
        ▼                ▼               ▼               ▼           ▼
┌────────────────────────────────────────────────────────────────────────┐
│                         CONTRADICTION ENGINE                           │
│     Cross-checks indicators against each other to expose traps         │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                         REGIME STATE MACHINE                           │
│    [ACCUMULATION]  •  [BULL BREAKOUT]  •  [CHOP]  •  [CAPITULATION]    │
└────────────────────────────────────────────────────────────────────────┘
```

### The Contradiction Engine (The Anti-Ruin Filter)
Standard bots buy when a moving average crosses. Sentinel requires the rest of the market to validate the move. It flags three fatal divergence types:

1. **Leverage vs. Fundamental Divergence:**
   * *Condition:* Price breaking out + Sentiment is Extreme Greed, BUT Active Addresses are dropping and Transaction Volume is flat.
   * *Verdict:* **Flow-driven speculative bubble.** Do not take long breakouts; prepare for liquidation cascade.
2. **Sentiment vs. Positioning Divergence:**
   * *Condition:* Fear & Greed Index is low (Extreme Fear), BUT Perpetual Funding Rates remain persistently positive and elevated.
   * *Verdict:* **Longs have not capitulated yet.** Downside continuation probable.
3. **Macro Headwind Divergence:**
   * *Condition:* BTC technical breakout, BUT US 10-Year Yields are spiking above 5.0% and DXY is surging.
   * *Verdict:* **Risk-off capital flight.** High probability of false breakout. Trade rejected.

---

## 3. Asymmetric Execution Model (The 30% Win-Rate Engine)

### The Trade Lifecycle
```text
  Signal Fired (Breakout + Clean Regime)
              │
              ▼
  [ENTRY] Limit order placed inside candle spread (Never chase spikes)
              │
              ├── Stopped out immediately at -1R (Small scratch)
              │
              └── Price moves in favor (+1.5R):
                      │
                      ▼
              [BREAKEVEN SHIELD] Stop loss automatically moves to Entry + Fees (Risk = $0)
                      │
                      ▼
              [VOLATILITY TRAILING STOP] Ratchets upward using 2.5x ATR trailing band
                      │
                      ▼
              [EXIT] Triggered only when trend bends (Captures +3.5R, +5R, or +9R)
```

### Mathematical Edge Formulation
* **Risk Unit ($R$):** Exactly 1% of total account equity per trade (e.g., $1.00 risk on a $100 account).
* **Target Expectancy Equation:**
  $$\text{Expectancy} = (P_{\text{win}} \times R_{\text{win}}) - (P_{\text{loss}} \times R_{\text{loss}}) - \text{Fees}$$
* **Live Target Example:**
  * Win Rate: $35\%$
  * Average Loss ($R_{\text{loss}}$): $1.0R$
  * Average Win ($R_{\text{win}}$): $3.8R$
  * Round-trip Cost: $0.15R$
  * **Net Expectancy per trade:** $(0.35 \times 3.8) - (0.65 \times 1.0) - 0.15 = +0.53R$
  * *Result:* Profitable and scalable despite losing 6.5 out of every 10 trades.

---

## 4. Zero-Honeypot Security & Threat Model

As the platform scales to 1,000+ users, it will attract hackers, predatory MEV searchers, and hostile competitors. Centralized bot architectures fail because they pool exchange keys in a central database.

```text
THE FLAWED TRADITIONAL MODEL (Target for Hackers)
[Users] ──API Keys──> [Central Cloud DB] ──Trades──> [Exchanges]
                             ▲
                             │ 💥 HACKER TARGET (One leak ruins everyone)

THE SENTINEL ZERO-HONEYPOT MODEL (Cryptographic & Non-Custodial)
[Central Brain] ──Cryptographically Signed Signal──> [User's Edge Runner]
(No keys, no funds)                                  (API keys stored locally/enclave)
                                                             │
                                                             ▼
                                                    [Direct to Exchange]
```

### Security Defenses
1. **Decoupled Architecture (Zero Central Custody):**
   * The central server analyzes data and broadcasts **Ed25519-signed trade intent payloads** (e.g., `ACTION: BUY, PAIR: BTC/USDT, SL: 64200, TS: 1795640300, SIG: 0x...`).
   * The user’s client (local Docker container, desktop electron app, or isolated personal micro-worker) verifies the signature, applies personal risk parameters, and routes orders directly to their exchange.
   * If Sentinel’s core servers are compromised, **zero API keys exist to be stolen**.
2. **Exchange Key Isolation:**
   * IP-whitelisted to the user's runner.
   * Withdrawal permissions permanently disabled.
   * Dedicated sub-accounts recommended to insulate main capital.
3. **Anti-Front-Running & Order Staggering (The 1,000-User Problem):**
   * If 1,000 accounts place identical market orders simultaneously, they spike slippage and get front-run by toxic flow.
   * Sentinel uses **Randomized TWAP Dispersion**: When a breakout occurs, orders are staggered across a 30–90 second execution window using limit orders that seek maker liquidity.

---

## 5. Dual-Layer User Experience

To achieve universal appeal—intuitive for beginners, indispensable for quants:

### 1. The Beginner Shell (Simplicity & Emotional Protection)
* **Status Card:** Single traffic-light indicator (Green = Safe/In Position, Yellow = Watching/Chop, Red = Capital Parked).
* **Plain-English Digest:** Sent via Telegram:  
  *"Sentinel took 1 loss today (-$0.95) on an ETH false breakout and safely exited. BTC is trending upward; trailing stop locked at $66,400 to secure profit. No action needed."*
* **The "Panic / Kill Switch":** One-click button that cancels all open orders and liquidates positions into USDT.
* **Risk Dial:** A single slider: Conservative (0.5% risk/trade), Moderate (1% risk/trade), Dynamic (Regime-weighted).

### 2. The Expert Cockpit (Full Quantitative Telemetry)
* **Live Contradiction Matrix:** Full radar showing where macro, on-chain, and derivatives conflict.
* **Dynamic Exposure & Drawdown Attribution:** Underwater curves, Sortino ratios, and Sharpe tracking.
* **Cryptographic Signal Verification:** Verifiable proofs of why each signal was triggered or suppressed.
* **Custom Overrides:** Ability to adjust ATR multipliers, moving average lengths, and minimum volume filters.

---

## 6. Phased Growth & Scaling Roadmap

```text
┌─────────────────┐      ┌─────────────────┐      ┌─────────────────┐      ┌─────────────────┐
│     PHASE 1     │      │     PHASE 2     │      │     PHASE 3     │      │     PHASE 4     │
│   SOLO RUNNER   │ ───> │  CLOSED ALPHA   │ ───> │  1,000 PLATFORM │ ───> │   ENTERPRISE    │
│   $100 / Local  │      │  5-20 Friends   │      │  Multi-Tenant   │      │ Institutional   │
└─────────────────┘      └─────────────────┘      └─────────────────┘      └─────────────────┘
```

### Phase 1: Solo Engine (Current Stage)
* **Budget:** $100 total (Keep spend at **$0**; run locally on Windows 12GB PC).
* **Engine:** Python / Freqtrade / Custom Strategy Harness.
* **Focus:** Verify the 35% win-rate asymmetric breakout logic against Bitget/Binance historical spot data.
* **Output:** Local automated paper trading, decision journal, and Telegram alerts.

### Phase 2: Closed Alpha (5–20 Traders)
* **Focus:** Multi-user signal distribution without central key custody.
* **Mechanism:** Central runner broadcasts signals to a private Telegram channel or webhook.
* **Testing:** Cross-verify how fills differ across different user accounts and exchanges.

### Phase 3: The 1,000-User Commercial Platform
* **Architecture:** Non-custodial SaaS.
* **Frontend:** Next.js / Tailwind dashboard hosted on Vercel (clean, responsive, multi-tenant).
* **Backend:** Microservices for 18-source ingestion, regime calculation, and signal signing.
* **Client Execution:** Lightweight desktop client or single-tenant cloud micro-runner per user.
* **Monetization:** Performance-based subscription or tiered SaaS fee (No profit-sharing pools that trigger heavy VASP/fund regulations).

### Phase 4: Enterprise & Institutional
* **Connectivity:** High-speed FIX protocol & low-latency WebSocket connections.
* **Features:** Multi-subaccount routing, institutional custody integration (Fireblocks/Copper), comprehensive regulatory audit trails.
* **Compliance:** Formal alignment with Ghana SEC/BoG VASP regulations, EU MiCA guidelines, and SOC2 security certification.

---

## 7. Immediate Technical Implementation (Phase 1 Build)

To prove this architecture without spending capital, Phase 1 code starts immediately in this workspace:

1. **`engine/collector.py`:** Public REST/WS collectors for Bitget & Binance spot candle data (1h & 15m).
2. **`engine/contradiction.py`:** The rules engine checking Funding Rates, Price vs. 200d MA, and Volume.
3. **`engine/strategy_asymmetric.py`:** The Breakout + 2.5x ATR dynamic trailing stop algorithm.
4. **`engine/backtest_harness.py`:** Fast historical simulation engine measuring Net Profit, 30% Win-Rate viability, Max Drawdown, and realistic fee drag (0.1%–0.2%).
5. **`engine/journal.py`:** Structured logger recording reasons for every entry, trailing stop ratchet, and rejection.
