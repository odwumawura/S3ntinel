# S3ntinel — User Intent (Canonical Draft v3)

**Status:** DRAFT for owner approval. v2 recorded the owner's Dec 2026 vision
statement; v3 folds in the owner's answers to the open questions (Dec 2026).
Until the owner approves §2, no feature work happens against this document.

**How to use this file:** §2 is what the owner actually decided (with sources).
§3 is what agents wrongly treated as decided. §4 is still open — agents must not
guess these. §6 (quality gates) is the standard every implementation must pass.
Later blueprint/brief/charter documents are aspirations or agent
recommendations unless they appear in §2.

---

## 1. What the owner wants, in his own words (Dec 2026)

> An agentic trading bot that doesn't just read charts — it reads **news** and
> the data that moves crypto: **whales, on-chain activity**, and more. It must
> **confirm/cross-check all of these before predicting or trading** or doing
> anything else. It has an **LLM brain**. It can **learn from mistakes and
> successes, but never updates itself until a human/dev approves**. It never
> changes risk settings or anything it is not allowed to change.
>
> Modes: **Autonomous** (busy people / beginners: less cluttered, beginner-
> friendly language, bot trades autonomously **within our rules** — but for
> **memes the user must approve**); **Co-Pilot** (bot proposes, human decides;
> user selects the trading type); **Expert** (full control/terminology).
> Trading types include **spot, futures, memes**, etc.
>
> UI/UX must be **enterprise grade** — inspired by how Binance implemented
> Lite/Expert modes (inspiration, not copy), Uber-like smoothness.
>
> Origin: the owner asked how money is made in crypto, then built the bot
> around those methods. He started with himself and plans to share with
> **~1,000 users** eventually. Because bad actors are everywhere ("us vs
> them"), the bot must be **engineered defensively**. Starting point: signals,
> paper trading, backtesting — **real-world data only, no invented data**:
> signal from real data → prediction → paper trade against the real market →
> judge whether it would have been worth it. Same for memes.
>
> Win rate is **not** the focus. Expectancy is: at a 40% win rate, winning 300
> while losing 159 across 5 trades is still profit. Asymmetry is the strategy.

The "18-dimensional" model was an agent recommendation the owner adopted as a
starting point and explicitly allows us to **improve or extend**.

## 2. Decisions recorded as the owner's

From genesis records:

| # | Decision | Source |
|---|---|---|
| 1 | Goal: build something. Can code, balanced 6–12 month horizon | Playbook Part 10; CHAT_RECORD §2.3 |
| 2 | Goal A (Edge Lab) first, then grow toward Goal B (Scanner) | CHAT_RECORD §2.3 |
| 3 | Human decides in companion mode; decision journal records why | project_decision_record §4 |
| 4 | Telegram delivery; all severities enabled; GitHub Actions hosting | project_decision_record §5 |
| 5 | Paper-first; no live-from-day-one; tiny live only after adequate record + hard limits + separate written approval | CHAT_RECORD §2.4; DEVELOPER_HANDOFF §8 |
| 6 | LLM provider-agnostic, DeepSeek preferred, key only in local `.env` | CHAT_RECORD §2.4 |
| 7 | Ghana VASP caution before offering service publicly | crypto-agent-project-log §5 |
| 8 | Secrets never in prompts, chat, source control, or logs | Genesis log §3; DEVELOPER_HANDOFF §8 |

From the owner's Dec 2026 vision statement:

| # | Decision | Source |
|---|---|---|
| 9 | Agentic bot fusing charts + news + whales/on-chain + market data; **cross-confirmation before any prediction/trade** | Owner statement |
| 10 | LLM brain bounded by deterministic rules: may learn/propose, **never self-updates without human/dev approval**; **never changes risk settings** | Owner statement |
| 11 | Three modes are **real engine behaviour**: **Autonomous** (acts within rules; beginner-friendly; **memes need user approval** — owner revision 2026-12-31: in Autonomous only, a bounded auto-entry lane may enter memes paper-only within hard limits [$10/trade · 3/day · $30 day exposure · $20 realized-loss cap · risk ≤25 · liquidity ≥$10k · single open slot]; any breach falls back to user approval, and the HTTP execute endpoint still always requires an approval token), **Co-Pilot** (proposes, human approves, user picks type), **Expert** (full control) | Owner statement |
| 12 | Trading types in scope: **spot, futures, memes**, etc. | Owner statement |
| 13 | UI/UX enterprise grade; Binance Lite/Expert-style mode UX as inspiration (not copy); Uber-smooth | Owner statement |
| 14 | Audience path: owner first → **~1,000 users** eventually | Owner statement |
| 15 | **Adversarial engineering required**: anticipate manipulation, fake signals, wash trading, rugs, poisoned data | Owner statement |
| 16 | **No infrastructure spending until the bot proves useful** | Owner statement |
| 17 | **Real data only — no invented/simulated market data** in signal/paper/backtest paths; paper trades judged against the real market; same for memes | Owner statement |
| 18 | Success = **expectancy / asymmetric payoff**, not win rate | Owner statement; playbook |
| 19 | Build around the identified ways money is made in crypto, in code where possible | Owner statement; playbook |

From the owner's answers (Dec 2026):

| # | Decision | Source |
|---|---|---|
| 20 | **Capital:** exploration envelope **under $500**; owner's starting **trading capital was $100–150** ("how can I increase 100 or 150 dollars (under 500) to 300 in a month or two" was the owner's opening question). All risk rules are %-based so they scale to larger capital. **Separately: zero infrastructure/tool spend now** until necessary; may spend later once proven/revenue exists. The $300 growth figure is the owner's aspiration/question, **not** an engineering target | Owner answers 1 (corrected Dec 2026) |
| 21 | **Keep what already works in code** ("check for them and let's still use them") — specifically: risk defaults **1%/trade, 3% daily-loss, 20% exposure, 2×ATR stop, +1.5R breakeven, 2.5×ATR trail** (clamps 0.25–5% / 1.5–10% / 10–50%); **$10 default meme stake, editable**; wired data sources **Binance, Bitget, OKX, CoinGecko** (majors/collectors) + **DexScreener, RugCheck** (memes); existing UI levels (Auto-Pilot/Lite, Co-Pilot, Pro/Expert, Sniper) retained and mapped to the owner's mode names | Owner answers 2, 5; code check Dec 2026 |
| 22 | **Audience now:** the owner ("these ones for now, and more later") — small/private start, wider sharing later toward the ~1,000-user plan | Owner answer 3 |
| 23 | **Product is a customizable tool:** feature/type availability is governed by mode + user settings, not fixed bans. The handoff's §7 exclusion list is superseded; already-built sniper/dashboard are **kept** under the owner's rules (meme approval, real data, paper-first) | Owner answer 4 |
| 24 | **Paper gates (owner-approved):** **14–30 days** clean paper before any live pilot proposal (majors/futures). **Meme scan/alert active immediately**, paper-first. Owner initially proposed ~7 days paper then live; on expert advice the owner **approved**: 7 days = mechanics shakedown only, then **14–30 days AND 50–100 paper trades with realistic slippage/fees modelled**, positive expectancy after costs, before an optional **micro-live meme pilot** (tiny fixed stake, daily cap, predefined kill criteria) | Owner answer 6; approved Dec 2026 |
| 25 | **Hosting: free-tier-first, zero spend until necessary.** Keep the current free topology — GitHub Actions cron (majors), Vercel (dashboard), Neon free tier (DB), Render worker (memes) — with workarounds where free tiers require them. Pay only when paying users/revenue justify it. **No rebuild from scratch:** retain and harden useful existing parts | Owner answer 7 + statement |
| 26 | **DEX→CEX listing-watch approved (owner-approved Dec 2026)** as a **paper research strategy**: detect from **official CEX sources only**, log **every** candidate (incl. never-listed), paper entries at next tradable price with slippage, defined exits; judge hit-rate/expectancy over many events. Live only after a long paper record, micro-sized | Owner proposal + approval Dec 2026 |

## 3. Corrections — wrongly treated as decided

### 3.1 Freqtrade was never the owner's choice
Owner correction (Dec 2026): he did not want Freqtrade. It appears only as an
agent recommendation (`DEVELOPER_HANDOFF.md` §5–§6,
`TRADING_BOT_PROJECT_BRIEF.md`, one blueprint line). The genesis log states no
vendor/exchange/model/budget/execution mode had been selected by the user
(`crypto-agent-project-log.md` §6). A custom-built engine is **not** a deviation
on stack choice. The real deviations were skipping the handoff's "plan before
code" gate (§15) and building items without recorded approval.

### 3.2 Handoff §7 bans superseded
The handoff's v1 exclusions (leverage/futures, meme sniping, custom dashboard)
are replaced by §2.23: a customizable product governed by mode/type settings
and the owner's standing laws (real data, cross-confirmation, meme approval,
paper-first, immutable risk settings, governed learning).

### 3.3 Agent suggestions promoted to "decisions"
- 2–3 week alert review; 15-minute polling — suggestions, not owner decisions.
- Jupiter/CCXT live execution, Vault/KMS/Redis, signed-signal dispatch,
  multi-user beyond ~1,000 — blueprint aspirations; none are owner decisions
  (yet) and none exist in code.

## 4. Still open — owner's answers needed

Short answers are enough. Agents must not guess.

1. **Autonomous limits detail:** existing risk % defaults are kept (§2.21).
   Confirm/adjust: max auto stake per trade and per day in Autonomous mode
   (spot/futures, paper), and auto-approved meme criteria if any (default:
   memes always need approval, per §2.11 — owner set the bounded
   Autonomous auto-lane criteria 2026-12-31; see §2.11 revision).
2. **Futures specifics:** which venue for futures data/paper? Leverage caps
   (if any) for futures paper when that loop is built?
3. **Meme approval screen:** what must the owner see/check before approving a
   meme (existing Telegram card fields — liquidity, authorities, risk score —
   sufficient, or add anything)?
4. **Live pilot after the 14–30 day gate:** capital slice from the $150 base,
   account/key steps (owner-only), and the expectancy evidence required to
   propose it.
5. **18-dimension feeds:** verify each feed on real data, then improve/extend
   per owner's allowance (§1). Any feed the owner wants added/removed first?
6. **Mode naming:** map existing UI levels to Autonomous / Co-Pilot / Expert
   (+ type selection spot/futures/meme) — labels only, or any UX change wanted
   first?

### Answers recorded 2026-12-30 (owner, via structured questions)

1. **Autonomous caps — BOTH adopted, %-of-equity based.** Users' funds
   differ, so no fixed-dollar ceilings and no babysitting beyond the
   risk engine itself. Existing risk-% defaults (§2.21) stay;
   additionally: a per-trade automatic notional cap (recommended
   default **25% of equity**) and a daily automatic-turnover cap
   (recommended default **50% of equity/day**), user-adjustable
   within server hard ceilings like other risk settings. The
   *existence* of both caps is settled; the numbers are defaults the
   owner may adjust anytime.
2. **Futures — platform-agnostic**, venue adapters in verified
   order: OKX first (already a verified price source), Bitget second
   (already a listing venue), Binance when needed. One abstraction
   for data + paper execution; cross-venue disagreement still means
   unknown ⇒ no trade.
3. **Futures paper leverage — 1× default, 3× hard ceiling**
   (agent recommendation at owner's request, anti-babysitting: freely
   adjustable 1–3× in risk settings, server-enforced ceiling only
   against self-destructive configs). Live leverage is NOT decided
   here — it rides the live-pilot gate (item 4).
4. **Meme approval screen — add all three** (agent recommendation at
   owner's request): holder concentration (top-10 %), creator/dev
   holdings, and the Jupiter sell-simulation result (Mem3rade §13
   phase 1). Shown on the dashboard card and the Telegram approval
   card.
5. **Live pilot — decide at gate time.** No slice size fixed now;
   capital, key steps, and the evidence bar are set when the gates
   pass, before any live step, with the owner's separate written
   approval.
6. **Feeds — fill known gaps first** (owner's choice): news
   comprehension with source-trust scoring, derivatives depth (open
   interest / liquidations), majors-side whale signals — each
   probe-verified and fail-closed before it may influence a signal.
   No feed-count target; a verified gap-filler beats a larger
   unverified list. (Item 6 mode naming above is settled in
   practice: Autonomous / Co-Pilot / Expert labels are live.)

## 5. Standing gates from the genesis records

- **Plan before code:** short plan to owner first (stack, exchange, exact
  rules, anti-lookahead approach, estimate, blockers). No keys, funds, or
  purchases without written approval. (`DEVELOPER_HANDOFF.md` §11, §15)
- **Bias controls:** completed candles only; no future-data leakage;
  walk-forward/separated test periods; every variant recorded; multiple
  fee/slippage scenarios. (`DEVELOPER_HANDOFF.md` §6)
- **Live prerequisites** (if ever approved): dedicated/sub account, trade-only
  key, withdrawals disabled, IP allowlist, small isolated balance, written
  approval of exchange/pairs/strategy/capital/risk/shutdown.
  (`DEVELOPER_HANDOFF.md` §8)

## 6. Quality gates — standard for every implementation

No agent certifies its own work. "Done" means evidence, not claims.

1. **Intent check:** every task cites the intent section it serves. Uncovered
   work stops for the owner's decision.
2. **Acceptance criteria first:** observable pass/fail, on what real data.
3. **Tests mandatory:** network mocked with **recorded real API responses**
   (never invented data, never live calls in tests). Fail-closed paths tested
   (source down, sources disagree, provider errors).
4. **Backtest honesty:** enforced out-of-sample split; fees + slippage
   scenarios; lookahead/recursive checks; all variants counted; expectancy
   reported first with trade count and drawdown.
5. **Real-data law:** no synthetic fallback, no hardcoded market/journal seeds
   in production paths. Missing data ⇒ "unknown". Known violations to remove:
   `market_data.py` synthetic fallback; dashboard hardcoded seeds.
6. **Server-side enforcement** of modes, meme approval, and risk settings —
   UI hiding is not enforcement. LLM structurally cannot hold keys, place
   orders directly, or alter risk settings.
7. **Adversarial checks:** cross-source confirmation before action;
   outlier/manipulation filters; source-health tracking; fail-closed on
   honeypot/rug/unverifiable tokens; stale-data and rate-limit handling.
8. **Evidence rule:** PR "done" ⇔ test output + timestamped real-data run
   attached. Reviewer checks evidence, not summaries. CI (tests + lint) green;
   no direct-to-main merges.
9. **Milestone audits:** re-audit code vs this document; publish gaps honestly.
10. **Idea capture (owner rule, 2026-12-30):** when the owner brings an
    *idea* — a proposal, preference, decision, correction, or new
    requirement, in any phrasing including questions like "should we…?" —
    the agent documents it in the same turn: the owner's raw words
    verbatim (appendix/log), a dated refinement entry, and the affected
    plan section updated with honest status (proposed/confirmed/open).
    Routine instructions ("continue", "merge", status questions,
    approvals of already-documented items) do not trigger capture.
    Capture is never a substitute for plan approval (gate 1) or evidence
    (gate 8); §2 decisions change only on explicit owner confirmation.
    Operationalized in `AGENTS.md`.

## 7. Source map — where intent actually lives

Owner intent: `docs/crypto-agent-project-log.md` ·
`docs/crypto-profit-playbook.md` · `docs/project_decision_record.md` ·
`docs/DEVELOPER_HANDOFF.md` · `docs/CHAT_RECORD_AND_BOT_SPEC.md` ·
**owner statement + answers, Dec 2026 (this file §1–§2)**

Later layers (implementations/aspirations — not intent unless in §2):
`PROJECT_CHARTER.md`, `AGENT_BRIEF.md`,
`docs/00_AGENT_PRIMARY_DIRECTIVE_AND_FAQ.md`,
`docs/MASTER_PRODUCT_BLUEPRINT.md`, `docs/S3NTINEL_SYSTEM_BIBLE.md`,
`docs/S3NTINEL_WORLD_CLASS_SPEC.md`, `docs/HOW_IT_WORKS_AND_ARCHITECTURE.md`,
`docs/LOCAL_AGENT_HANDOFF_AND_ARCHITECTURE.md`,
`docs/EXECUTION_MODE_ARCHITECTURE.md` (paper/live separation design, approved
as built).
