# S3NTINEL: Master System Bible & Multi-User Architecture
**The Single Source of Truth for Human Engineers and Autonomous AI Agents**

---

## 1. System-Wide Philosophy & Core Law

This document consolidates every architectural mandate, behavioral finding, risk formulation, and data specification across S3ntinel. **No future agent or developer is authorized to invent contradictory architecture or deviate from the principles below.**

---

## 2. Risk Sizing & The "20% Rule" Deconstructed

### A. Why Did Standard Systems Default to 0.5% – 2.0% Risk?
In quantitative finance and prop firm risk modeling, risking 0.5% to 2.0% of account equity per trade is rooted in the **Kelly Criterion and Risk of Ruin**:
* **The Mathematics of Asymmetry:** Any trading strategy will experience consecutive losses (e.g., 5 to 7 false breakouts in a row).
  * If a trader risks **10% per trade**, 5 losses compound to **-41% drawdown**. Recovering requires a **+70% gain** just to break even.
  * If a trader risks **1% per trade**, 5 losses equal **-4.9% drawdown**. Recovering requires a modest **+5.1% gain**.
* **The Sizing Formula:**
  $$\text{Risk USD} = \text{Account Equity} \times \left(\frac{\text{Risk \%}}{100}\right)$$
  $$\text{Position Size USD} = \frac{\text{Risk USD}}{\left(\frac{\text{Stop Distance}}{\text{Entry Price}}\right)}$$

### B. Mode-Specific Risk Freedom (No Babysitting in Expert Mode)
We do not hard-block users across all modes. The freedom scales with user competence:

| Mode | Risk per Trade ($R$) | Max Account Exposure | Stop-Loss Enforcement | Target Persona |
|---|---|---|---|---|
| **Easy / Lite Mode** | Hard-capped at **0.5% – 1.5%** | Max **20% of capital** deployed | **Non-negotiable machine law** | Casual, high cognitive load, beginners |
| **Copilot Mode** | Configurable **0.5% – 3.0%** (Default: 1.0%) | User chooses cap (Default: 20%) | Co-signed entry; machine manages exit | Active discretionary traders |
| **Expert Mode** | **UNRESTRICTED** (User defined: 1% to 20%+) | **UNRESTRICTED** (Up to 100% allocation / leverage) | Discretionary or algorithmic | Quantitative quants & hedge funds |

* **Expert Mode Covenant:** Expert mode displays unvarnished risk warnings (e.g., *"Risking >5% per trade introduces a >60% probability of 50%+ peak-to-trough drawdown"*). Once accepted, **the expert trader is not babysat.**

---

## 3. Multi-User Architecture from Day 1

S3ntinel is engineered as a multi-tenant platform from day one. All database schemas and event dispatchers isolate users cryptographically:

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                       MULTI-USER TENANCY TOPOLOGY                           │
├─────────────────────────────────────────────────────────────────────────────┤
│ 1. USERS & PREFERENCES TABLE (PostgreSQL / Supabase / Prisma)               │
│    • user_id (UUID)                                                         │
│    • tier: "free" | "copilot_subscriber" | "pro_enterprise"                 │
│    • active_mode: "lite" | "copilot" | "expert"                             │
│    • risk_profile: { user_risk_pct: 1.0, max_exposure_pct: 20.0 }           │
│    • notification_channels: { telegram_chat_id, discord_webhook_url }      │
│                                                                             │
│ 2. NON-CUSTODIAL SECRETS VAULT (HashiCorp Vault / AWS KMS Transit)         │
│    • user_api_key (AES-256-GCM encrypted, per-user tenant key)             │
│    • exchange: "binance" | "bitget" | "kucoin"                              │
│    • ip_whitelist_pin: Static egress IP proxy                               │
│    • permissions_verified: { trade: true, withdraw: false }                │
│                                                                             │
│ 3. EVENT FAN-OUT & SIGNAL DISPATCHER (Redis Pub/Sub)                        │
│    • Engine computes 1 breakout signal                                      │
│    • Fans out personalized Telegram/Discord alert cards to 1,000+ users     │
│    • Dispatches 1-tap co-signing webhook tokens                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 4. The "Thingy" Lesson: Jargon-to-Human UX Translation

In Easy and Lite mode, users do not speak quantitative finance. If the software uses intimidating jargon, users make emotional mistakes or disengage.

### The S3ntinel UX Dictionary:
| Internal Quant Term | What Expert Sees | What Lite / Easy Mode Sees (The "Thingy") |
|---|---|---|
| **Momentum Breakout** | 20-bar rolling high + 1.2x Vol | **"Surge Alert"** (Buyers just stepped in with high volume) |
| **2.5x ATR Trailing Stop** | Dynamic Chandelier ratchet | **"Moving Safety Net"** (Locks in profits as price climbs) |
| **Contradiction Divergence** | Yield headwind / Funding crowding | **"Red Light"** (Market is looking tired; capital parked) |
| **Position Sizing Math** | $R / (\Delta p / p)$ | **"Auto-Shield Size"** (Sized so you only ever risk $1) |
| **18-Source Radar** | Telemetry Ingestion Grid | **"The Market Radar"** (18 live checks running 24/7) |
| **Breakeven Shield** | SL ratchet to entry + fee at +1.5R | **"Free Trade Unlocked"** (Worst case: you lose $0.00) |

---

## 5. Comprehensive Audit of Data APIs: Realities & Gotchas

Never assume public APIs are infinite or free without consequences. Here is the operational audit of every feed, their known traps, and our mitigation architecture:

| Provider / Feed | Type | Real Rate Limit | Failure Modes & Known Traps | S3ntinel Mitigation Architecture |
|---|---|---|---|---|
| **Bitstamp Spot** | Ticker | ~600 req / 10 min | IP throttle during high volatility | Local 30s TTL cache; fallback to Bitget / Binance |
| **CoinGecko** | Global Data | 10–30 req/min (Keyless), 100/min (Demo Key) | Keyless calls share IP pool; returns immediate HTTP 429 | Automatic fallback to Coinpaprika `/global` |
| **Blockchain.info** | On-chain charts | 1 req / 10 sec | Very slow responses (up to 8s); USD volume is noisy | 15-minute TTL cache; timeout clamped at 4s |
| **Mempool.space** | Fees & Difficulty | Undisclosed (~10/s) | Enforces silent 429s and temporary IP bans on spam | 10-minute TTL cache; self-hostable in Enterprise |
| **OKX Public** | Funding Rate | 20 req / 2 sec | Requires proper User-Agent headers | Cached per 8h funding cycle (TTL 120s) |
| **Alternative.me** | Fear & Greed | ~1 req / sec | Only updates once per day at 00:00 UTC | Cached for 30 minutes; redundant polling eliminated |
| **Yahoo Finance** | Macro (DXY, Yields) | Unofficial endpoint | Aggressively blocks datacenter / cloud server IPs | Scrape via residential/edge proxy or switch to FRED API |
| **RSS Feeds (5)** | News | Varied | Malformed XML, feed downtime, CDN bot challenges | Wrapped in silent `try...except`, never blocks engine |

### The Central Ingestion Proxy Pattern (Scales to 10,000 Users)
To prevent 1,000 users from firing 1,000 requests to CoinGecko and getting banned:
* **The Central S3ntinel Worker** calls each upstream API **once** on its schedule.
* It saves the normalized snapshot into an edge cache (Upstash Redis / PostgreSQL).
* 10,000 users query Sentinel's cache—**zero outgoing rate-limit consumption**.

---

## 6. Multiple Ways to Profit Across Trader Personas

As proven in `crypto-profit-playbook.md`, different traders have different risk profiles. S3ntinel supports modular execution strategies:

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                        S3NTINEL STRATEGY CATALOG                            │
├───────────────────┬───────────────────┬───────────────────┬─────────────────┤
│ 1. SPOT BREAKOUT  │ 2. FUTURES MOMENTUM│ 3. FUNDING CARRY │ 4. ON-CHAIN MEME│
│ (Capital Shield)  │ (Two-Way Alpha)   │ (Market-Neutral)  │ (Sniper Radar)  │
├───────────────────┼───────────────────┼───────────────────┼─────────────────┤
│ Mode: Spot Only   │ Mode: Perps (1-3x)│ Mode: Spot + Perp │ Mode: Solana/DEX│
│ Direction: Long   │ Direction: Long/Sh│ Direction: Neutral│ Direction: Fast │
│ Asset: BTC/ETH/SOL│ Asset: Top 10     │ Yield: 8h Funding │ Protection:     │
│ Target: +3R to +8R│ Target: +2R to +5R│ Risk: Delta Zero  │ GoPlus/RugCheck │
└───────────────────┴───────────────────┴───────────────────┴─────────────────┘
```

1. **Module A — Spot Asymmetric Breakout (Default):** Never shorts. In bear regimes, holds 100% USDT.
2. **Module B — Perpetual Futures Two-Way Momentum (Expert Mode):** Employs isolated margin (1–3× max) to capture both upward breakouts and downward cascades.
3. **Module C — Funding Rate Cash-and-Carry Arbitrage:** Long Spot + Short Perp when funding rate is >40% annualized. Harvests passive funding yield with zero directional price exposure.
4. **Module D — On-Chain Meme & Catalyst Radar:** Monitors DEX volume spikes while running GoPlus / RugCheck honeypot, mint authority, and liquidity lock filters.

---

## 7. Non-Custodial Architecture: How Users Connect Keys Safely

### The Problem:
Users in Easy, Lite, and Copilot modes want the bot to trade for them, but **we must never hold custody of their funds or risk a database honeypot.**

### How S3ntinel Implements Non-Custodial Automated Trading:

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                 HOW TRADERS CONNECT KEYS WITHOUT CUSTODY                    │
├─────────────────────────────────────────────────────────────────────────────┤
│ STEP 1: RESTRICTED API KEY CREATION (At Binance / Bitget / KuCoin)          │
│ • User toggles "Spot Trading: ENABLED"                                      │
│ • User toggles "Withdrawals: STRICTLY DISABLED" (Exchange hard-locks funds) │
│ • User binds IP to S3ntinel's Dedicated Static Proxy IP Cluster             │
│                                                                             │
│ STEP 2: HARDWARE-LEVEL ENCRYPTION IN TRANSIT & AT REST                      │
│ • Key & Secret are submitted over TLS 1.3 to S3ntinel's Vault Enclave       │
│ • Encrypted using AES-256-GCM with per-user isolated keys via AWS KMS       │
│ • Web servers and databases CANNOT decrypt the key without KMS HSM quorum   │
│                                                                             │
│ STEP 3: PRE-FLIGHT RISK GATE VALIDATION                                     │
│ • Before any order is signed, S3ntinel's Risk Law tests the order:         │
│   1. Is position size within user's risk dial?                              │
│   2. Does it exceed the mode's exposure cap?                               │
│   3. Is there a valid stop-loss payload attached?                           │
│                                                                             │
│ STEP 4: DIRECT OUTBOUND ORDER DISPATCH                                      │
│ • The dedicated execution proxy signs the HMAC-SHA256 order                 │
│ • Order dispatched directly to the exchange API                             │
│ • Keys are discarded from execution memory immediately after signing       │
└─────────────────────────────────────────────────────────────────────────────┘
```

* **Why this is safe:** Even in an absolute worst-case scenario where an attacker breaches the web application:
  1. No funds can be withdrawn (the exchange physically forbids withdrawals on that API key).
  2. The keys cannot be used from any other IP (the exchange rejects requests outside the whitelisted proxy cluster).
  3. Power traders can choose **Local Edge Mode**, where keys stay on their own computer and S3ntinel only sends signed webhook signals.
