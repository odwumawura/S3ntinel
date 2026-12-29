# S3NTINEL: Autonomous Multi-Source Trading Engine & Intelligence Desk

S3ntinel is an asymmetric quantitative crypto trading engine, multi-dimensional intelligence desk, and non-custodial trading terminal.

> **Execution mode (read this first):** S3ntinel today runs in **paper mode only; live trading does not exist yet** — there is no exchange adapter and the engine stores no exchange credentials. Every fill is a simulation. The engine owns the truth via `execution_mode` in `engine_state.json` (ceiling: the `EXECUTION_MODE` env var; authority: `engine/s3ntinel/execution/mode.py`; design: `docs/EXECUTION_MODE_ARCHITECTURE.md`). The dashboard only *displays* what `GET /api/status` reports.
>
> Note the two different "modes": `python main.py --mode radar|backtest|paper|serve` picks **which script to run** (the *run task*), while *execution mode* (`paper|live`) governs what orders may touch. Journal entries and Neon rows are stamped with `mode` since 2026-12-25; rows written before that are implicitly paper (no backfill).

---

## 🌟 Architecture Overview

```text
                        18 MULTI-DIMENSIONAL FEEDS
            (On-Chain • Derivatives • Macro • News • Market Data)
                                    │
                                    ▼
                         CONTRADICTION ENGINE
                (Exposes divergences before trades fire)
                                    │
                                    ▼
                         QUANT BREAKOUT ENGINE
               (Momentum Breakout with Volume Confirmation)
                                    │
                                    ▼
                     SKEPTICAL BRAIN ANALYST GATE
               (DeepSeek or Local Mock Brain: APPROVE / VETO)
                                    │
                                    ▼
                     THE LAW: DETERMINISTIC RISK
            (1% Risk via 2x ATR Sizing • 3% Daily Circuit Breaker)
                                    │
                                    ▼
                        EXECUTION & AUDIT BLOTTER
                  (Paper Engine • Trailing Stop Ratchet)
```

---

## 📦 Project Structure

```text
S3ntinel/
├── engine/                   # Python Core Intelligence & Trading Engine
│   ├── main.py               # Master CLI (--mode radar | backtest | paper | serve)
│   ├── requirements.txt      # Python dependencies
│   ├── .env.example          # Environment configuration template
│   ├── s3ntinel/
│   │   ├── core/             # 18-source collectors, contradiction engine, radar
│   │   ├── strategies/       # Asymmetric Breakout & Trend Following (Spot-Safe)
│   │   ├── risk/             # Sizing law, daily circuit breaker, trailing stops
│   │   ├── brain/            # DeepSeek LLM analyst & mock providers
│   │   ├── execution/        # Event backtester, paper engine, audit journal
│   │   ├── alerts/           # Telegram & threshold crossing alert dispatcher
│   │   └── api.py            # Zero-dependency local REST API
│   ├── data/                 # Historical daily Bitcoin series for base-rate calibration
│   └── tests/                # Automated unit and pipeline tests
│
├── dashboard/                # Vite React Web Terminal (not Next.js)
│   ├── package.json
│   ├── src/
│   │   ├── App.jsx           # Dual-mode UI: Lite Mode ("Set & Sleep") vs. Expert Cockpit
│   │   └── index.css         # Institutional dark theme & styles
│   └── vite.config.js
│
└── docs/                     # Specifications & Technical Blueprints
    ├── DEPLOYMENT_AND_GITHUB_ACTIONS_DEEP_GUIDE.md
    ├── FLEET_INTELLIGENCE_AND_ADMIN_GOVERNANCE.md
    ├── FUTURE_FEATURE_ROADMAP.md
    ├── RASPBERRY_PI_3B_DEPLOYMENT_GUIDE.md
    ├── SERVERLESS_AND_CLOUD_DEPLOYMENT_GUIDE.md
    ├── INSTALLATION_AND_SETUP_GUIDE.md
    ├── HOSTING_AND_DEPLOYMENT_OPTIONS.md
    ├── S3NTINEL_SYSTEM_BIBLE.md
    ├── DECISIONS_AND_AUDIT_LOG.md
    ├── TRADER_PSYCHOLOGY_AND_UX_RESEARCH.md
    ├── EXCHANGE_MECHANICS_AND_RULES_EXPLAINED.md
    ├── COMPETITIVE_ANALYSIS_AND_LESSONS.md
    ├── MASTER_PRODUCT_BLUEPRINT.md
    └── S3NTINEL_WORLD_CLASS_SPEC.md
```

---

## 🚀 Quickstart

### 1. Run the Engine
```bash
cd engine
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Run Live 18-Source Radar & Contradiction Briefing
python main.py --mode radar

# Run Asymmetric Spot Backtester
python main.py --mode backtest --symbol BTCUSDT --timeframe 1h

# Run Bar-by-Bar Paper Trading Simulation
python main.py --mode paper --symbol BTCUSDT --timeframe 1h

# Run Unit Tests
python -m unittest discover -s tests
```

### 2. Run the Web Dashboard
```bash
cd dashboard
npm install
npm run dev
```

---

## 🔑 Environment Variables

Set each var **where its service runs**. Secrets belong only on the server-side engine (Render) — never in `VITE_*` vars (those are public and baked into the browser bundle) and never commit a real `.env` (no `.env.example` is shipped for the engine; values below are the contract).

| Surface | Where to set | Timing |
|---|---|---|
| **Render** — engine (API + 24/7 meme worker) | Render dashboard → your service → **Environment** | Read at process start → **restart/redeploy** after changing |
| **Vercel** — dashboard (static Vite app) | Vercel dashboard → project → Settings → **Environment Variables** | **Build-time** → **redeploy** after changing |
| **Vercel** — `api/hunt.js` (gated fallback hunt) | `RENDER_HEALTH_URL` (optional) | Fallback only: hunts only when the Render engine `/health` is unreachable (default `https://s3ntinel.onrender.com/health`); `PORT` is only for local `node` runs |
| Local dev | `engine/.env` (auto-loaded, gitignored) · optional `dashboard/.env.local` | Restart the dev processes |

### Render — engine service (root directory: `engine/`)

The Render service's root directory is `engine/` (that's where the `Dockerfile` and `render_entry.py` live; it runs both the web/API server and the meme worker). **Branch vs root directory:** deploy *from* branch **`main`** with Root Directory **`engine/`** (Settings → Source: Branch = `main`, Root Directory = `engine`; Runtime = Docker picks up `engine/Dockerfile`). `engine/` is the in-repo folder that holds the app — it is not a branch. Equivalently, apply the repo-root **`render.yaml`** blueprint (New > Blueprint): it pins `branch: main` + Docker context `./engine`. Apply it only once and delete any pre-existing duplicate service first — two services running `render_entry.py` means two meme hunters.

The entrypoint (`engine/render_entry.py`) serves the engine REST API (`/api/*`, incl. `/api/status`) **and** health (`/health`) on `$PORT`, with the meme worker in a thread. The dashboard reaches it only if Vercel has `VITE_API_URL=https://<your-render-service>.onrender.com` (**Production**, build-time → redeploy after setting); unset/wrong ⇒ the dashboard polls Vercel's own `/api/*` rewrite, gets 404, and shows **ENGINE OFFLINE** (snipe/approve disabled) even though token data still loads from DexScreener directly.

**Required / secrets**

| Var | Required | Default | Purpose |
|---|---|---|---|
| `DATABASE_URL` (alias `NEON_DATABASE_URL`) | for persistence | — | Neon PostgreSQL (telemetry, journal, token registry). Without it the engine runs stateless with local-JSON fallback. 🔒 secret |
| `TELEGRAM_BOT_TOKEN` | for Telegram | — | Bot token: meme alerts, ⭐/⏭ buttons, interactive bot. 🔒 secret |
| `TELEGRAM_CHAT_ID` | for Telegram | — | Your chat: receives alerts; only this chat may press star/skip buttons. |
| `LLM_API_KEY` | for a real LLM brain | `""` → mock | 🔒 secret. See LLM table below. |

**LLM brain — model-agnostic** (daemon copilot + meme re-alert gate; any OpenAI-compatible endpoint)

| Var | Required | Default | Meaning |
|---|---|---|---|
| `LLM_PROVIDER` | no | `deepseek` | `mock` forces the deterministic mock; `deepseek`/`openai` use presets; **any other name** = custom endpoint (pure env below). |
| `LLM_BASE_URL` | custom providers only | provider preset | Chat-completions base URL. Presets: `deepseek` → `https://api.deepseek.com/v1`, `openai` → `https://api.openai.com/v1`. Env always wins over presets. |
| `LLM_MODEL` | custom providers only | provider preset | Presets: `deepseek` → `deepseek-chat`, `openai` → `gpt-4o-mini`. |

**Behavior**

| Var | Default | Purpose |
|---|---|---|
| `EXECUTION_MODE` | `paper` | Mode ceiling. Keep `paper` (a live adapter does not exist yet — Phase 3). |
| `MEME_POLL_INTERVAL` | `25` (clamped 5–3600) | Meme hunter poll interval, seconds. |
| `MEME_TRACK_SYNC_SECONDS` | `600` (clamped 60–3600) | Batched Neon sync cadence for the token registry (local file is primary/immediate; new discovery deliveries and ⭐/⏭ decisions sync instantly). Spaced past Neon's idle autosuspend to protect free-tier compute. |
| `MEME_DISCOVERY_ALERT_COOLDOWN_SECONDS` | `300` (clamped 0–86400) | Minimum gap between brand-new "GEM DISCOVERED" Telegram cards. Extra gems are held pending, not carded. Set `0` to disable the gap. |
| `MEME_DISCOVERY_ALERTS_PER_HOUR` | `6` (clamped 1–10000) | Rolling hourly cap on brand-new discovery cards. Set very high (e.g. `10000`) with cooldown `0` to restore carding every gem. |
| `MIN_ALERT_SEVERITY` | `info` | `act` \| `watch` \| `info` Telegram severity floor. |
| `TELEGRAM_HEARTBEAT_INTERVAL_HOURS` | `24` | Heartbeat cadence. |
| `PORT` | injected by Render (`10000` fallback) | API/health server port — **don't set manually**. |

**Strategy tuning (all optional)** — `SYMBOL`=`BTCUSDT` · `WATCHLIST`=`BTCUSDT,ETHUSDT,SOLUSDT` · `TIMEFRAME`=`1h` · `MARKET_TYPE`=`futures` · `SPOT_ONLY`=`false` · `LEVERAGE`=`1.0` · `INITIAL_EQUITY`=`100.0` · `RISK_PER_TRADE_PCT`=`1.0` · `MAX_DAILY_LOSS_PCT`=`3.0` · `MAX_OPEN_POSITIONS`=`3` · `MAX_SYSTEM_EXPOSURE_PCT`=`20.0` · `MIN_NOTIONAL_USD`=`5.0` · `PORTFOLIO_MODE`=`multi` · `FEE_PCT`=`0.10` · `SLIPPAGE_PCT`=`0.05` · `STOP_ATR_MULT`=`2.0` · `BREAKEVEN_R_MULT`=`1.5` · `TRAILING_ATR_MULT`=`2.5`

### Vercel — dashboard

| Var | Required | Purpose |
|---|---|---|
| `VITE_API_URL` | **Yes, in production** | Base URL of the Render engine, e.g. `https://<your-service>.onrender.com`. Without it the app calls same-origin `/api/*` — fine locally (Vite dev proxy → `localhost:8000`), but in production that hits the Vercel hunt function, **not** the engine (dashboard shows OFFLINE). Public + build-time: set it in Vercel → Settings → Environment Variables (Production), then redeploy. Never put secrets in `VITE_*`. |

(The root `vercel.json` wires the `dashboard` + `api` services and the `/api` rewrite to the hunt function — no env vars involved.)

### Local development

- **Engine:** create `engine/.env` with your values (auto-loaded via python-dotenv; gitignored). Everything except the secrets above has a sane default, so a minimal local `.env` only needs the keys you actually use.
- **Dashboard:** leave `VITE_API_URL` unset (Vite proxies `/api` → `http://localhost:8000`), or set it in `dashboard/.env.local` to point at a non-local engine — see `dashboard/.env.example`.

---

## 🛡️ Key Pillars & Rules
1. **Asymmetric 30–40% Win Rate:** Targets small mechanical cuts (-1R) and dynamic 2.5x ATR trailing stop captures (+3R to +8R).
2. **Zero-Honeypot Security:** The central engine and frontend **never store user exchange API keys or private keys**. Signals are evaluated locally at the user's edge.
3. **Spot-Safe:** Zero unbacked shorting or margin risks. In choppy or bearish regimes, capital is preserved in 100% USDT.
4. **Fails Closed:** Brain timeouts, network glitches, or malformed responses strictly default to `VETO`.
