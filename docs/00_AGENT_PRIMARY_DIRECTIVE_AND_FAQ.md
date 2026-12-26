# S3NTINEL: AGENT PRIMARY DIRECTIVE & MASTER ARCHITECTURAL FAQ
> **MANDATORY READING FOR ALL AGENTS & DEVELOPERS BEFORE WRITING CODE OR ASKING QUESTIONS.**  
> If you are an AI agent working on S3ntinel, **DO NOT ask the user foundational questions about product identity, loops, or state.** The answers are codified below.

---

## 1. PRODUCT IDENTITY: WHAT IS S3NTINEL?
**Question: Is S3ntinel a personal research copilot, an alerting desk, or eventually a live autonomous trader?**

**Answer: S3ntinel is an AGENTIC TRADING DESK designed to scale from an alerting desk into a fully autonomous live trader.**

S3ntinel is **never** just a passive "research notebook" or backtesting playground. It is an execution engine built on a **2-Layer Matrix**:

1. **Layer 1: Autonomy Levels (User Control)**:
   * **`🤖 Auto-Pilot`**: Fully autonomous agent. Scans 24/7, audits setups, auto-enters trades, and ratchets trailing stops without human intervention.
   * **`🧭 Co-Pilot`**: Semi-autonomous partner. Calculates math, runs pre-flight audits, and delivers 1-tap Opportunity Cards to Telegram: `[ ⚡ Approve ]` or `[ ✕ Dismiss ]`.
   * **`📊 Pro Desk`**: Manual execution desk displaying deep 18-feed market radar, orderbook depth, holder clusters, and manual triggers.
2. **Current Reality (Phase 1)**:
   * It is an **Active Intelligent Alerting Desk & Non-Custodial Paper Trader**.
   * It tracks live prices, scans on-chain tokens, tests the 2x Moonbag law in simulation, and alerts the user in real time.
3. **Target Destination (Phase 2 & 3)**:
   * A **Live Autonomous Trader**. Real on-chain Solana swaps via Jupiter v6 and CEX execution via CCXT, guarded by a master `[ LIVE EXECUTION ]` vs `[ PAPER PRACTICE ]` switch.

---

## 2. WHICH LOOP MATTERS MOST: MAJORS, MEMES, OR BOTH?
**Question: Which loop matters most: market Copilot signals, meme hunting, or both?**

**Answer: BOTH LOOPS MATTER, but they run on different infrastructure at different speeds.**

| Loop | Target Market | Speed / Cadence | Infrastructure Host | Primary Goal |
| :--- | :--- | :--- | :--- | :--- |
| **Loop A: Macro / Swing Majors** | Bitcoin, Ethereum, Solana | **Every 30 minutes** | GitHub Actions / Local Daemon | Asymmetric swing breakouts (1h/4h), 1% fixed risk ($R$), 2.5x ATR trailing stop ratchet, 100% USDT capital preservation during bear regimes. |
| **Loop B: Fast Meme Hunter** | Solana DEX (Pump.fun, Raydium) | **Every 25 seconds (Continuous)** | Render.com Web Service (`render_entry.py`) | Micro-cap surveillance. Audits mint authority, freeze honeypots, and liquidity depth. Enforces the **2x Moonbag Exit Law** (sell 50% at +100% to extract original deposit, trail remainder with 20% stop). |

Neither loop is optional. S3ntinel was specifically requested to handle **both macro portfolio wealth preservation (Majors)** and **high-velocity asymmetric growth (Memes)**.

---

## 3. WHAT IS THE SINGLE SOURCE OF TRUTH FOR STATE?
**Question: What is the single source of truth for state — Neon, local files, or Git?**

**Answer: NEON POSTGRESQL is the operational cloud source of truth. Local files are the in-memory runtime cache. GIT IS CODE-ONLY.**

```text
┌────────────────────────────────────────────────────────────────────────┐
│                        STATE & STORAGE HIERARCHY                       │
├────────────────────┬───────────────────────────────────────────────────┤
│ 1. NEON POSTGRESQL │ THE CLOUD SOURCE OF TRUTH                         │
│    (Operational)   │ • `cron_telemetry`: Cloud runner latency & uptime │
│                    │ • `radar_snapshots`: 18-feed market indicators    │
│                    │ • `trade_journal`: Trade receipts & R-multiples   │
│                    │ • `token_audits`: On-chain honeypot scores        │
├────────────────────┼───────────────────────────────────────────────────┤
│ 2. LOCAL JSON/JSONL│ THE RUNTIME CACHE (CONTAINER / LOCAL ENGINE)      │
│    (Runtime Cache) │ • `engine/s3ntinel/state/engine_state.json`       │
│                    │ • `engine/outputs/journal.jsonl`                  │
├────────────────────┼───────────────────────────────────────────────────┤
│ 3. GIT (GitHub)    │ CODE VERSIONING ONLY — NOT A DATABASE             │
│    (Do Not Abuse)  │ • Committing state back to Git was an early       │
│                    │   prototype workaround. All future state must go  │
│                    │   into Neon DB to prevent Git merge conflicts.    │
└────────────────────┴───────────────────────────────────────────────────┘
```

**Non-Custodial Law:** Private keys, seed phrases, and exchange API credentials **NEVER touch Neon or Git**.

---

## 4. ESSENTIAL DEPLOYMENT PIECES VS. ACCIDENTAL COMPLEXITY
**Question: Which deployment pieces are essential, and which are accidental complexity?**

### The Essential Production Fleet (DO NOT BREAK):
1. **Render Web Service (`engine/render_entry.py`):** Runs the 24/7 continuous 25-second meme surveillance worker. Listens on `PORT=10000` for health checks.
2. **Vercel Web Terminal (`dashboard/`):** React 19 + Vite dashboard providing user control, 2D Matrix, Proximity Radar, and the Moonbag Simulator.
3. **Neon PostgreSQL (`neondb`):** Relational serverless database for telemetry, radar, and audit receipts.
4. **Telegram Command Desk:** Interactive Telegram bot delivering 1-tap Opportunity Cards and the single 08:00 UTC daily briefing.
5. **cron-job.org:** Pings Render every 10 minutes to prevent the free tier from sleeping, and triggers GitHub Actions.

### Accidental Complexity (DEPRECATE & CLEAN UP):
1. **Git State Pushes:** GitHub Actions using `git push origin main` to commit `status.json` and `journal.jsonl` back to Git. This causes git divergence and rebase conflicts on every push. State belongs in Neon DB.
2. **Duplicate `hunt.js`:** Having `api/hunt.js` and `dashboard/api/hunt.js` due to Vercel Services routing quirks.
3. **Scattered Historical Docs:** 30 overlapping markdown files in `docs/` reflecting past iterations (Next.js, local CLI, Raspberry Pi) that confuse new developers.

---

## 5. WHAT DOES "WORKING" MEAN? (THE DEFINITION OF DONE)
**Question: What does “working” mean: dashboard online, signals trustworthy, alerts tolerable, or profitable paper performance?**

**Answer: IT MEANS ALL FOUR, ORGANIZED IN A 4-TIER HIERARCHY:**

```text
┌────────────────────────────────────────────────────────────────────────┐
│                     THE 4 TIERS OF "WORKING"                           │
├────────────────────┬───────────────────────────────────────────────────┤
│ TIER 1: UPTIME     │ • Dashboard online at s3ntinel.vercel.app         │
│ (Infrastructure)   │ • Render worker running 24/7 every 25 seconds     │
│                    │ • Neon DB actively recording rows                 │
├────────────────────┼───────────────────────────────────────────────────┤
│ TIER 2: INTEGRITY  │ • ZERO fake demo signals (no hardcoded seeds)     │
│ (Data Trust)       │ • ZERO random-walk synthetic data in live paths   │
│                    │ • All prices live from Bitget/CoinGecko/DexScreener│
├────────────────────┼───────────────────────────────────────────────────┤
│ TIER 3: DISCIPLINE │ • ZERO 30-minute Telegram spam                    │
│ (Alert UX)         │ • Alerts buzz ONLY for verified setups (>80% Safe)│
│                    │ • Single 08:00 UTC Daily Executive Briefing       │
├────────────────────┼───────────────────────────────────────────────────┤
│ TIER 4: CAPITAL    │ • 1% maximum risk per trade ($R = $1 on $100)     │
│ (Quant Execution)  │ • Hard 20% total system exposure cap              │
│                    │ • Automated 2x Moonbag capital extraction         │
└────────────────────┴───────────────────────────────────────────────────┘
```

---

## 6. AUTHORITATIVE DOCUMENTATION INDEX
When looking for project knowledge, read files in this exact order:
1. **`AGENT_BRIEF.md`** (This file): Product identity, architecture, and core FAQs.
2. **`PROJECT_CHARTER.md`**: Core rules for user control, editable capital, and model anonymization.
3. **`INFRASTRUCTURE_AND_OPERATIONS_TRACKER.md`**: Exact mapping of URLs, hosts, cron schedules, and environment variables.
4. **`docs/LOCAL_AGENT_HANDOFF_AND_ARCHITECTURE.md`**: Technical code patterns, directory layouts, and risk engine math.
5. **`docs/EXECUTION_MODE_ARCHITECTURE.md`**: Architectural design for paper vs. live mode separation.
6. *All other files in `docs/` are historical logs or component-specific guides (e.g. Raspberry Pi setup).*
