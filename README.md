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

## 🛡️ Key Pillars & Rules
1. **Asymmetric 30–40% Win Rate:** Targets small mechanical cuts (-1R) and dynamic 2.5x ATR trailing stop captures (+3R to +8R).
2. **Zero-Honeypot Security:** The central engine and frontend **never store user exchange API keys or private keys**. Signals are evaluated locally at the user's edge.
3. **Spot-Safe:** Zero unbacked shorting or margin risks. In choppy or bearish regimes, capital is preserved in 100% USDT.
4. **Fails Closed:** Brain timeouts, network glitches, or malformed responses strictly default to `VETO`.
