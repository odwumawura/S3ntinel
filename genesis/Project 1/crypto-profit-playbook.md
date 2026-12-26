# The Crypto Profit Playbook

*Every realistic way people make money in crypto — how it works, who pays you, what it takes, and how it fails.*
*Plus: a personalized brainstorm & roadmap for a builder with <$500, coding skills, and a 6–12 month balanced timeline.*

> ⚠️ Educational document, not financial advice. Crypto is high-risk; most active traders lose money. Never invest money you cannot afford to lose, and never trust anyone (or any AI) guaranteeing returns.

---

## Part 0 — First Principles: Where Does Profit Come From?

Every profit in crypto comes from exactly one of four sources:

| # | Source | Meaning | Examples |
|---|--------|---------|----------|
| 1 | **Another trader** | Someone else took the other side and lost, or paid a premium | Spot/futures trading, memecoins, MEV |
| 2 | **Users paying fees** | People pay for a service: swaps, borrowing, blockspace | Market making, LPing, lending, mining/staking |
| 3 | **Token inflation** | A protocol prints new tokens and gives them to you | Staking rewards (partly), yield farming, airdrops, mining |
| 4 | **Borrowers paying interest** | Someone pays to use capital or take leverage | Lending, funding rates, basis trades |

**The Golden Question for any strategy:** *Who is paying me, and why?*
If you can't answer it clearly, you are probably the one paying.

**The Expectancy Formula** (the only "prediction" that matters):

```
Expectancy = (Win Rate × Avg Win) − (Loss Rate × Avg Loss)
```

A trader who wins only 40% of the time, loses $100 per loss and makes $300 per win, nets **+$600 per 10 trades**. Professionals optimize expectancy and survival — amateurs chase win rate and predictions.

**Survival rules that apply to EVERY method below:**
- Risk 0.5–2% of capital per trade/position. Never "all in."
- Leverage multiplies mistakes; a 10% move against a 10× position = −100%.
- Fees, spread, slippage, gas, and taxes quietly eat small accounts. Track them.
- Custody risk is real: exchanges collapse (FTX), protocols get hacked, stablecoins depeg.
- If returns sound guaranteed or absurd (>~50% APY with "no risk"), it's a Ponzi, inflation that will dump, or a scam.

---

## Part 1 — Investing (Buy & Hold Family)

### 1.1 Spot HODLing (BTC / ETH / blue chips)
- **How:** Buy and hold months–years. **Paid by:** future buyers at higher prices (Source 1, long-term adoption).
- **Capital:** Any | **Skill:** Low | **Time:** Minutes/month
- **Risk/Return:** Moderate (for crypto) / Moderate-High
- **How it fails:** Buying tops in euphoria, panic-selling bottoms, keeping everything on one exchange.
- **Realistic note:** Historically beat the majority of active traders with near-zero effort.

### 1.2 Dollar-Cost Averaging (DCA)
- **How:** Fixed-size buys on a schedule regardless of price. **Paid by:** the long-term trend.
- **Capital:** Low | **Skill:** Low | **Time:** Very low
- **Why it works:** Removes timing decisions — the #1 way beginners blow up.
- **How it fails:** DCA-ing into a dying asset; stopping during crashes (when it works best).

### 1.3 Early-Stage Investing (Presales, ICO/IDO, seed, small caps)
- **How:** Buy tokens before/at launch at low valuations. **Paid by:** later public buyers.
- **Capital:** Low–Med | **Skill:** High (due diligence) | **Time:** High (research)
- **Risk/Return:** Extreme / Extreme (100× possible, −100% common)
- **How it fails:** ~Most new tokens go to zero. Rug pulls, unlock dumps, fake teams.
- **Pro advantage:** VCs win here via early pricing + diversification across 50+ bets. Retail gets the worst pricing and the least information.

### 1.4 Memecoin Speculation
- **How:** Snipe/hold viral meme tokens early. **Paid by:** later FOMO buyers (pure Source 1; zero-sum, minus fees).
- **Capital:** Low | **Skill:** Speed + social reading | **Time:** Very high (it's a full-attention casino)
- **Risk/Return:** Extreme / Extreme
- **How it fails:** Insiders and sniper bots buy in the first seconds; late buyers are exit liquidity. Most launches die within hours.
- **Honest label:** Gambling with a skill element, not investing.

### 1.5 Index / Basket Exposure
- **How:** Hold a basket (manually or via index products) instead of picking single tokens.
- **Why:** Diversification reduces single-project death risk. Rebalance periodically.

---

## Part 2 — Active Trading

*Common traits: profit comes from other traders (Source 1). Highest failure rate of all categories. Fees and psychology are the main enemies.*

### 2.1 Swing Trading
- Hold days–weeks; trade trends/ranges with technical + fundamental catalysts.
- **Skill:** High | **Time:** Daily check-ins | **Fails by:** overtrading, no stop-loss discipline.

### 2.2 Day Trading
- In and out same day. **Fails by:** fees + emotional exhaustion. Needs a tested system and journaling.

### 2.3 Scalping
- Seconds–minutes, tiny targets, huge volume. In practice a bot/low-fee game now; humans compete against machines.

### 2.4 Trend Following
- Buy strength, cut losers fast, ride the few huge trends that pay for many small losses. Low win rate, high payoff ratio. Systematic and codable. ✅ *Good fit for a coder.*

### 2.5 Mean Reversion
- Buy extreme oversold, sell extreme overbought, betting on snap-back. Great in ranges, dangerous in real trends ("catching falling knives").

### 6 Breakout / Momentum Trading
- Enter when price breaks key levels on volume; ride FOMO momentum after you.

### 2.7 Shorting, Margin, Futures & Perpetuals
- Profit from price *falling*; leverage borrowed size. **How most retail accounts die:** liquidation. A "funding rate" is paid periodically between longs/shorts — see 3.4 for how pros harvest it instead of paying it.

### 2.8 Options
- Calls/puts to bet on direction *or volatility itself*. Sellers collect steady premium with rare catastrophic losses; buyers get leverage with expiry decay. Advanced; requires understanding the Greeks (delta, theta, IV).

### 2.9 Grid / DCA Bots
- Automated ladder of buys below / sells above price inside a range. Harvests choppy volatility. **Fails by:** strong trends running through the grid. Codable. ✅

### 2.10 Copy Trading & Signal Following
- Mirror another trader automatically. Risk: you copy their risk too, usually with worse entries, and the leader earns fees whether you win or not. Treat leader track records as marketing until independently verified.

---

## Part 3 — Market-Neutral & Quantitative Strategies

*Aim: profit without predicting direction. Where most durable professional edges live — and where coding is the entry ticket.* ✅✅

### 3.1 Cross-Exchange Arbitrage
- Same asset, different prices on two exchanges. Buy low, sell high. **Paid by:** market inefficiency.
- Now dominated by bots (milliseconds). Manual arbitrage is mostly dead; small/inefficient markets and withdrawal delays are the catch (price moves while funds transfer).

### 3.2 Triangular Arbitrage
- Cycle mispriced pairs on one exchange (e.g. USDT→BTC→ETH→USDT) ending with more than you started. Pure bot territory.

### 3.3 Statistical Arbitrage / Pairs Trading
- Long the underperformer, short the outperformer within correlated pairs; profit when the spread normalizes. Requires data, backtesting, and discipline.

### 3.4 Funding Rate Arbitrage (Cash-and-Carry's crypto cousin)
- Go long spot + short perpetual futures on the same asset. Price exposure ≈ zero; collect the funding payments longs pay shorts (or vice versa). **Paid by:** leveraged speculators (Source 4).
- Steady, boring, real. Risks: funding flips negative, exchange risk, liquidation management on the futures leg.

### 3.5 Basis Trade (Dated Futures)
- Buy spot, sell futures trading at a premium, lock the spread to expiry. Institutional-scale version powered the BTC ETF trade.

### 3.6 Market Making
- Quote both buy and sell orders continuously; earn spread + exchange maker rebates on every fill. **Paid by:** traders demanding instant execution (Source 2).
- Requires: capital on multiple venues, bots, inventory/risk management. You profit from *volume*, not direction.

### 3.7 Liquidation / Keeper Bots
- Execute liquidations of under-collateralized loans on lending protocols; earn the liquidation bonus. **Paid by:** reckless leveraged borrowers. Codable, competitive. ✅

### 3.8 MEV (Maximal Extractable Value)
- Bots profit from transaction ordering: legitimate arbitrage and liquidations, plus ethically grey **sandwich attacks** (frontrunning a user's trade — effectively extracting from ordinary users). Very high technical bar; know which side of the ethics/legal line you're on.

### 3.9 Flash-Loan Strategies
- Borrow millions uncollateralized *within one transaction* to execute arbitrage/liquidation, repay instantly. If it doesn't profit, the transaction reverts. Capital-efficient, extremely competitive, expert-only.

---

## Part 4 — Yield: Making Crypto Work For You

**Yield reality check:** Sustainable yields in crypto are roughly: staking ~3–7%, lending blue chips ~2–8%, LP fees highly variable. Anything far above that is paid in inflationary tokens, is subsidized temporarily, or is taking hidden risk (Anchor's 20% ended in the Terra collapse; Celsius users lost principal entirely).

### 4.1 Staking (Proof-of-Stake)
- Lock ETH/SOL/etc. to secure the network. **Paid by:** network fees + issuance (Sources 2+3).
- Risks: lockups/unbonding periods, slashing (validator penalties), and the token's price falling more than the yield earned.

### 4.2 Liquid Staking
- Stake via Lido/Rocket Pool-type protocols, receive a tradable receipt token (e.g. stETH). Same yield + DeFi flexibility; adds smart-contract and depeg risk.

### 4.3 Lending (DeFi & CeFi)
- Deposit on Aave/Compound (on-chain) or centralized platforms; borrowers pay interest (Source 4).
- DeFi risk: hacks, oracle failures. CeFi risk: the platform itself (Celsius/BlockFi/Voyager all went bankrupt).

### 4.4 Liquidity Providing (AMM LPing)
- Deposit a pair (e.g. ETH+USDC) into Uniswap-style pools; earn a share of swap fees (Source 2).
- **The catch — Impermanent Loss:** if the two assets' prices diverge, you can end up worse off than just holding. Profitable only when Fees earned > Impermanent loss. Stablecoin pairs minimize IL but earn less. Concentrated liquidity (Uniswap v3+) boosts fees but demands active management. LPing is advanced, not "passive income."

### 4.5 Yield Farming
- Chase promotional APYs across DeFi, rewards paid in the farm's own token. The 1,000% APY lasts days. Pros farm-and-dump rewards immediately; beginners marry the reward token on its way to zero.

### 4.6 Restaking
- Re-pledge staked ETH to secure additional networks for extra yield (EigenLayer-style). Extra yield = stacked slashing risk. Cutting-edge = cutting-edge failure modes.

### 4.7 Options Vaults / Structured Products
- Deposit into vaults that auto-sell options and share premium. Steady until a violent move collects its debt. Understand the payoff *before* depositing.

---

## Part 5 — Infrastructure

### 5.1 Mining (Proof-of-Work)
- Run ASICs/GPUs; profit = block rewards (Source 3) − electricity − hardware. Now an industrial game of cheap power and scale. A home laptop hasn't been profitable in over a decade.

### 5.2 Running Validators / Nodes
- The staking equivalent at operator level: run reliable infrastructure, keep full rewards. Needs technical skill, uptime discipline, and bond capital.

---

## Part 6 — Low/No-Capital Methods (Build a Stack From ~$0)

### 6.1 Airdrop Farming
- Use new protocols/testnets early; later token launches reward early users. Real 4–6 figure wins happened (Uniswap, Arbitrum, Jupiter). Today: heavily botted/Sybil-farmed, returns per hour far lower, many rewards go to users with real capital/activity. Still the classic zero-to-something path if you have *time instead of money*.

### 6.2 Testnets, Bounties & Quests
- Test products, complete tasks, report bugs for token/NFT rewards. Low pay per task, genuinely good for learning what real usage feels like.

### 6.3 Bug Bounties
- Find vulnerabilities in protocols for legitimate payouts — top-tier finds pay 6–7 figures (platforms like Immunefi). One of the highest-paying skill paths in all of crypto. Requires serious security/smart-contract skill.

### 6.4 Learn-to-Earn, Faucets, Play-to-Earn
- Quizzes, games, apps paying tiny crypto amounts. Honest rate: usually cents/hour in 2025–26 terms. Fine for a free first $10 and learning wallet mechanics; not an income strategy.

### 6.5 Freelancing Paid in Crypto
- Dev, design, writing, moderation, community work for DAOs/projects. Bridges directly into Part 7 — and the most reliable zero-capital method of all, because you're selling skill, not speculating.

---

## Part 7 — Building & Services ("Selling Shovels")

*Historically the most reliable money in any gold rush. You're paid fees/salaries regardless of market direction.*

| Business | How it earns | Notes |
|---|---|---|
| **Exchange / broker** | Fees on every trade, win or lose | The house always gets paid; huge regulatory/capital bar |
| **Developer (dApps, bots, tools)** | Salary, contracts, product revenue | Chronically in-demand skill |
| **Smart-contract auditor** | Audit fees | Elite pay; elite skill bar; bug bounties are the on-ramp |
| **Content creator** | Exchange affiliate/referral fees, sponsors | Often earns more from referrals than from the trades posted |
| **Copy-trading leader** | % of followers' volume/profit | Incentives can reward volume over follower profit — note the conflict |
| **Signals / courses / communities** | Subscriptions | Profitable business; apply skepticism: if the strategy printed money, why sell it for $50/mo? |
| **Tools & data products** | Subscriptions (scanners, trackers, alerts) | ✅ Directly in your skill set — see Part 9 |
| **OTC desks, marketing, community mgmt** | Service fees | Paid in bull and bear markets |

---

## Part 8 — The Shady Side (Know It So You Don't Fund It)

These "work" — for the perpetrator, at victims' expense. Recognizing them *is* a profit strategy (the money you don't lose):
- **Pump-and-dumps / coordinated insider launches** — market manipulation; illegal in most jurisdictions.
- **Rug pulls** — fake project drains liquidity and vanishes. Fraud, plain and simple.
- **Wash trading / fake volume & fake PnL screenshots** — manufacturing credibility to lure buyers/followers.
- **"Guaranteed return" schemes** — doubling bots, AI-trading Ponzi apps, fake airdrop *wallet drainers*, "send 1 ETH get 2 back." 100% theft, no exceptions.
- **Insider trading on non-public info** — front-running listings/launches with privileged knowledge. Illegal and increasingly prosecuted.

**Rule:** If someone guarantees returns in crypto, *they* are the strategy — and you are the yield.

---

## Part 9 — Master Comparison Table

| Method | Capital | Skill | Time | Risk | Coder advantage? | Income type |
|---|---|---|---|---|---|---|
| DCA / HODL | Low | Low | Very low | Moderate | No | Growth |
| Staking / Lending | Low–Med | Low | Very low | Low–Mod | No | Yield |
| Early-stage / memecoins | Low | Med–High | High | Extreme | Some (sniping tools) | Lottery |
| Swing trading | Med | High | Medium | High | Some (screeners) | Active |
| Day trading / scalping | Med | Very high | Very high | Very high | Yes (bots) | Active |
| Trend-following system | Med | High | Low (automated) | High | **Yes** | Active |
| Funding/basis arbitrage | Med–High | High | Low (automated) | Moderate | **Yes** | Steady |
| Market making | High | Very high | Automated | High | **Yes** | Steady |
| LPing / yield farming | Med | High | Medium | High | Some | Yield |
| Airdrops / bounties | ~Zero | Medium | High | Low (time risk) | Some (automation) | Windfall |
| Bug bounties | Zero | Very high | High | Low (time risk) | **Yes (security)** | Windfall |
| Mining / validators | High | Med–High | Low | Moderate | Some | Yield |
| **Building products/services** | **Low** | **High** | **High** | **Low–Mod** | **Yes — it's the skill** | **Earned income** |

---

## Part 10 — YOUR BRAINSTORM

### Your profile (from your answers)
- **Goal type:** Build something (bot / product / business)
- **Capital:** Under $500
- **Timeline/Risk:** Balanced, 6–12 months
- **Skills:** Can code (or willing to learn), wants automation

### What this rules OUT (and why)
- ❌ Trading your way up from <$500 — fees + variance + tiny position sizes make this a lottery ticket, not a plan. Even +100% is only +$500 while risking the whole stack.
- ❌ Market making / serious arbitrage as *manual* trading — needs capital & infrastructure you don't have yet. (As *software to build and paper-trade*, it's perfect — see below.)
- ❌ Yield farming for income — 5% of $400 is $20/year. Yield is for preserving capital you already have, not creating it.

### What this rules IN — the core insight
> **Your code is worth more than your capital.** $400 can become maybe $800 by trading. The same months spent building a tool can produce (a) a real, tested trading edge, (b) a portfolio piece that gets you paid work, and/or (c) a product other traders pay for. All three pay better than a $400 account.

### Candidate goals — pick ONE primary (brainstorm menu)

**Goal A — "The Edge Lab" (recommended starting point)**
Build a backtesting + paper-trading system, then use it to find ONE strategy with positive expectancy on historical data.
- Deliverable: a repo that pulls exchange data, backtests strategies (trend-following, mean reversion, grid), reports expectancy/win-rate/max-drawdown, and paper-trades the best one live.
- Why it fits: costs ~$0, teaches you the real game (most strategies fail backtests — learning that for free is the cheapest education in crypto), and everything later builds on it.
- Monetization path: later becomes Goal B or C.

**Goal B — "The Scanner" (info product/tool)**
Build a live opportunity scanner + alerts bot (e.g. Telegram): funding-rate extremes, cross-exchange price gaps, unusual volume, new listings.
- Deliverable: a web dashboard (this is where a Vercel deployment fits perfectly) + Telegram alert bot, free tier public, premium tier paid.
- Why it fits: traders genuinely pay for good, fast information tools; you dogfood it with your own small capital; <$500 covers domains/APIs/hosting easily.
- Risk: crowded space — win on speed, niche focus (e.g. one exchange, one strategy type), or UX.

**Goal C — "The Automation Service"**
Productize one bot strategy (funding-rate arbitrage monitor/executor, DCA/grid bot with proper risk controls) for non-coders.
- Why it fits: "selling shovels." Highest revenue ceiling, highest responsibility (other people's money = security & legal care — start with non-custodial, users keep their own keys/API).

**Goal D — "Security On-Ramp" (highest pay ceiling, slowest start)**
Use coding skills toward smart-contract security: learn Solidity, do audit contests/bug bounties.
- Why it fits: zero capital needed, elite payouts, bear-market-proof demand. Steepest learning curve of the four.

### Recommended blended goal (the balanced 6–12 month version)

> **Primary:** Goal A for months 1–3 → **grow it into Goal B** for months 3–12.
> **In one sentence:** *"In 9 months, I will have a live, public crypto opportunity scanner with a paper-trading track record, my first paying users or freelance clients from it, and my <$500 stack invested only via strategies my own system has validated."*

Why this blend: the Edge Lab gives the Scanner real substance (your alerts are backed by backtested logic, not vibes), the public product creates income optionality (subscriptions, freelance leads, affiliate revenue), and your own capital is only ever deployed behind tested systems with 1% risk rules.

### Roadmap

**Phase 1 — Foundations & first backtest (Weeks 1–4)**
- [ ] Pick stack: Python (data/backtesting) + a simple web front-end later
- [ ] Connect to a major exchange's free public API; pull OHLCV history for BTC/ETH
- [ ] Implement 2 starter strategies: simple trend-following (e.g. moving-average crossover) and mean reversion
- [ ] Build the report card: expectancy, win rate, max drawdown, Sharpe, total fees paid
- [ ] **Kill criteria practice:** if a strategy fails the backtest, document *why* and move on. That discipline IS the skill.

**Phase 2 — Paper trading & scanner MVP (Months 2–3)**
- [ ] Run the best strategy on live data with fake money; log every signal
- [ ] Add 2–3 scanner modules: funding-rate extremes, cross-exchange spread > threshold, volume spikes
- [ ] Telegram bot pushing alerts to yourself; measure: how many alerts would have been profitable?
- [ ] Keep your real <$500 parked (or DCA-ing conservatively) — it does NOT fund experiments yet

**Phase 3 — Go public (Months 3–6)**
- [ ] Ship the dashboard (e.g. on Vercel), free public tier with your paper-trading track record shown transparently
- [ ] Post build-in-public updates (X/dev forums) — this is your user acquisition and freelance lead-gen in one
- [ ] Talk to 10 actual traders; find the one alert/feature they'd pay for
- [ ] Optional: deploy max 10–20% of your stack behind the single best-validated strategy, 1% risk per trade, journal everything

**Phase 4 — Monetize & scale (Months 6–12)**
- [ ] Launch premium tier (more alerts, faster refresh, more pairs) — even 20 users × $10/mo = real signal you're onto something
- [ ] Or pivot the same codebase into freelance/contract bot work for clients (faster cash, less marketing)
- [ ] Reinvest earnings, not fresh savings, into scaling whichever strategy/product validated
- [ ] Quarterly review against the Goals Scoreboard below

### Scoreboard — how you'll know it's working

| Metric | Month 3 target | Month 6 target | Month 12 target |
|---|---|---|---|
| Strategies backtested (documented) | 3+ | 6+ | 10+ |
| Paper-trading track record | Live | 90+ days logged | 6+ months logged |
| Public product | — | MVP live | Paying users OR first client |
| Income from build (not trading) | $0 (expected) | First $ | Exceeds starting capital |
| Real-money trading | $0 | ≤20% of stack, 1% risk rule | Only behind validated systems |
| Journal entries | Every signal | Every trade | Reviewed quarterly |

### Your <$500 — suggested role allocation (not financial advice, a learning framework)
- **~70% — "Do not touch" reserve / conservative DCA:** this is your tuition-protected base, not experiment fuel.
- **~20% — Live-test budget (only from Phase 3, only behind backtested + paper-traded systems)**
- **~10% — Tools budget:** domain, hosting, data/API tiers, small bounties/test fees.
- Rule: trading profits may scale the test budget; fresh salary/savings may not, until the Scoreboard says so.

### Risks & honest failure modes for THIS plan
1. **The strategy graveyard:** most backtests fail or were overfit. Countermeasure: out-of-sample testing, include fees/slippage, distrust beautiful curves.
2. **Building forever, shipping never.** Countermeasure: Phase deadlines above; a live mediocre scanner beats a perfect private one.
3. **Scope creep into custody:** holding users' funds/keys multiplies legal/security risk 100×. Stay non-custodial.
4. **Market regime change:** a bear market kills user demand for trading tools but *increases* demand for risk/security tools — keep Goal D skills warm as a hedge.
5. **Burnout from market hours:** automate alerts; the system watches the 24/7 market so you don't have to.

### Decision worksheet (fill this in to lock the goal)
- My ONE primary goal for the next 90 days: ______________________
- The specific user (besides me) who benefits: ______________________
- What "done" looks like at day 90: ______________________
- Weekly time I commit: ______ hrs | Kill/pivot criteria: ______________________
- The metric I will check every Sunday: ______________________

---

## Appendix A — Universal Red-Flag Checklist
Before ANY deposit/investment, walk away if you see: guaranteed returns • pressure to act now • can't withdraw "profits" without paying a fee first • anonymous team + audited-by-nobody claims • yield with no identifiable payer • recruitment-based payouts • anyone DM-ing you an opportunity.

## Appendix B — Glossary (30 seconds each)
**Expectancy** — average profit per trade over many trades. **Drawdown** — peak-to-trough fall of your account. **Slippage** — gap between expected and actual fill price. **Funding rate** — periodic payment between futures longs/shorts. **Impermanent loss** — LP underperformance vs. holding. **Slashing** — staking penalty for validator faults. **Sybil** — one person running many fake accounts (e.g. to farm airdrops). **Exit liquidity** — the late buyers who let early holders sell at a profit. Don't be it.

*End of playbook — now pick the goal (Part 10 worksheet) and build.*

---

## Appendix C — Build Log: Agentic Trader (started from this playbook)

**Decision (Day 1):** Build "all of them," starting with the recommended blend —
Goal A (Edge Lab) fused with Goals B/C: an **agentic paper trader** with a
provider-agnostic AI brain (DeepSeek default), exchange-agnostic data layer,
multi-strategy quant engine, and a hard-coded Risk Manager the AI cannot override.

**Architecture rule:** LLM = analyst (regime review, approve/veto, rationale).
Quant strategies = signal generators. Risk Manager = final law
(1%/trade, 3% daily kill-switch, stop-loss sizing). Brain failure defaults to VETO.

**Phase 1 built & run on real BTCUSDT 1h data (~40 days, 971 candles):**

| Strategy | Return | Win rate | Expectancy/trade | Max DD | Verdict |
|---|---|---|---|---|---|
| Trend following | +5.9% | 28.6% | +$0.64 | −14.0% | Survives (barely) |
| Mean reversion | −19.7% | 41.9% | −$2.44 | −20.0% | **KILLED by the gate** |
| Momentum breakout | +13.6% | 39.1% | +$2.37 | −13.5% | Survives |

**Lessons the paper engine taught immediately:**
1. First paper run: −17.9% — the brain was approving mean-reversion trades its
   own backtest had already proven dead. Fix: **strategy gating** (only
   expectancy > 0 strategies may propose).
2. Sizing assumed a 2×ATR stop that wasn't executed. Fix: real stop-loss execution.
3. Daily kill-switch never reset across days. Fix: calendar-day reset.
After fixes: paper run −0.36% (2 approved trades, 58 vetoes — cautious, as designed).

**Status:** Phase 1 complete (mock brain). Next: plug in real DeepSeek key,
Phase 2 live paper loop + funding/spread scanners + alerts, Phase 3 Vercel dashboard.
No real money until: positive expectancy in backtest AND 90+ days paper record.
