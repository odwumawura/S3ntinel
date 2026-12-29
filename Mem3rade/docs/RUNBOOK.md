# RUNBOOK.md — operator manual

> How to install, run, configure, watch, troubleshoot, and (eventually) go
> live. For design details see `docs/ARCHITECTURE.md`.

## 1. Install

```bash
cd memecoin-bot
pip install -r requirements.txt        # requests, pyyaml, python-dotenv
python tests/test_offline.py           # expect: ALL OFFLINE TESTS PASSED ✔
python bot.py --once                   # one real scan (no keys needed)
```

No API keys are required for paper mode. Everything below is optional and
degrades gracefully if missing.

## 2. Running

| Command | What it does |
|---|---|
| `python scripts/check_keys.py` | validate every key in `.env` against its provider (masked output; `--fix` auto-writes a discovered Telegram chat id) |
| `python bot.py --dashboard` | loop + dashboard on http://localhost:8787 |
| `python bot.py --dashboard-only` | dashboard only (no scanning) |
| `python reports/daily.py --days 7` | paper-performance report (win rate, expectancy, drawdown, per-strategy) |
| `python reports/daily.py --days 1 --send` | same, pushed to Telegram |
| `python bot.py --live --i-understand-live` | requests live mode — still refused unless `.env` allows it; execution is scaffolded (raises) |
| `python -m dashboard.server` | dashboard standalone (used for the live preview) |
| `LOG_LEVEL=DEBUG python bot.py --once` | verbose |

Runtime data lives in `data/bot.db` (SQLite, WAL). Reset the experiment:
stop the bot, `rm data/bot.db*` (loses all paper history and risk state).

## 3. Keys & environment variables (.env)

**Never paste keys into chat.** Three ways to get them in, best first:

1. **Dashboard key page** (no file access needed): open the dashboard →
   **🔑 keys** button (or `/setup`) → paste into the password fields → Save.
   The running bot hot-reloads keys within ~30 s. Status shows masked values.
2. Edit `.env` directly if you have file access.
3. `python scripts/check_keys.py` — live-validates each provider (Deepseek
   `/models`, Telegram `getMe`+test message, Helius `getHealth`); `--fix`
   auto-writes a discovered Telegram chat id after you message your bot once.

| Variable | Default | Effect |
|---|---|---|
| `DEEPSEEK_API_KEY` | — | enables narrative scoring + alert rationales |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | any OpenAI-compatible endpoint |
| `DEEPSEEK_MODEL` | `deepseek-chat` | model name |
| `TELEGRAM_BOT_TOKEN` | — | enables alerts (with CHAT_ID) |
| `TELEGRAM_CHAT_ID` | — | destination chat |
| `ALLOW_LIVE_TRADING` | `false` | first of 3 live-mode conditions |
| `SOLANA_PRIVATE_KEY` / `EVM_PRIVATE_KEY` | — | required for live; never needed in paper |
| `SOLANA_RPC_URL` | public mainnet RPC | for future live tx submission |
| `HELIUS_API_KEY` / `HELIUS_RPC_URL` | — | reserved (holder data / webhooks) |
| `BIRDEYE_API_KEY`, `GMGN_API_KEY`, `RUGCHECK_API_KEY` | — | optional rate-limit headroom / future feeds |
| `PORT` | `8787` | dashboard port |
| `LOG_LEVEL` | `INFO` | `DEBUG` for verbose |

## 4. Configuration (config.yaml) — cheat sheet

Full annotated file is the source of truth. The knobs people actually turn
(plus one recent addition: `risk.use_real_quotes` — real Jupiter route
impact for Solana paper fills, default true):

**discovery** — `min/max_market_cap_usd` (5k/5M), `min_liquidity_usd` (8k),
`min_volume_24h_usd` (5k), `min/max_age_seconds` (600/604800),
`max_candidates_per_scan` (60), source toggles.

**safety** (all flat keys) — `min_lp_locked_pct` 80, `max_top10_holder_pct` 35,
`max_single_holder_pct` 20, `max_dev_holder_pct` 10, `max_buy/sell_tax_pct` 10,
`reject_on_*` toggles, `min_buy_sell_ratio` 0.2 (wash guard). Keys marked
RESERVED are declared but not enforced yet (see `docs/ROADMAP.md`).

**scoring** — component weights + `entry_threshold` (62). Lowering the
threshold buys more/noisier tokens; raising it buys fewer/stronger.

**strategies** — `momentum`, `bonding_curve`, `migration` enabled;
`copy_trade` disabled until a wallet feed exists.

**risk** — `risk_per_trade_pct` 1.5, `max_open_positions` 6,
`daily_loss_limit_pct` 8, `kill_switch_drawdown_pct` 25,
`loss_streak_cooldown` 5 (losses) for 120 min, `starting_bankroll_usd` 1000.

**exits** — `stop_loss_pct` −30, TP ladder 50%@2x / 25%@4x / 25%@8x,
`trailing_stop_pct` 25 (moon bag), `break_even_after_first_tp` true,
`time_stop_minutes` 180, `liquidity_drop_pct` 60 (enforced).

**llm / notify** — provider plumbing and alert toggles.

## 5. Telegram setup (2 minutes)

1. Message @BotFather → `/newbot` → copy the token.
2. Send your new bot any message (e.g. "hi").
3. Open `https://api.telegram.org/bot<TOKEN>/getUpdates` → copy
   `result[0].message.chat.id`.
4. Put both in `.env`, restart the bot. Test: the startup STATUS message.

## 6. Deepseek setup

1. Get a key at platform.deepseek.com → save it on the dashboard **🔑 keys**
   page (or `.env`): `DEEPSEEK_API_KEY=sk-...`.
2. The bot hot-reloads it within ~30 s; the dashboard LLM pill flips to **on**.
3. **Quota hardening** (default-on, see ARCHITECTURE §10): narrative is cached
   per token for 6 h (no repeat calls across scans), only strategy-eligible
   candidates trigger LLM calls, a 150-calls/day budget caps spend (tunable
   `llm.max_calls_per_day`), invalid keys disable the LLM after 2 auth
   failures, 429s trigger a 60-min cooldown, and 5xx/timeouts back off
   exponentially. All of it is visible on the dashboard LLM pill (tooltip
   shows the reason; `calls/budget today` while cooling/disabled).
4. Emergency off-switch: `llm.enabled: false` in config.yaml (or clear the
   key on the keys page).

## 7. Reading the dashboard

- **Bankroll / P&L cards** — realized + unrealized, marked to live prices.
- **Status** — ACTIVE (green) / COOLDOWN (loss-streak time-out).
- **Positions** — live multiple (x), stop level, moon-bag progress.
- **Recent evaluations** — decision color-coded; alpha/safety scores.
- **Scan now** — queues a scan; runs on the engine's next cycle (≤30 s).

## 8. Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| 0 candidates every scan | gates too tight for the moment (mcap/liq/age); loosen `discovery:` or check DexScreener reachability |
| `ModuleNotFoundError: dotenv` | deps not installed in this environment: `pip install -r requirements.txt` |
| RugCheck rate limits / slow scans | add `RUGCHECK_API_KEY`; bot backs off and continues |
| No Telegram messages | token/chat id wrong, or you never messaged the bot (getUpdates empty) |
| `kill_switch_tripped: true` and no buys | drawdown ≥ 25% — by design; reset by wiping `data/bot.db*` (fresh paper start) or lowering exposure manually |
| Dashboard port busy | `PORT=8788 python -m dashboard.server` |
| Everything WATCH, nothing BUYs | normal in dead markets; also check alpha vs `entry_threshold` in reports |

## 9. Going-live checklist (do NOT skip steps)

1. Paper-run for **weeks** across market conditions; confirm the equity
   curve and drawdown behavior match expectations (docs/AUDIT.md evidence).
2. Wire the live TODOs in `src/execution/live.py` (Jupiter sign+submit;
   EVM router) — prefer a **separate burner wallet** with only fun money.
3. `.env`: `ALLOW_LIVE_TRADING=true` + private key for ONE chain first.
4. Dry-run the guard: without `--i-understand-live` the bot must refuse.
5. Start `python bot.py --live --i-understand-live` with
   `risk.risk_per_trade_pct` lowered (0.5%) and `max_open_positions` 2–3.
6. Watch the first 20 live trades personally; re-audit fills vs paper.
7. Keep the kill switch at 25%; never "temporarily" disable risk gates.

## 10. Backups & git

Everything important is `data/bot.db` + `config.yaml` + `.env`. Copy the DB
while the bot is stopped (WAL allows live copy but stop is cleaner).

**Git status:** the repo is initialized (`main` branch) with a hardened
`.gitignore`. Verified trackable set = 48 files, code/docs only — `.env`,
`data/` (DBs = your paper P&L + risk state), caches and logs are ignored.

**When you're ready to push:**
```bash
git add . && git commit -m "memecoin bot v0.1 — paper-first foundation"
git remote add origin git@github.com:<you>/<repo>.git
git push -u origin main
```

**Non-negotiables before pushing:**
- NEVER `git add -f .env` or loosen the `.env`/`data/` ignore rules.
- `.env.example` must stay value-free (template only) — it IS tracked.
- If you ever committed a secret by accident, it's leaked once history
  exists: rotate the key AND rewrite history (git filter-repo), don't just
  delete the file in a later commit.
