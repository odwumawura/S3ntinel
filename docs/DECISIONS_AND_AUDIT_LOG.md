# S3ntinel: Engineering Decisions, Post-Mortem & Audit Log
**Living Architecture & Decision Record**  
*Maintained as we build: tracking failure modes, quantitative corrections, behavioral psychology, and system evolution.*

---

## 1. Post-Mortem: 6 Critical Flaws Caught & Fixed (Audit v1.0)

During the Phase 1 audit of the initial backtester and paper execution loop, six subtle bugs and dangerous assumptions were identified and eliminated. Left uncorrected, these would have caused live exchange crashes, account churn, or catastrophic loss of capital.

### Bug 1: The "Spot Shorting" Trap (Live Execution Crash)
* **What went wrong:** The breakout strategy output `+1` (Long) and `-1` (Short). In historical backtesting and paper simulation, it was executing short positions.
* **Why it was dangerous:** The owner's initial budget is $100 on a centralized spot account (Binance / Bitget / KuCoin). Spot accounts holding USDT **cannot short assets without margin/borrowing**, which violates our core capital preservation mandate. On a live exchange, every short order would fail with `INSUFFICIENT_BALANCE` or `ORDER_REJECTED`.
* **The Correction:** Introduced `spot_only: bool = True` across `Settings`, `Strategy`, and `RiskManager`. In spot mode:
  * Long signal (`1`): Buys asset with USDT.
  * Exit signal / Trailing stop (`0`): Sells asset back to 100% USDT.
  * Short breakdown (`-1`): Treated as `0` (Flat). The bot preserves capital in 100% USDT while the crash unfolds.

---

### Bug 2: The "Post-Stop Immediate Re-Entry Churn" Flaw (Capital Bleed)
* **What went wrong:** In `EventBacktester`, when a position hit its stop-loss on bar $i$, `in_pos` was toggled to `False`. However, the loop immediately proceeded to step 2 on the *same bar*. Because the breakout indicator was still above its rolling threshold, the backtester immediately opened a brand-new trade on the exact same bar at the same price.
* **Why it was dangerous:** On choppy days, the bot bought into falling candles, got stopped out, re-bought on the exact same bar, and took up to 5 consecutive stop-outs in 24 hours.
* **The Correction:** 
  1. Enforced a hard bar cooldown (`last_exit_bar = i`): no re-entry can occur on the exit bar.
  2. Shifted entry logic from persistent "states" to discrete "transition triggers": a new entry requires a *fresh* breakout candle.
* **Result:** On a 171-bar choppy downtrend, trade count dropped from 11 churned trades to **3 disciplined trades**, reducing drawdown from **-5.74%** to **-2.43%**.

---

### Bug 3: The Entry-Bar Stop Blind Spot (Tail-Risk Vulnerability)
* **What went wrong:** Trades entered at `row["open"]`. However, trailing stop checks were only executed in step 1 of subsequent bars ($i+1$).
* **Why it was dangerous:** If a trade entered at 14:00 UTC and an extreme flash-crash wick occurred within that same 1-hour candle, the drop was ignored until the next candle opened, creating hidden drawdown far exceeding the planned 1R risk.
* **The Correction:** Added an intra-bar stop check on the entry candle itself: if `row["low"] <= current_stop`, the position exits immediately at the stop price with slippage and is logged as `entry_bar_stop`.

---

### Bug 4: NaN ATR Pollution (Sizing Engine Corruption)
* **What went wrong:** In Python, `max(float('nan'), 10.0)` evaluates to `nan`. If warm-up bars or network interruptions produced a NaN ATR, `stop_dist` became NaN, corrupting `qty_usd` and `stop_price`.
* **The Correction:** Added strict `math.isnan(atr)` sanitization with an automatic fallback to a conservative 1.5% proxy stop distance.

---

### Bug 5: Multi-Day Holding vs. Daily Circuit Breaker Drift
* **What went wrong:** The 3% daily loss circuit breaker only reset its baseline equity when an *entry order* was evaluated. If a trade was held across 3 days without opening new positions, the start-of-day equity for Days 2 and 3 was never captured.
* **The Correction:** Implemented `RiskManager.on_bar_tick(cal_day, current_equity)`, which checks the UTC calendar day on every single bar tick. The daily equity baseline is captured cleanly at `00:00 UTC`, and circuit breakers reset automatically each day.

---

### Bug 6: Static Contradiction Leakage in Historical Replay
* **What went wrong:** `main.py` pulled real-time live contradictions (from today) and passed them into historical replay bars from 7 days prior.
* **The Correction:** Decoupled live radar contradictions from historical simulation. Historical replays use point-in-time candle indicators; live radar contradictions are evaluated strictly during live polling.

---

## 2. Quantitative Performance Ledger

| Milestone / Run | Timeframe | Trades | Win Rate | Net Return | Max DD | Key Lesson |
|---|---|---|---|---|---|---|
| **Early Prototype (Project 1)** | 1h (971 bars) | 31 | 41.9% | -19.70% | -20.0% | Mean reversion has high win rate but bleeds out on fees and false snaps. |
| **Early Breakout (Project 1)** | 1h (971 bars) | 23 | 39.1% | +13.65% | -13.5% | Low win rate (39.1%) + 2x ATR trailing stop produces positive expectancy (+2.37R). |
| **S3ntinel v1.0 (Pre-Audit)** | 1h (171 bars) | 11 | 9.1% | -5.74% | -5.74% | Uncovered the "immediate re-entry churn" bug on stop-outs. |
| **S3ntinel v1.0 (Post-Audit)** | 1h (171 bars) | 3 | 0.0% | -2.43% | -2.43% | Churn eliminated; spot-safe mode parked capital in 100% USDT during severe dump. |

---

## 3. Architecture Decision Records (ADRs)

### ADR 001: Non-Custodial Edge Execution vs. Centralized Database
* **Context:** Storing 1,000 users' API keys on a central server creates a massive honeypot for hackers and competitive sabotage.
* **Decision:** The central server computes intelligence and signs trade payloads. Execution occurs at the user's edge (local runner, desktop client, or isolated container).
* **Consequence:** Zero user API keys exist on the central server. Compromising the backend yields only public data and signal logs.

### ADR 002: Next-Bar Execution Convention
* **Context:** Evaluating signals on candle close and assuming an immediate fill at that same candle's close price introduces lookahead bias and unrealistic fills.
* **Decision:** All strategy signals evaluated at close of bar $t$ must execute at the `open` of bar $t+1$ with simulated slippage.

### ADR 003: Asymmetric Reward-to-Risk (The 30% Win-Rate Standard)
* **Context:** Traders naturally gravitate toward high-win-rate scalping systems that blow up during tail events.
* **Decision:** S3ntinel standardizes on asymmetric trend breakouts: 1R initial risk, breakeven shield at +1.5R, and 2.5x ATR dynamic trailing profit capture.
