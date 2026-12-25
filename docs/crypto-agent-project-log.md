# Crypto Trading & Information Expert Agent
## Discovery, Research and Decision Log

**Prepared:** 28 September 2026  
**Status:** Discovery and research only — no agent, codebase, exchange connection, account, or deployment has been created yet.

---

## 1. Project goal

Build a crypto trading and information expert agent that can answer current crypto questions, analyze market information, and potentially support or execute trades.

The original request was to find out how this should be done first, then research which resources are free and which are paid. This log records the conversation's progress, findings, recommendations, and what remains undecided.

## 2. Evolution of the conversation

### Stage 1 — Initial request

The user asked for available free resources and costs for building a crypto trading and information expert agent, with a specific instruction to establish the approach before researching resources.

### Stage 2 — Scope and implementation approach established

The research treated the proposed product as an agent that may have two capabilities:

1. **Information and analysis:** answer crypto questions using current market data, news, and reference material.
2. **Trading:** potentially propose or execute trades through an exchange API.

A key design principle was identified: keep the language model separate from deterministic trading and risk controls. The model can explain, summarize, and help users explore data; deterministic software should calculate amounts, enforce limits, and control order execution.

### Stage 3 — Research completed

The reviewed resource categories included:

- Exchange APIs and test environments
- Market-data APIs
- Open-source trading and backtesting software
- AI models and API billing
- Hosting and operational costs
- Ghanaian virtual-asset regulation

### Stage 4 — Current project position

The conversation has produced an initial design, a free-versus-paid resource map, a recommended low-cost starting path, and a Ghana-specific regulatory caution. No build or implementation work has started.

---

## 3. Proposed system design

The proposed architecture has six logical parts:

1. **Chat or dashboard** — questions, market summaries, portfolio views, and trade review.
2. **Information layer** — retrieves current data and relevant documents; answers should show source and timestamp.
3. **Analysis layer** — calculates indicators, portfolio exposure, and strategy signals in code rather than relying on a language model to perform precision calculations from memory.
4. **Risk gate** — applies hard constraints such as allowed assets, maximum order size, balance checks, daily loss limits, and pause conditions.
5. **Execution layer** — connects to an exchange, initially in simulation or test mode.
6. **Audit and monitoring** — logs inputs, data, decisions, orders, errors, and alerts; includes a kill switch.

### Recommended maturity path

**Read-only research → backtesting → paper trading → manually approved live trades → optional automated live trading.**

The recommendation is to begin with research and simulated trading, not autonomous live order placement.

### Security principles discussed

- Start with read-only or test credentials wherever possible.
- If live trading is later enabled, use the narrowest exchange-key permissions needed.
- Do not enable withdrawal permissions for trading keys.
- Keep API secrets out of prompts, chat history, source control, and logs.
- Use separate risk checks and a kill switch before any live order.

---

## 4. Resource research: free and paid

### Free or free-to-start resources identified

| Area | Resource | Research finding | Caveat |
|---|---|---|---|
| Exchange integration | [CCXT](https://github.com/ccxt/ccxt) | Open-source, MIT-licensed library for connecting to many exchange APIs. | Exchange trading fees, spreads, API limits, and terms still apply. |
| Backtesting and bot framework | [Freqtrade](https://www.freqtrade.io/en/stable/bot-usage/) | Open-source crypto trading software with backtesting and dry-run modes. | Backtest performance does not guarantee live results; fees, slippage, data quality, and overfitting matter. |
| Simulated exchange orders | [Binance Spot Test Network](https://developers.binance.com/docs/binance-spot-api-docs/testnet/general-info) | Test API order workflows using virtual balances. | Test funds are not real and cannot be transferred; sandbox conditions may not match live markets. |
| Aggregated market data | [CoinGecko API pricing](https://www.coingecko.com/en/api/pricing) | The research found a free Demo tier listing 100 calls/minute and 10,000 monthly calls. | Limited quota and access; check current plan and usage terms before relying on it. |
| Alternative market data | [CoinMarketCap API](https://coinmarketcap.com/api/) | The official API page lists a free Basic plan with 15,000 monthly credits and a 50 requests/minute limit. | Credits, endpoints, and permitted usage are subject to current terms. Verify before public or commercial use. |
| AI experimentation | Open-weight models and local runners such as Ollama | Can support local experiments without a per-request hosted model bill. | Hardware, electricity, setup, and maintenance still cost something; model capability varies. |
| News/reference inputs | Exchange status pages, project announcements, and RSS feeds | Potential low-cost sources for direct monitoring. | Coverage, freshness, reuse rights, and redistribution permissions vary by publisher. |
| Software stack | Python, web frameworks, local databases, and open-source libraries | Suitable for a prototype without software licence fees. | Engineering, security, backup, and maintenance remain the builder's responsibility. |

### Costs that may require payment

- **Hosted AI inference:** typically usage-based, billed according to model and input/output tokens. See [OpenAI API pricing](https://openai.com/api/pricing/) and [Anthropic pricing](https://www.anthropic.com/pricing/). A chat-product subscription should not be assumed to include API usage for an independently built agent.
- **Expanded data:** higher quotas, longer or finer-grained history, streaming, support, or commercial terms may require a paid data plan. See [CoinGecko pricing](https://www.coingecko.com/en/api/pricing).
- **News aggregation:** some providers charge for API access, volume, or commercial use. Confirm the current official plan and licence before implementation; free webpages are not automatically licensed for reuse.
- **Hosting:** local development can avoid a hosting bill, but a local machine must remain available for continuous operation. Trials/free tiers may be useful for prototypes; reliable always-on hosting can become a recurring cost.
- **Trading:** API access may be free while trades are not. Live trading can incur exchange fees, spread, and deposit/withdrawal costs.
- **Operations:** domain, alerting, backups, storage, monitoring, and professional security or legal advice may add cost as the project matures.

**Budget conclusion so far:** a local, read-only prototype using open-source software and free data tiers may be possible without a recurring software bill. A production-grade or continuously available system should not be assumed to be free. No exact monthly budget has been selected because expected traffic, hosting choice, model, data freshness, and trading frequency are not yet known.

---

## 5. Ghana-specific regulatory note

The research identified Ghana's Virtual Asset Service Providers Act, 2025 (Act 1154) as relevant to a product that offers virtual-asset services. The Bank of Ghana says the Act establishes the framework for registration, licensing, and supervision of VASPs. Its FAQ distinguishes personal trading from providing services to the public, indicating that the law targets service providers rather than individuals trading on their own behalf.

Relevant sources:

- [Bank of Ghana — Virtual Assets](https://www.bog.gov.gh/virtual-assets/)
- [Bank of Ghana — VASP Act FAQ (PDF)](https://www.bog.gov.gh/wp-content/uploads/2026/03/VASP-Act-FAQs.pdf)
- [SEC Ghana — Virtual Asset Sandbox Participants](https://sec.gov.gh/press-release-official-announcement-of-virtual-asset-sandbox-participants/)

**Practical implication:** if the tool is offered to customers, executes trades for them, manages funds, provides investment advice, or functions as a platform, obtain Ghana-specific legal advice before launch. This is a project-planning caution, not a legal opinion.

---

## 6. Decisions and recommendations recorded

### Decisions actually made

No product, vendor, exchange, model, budget, or execution mode has been selected by the user so far.

### Working assumptions used for this research

- The product may eventually combine information and trading features.
- The initial response should cover both user-only trading and the possibility of a public-facing service.
- Ghana is relevant to the regulatory context.
- The first implementation should be a prototype, not a live autonomous trading service.

### Recommendations, not yet user-approved decisions

1. Start with read-only market research and paper trading.
2. Separate AI explanations from calculations, risk controls, and order execution.
3. Use one exchange and a narrow set of assets for the first prototype.
4. Use an open-source integration/backtesting stack and free-tier data at first.
5. Add live trading only after backtesting, simulation, security review, and risk-limit testing.
6. Obtain regulatory advice before providing the tool as a service to others in Ghana.

---

## 7. What has and has not been done

### Done

- Translated the initial goal into an information component plus an optional trading component.
- Outlined a modular architecture and a safe development sequence.
- Researched examples of free exchange tooling, test environments, market-data tiers, and open-source bot/backtesting software.
- Identified likely paid cost categories.
- Flagged the Ghana VASP framework as an important issue if the service is offered publicly.
- Recorded official-source links for key resources and regulatory information.

### Not done

- No user requirements interview or feature prioritization has taken place.
- No exchange availability or account has been checked for the user's intended use.
- No API keys have been created or connected.
- No source code, database, dashboard, trading strategy, or AI agent has been built.
- No live or paper trades have been placed.
- No hosting provider or Vercel project has been configured. Vercel is connected in the conversation, but it has not been used.
- No formal legal review, security review, or cost estimate based on a defined workload has been completed.

---

## 8. Open questions for the next discovery step

These questions will materially affect architecture, costs, and regulatory exposure:

1. **Who will use it?** Just you, a private team, or public customers?
2. **What should it do at launch?** Answer questions only, send signals, prepare orders for approval, or execute automatically?
3. **Which markets?** Spot, derivatives, or both? Which assets and exchanges are in scope?
4. **What information is needed?** Prices and charts, news, on-chain data, portfolio analysis, technical indicators, or fundamentals?
5. **How current must the data be?** Periodic updates, near-real-time alerts, or low-latency trading?
6. **What is the budget and operating model?** Local machine, cloud hosting, or Vercel-based interface with a separate always-on service?
7. **What are the risk limits?** Maximum capital, trade size, daily loss, asset restrictions, and approval requirements?
8. **What deliverable should come next?** Requirements/specification, a system architecture, a prototype, or an implementation plan with an itemized budget?

---

## 9. Suggested next milestone

Complete a short requirements interview, then produce a version-one specification with:

- target users and use cases;
- launch features and explicit exclusions;
- exchange, market, and asset scope;
- chosen information sources and data freshness;
- risk and security controls;
- deployment approach;
- monthly operating-cost assumptions; and
- acceptance tests for research quality and simulated trade behavior.

Only after that should implementation choices be finalized.

---

## 10. Source and freshness note

This document records findings and recommendations from the conversation as of **28 September 2026**. API limits, plan prices, exchange support, provider terms, and regulations can change. Re-check the linked official pages before implementation. The findings summarize public information and do not constitute financial, investment, or legal advice.
