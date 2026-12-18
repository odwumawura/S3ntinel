# S3ntinel: World-Class Agentic Trading Terminal
## Complete Product Vision, System Architecture & Tool-Calling Specification

---

## 1. Product Vision & Personas

S3ntinel is built with a dual-personality architecture modeled after modern enterprise software and platforms like Binance: **an accessible, intuitive outer shell for beginners, backed by an institutional-grade quantitative cockpit for professionals.**

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│                            S3NTINEL TERMINAL                                 │
│                                                                              │
│    ┌───────────────────────────┐             ┌───────────────────────────┐   │
│    │        LITE MODE          │             │        EXPERT MODE        │   │
│    │  (Consumers & Beginners)  │   SWITCH    │  (Quants & Power Traders) │   │
│    │  • Traffic-Light Weather  │  ◄───────►  │  • 18-Source Telemetry    │   │
│    │  • 1-Click Strategy Dials │             │  • Contradiction Matrix   │   │
│    │  • Plain-English Telegram │             │  • Strategy Code Sandbox  │   │
│    │  • 1-Click Panic Button   │             │  • Audit Blotter & Latency│   │
│    └───────────────────────────┘             └───────────────────────────┘   │
└──────────────────────────────────────┬───────────────────────────────────────┘
                                       │
                                       ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                    AGENTIC ORCHESTRATION LAYER (The IDE)                     │
│    Autonomous Sub-Agents collaborating via Tools, Memory & Human-in-the-Loop  │
└──────────────────────────────────────┬───────────────────────────────────────┘
                                       │
                                       ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                     ZERO-HONEYPOT EXECUTION GATEWAY                          │
│          Non-Custodial Client Runners • Hardware Enclaves • API Vault        │
└──────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Lite vs. Expert Modes

### A. Lite Mode ("Set & Sleep")
Designed for busy individuals, casual investors, and beginners who want professional risk management without chart anxiety.

* **Market Weather Card:** A single visual gauge showing the overall regime:
  * 🟢 **Green (Trend Active):** Favorable conditions; breakout engine deployed.
  * 🟡 **Yellow (Chop / Contested):** Tight consolidation; stops tightened, selective entries.
  * 🔴 **Red (High Risk / Divergence):** Contradiction active or macro headwind; 100% parked in USDT.
* **Risk Dial (3 Presets):**
  * *Conservative (Capital Shield):* 0.5% risk/trade, 2% daily loss limit, only high-conviction trends.
  * *Balanced (Standard Sentinel):* 1.0% risk/trade, 3% daily loss limit, trailing stop ratchet at +1.5R.
  * *Aggressive (Momentum Hunter):* 1.5% risk/trade, wider ATR bands, trades fast market surges.
* **Plain-English Telegram / Mobile Push:**
  > *"Good morning! While you were asleep, BTC surged +3.2%. S3ntinel locked in your profit by moving your trailing stop up to $66,400. Max risk on this position is now $0.00. Relax and have a great day."*
* **One-Click Panic Button:** Instantly cancels all open orders and converts open bot holdings to USDT on the exchange.

---

### B. Expert Mode ("The Institutional Cockpit")
Designed for algorithmic traders, crypto funds, and technical analysts who demand full transparency.

* **18-Source Telemetry Matrix:** Real-time data cards for on-chain hashrate, active addresses, transfer volume, miner revenues, OKX funding rates, Alternative.me Fear & Greed, and Polymarket odds.
* **Live Contradiction Inspector:** Scatter plots and correlation divergence charts (e.g., UST10Y yield spiking vs. BTC breakout; spot price rising while network usage drops).
* **Strategy Sandbox & Code Editor:**
  * Interactive backtester with walk-forward cross-validation.
  * Custom ATR multiplier, breakout lookback, and fee customization.
* **Execution Blotter & Cryptographic Audit Trail:**
  * Every single tick, slippage calculation, order routing latency, and DeepSeek rationale logged in tamper-evident JSONL format.

---

## 3. Agentic Orchestration: The Autonomous IDE Model

Just like modern agentic development environments (e.g., Cline, Claude Code, Antigravity IDE) coordinate multiple tools to build software, **S3ntinel coordinates specialized sub-agents to trade and monitor markets.**

```text
                        ┌────────────────────────┐
                        │   SUPERVISOR AGENT     │
                        │ (The Orchestrator/PM)  │
                        └───────────┬────────────┘
                                    │
         ┌──────────────────────────┼──────────────────────────┐
         │                          │                          │
         ▼                          ▼                          ▼
┌──────────────────┐       ┌──────────────────┐       ┌──────────────────┐
│  RADAR RESEARCH  │       │  QUANT STRATEGY  │       │  RISK OFFICER    │
│    (Eyes & Ears) │       │    (The Muscles) │       │     (The Law)    │
│ • Web Browser    │       │ • Breakout Logic │       │ • 1% Risk Sizing │
│ • 18 Data Feeds  │       │ • Baseline Check │       │ • Circuit Break  │
│ • News Scraper   │       │ • Trailing Stops │       │ • Trailing Ratchet│
└──────────────────┘       └──────────────────┘       └──────────────────┘
```

### The Sub-Agent Roles:
1. **Radar Researcher (The Eyes):** Continuously browses the web, queries APIs, and scrapes verified announcements.
2. **Quant Strategist (The Muscles):** Calculates indicators, detects breakouts, and submits candidate order requests.
3. **DeepSeek Analyst (The Brain):** Challenges the strategist: *"The breakout looks clean on the chart, but US 10-year yields are breaking out to 5.2% and funding is crowded. VETO."*
4. **Risk Officer (The Law):** Has veto power over all agents. Enforces strict position math, daily drawdown limits, and trailing stop ratchets.
5. **Executioner (The Hands):** Formulates order payloads, calculates slippage, and communicates with the exchange.

---

## 4. Agent Tool Calling & Browser Capabilities

The S3ntinel agents are equipped with explicit function calling tools:

### Tool Catalog
```json
[
  {
    "name": "browse_catalyst_source",
    "description": "Scrapes and parses official regulatory, protocol, or exchange news releases.",
    "parameters": {
      "type": "object",
      "properties": {
        "url": {"type": "string"},
        "asset": {"type": "string"}
      },
      "required": ["url", "asset"]
    }
  },
  {
    "name": "query_funding_rates",
    "description": "Retrieves perpetual swap funding rates across OKX, Binance, and Bybit.",
    "parameters": {
      "type": "object",
      "properties": {
        "symbol": {"type": "string"}
      },
      "required": ["symbol"]
    }
  },
  {
    "name": "verify_onchain_divergence",
    "description": "Checks 30-day changes in hashrate, active addresses, and mempool depth.",
    "parameters": {
      "type": "object",
      "properties": {
        "metric": {"type": "string", "enum": ["hashrate", "active_addresses", "tx_volume"]}
      },
      "required": ["metric"]
    }
  },
  {
    "name": "simulate_order_fill",
    "description": "Calculates expected slippage, round-trip fees, and notional constraints.",
    "parameters": {
      "type": "object",
      "properties": {
        "symbol": {"type": "string"},
        "side": {"type": "string", "enum": ["buy", "sell"]},
        "qty_usd": {"type": "number"}
      },
      "required": ["symbol", "side", "qty_usd"]
    }
  },
  {
    "name": "dispatch_telegram_alert",
    "description": "Dispatches high-priority threshold crossing alerts to the trader.",
    "parameters": {
      "type": "object",
      "properties": {
        "severity": {"type": "string", "enum": ["act", "watch", "info"]},
        "title": {"type": "string"},
        "message": {"type": "string"}
      },
      "required": ["severity", "title", "message"]
    }
  }
]
```

---

## 5. Hosting & Deployment Topology

To maintain **zero-trust security**, maximum speed, and minimal operating costs:

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                           VERCEL EDGE DEPLOYMENT                            │
│  • Next.js 15+ App Router Frontend (Lite Mode & Expert Cockpit)             │
│  • Global Edge CDN & SSL                                                    │
│  • Read-Only Serverless API Routes (Telemetry, Public Dashboards)           │
│  • Webhooks Receiver for Alerts & User Preferences                          │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │ Real-time WebSockets / SSE
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                     PERSISTENT ORCHESTRATION BACKEND                        │
│  • Fly.io / AWS ECS / Self-Hosted Linux Node (FastAPI + Async Worker)       │
│  • Continuously ingests 18 sources with TTL Cache                           │
│  • Runs DeepSeek Analyst LLM loops & Contradiction Engine                   │
│  • Broadcasts Signed Trade Intent Payloads (No private keys on this server) │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │ Cryptographically Signed Payloads
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         TRADER EXECUTION RUNNER                             │
│  Option A (Ultra-Secure): Local Docker / Desktop Client on user's PC        │
│  Option B (Cloud-Managed): Isolated micro-container with AWS KMS Vault      │
│  • Holds Exchange API Key (Trade-only, No withdrawals, IP whitelisted)      │
│  • Verifies payload signature, validates personal risk limits, routes order │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Why this split works:
1. **Frontend on Vercel:** Lightning-fast, modern, accessible from any phone or browser anywhere in the world. Zero server maintenance.
2. **Backend on a Persistent Container (Fly.io / AWS):** Maintains long-lived WebSockets, calculates rolling 20-bar indicators, and polls news feeds.
3. **Execution at the Edge:** User exchange keys **never touch Vercel or the central backend**. The central platform cannot be hacked for user funds because it holds no keys.

---

## 6. Personalization Engine (Customizable for Every Trader)

Every trader has different risk tolerances, exchange accounts, and preferred coins. S3ntinel allows modular customization:

* **Asset Whitelist:** Toggle between BTC-only, Top 5 Blue Chips, or custom liquid spot pairs.
* **Capital Envelope:** Set custom equity allocations (e.g., $100 test bankroll vs. $10,000 portfolio).
* **Trailing Stop Sensitivity:** Choose between tight (1.8× ATR) for scalping or wide (3.0× ATR) for multi-week trend riding.
* **Contradiction Thresholds:** Adjust macro sensitivity (e.g., ignore US yields or weight funding rates higher).
* **Notification Filters:** Choose what rings your phone: `act` only (emergencies and cycle breaks), `watch` (breakouts), or all `info` updates.

---

## 7. Next Engineering Steps

1. **Deploy Frontend:** Initialize a Next.js / Tailwind dashboard on **Vercel** with the **Lite Mode** traffic-light card and the **Expert Mode** telemetry table.
2. **Expose WebSocket / REST Bridge:** Connect the Python `s3ntinel` core to stream live radar updates and journal events to the Vercel frontend.
3. **Add Headless Scraping & Web Search Tools:** Equip the DeepSeek brain with real-time news retrieval tools.
4. **Package the Client Runner:** Create a 1-click Docker Compose file for users to run on Windows/Mac/Linux with zero configuration.
