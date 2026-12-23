# S3NTINEL: INSTITUTIONAL PRODUCT CHARTER & SPECIFICATION
> **MANDATE FOR ALL FUTURE AGENTS & DEVELOPERS:**  
> Read this document before making any changes. **DO NOT invent features, alter core paradigms, or change user-facing architecture without explicit user approval.**

---

## 1. THE 2-DIMENSIONAL AGENTIC ARCHITECTURE
S3ntinel is built on a clean separation between **Autonomy Level** and **Target Market**. Do NOT mix markets into autonomy modes.

### Layer 1: Autonomy Levels (Who pulls the trigger?)
1. **🤖 AUTO-PILOT (Autonomous Agent):**
   * Hands-free personal quant fund manager.
   * Scans 24/7, verifies pre-flight safety audits, auto-enters approved trades, and automatically ratchets trailing stops.
2. **🧭 CO-PILOT (Agentic Partner):**
   * The bot performs all calculations, scans, and audits.
   * Delivers interactive 1-tap Opportunity Cards to Telegram: `[ ⚡ Approve ]` or `[ ✕ Dismiss ]`.
   * Requires trader co-signing before execution.
3. **📊 PRO DESK (Manual Control):**
   * Displays the 18-feed market radar, orderbook metrics, cabal holder clusters, and developer wallet reputation.
   * Trader triggers manual entries with custom parameters.

### Layer 2: Target Markets (What is the agent trading?)
1. **🏛️ Spot Majors:** Bitcoin, Ethereum, Solana breakouts (Never shorts; parks 100% in USDT during bear regimes).
2. **⚡ Perpetual Futures:** 1x Collateralized Long/Short with Delta-Neutral Funding Carry.
3. **🚀 DEX Meme Coins:** High-velocity Pump.fun & Raydium launches governed by the **2x Moonbag Exit Law** (auto-sells 50% at +100% to recover initial capital, trails remainder with 20% stop).

---

## 2. USER PREFERENCES & STRICT UX LAWS
1. **Meme Trade Capital is User-Editable:**  
   * The user must be able to freely enter any allocation amount (e.g. $5, $10, $25, $100).  
   * It must NEVER be hardcoded or restricted to fixed button presets.
2. **Tab Memory & State Persistence:**  
   * The active tab and user preferences must persist in `localStorage` across page reloads. A page refresh must NEVER reset the user to a different mode.
3. **Model Anonymization:**  
   * Never reveal or display external LLM model names (e.g. DeepSeek, OpenAI) in customer-facing UI, Telegram alerts, or diagnostic summaries.  
   * Always brand as: **Autonomous AI Reasoning Engine** or **AI Safety Gate**.
4. **Notification Discipline:**  
   * Routine 30-minute cloud runner ticks must run **100% SILENTLY**.  
   * Telegram alerts are strictly reserved for:
     a) Real actionable trade signals (Co-Pilot cards),
     b) Risk events (circuit breaker or stop ratchets),
     c) The single 08:00 UTC Daily Executive Briefing.

---

## 3. NEON POSTGRESQL DATABASE LAWS
* **The Non-Custodial Boundary:** Private keys, seed phrases, and exchange API secrets **NEVER touch the database**.
* **The 4 Core Relational Tables:**
  1. `cron_telemetry`: Logs 30-minute cloud runner execution latency, status, and health.
  2. `radar_snapshots`: Logs all 18 market indicators on every cycle.
  3. `trade_journal`: Cryptographic ledger of entries, exits, and realized $R$-multiples.
  4. `token_audits`: Registry of every scanned token address, risk score, and honeypot verdict.
* **Resilience:** The system must gracefully fall back to local JSONL files if `DATABASE_URL` is temporarily unconfigured.

---

## 4. EXECUTION REALITY (LIVE VS. PAPER)
* S3ntinel operates with an explicit **Execution Mode Switch**:
  * `[ 🟢 LIVE TRADING ]`: Real transactions executed via Jupiter v6 DEX aggregator or exchange API.
  * `[ 🟡 PAPER TRADING ]`: Quarantined mathematical simulation without risking real funds.
* Always be 100% transparent about whether execution is live on-chain or paper simulation.
