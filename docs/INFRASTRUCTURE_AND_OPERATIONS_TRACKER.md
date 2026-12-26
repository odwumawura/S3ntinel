# S3NTINEL: INFRASTRUCTURE & OPERATIONS TRACKER
> **AUTHORITATIVE CLOUD & LOCAL DEPLOYMENT DIRECTORY**  
> Last Updated: December 25, 2026 | Repository: `odwumawura/S3ntinel` | Branch: `main`
<<<<<<< HEAD
> **Canonical copy:** this file in `docs/` (single source — no repo-root duplicate).  
> **Env var contract:** see README → Environment Variables. Values/secrets are never committed here.
=======
>>>>>>> 92f891b (docs: add comprehensive INFRASTRUCTURE_AND_OPERATIONS_TRACKER.md mapping all cloud endpoints, crons, and databases)

---

## 1. THE COMPLETE ARCHITECTURAL INVENTORY ("WHERE IS WHAT?")

| Component | Platform / Service | Public URL / Host | Purpose / Responsibility | Active Schedule | Cost |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Source Code & CI** | **GitHub** | `github.com/odwumawura/S3ntinel` | Source control, issue tracking, and cloud runner CI | Permanent | $0.00 |
| **Web Terminal** | **Vercel** | `https://s3ntinel.vercel.app` | React 19 + Vite dashboard, 2D Matrix, Moonbag Simulator | On-demand (Instant) | $0.00 |
| **Serverless API** | **Vercel Services** | `https://s3ntinel.vercel.app/api/hunt` | Fast Express.js serverless token auditor and scanner | On-demand (<1.5s) | $0.00 |
| **24/7 Meme Worker** | **Render.com** | `https://s3ntinel-worker.onrender.com` | Continuous background Python daemon (`render_entry.py`) | **Continuous (Every 25s)** | $0.00 |
| **Cloud Market Runner**| **GitHub Actions** | `github.com/.../actions` | 18-feed market scan, ATR trailing stop ratchet, daily digest | **Every 30 minutes** | $0.00 |
| **Relational Database**| **Neon.tech** | `ep-xxx.neon.tech/neondb` | Serverless PostgreSQL storage for telemetry, radar, audits | Serverless on-demand | $0.00 |
| **Scheduler Timer 1**  | **cron-job.org** | `console.cron-job.org` | Pings GitHub Actions `workflow_dispatch` API | **Every 30 minutes** | $0.00 |
| **Scheduler Timer 2**  | **cron-job.org** | `console.cron-job.org` | Pings Render worker URL to keep free container awake | **Every 10 minutes** | $0.00 |
<<<<<<< HEAD
| **Alert Command Desk** | **Telegram Bot API**| Chat ID: `<your-operator-chat-id>` | Push alerts, 1-tap Co-Pilot Cards, Daily 08:00 UTC summary | Event-driven (Instant) | $0.00 |
=======
| **Alert Command Desk** | **Telegram Bot API**| Chat ID: `1311923931` | Push alerts, 1-tap Co-Pilot Cards, Daily 08:00 UTC summary | Event-driven (Instant) | $0.00 |
>>>>>>> 92f891b (docs: add comprehensive INFRASTRUCTURE_AND_OPERATIONS_TRACKER.md mapping all cloud endpoints, crons, and databases)
| **Local PC Launcher**  | **Windows / Bash** | `http://localhost:3000` & `8000` | Local diagnostic and paper-trading companion | Manual (optional) | $0.00 |

---

## 2. SERVICE-BY-SERVICE ARCHITECTURE & ROLES

### A. Vercel (`https://s3ntinel.vercel.app`)
* **Framework:** React 19, Vite 8, Tailwind CSS, Vercel Services Monorepo.
* **Configuration File:** `vercel.json` (root) and `dashboard/vercel.json`.
* **What it does:**  
  * Displays the 2D Matrix trading desk: `Autonomy` (`Auto-Pilot` | `Co-Pilot` | `Pro Desk`) × `Market` (`Spot` | `Futures` | `Memes`).
  * Features the **Breakout Proximity Radar** (% distance to entry for BTC/ETH/SOL).
  * Features the **Interactive $10 Meme Walkthrough Wizard** with live price multiplier slider.
  * Queries public Bitget & CoinGecko CORS REST feeds every 6 seconds so prices update live even when local PC is shut down.
* **Serverless Endpoint (`/api/hunt`):** Runs Express.js to audit DexScreener tokens against RugCheck in < 1.5 seconds.

### B. Render.com (`https://s3ntinel-worker.onrender.com`)
* **Runtime:** Python 3.11/3.14 (Free Web Service).
* **Entrypoint:** `engine/render_entry.py`.
* **What it does:**  
  * **Main Thread:** Binds to Render’s port (`0.0.0.0:10000`) and serves HTTP 200 health checks at `/` and `/health`.
  * **Background Thread:** Runs `run_continuous_meme_worker()` continuously. Every 25 seconds, it fetches top boosted Solana tokens, audits mint/freeze authorities, saves records to Neon DB, and sends Telegram alert cards for coins scoring **≥ 75% Safety**.
* **Keep-Alive:** Kept awake 24/7 by `cron-job.org` pinging its URL every 10 minutes.

### C. GitHub Actions (`.github/workflows/s3ntinel_cloud_runner.yml`)
* **Trigger:** Dispatched every 30 minutes at off-peak minutes (:17 and :47) by `cron-job.org`.
* **Runtime:** Ubuntu Latest (~38 seconds runtime).
* **What it does:**  
  * Pulls live derivatives funding rates, liquidation ratios, and market candles.
  * Checks open positions and ratchets trailing stop losses upward to lock in profits.
  * Saves audit logs to `engine/outputs/journal.jsonl` and commits state to Git.
  * Writes cycle telemetry and 18-feed radar snapshots into Neon PostgreSQL.
  * **Zero-Spam Discipline:** Routine 30-min ticks run **100% silently**. Pings Telegram only on active trade triggers or at the **08:00 UTC Daily Briefing**.

### D. Neon Serverless PostgreSQL (`console.neon.tech`)
* **Engine:** PostgreSQL 16/17 (Serverless, `sslmode=require`).
* **Client Module:** `engine/s3ntinel/db/neon.py` (auto-closing connection context managers).
<<<<<<< HEAD
* **The 5 Tables:**
=======
* **The 4 Tables:**
>>>>>>> 92f891b (docs: add comprehensive INFRASTRUCTURE_AND_OPERATIONS_TRACKER.md mapping all cloud endpoints, crons, and databases)
  1. `cron_telemetry`: Cloud runner cycle latency, status, and health logs.
  2. `radar_snapshots`: All 18 multidimensional market indicators over time.
  3. `trade_journal`: Cryptographic permanent ledger of trade entries and exits.
  4. `token_audits`: Historical registry of all scanned meme contracts and honeypot scores.
<<<<<<< HEAD
  5. `meme_token_tracking`: Telegram meme-token lifecycle registry (alerted/starred/skipped/archived + milestones) — see `docs/MEME_TOKEN_TRACKING.md`.
=======
>>>>>>> 92f891b (docs: add comprehensive INFRASTRUCTURE_AND_OPERATIONS_TRACKER.md mapping all cloud endpoints, crons, and databases)
* **Verification Script:** `python engine/init_neon_db.py`.

### E. cron-job.org (Free Cloud Schedulers)
* **Job 1 (GitHub Actions Trigger):**  
  * **URL:** `https://api.github.com/repos/odwumawura/S3ntinel/actions/workflows/s3ntinel_cloud_runner.yml/dispatches`
  * **Method:** `POST`
  * **Body:** `{"ref":"main"}`
  * **Schedule:** Every 30 minutes.
* **Job 2 (Render Keep-Alive & Fallback):**  
  * **URL:** `https://s3ntinel-worker.onrender.com/` (or `https://s3ntinel.vercel.app/api/hunt`)
  * **Method:** `GET`
  * **Schedule:** Every 10 minutes.

---

## 3. MASTER ENVIRONMENT VARIABLES & SECRETS DIRECTORY

| Variable Name | Required On | Purpose / Example Value |
| :--- | :--- | :--- |
<<<<<<< HEAD
| **`TELEGRAM_BOT_TOKEN`** | GitHub Secrets, Render, Local `.env` | Telegram bot token from @BotFather — 🔒 secret, never commit values |
| **`TELEGRAM_CHAT_ID`** | GitHub Secrets, Render, Local `.env` | Your personal Telegram chat ID — identifier only, keep uncommitted |
| **`DATABASE_URL`** | GitHub Secrets, Render, Local `.env` | Neon PostgreSQL connection string — 🔒 secret, set on Render/GitHub Secrets only |
| **`LLM_PROVIDER`** | GitHub Secrets, Local `.env` | AI Reasoning Core provider (`deepseek` or `mock`) |
| **`LLM_API_KEY`** | GitHub Secrets, Local `.env` | API key for AI reasoning — 🔒 secret |
=======
| **`TELEGRAM_BOT_TOKEN`** | GitHub Secrets, Render, Local `.env` | Telegram bot token from @BotFather (`926342...:AAG...`) |
| **`TELEGRAM_CHAT_ID`** | GitHub Secrets, Render, Local `.env` | Your personal Telegram chat ID (`1311923931`) |
| **`DATABASE_URL`** | GitHub Secrets, Render, Local `.env` | Neon PostgreSQL connection string (`postgresql://user:pass@ep-xxx.neon.tech/neondb?sslmode=require`) |
| **`LLM_PROVIDER`** | GitHub Secrets, Local `.env` | AI Reasoning Core provider (`deepseek` or `mock`) |
| **`LLM_API_KEY`** | GitHub Secrets, Local `.env` | API key for AI reasoning (`sk-...`) |
>>>>>>> 92f891b (docs: add comprehensive INFRASTRUCTURE_AND_OPERATIONS_TRACKER.md mapping all cloud endpoints, crons, and databases)
| **`MEME_POLL_INTERVAL`** | Render | Background worker sleep interval in seconds (Default: `25`) |
| **`PORT`** | Render, Vercel | Automatically injected by host (`10000` on Render, `3000` on Vercel) |

---

## 4. DATA FLOW & RADAR TOPOLOGY

```text
               ┌────────────────────────────────────────────────────────┐
               │           PUBLIC CRYPTO MARKET DATA SOURCES            │
               │ (DexScreener, RugCheck, Bitget, OKX, Alternative.me)   │
               └───────────┬────────────────────────────────┬───────────┘
                           │                                │
                 Every 25s │                      Every 30m │
                           ▼                                ▼
               ┌──────────────────────┐          ┌──────────────────────┐
               │ RENDER CLOUD WORKER  │          │    GITHUB ACTIONS    │
               │  (engine/render_     │          │ (s3ntinel_cloud_     │
               │      entry.py)       │          │     runner.yml)      │
               └───────────┬──────────┘          └──────────┬───────────┘
                           │                                │
            High-Safety    │ Audit Logs /                   │ Telemetry /
            Gem Alert (>80%)│ Telemetry                      │ Radar Snapshot
                           ▼                                ▼
               ┌──────────────────────┐          ┌──────────────────────┐
               │  TELEGRAM COMMAND    │          │  NEON SERVERLESS DB  │
               │      DESK APP        │◄─────────┤ (cron_telemetry,     │
               │  (1-Tap Co-Signing)  │          │  radar_snapshots)    │
               └───────────┬──────────┘          └──────────┬───────────┘
                           │                                │
                           │ 1-Tap Open / Deep Link         │ Real-time Fetch
                           ▼                                ▼
               ┌────────────────────────────────────────────────────────┐
               │                 S3NTINEL WEB TERMINAL                  │
               │              (https://s3ntinel.vercel.app)             │
               │ • 2D Matrix (Autonomy × Market)                        │
               │ • Signal Proximity Radar                               │
               │ • Interactive 2x Moonbag Simulator                     │
               │ • Neon DB Inspector                                    │
               └────────────────────────────────────────────────────────┘
```

---

## 5. INCIDENT RESPONSE & QUICK RUNBOOK

### If Telegram Alerts Stop:
1. Open **`https://s3ntinel-worker.onrender.com/`** in your browser. If it returns `{"status":"HEALTHY","worker_active":true}`, Render is active.
2. If Render is asleep, check **`cron-job.org`** to verify the 10-minute keep-alive ping is firing.
3. Check **`https://github.com/odwumawura/S3ntinel/actions`** to see if the 30-minute GitHub cloud runner is succeeding.

### If Web Terminal Shows Outdated Data:
1. Hard refresh your browser (`Ctrl+F5` on Windows or pull-to-refresh in Safari).
2. The terminal automatically falls back to Bitget’s live REST API every 6 seconds.
3. Tap the **Neon DB** pill at the top of the terminal to inspect table sync health.
