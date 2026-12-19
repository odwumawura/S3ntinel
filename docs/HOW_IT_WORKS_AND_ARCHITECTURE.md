# S3ntinel: How It Works & Complete System Architecture
**A Plain-English Guide to the Engine, the 18-Source Radar, and the Signal Pipeline**

---

## 1. Where We Are Right Now (The Plain-English Orientation)

It is easy to get lost when multiple AI agents have been writing code across different sessions. Here is exactly what exists, what has been done, and where we stand today:

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                             WHERE WE ARE TODAY                              │
├─────────────────────────────────────────────────────────────────────────────┤
│ 1. THE CODEBASE IS UNIFIED & PUSHED TO GITHUB (odwumawura/S3ntinel):        │
│    • engine/     -> Complete Python trading engine, backtester & radar      │
│    • dashboard/  -> Live Next.js / React terminal (Lite, Copilot & Expert)  │
│    • docs/       -> Full architecture, audit log, and psychology specs     │
│                                                                             │
│ 2. THE 6 FATAL BUGS ARE FIXED:                                              │
│    • Spot Shorting Trap eliminated (capital sits in 100% USDT during dumps) │
│    • Post-Stop Churn bug eliminated (no instant re-buying on stop-outs)     │
│    • Entry-Bar stop blind spot closed (intra-bar wicks checked on entry)    │
│    • Daily circuit breaker calendar resets fixed at 00:00 UTC               │
│                                                                             │
│ 3. THE RISK RULES ARE LOCKED:                                               │
│    • Trader can choose risk per trade (0.5% - 2.0%)                         │
│    • Hard 20% system-wide ceiling: Max $20 deployed on a $100 account       │
│                                                                             │
│ 4. THE LIVE PREVIEW IS RUNNING:                                             │
│    • Local dashboard server is active on Port 3000                          │
│    • All 6 unit and pipeline tests are passing cleanly                      │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. What Is the "18 Thingy"? (The Multi-Dimensional Radar)

Most trading bots only look at **1 indicator on 1 chart** (e.g., RSI or an EMA crossover). That is why they get destroyed when a whale dumps or the Federal Reserve hikes rates.

S3ntinel's **"18 Thingy"** is an intelligence radar that simultaneously measures **18 public data points across 5 distinct market layers**. It gathers all of them concurrently in ~3 seconds using free public APIs:

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                          THE 18 INTELLIGENCE FEEDS                          │
├───────────────────────────────────┬─────────────────────────────────────────┤
│ LAYER 1: MARKET TELEMETRY (4)     │ WHERE IT COMES FROM (100% FREE APIs)    │
├───────────────────────────────────┼─────────────────────────────────────────┤
│ 1. BTC Spot Price                 │ Bitstamp Public REST Ticker             │
│ 2. Total Crypto Market Cap        │ CoinGecko / Coinpaprika Global API      │
│ 3. Bitcoin Dominance %            │ CoinGecko / Coinpaprika Global API      │
│ 4. DeFi Total Value Locked (TVL)  │ DeFiLlama Historical Chain TVL API      │
├───────────────────────────────────┼─────────────────────────────────────────┤
│ LAYER 2: ON-CHAIN HEALTH (7)      │                                         │
├───────────────────────────────────┼─────────────────────────────────────────┤
│ 5. Bitcoin Hash Rate (EH/s)       │ Blockchain.info Charts API (hash-rate)  │
│ 6. Active Addresses (Daily Users) │ Blockchain.info (n-unique-addresses)    │
│ 7. Daily Transfer Volume ($ USD)  │ Blockchain.info (tx-volume-usd)         │
│ 8. Miner Revenue ($ USD/day)      │ Blockchain.info (miners-revenue)        │
│ 9. Mempool Size (MB Backlog)      │ Blockchain.info (mempool-size)          │
│ 10. Recommended Fee (sat/vB)      │ Mempool.space API (/fees/recommended)   │
│ 11. Difficulty Adjustment (%)     │ Mempool.space (/difficulty-adjustment)  │
├───────────────────────────────────┼─────────────────────────────────────────┤
│ LAYER 3: DERIVATIVES & CROWD (3)  │                                         │
├───────────────────────────────────┼─────────────────────────────────────────┤
│ 12. Crypto Fear & Greed Index     │ Alternative.me Public API (/fng)        │
│ 13. OKX BTC Perp Funding Rate     │ OKX Public Swap Funding Rate API        │
│ 14. Polymarket Crowd Odds         │ Polymarket Gamma API (Real-Money Odds)  │
├───────────────────────────────────┼─────────────────────────────────────────┤
│ LAYER 4: MACRO HEADWINDS (4)      │                                         │
├───────────────────────────────────┼─────────────────────────────────────────┤
│ 15. US Dollar Index (DXY)         │ Yahoo Finance Public Chart API          │
│ 16. US 10-Year Treasury Yield     │ Yahoo Finance (^TNX)                    │
│ 17. S&P 500 Index (SPY)           │ Yahoo Finance (SPY)                     │
│ 18. Gold (GLD)                    │ Yahoo Finance (GLD)                     │
├───────────────────────────────────┼─────────────────────────────────────────┤
│ BONUS LAYER: NEWS FLOW            │ 5 Live RSS Feeds (CoinDesk, Block, etc) │
└───────────────────────────────────┴─────────────────────────────────────────┘
```

### How is it implemented in code?
It lives in **`s3ntinel/core/collectors.py`**:
* It uses a **Thread Pool Executor** with 5 background workers so all feeds fetch in parallel.
* It has a local **TTL Disk Cache** (`s3ntinel/state/cache/`): it remembers values for 5–15 minutes. This ensures public APIs are never spammed and your bot never gets rate-limited or blocked.
* It **never crashes**: every source is wrapped in fallback logic (e.g., if CoinGecko is down, it seamlessly falls back to Coinpaprika).

---

## 3. How Signals Work & How They Reach You

You asked: *"Also the bot will give signals too right?"*  
**Yes.** Signal generation is the foundation of both your own trading and the product you will offer to others.

### The Signal Pipeline: From Market Data to Your Phone

```text
[Step 1] Every 1h candle close, S3ntinel ingests OHLCV price & the 18 feeds.
                             │
                             ▼
[Step 2] QUANT STRATEGY CHECKS FOR A BREAKOUT
         Is price breaking above the 20-bar rolling high?
         Is volume spiking > 1.2x above average?
         If YES ➔ A candidate signal is born!
                             │
                             ▼
[Step 3] THE CONTRADICTION ENGINE FILTER
         Does the breakout fight reality?
         • Is US 10-year yield surging above 5%?
         • Is Fear & Greed extreme while volume is dead?
         If YES ➔ Filtered out immediately (False Breakout Trap).
         If NO  ➔ Passes to the Brain.
                             │
                             ▼
[Step 4] DEEPSEEK ANALYST REVIEW
         DeepSeek inspects the regime and outputs:
         {"decision": "APPROVE", "confidence": 0.78, "rationale": "..."}
                             │
                             ▼
[Step 5] SIZING LAW APPLIED
         Risk Manager sizes the order so max loss = 1% ($0.97).
         Enforces 20% max exposure ($19.40 max position size).
                             │
                             ▼
[Step 6] DISPATCH!
         • In LITE MODE: Auto-executes paper order & sets 2x ATR trailing stop.
         • In COPILOT MODE: Pushes an Opportunity Card to Dashboard & Telegram:
           "BTCUSDT Breakout Detected! Risk: $0.97. [1-Tap to Co-Sign]"
         • FOR SUBSCRIBERS: Broadcasts verified signal to your private Telegram group.
```

---

## 4. Multi-User Product Architecture: How Others Will Use It

You don't just want a bot for yourself—you want a world-class platform that 1,000 other people can use.

### Why S3ntinel is Built Non-Custodial (Zero Honeypot):
If you store 1,000 users' Binance/Bitget API keys in a central database, a single hacker breach destroys your business and your reputation.

Instead, S3ntinel uses **Signal Dispatch Architecture**:

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                           CENTRAL S3NTINEL CLOUD                            │
│  • Monitors the 18 Feeds & Runs DeepSeek Brain                              │
│  • Generates Verified, Signed Trade Payloads                                │
│  • ZERO USER KEYS STORED HERE (Zero Honeypot for Hackers)                   │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │
                      ┌────────────────┴────────────────┐
                      │                                 │
                      ▼                                 ▼
┌──────────────────────────────────────┐  ┌───────────────────────────────────┐
│           FREE / LITE USERS          │  │       PREMIUM TRADER RUNNERS      │
│  • Receives Telegram Signals         │  │  • Runs local Docker or Copilot   │
│  • Views Web Dashboard on Vercel     │  │  • Connects trade-only API key    │
│  • Manually trades on their phone    │  │  • Executes co-signed 1-tap orders│
└──────────────────────────────────────┘  └───────────────────────────────────┘
```

1. **For Free Users:** They open your Vercel web dashboard, see the live Traffic-Light Market Posture, and read your daily plain-English market briefings.
2. **For Paid Subscribers ($15–$25/month):** They get added to your private Telegram channel where verified Breakout Signals and Macro Contradiction alerts are broadcast in real time.
3. **For Advanced Users:** They run S3ntinel’s lightweight client on their own machine, which automatically executes the signals on their exchange account using withdrawal-disabled API keys.

---

## 5. Summary: What to Tell Anyone Asking About S3ntinel

If a developer, trader, or friend asks what you are building:

> *"S3ntinel is an asymmetric crypto trading engine. Unlike basic bots that gamble with high leverage, S3ntinel uses an 18-source intelligence radar to catch false breakout traps, risks only 1% per trade, and rides big trends using dynamic volatility trailing stops. Beginners use our 1-click Lite Mode, discretionary traders use our 1-tap Copilot mode to co-sign entries, and quants use our full telemetry cockpit."*
