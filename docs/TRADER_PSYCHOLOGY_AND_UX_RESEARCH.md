# S3ntinel: Behavioral Finance, Trader Psychology & Multi-Mode UX Specification
**Research-Backed Design for Tri-Mode Interaction: Lite, Copilot (Semi-Auto), and Expert**

---

## 1. Grounded Behavioral Finance & Psychological Foundations

To build an interface that users trust, adopt, and stick with during drawdowns, S3ntinel's interaction design is anchored in empirical behavioral finance, human-computer interaction (HCI), and decision psychology research:

### A. Algorithm Aversion vs. Algorithm Appreciation
* **Wharton Empirical Studies (Dietvorst, Simmons, & Massey, 2015, 2018):**
  * *The Trap:* When an algorithmic system operates with 100% autonomy and produces a single visible loss, humans experience sudden, severe **algorithm aversion**—abandoning the bot even when it statistically outperforms human judgment over long horizons.
  * *The Breakthrough Solution:* Dietvorst et al. (2018) proved that **giving users control over the output—even modest or restricted modification authority—dramatically increases adoption, trust, and net performance.**
  * *Application:* This is the exact reason pure "black-box" trading bots get uninstalled after their first losing streak, and why **Copilot Mode (Human-in-the-Loop Semi-Automation)** is the psychological sweet spot for sustainable trading software.

### B. The Disposition Effect & Sizing Asymmetry
* **Shefrin & Statman (1985); Narimani (2026, SSRN):**
  * Discretionary human traders suffer from the **disposition effect**: they cut winning trades prematurely (fearing paper gains will vanish) and hold losing trades too long (hoping to get back to breakeven).
  * In day-trading datasets, algorithms exhibit an insignificant disposition effect because their exits are mathematical.
  * *Application in S3ntinel:* In Copilot mode, the human selects or approves the entry (giving them ownership), but **the software strictly enforces the exit law** (cutting losses at -1R and trailing profits with 2.5x ATR bands).

### C. Regret Avoidance & Action/Omission Asymmetry
* **Kahneman & Tversky (Prospect Theory):**
  * The psychological pain of an active error ("I turned on this bot and it lost my money") is felt **2.3× more intensely** than the regret of a missed opportunity ("I didn't enter that trade").
  * When a fully autonomous bot takes an entry that fails, users experience *delegated regret*, breeding hostility toward the product. When an entry is confirmed via a 1-tap checkpoint, users retain psychological agency, eliminating resentment.

### D. Intermediate Confirmation vs. Cognitive Tax
* **Multi-Step Agentic AI Tasks (arXiv, 2025/2026):**
  * Studies on agentic interfaces demonstrate that **81% of users prefer intermediate confirmation checkpoints** over "confirm-at-end" (uncontrolled automation) or "confirm-every-micro-step" (tedious micro-management).
  * Intermediate checkpoints reduce total task completion time by 13.54% and lower perceived cognitive burden by 63%.

---

## 2. The Tri-Mode Architecture & Why Traders Choose Each

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                          THE S3NTINEL TRI-MODE SPECTRUM                     │
├───────────────────────┬─────────────────────────────┬───────────────────────┤
│       LITE MODE       │     COPILOT MODE (NEW)      │      EXPERT MODE      │
│     "Set & Sleep"     │      "Tactical Centaur"     │    "Alpha Cockpit"    │
├───────────────────────┼─────────────────────────────┼───────────────────────┤
│ Target: Casual/Busy   │ Target: Active/Cautious     │ Target: Quants/Devs   │
│ Autonomy: Full Guard  │ Autonomy: Semi-Autonomous   │ Autonomy: Full Manual │
│ Decision: Machine     │ Decision: 1-Tap Co-Signed   │ Decision: Quantitative│
│ Exits: Fully Auto     │ Exits: Machine Law (Strict) │ Exits: Configurable   │
│ Cognitive Load: Low   │ Cognitive Load: Calibrated  │ Cognitive Load: High  │
└───────────────────────┴─────────────────────────────┴───────────────────────┘
```

---

## 3. Deep Dive: Why Someone Selects Each Mode

### Mode 1: LITE MODE ("The Autonomous Investor / Set & Sleep")

#### Who selects it?
Busy professionals, long-term crypto holders, and beginners who have jobs, families, and zero desire to stare at TradingView screens or manage order books.

#### Psychological Needs & Expectations
1. **Decision Fatigue Relief:** They are overwhelmed by 24/7 crypto noise. They want a system that acts as a filter so they can live their lives.
2. **Loss Aversion Mitigation:** Their primary fear is waking up to a -20% surprise liquidation. They value **capital preservation** over aggressive profit.
3. **Reassurance & Clarity:** They expect plain-English explanations rather than technical indicator acronyms (RSI, Z-score, MACD).

#### UX Patterns & Visual Language
* **The Posture Banner:** Large, color-coded traffic light:
  * 🟢 Green: Trend Active (Position protected by trailing stop).
  * 🟡 Amber: Chop / Cautious (Consolidating, no trades).
  * 🔴 Red: Capital Shield Active (Parked 100% in USDT).
* **3-Button Risk Slider:** Conservative (0.5%), Balanced (1.0%), Aggressive (1.5%).
* **Big Red Panic Button:** Instant one-click liquidation to stablecoins.

#### UX Copy Tone & In-App Examples
* *Hero Status:* `"S3ntinel Posture: Active Shield — Capital Parked in 100% USDT"`
* *Daily Telegram Digest:*
  > *"Good morning! While you were sleeping, Bitcoin broke below $44,000. S3ntinel detected the weakness, rejected all buy signals, and kept your $97.52 safely in USDT. Max risk right now: $0.00. Enjoy your day."*
* *Panic Button Copy:* `"PANIC: LIQUIDATE ALL TO USDT (Instant Peace of Mind)"`

---

### Mode 2: COPILOT MODE ("The Tactical Centaur / Semi-Autonomous")

#### Who selects it?
Active discretionary traders, swing traders, and experienced users who **refuse to trust a 100% black-box bot with their hard-earned money**, but who recognize their own execution flaws (hesitation on entries, moving stop-losses, cutting winners early).

#### Psychological Needs & Expectations
1. **Agency & Autonomy:** They demand the final say over when money is put at risk. They want to say *"Yes, this setup looks real"* or *"No, market feels off."*
2. **Execution Discipline:** They want the software to be their "bad cop" after the trade is opened—managing trailing stops without emotion.
3. **Regret Minimization:** If an entry fails, it was *their* conscious choice based on data, not a rogue bot going crazy while they slept.

#### The Centaur Division of Responsibility:
```text
┌──────────────────────────────────────┐
│        S3NTINEL MACHINE ENGINE       │
│  • Scans 18 feeds continuously       │
│  • Detects 20-bar volume breakout    │
│  • Runs DeepSeek Contradiction Check │
│  • Sizes trade to exactly 1% risk    │
└──────────────────┬───────────────────┘
                   │
                   ▼ (Dispatches "1-Tap Execution Card")
┌──────────────────────────────────────┐
│         HUMAN TRADER CHECKPOINT      │
│         [ APPROVE ] or [ DISMISS ]   │
└──────────────────┬───────────────────┘
                   │ (If Approved)
                   ▼
┌──────────────────────────────────────┐
│        S3NTINEL EXECUTION LAW        │
│  • Fills order with slippage control │
│  • Places non-negotiable 2x ATR stop │
│  • Activates Breakeven Shield @ 1.5R │
│  • Ratchets 2.5x ATR trailing band   │
└──────────────────────────────────────┘
```

#### UX Patterns & Visual Language
* **The "Opportunity Card":** A crisp, interactive trade proposal card featuring:
  * Setup: `BTCUSDT Momentum Breakout (1h)`
  * DeepSeek Rationale: *"Breakout confirmed by +42% volume spike; funding rates balanced on OKX; macro yields flat."*
  * Risk/Reward Equation: `Risk: $0.98 (-1R) ➔ Target: Trailing Stop (Avg +3.8R)`
  * 90-Second Countdown Timer: Ensures the signal is not executed on stale prices.
  * Dual Buttons: `[ APPROVE & EXECUTE (1% RISK) ]` vs `[ DISMISS (STAND ASIDE) ]`.

#### UX Copy Tone & In-App Examples
* *Card Headline:* `"Verified Setup: BTCUSDT Bullish Breakout"`
* *Risk Subtext:* `"1-Tap Execution: Buys $48 of BTC. Stop loss pre-set at $43,200. Max downside: $0.98."`
* *Brain Quote:* `"DeepSeek Analyst: APPROVE — Technical breakout agrees with 200DMA support and zero derivative leverage crowding."`

---

### Mode 3: EXPERT MODE ("The Quantitative Pilot / Alpha Cockpit")

#### Who selects it?
Quant researchers, software engineers, fund operators, and professional chartists who view markets as a mathematical distribution.

#### Psychological Needs & Expectations
1. **High Internal Locus of Control:** They want zero hand-waving or magic numbers. They demand raw telemetry, data provenance, and exact mathematical formulations.
2. **Hypothesis Testing & Optimization:** They want to test assumptions (e.g., *What happens if I increase ATR trailing multiplier from 2.0 to 3.0?*).
3. **Auditability:** Every order, partial fill, fee deduction, and latency millisecond must be logged.

#### UX Patterns & Visual Language
* **18-Source Multi-Dimensional Matrix:** Full status tiles for on-chain, derivatives, macro, and news.
* **Interactive Contradiction Matrix:** Visual cross-checks exposing market lies.
* **Strategy Lab Blotter:** Raw table displaying Win Rate, Expectancy ($ and R), Profit Factor, Max Drawdown, and Sharpe.
* **Cryptographic Journal Blotter:** Live JSONL event stream showing `BRAIN_REVIEW`, `POSITION_OPENED`, and `TRAILING_STOP_RATCHET`.

#### UX Copy Tone & In-App Examples
* *Metric Header:* `"Telemetry Status: 18/18 Ingestion Streams Active [TTL Cached]"`
* *Audit Log Line:* `"[14:15:26 UTC] TRAILING_STOP_RATCHET: Stop ratcheted $45,024 -> $45,544 (+2.77R locked)"`
* *Takeaway Box:* `"Quantitative Note: Mean Reversion win rate: 41.9%, net expectancy: -2.44R (Dead). Breakout win rate: 39.1%, net expectancy: +2.37R (Edge Confirmed)."`
