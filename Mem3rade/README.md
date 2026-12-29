# Memecoin Bot — disciplined meme-coin screener & trader

A **paper-first** meme-coin trading bot for **Solana + EVM (Ethereum/Base/BSC)**
with layered scam verification, 4 strategies, hard risk discipline, a
Deepseek-powered narrative layer, Telegram alerts and a live web dashboard.

> Design philosophy: **profitability over win rate**. A 40% win rate with a
> 2:1 ladder and strict loss caps is a working system. The bot is built to
> survive long enough for its edges to pay: verify everything, size small,
> cut losses mechanically, let the moon bag ride.

```
discover (DexScreener/RugCheck feeds, multi-chain)
   → market gates (mcap/liq/vol/age)
   → SAFETY CHECKS  (RugCheck, GoPlus, Jupiter sell-sim, holder/tax/authority)
   → alpha scoring  (safety-weighted, threshold-gated)
   → strategy match (momentum / bonding_curve / migration / copy_trade)
   → LLM narrative  (Deepseek: coherence, hype-vs-organic, discordance)
   → RISK GATES     (kill switch, daily cap, streak cooldown, sizing)
   → RECOMMEND / paper-buy
   → exit engine    (TP ladder → moon bag trailing stop, break-even, time stop)
```

## Quick start

```bash
pip install -r requirements.txt

# 1. one scan right now (paper mode, prints decisions)
python bot.py --once

# 2. run the loop + web dashboard
python bot.py --dashboard          # dashboard on http://localhost:8787

# 3. dashboard only (no bot loop)
python bot.py --dashboard-only

# 4. paper-performance report
python reports/daily.py --days 7            # add --send for Telegram

# 5. run tests (offline, no API keys needed)
python tests/test_offline.py
```

No API keys are required for paper mode — DexScreener, RugCheck, GoPlus and
Jupiter quotes are free. Optional keys unlock more (see `.env.example`).

## Configuration

All tunables live in **config.yaml**. Secrets live in **.env** (copy
`.env.example` → `.env`). Highlights:

| Area | Defaults | Meaning |
|---|---|---|
| Discovery | $5k–$5M mcap, $8k liq, 10min–7d age | cheap pre-filters before any verification |
| Safety | LP ≥80% locked, no mint/freeze authority, top-10 <35%, dev <10%, taxes <10%, honeypot sim | FAIL = reject + blacklist |
| Scoring | safety 40 / volume 16 / liquidity 12 / momentum 12 / holders 10 / social 10 | BUY needs α ≥ 62 |
| Risk | 1.5%/trade, max 6 positions, daily −8% pause, −25% kill switch, 5-loss cooldown 120min | non-negotiable |
| Exits | SL −30%, TP 50%@2x / 25%@4x / 25%@8x, trailing 25% on the moon bag, break-even after TP1, 3h time stop | the moon bag IS the strategy |

## Safety verification (the anti-rug stack)

Every candidate must pass **hard** checks — one FAIL rejects and blacklists:

1. **RugCheck** (Solana) — LP lock %, mint/freeze authority, insider/bundled
   supply, danger-level risks.
2. **GoPlus** (EVM + Solana cross-check) — real on-chain simulation: honeypot,
   buy/sell tax, holder distribution, creator share, verified source.
3. **Jupiter round-trip sim** (Solana) — a synthetic SOL→token→SOL swap; if
   the sell leg fails or loses >50%, the token cannot be exited → honeypot.
4. **Flow-diversity guard** — many buys with ~zero sells flags wash trading
   or a sell-block.

Policy: **no verification data = no buy** (token stays WATCH). Alpha can
never override safety — a rejected token's score is capped at 25.

## Strategies

- **momentum** — trending tokens with volume + buy-pressure confirmation.
- **bonding_curve** — early pump.fun-style entries (Solana) via buy-count and
  5m-volume gates.
- **migration** — just-graduated tokens entering a real DEX pool inside the
  3–30 min window, with liquidity and buy/sell ratio gates.
- **copy_trade** — mirror tracked smart-money wallets (opt-in; needs a wallet
  activity feed — see limitations).

## Risk management

- Position size = `(bankroll × 1.5%) / |stop distance|` — every trade risks
  exactly 1.5% at the −30% stop; capped at 5% of bankroll.
- **Kill switch**: −25% drawdown from peak equity halts everything.
- **Daily loss cap**: −8% on the day pauses new entries.
- **Loss-streak cooldown**: 5 consecutive losses → 120 min time-out.
- **Re-entry cooldown**: 24 h per token after a rejection or full exit.
- **Round-trip cost guard**: skip entries where slippage + fees + taxes eat
  more than 14% of the position.
- All risk state persists in SQLite and survives restarts.

## Exits & the moon bag

TP ladder sells 50% at 2x and 25% at 4x; the final 25% is the **moon bag**
that rides a 25% trailing stop. After the first TP the hard stop moves to
break-even. A −30% hard stop and a 3-hour time stop (no momentum) cap the
downside. Emergency exits trigger on liquidity collapse (−60%).

## LLM layer (Deepseek)

A secondary signal, never the sole input. If `DEEPSEEK_API_KEY` is set, the
bot asks Deepseek to (1) score narrative coherence (fresh meme vs noise vs
copycat), (2) flag **discordance** — a story that conflicts with on-chain
data caps the narrative score at 0.3 — and (3) write the plain-language trade
brief sent to Telegram. Provider is OpenAI-compatible, so any compatible
endpoint can drop in via `DEEPSEEK_BASE_URL`/`DEEPSEEK_MODEL`.

## Telegram

Set `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` in `.env` (create a bot with
@BotFather, send your bot a message, get the chat id from
`https://api.telegram.org/bot<token>/getUpdates`). Alerts fire on
recommendations, trades and risk events.

## Dashboard

`python bot.py --dashboard` → http://localhost:8787 — bankroll, P&L,
drawdown, open positions with live multiples, recent evaluations with
pass/fail checks, trades, blacklist. "Scan now" queues a scan on the bot's
next cycle. Zero frontend dependencies (inline CSS/JS).

## Going live (read this twice)

Live execution is **scaffolded but hard-guarded**:

1. `.env`: `ALLOW_LIVE_TRADING=true`
2. start with `python bot.py --live --i-understand-live`
3. the chain's private key must be present

Otherwise every live call raises `LiveTradingRefused`. The Solana path
(Jupiter swap build/sign/submit) and the EVM path (router contract calls)
are stubbed with `NotImplementedError` and clearly marked `TODO (live)` —
wire them only after the paper results convince you.

## Honest limitations

- Alpha feeds are free-tier (DexScreener/RugCheck/GoPlus). PumpPortal/GMGN
  key feeds and wallet-level intel (dev-sell alerts, bundler tracing,
  smart-money following) need keyed APIs — the discovery source list and
  copy_trade strategy have hooks for them.
- pump.fun pre-graduation tokens can't be exit-simulated (no Jupiter route);
  they are only buyable after passing all supply-side checks, and the
  bonding-curve strategy is the only one that may take them.
- Backtesting is not included yet — paper mode on live data is the first
  filter. Run it weeks, not hours, before trusting it.

## Documentation

Full docs live in [`docs/`](docs/INDEX.md): **AGENTS.md** (playbook for
future AI agents), **ARCHITECTURE.md** (system reference),
**RUNBOOK.md** (operations & going-live checklist), **AUDIT.md**
(claims → evidence, limitations), **CHANGELOG.md** (what's done),
**ROADMAP.md** (what's next). Start with `docs/INDEX.md`.

## Deployment (free tier)

The paper experiment runs 24/7 at ~1-minute cadence on the free tier:
**cron-job.org (1-min GET) → Vercel function `/api/cron-run` (one engine
cycle) → Turso cloud DB → hosted dashboard**. GitHub Actions `scan.yml` is
a screening fallback only (its scheduler is unreliable — measured hours
late). Setup steps and the cutover checklist: **`docs/DEPLOY.md`**. Push
needs only a GitHub PAT + repo name saved on the dashboard 🔑 keys page —
`python scripts/git_push.py` pushes and sanitizes the token automatically.

## Layout

```
bot.py                  entry point (CLI)
config.yaml             all tunables
.env                    secrets (you edit this; never committed, never logged)
.env.example            secrets template
scripts/check_keys.py   live validation of every key in .env (+ Telegram chat-id discovery)
src/
  engine.py             pipeline orchestrator + exit engine
  config.py  db.py  log.py  models.py
  sources/              dexscreener client, discovery manager
  safety/               rugcheck, goplus, honeypot sim, checker
  scoring/scorer.py     weighted alpha score
  strategies/           momentum, bonding_curve, migration, copy_trade
  risk/manager.py       sizing + kill switch + streaks
  execution/            paper broker, live guard, live scaffold
  llm/engine.py         Deepseek narrative + rationale
  notify/telegram.py    alerts
dashboard/server.py     stdlib web dashboard (no deps)
tests/test_offline.py   end-to-end offline pipeline test
```
