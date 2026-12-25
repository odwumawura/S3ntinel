# S3NTINEL: LOCAL AGENT HANDOFF & ARCHITECTURAL MASTER DOSSIER
> **CONFIDENTIAL & PROPRIETARY — FOR LOCAL AGENTS & SYSTEM ARCHITECTS**  
> **Repository:** `odwumawura/S3ntinel` | **Branch:** `main` | **Target Platform:** Web (Vercel), Cloud (GitHub Actions + cron-job.org), Local (Windows / Raspberry Pi 3B)

---

## 1. EXECUTIVE PRODUCT OVERVIEW
S3ntinel is an **asymmetric, non-custodial quantitative crypto trading engine and intelligence terminal**. It was designed from first principles under a strict $100 budget crucible, making it mathematically scale-invariant: the exact risk laws that protect a $100 portfolio scale automatically to $1,000, $50,000, or $1,000,000+.

### Core Quantitative Laws (Non-Negotiable)
1. **1% Fixed Risk Per Trade ($R$):** The maximum dollar loss on any single trade is mathematically capped at $1.00 on $100 equity.
2. **2.0x ATR Stop Distance:** Initial stop loss is placed dynamically at 2.0x Average True Range to absorb normal market noise without getting stopped out prematurely.
3. **+1.5R Breakeven Shield:** Once price moves favorably by +1.5R, the stop loss automatically ratchets to entry price (zero-risk trade).
4. **2.5x ATR Trailing Ratchet:** Trailing stop follows price upward, locking in outlier asymmetric gains (+3.8R historical average).
5. **20% Max System Exposure:** Total open position size across all active slots cannot exceed 20% of account equity ($20 max on $100).
6. **3% Daily Circuit Breaker:** If daily drawdown reaches -3%, all bot operations halt until 00:00 UTC.

---

## 2. THE 2-DIMENSIONAL AGENTIC ARCHITECTURE

S3ntinel enforces a strict decoupling between **Autonomy Level** (who pulls the trigger) and **Target Market** (what asset is being traded):

```text
┌────────────────────────────────────────────────────────────────────────┐
│                   THE UNIFIED S3NTINEL MATRIX                          │
├────────────────────────────────────────────────────────────────────────┤
│ LAYER 1: AUTONOMY LEVELS                                               │
│                                                                        │
│  🤖 AUTO-PILOT (Autonomous Agent)                                      │
│     Hands-free fund manager. Scans 24/7, verifies pre-flight safety,   │
│     enters trades automatically on user's behalf, and ratchets stops. │
│                                                                        │
│  🧭 CO-PILOT (Agentic Partner)                                         │
│     Software computes all math and audits. Sends interactive 1-tap     │
│     Opportunity Cards to Telegram: "[ ⚡ Approve ]  [ ✕ Dismiss ]".    │
│                                                                        │
│  📊 PRO DESK (Manual Control)                                          │
│     Displays 18-feed radar telemetry, orderbook depth, holder clusters │
│     and manual trigger controls.                                       │
├────────────────────────────────────────────────────────────────────────┤
│ LAYER 2: TARGET MARKETS                                                │
│                                                                        │
│  🏛️ SPOT MAJORS      • Bitcoin, Ethereum, Solana breakouts              │
│  ⚡ PERP FUTURES     • 1x Long/Short with Delta-Neutral Funding Carry   │
│  🚀 DEX MEME COINS   • Pump.fun & Raydium launches with 2x Moonbag     │
├────────────────────────────────────────────────────────────────────────┤
│ LAYER 3: TRADING PACE                                                  │
│                                                                        │
│  🛡️ CONSERVATIVE     • 1-3 high-conviction trades per week (1h/4h)      │
│  ⚡ ACTIVE SWING     • 1-2 setups per day across Top-20 altcoins        │
│  🎯 FAST HUNTER      • High-velocity intraday scalps & trending DEX     │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 3. ABSOLUTE SEPARATION: SIMULATION VS. REAL CAPITAL

The system operates under an unmistakable, visually distinct **Execution Environment Switch**:
1. **`🟡 PAPER PRACTICE (SIMULATION)`**:
   * High-visibility amber banner across the top of the terminal.
   * Virtual paper capital ($100.00).
   * All order buttons explicitly labeled: `🧪 TEST PAPER SNIPE (SIMULATED)`.
   * Absolutely zero real funds at risk.
2. **`🟢 LIVE EXECUTION (REAL ASSETS)`**:
   * High-visibility red pulsing banner: `LIVE CAPITAL ACTIVE · REAL ASSETS AT RISK`.
   * Order buttons explicitly labeled: `⚡ LIVE SNIPE (REAL ASSETS)`.
   * Pre-flight confirmation modal required before any real transaction.

---

## 4. DATABASE ARCHITECTURE: NEON SERVERLESS POSTGRESQL

S3ntinel uses **Neon Serverless PostgreSQL** (`sslmode=require`) for cloud persistence.

### The 4 Relational Tables:
1. `cron_telemetry`: Logs 30-minute cloud runner execution latency (~38s), status, and health.
2. `radar_snapshots`: Records all 18 multidimensional market indicators on every cycle.
3. `trade_journal`: Cryptographic permanent ledger of entries, exits, and realized $R$-multiples.
4. `token_audits`: Historical registry of every scanned token address, risk score, and honeypot verdict.

### Non-Custodial Security Law:
* **Private keys, seed phrases, and exchange API secrets NEVER touch the database.**
* Neon stores only market intelligence, execution telemetry, and audit receipts.

### Zero-Crash Resilience & Connection Management:
* Every query uses `@contextmanager def connection(self)` which strictly executes `conn.close()` inside a `finally` block to prevent TCP connection pool exhaustion.
* If `DATABASE_URL` is not set, S3ntinel operates seamlessly on local `engine/outputs/journal.jsonl` without errors.
* Verification tool: `python engine/init_neon_db.py`.

---

## 5. CLOUD AUTOMATION PIPELINE

1. **GitHub Actions 24/7 Cloud Runner (`.github/workflows/s3ntinel_cloud_runner.yml`):**
   * Triggered every 30 minutes by `cron-job.org` via `workflow_dispatch`.
   * Runs in ~38 seconds on Ubuntu cloud runners.
   * Silently executes market scan, stop loss ratchets, and Neon DB persistence.
2. **Vercel Serverless Meme Hunter (`/api/hunt.js`):**
   * High-speed serverless endpoint running in < 1.5 seconds.
   * Can be pinged every 1–2 minutes by `cron-job.org` (`https://s3ntinel.vercel.app/api/hunt`).
   * Audits DexScreener boosted Solana meme coins, checks freeze/mint authorities on RugCheck, and delivers Telegram cards for tokens scoring **≥ 80% Safety**.
3. **Telegram Notification Law (Zero-Spam Discipline):**
   * Routine 30-min ticks run **100% SILENTLY**.
   * Telegram alerts trigger ONLY for:
     a) Real actionable Co-Pilot trade opportunities,
     b) Stop loss ratchets or circuit breaker triggers,
     c) The single 08:00 UTC Daily Executive Briefing.

---

## 6. REPOSITORY DIRECTORY STRUCTURE

```text
S3ntinel/
├── .github/
│   └── workflows/
│       └── s3ntinel_cloud_runner.yml  # 24/7 background market runner
├── api/
│   └── hunt.js                        # Vercel serverless meme hunter endpoint
├── dashboard/                         # React 19 + Vite web terminal
│   ├── api/hunt.js                    # Monorepo fallback API endpoint
│   ├── src/
│   │   ├── App.jsx                    # Main 2D Matrix trading desk terminal
│   │   ├── Handbook.jsx               # Master Operator's Handbook modal
│   │   └── main.jsx                   # Entry point
│   ├── package.json
│   ├── vercel.json                    # Vercel SPA + API routing
│   └── vite.config.js
├── docs/                              # Comprehensive architectural handoff docs
├── engine/                            # Python quantitative trading engine
│   ├── outputs/
│   │   ├── .gitkeep                   # Tracks outputs directory in git
│   │   └── journal.jsonl              # Cryptographic trade audit ledger
│   ├── s3ntinel/
│   │   ├── alerts/                    # Telegram bot & webhook dispatcher
│   │   ├── brain/                     # Model-agnostic AI reasoning engine
│   │   ├── core/                      # Data collectors, caching, regimes
│   │   ├── db/
│   │   │   └── neon.py                # Neon PostgreSQL connection & sync client
│   │   ├── execution/                 # Trade journal & order routing
│   │   ├── modes/                     # Sniper, hunter, carry, sandbox
│   │   ├── risk/                      # 1% risk manager, ATR stops, circuit breaker
│   │   ├── strategies/                # Momentum breakout, trend following
│   │   ├── api.py                     # Local REST API server (port 8000)
│   │   ├── config.py                  # Environment settings & thresholds
│   │   └── daemon.py                  # Continuous background monitoring loop
│   ├── init_neon_db.py                # 1-command Neon database verification script
│   ├── requirements.txt               # Python dependencies
│   └── verify_all.py                  # 1-command DeepSeek & Telegram verification
├── PROJECT_CHARTER.md                 # Authoritative product rules for all agents
├── run_s3ntinel.bat                   # Windows 1-click launcher
├── run_s3ntinel.ps1                   # Native PowerShell launcher
├── stop_s3ntinel.bat                  # Windows 1-click stop script
└── vercel.json                        # Root Vercel deployment configuration
```

---

## 7. CRITICAL INSTRUCTIONS FOR FUTURE AGENTS
1. **Never leak model names:** Brand all AI reasoning as **Autonomous AI Reasoning Engine** or **AI Safety Gate**.
2. **Never lock meme trade capital:** Trade size must always be an open, user-editable input.
3. **Never invent unapproved features:** Always ask the user and propose a plan before touching code.
4. **Never store private keys:** Self-custody is non-negotiable; all database operations are non-custodial telemetry only.
