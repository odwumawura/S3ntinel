# ARCHITECTURE.md — system reference

> Audience: engineers and agents modifying the bot. For operations see
> `docs/RUNBOOK.md`. Everything here reflects the code as of v0.1.0
> (`docs/CHANGELOG.md`).

## 1. System overview

```
                         ┌──────────────────────────────────────────────┐
                         │                    Engine (src/engine.py)     │
   scan loop (30s)       │                                              │
  ┌──────────────┐       │   discover → gates → SAFETY → strategy →     │
  │ DexScreener  │──────▶│   alpha score → RISK GATES → BUY?            │
  │ RugCheck new │       │        │            │            │           │
  └──────────────┘       │        ▼            ▼            ▼           │
                         │   SafetyChecker   Scorer    RiskManager      │
                         │   (rugcheck,      (weighted)  (kill switch,  │
                         │    goplus,        α ≥ 62      daily cap,     │
                         │    jupiter sim)              streak, size)  │
                         │        │                                     │
                         │        ▼                                     │
                         │   PaperBroker (fills w/ slippage+fees)  ─ or ─▶ LiveExecutor
                         │        │                                     (guarded stub)
                         │        ▼                                     │
                         │   Exit engine: TP ladder → moon-bag trail,   │
                         │   break-even, time stop, liq-collapse        │
                         └───────┬──────────────────┬───────────────────┘
                                 ▼                  ▼
                          SQLite (data/bot.db)   Notifier (Telegram, optional)
                                 ▲
                          Dashboard (dashboard/server.py, reads DB directly)
```

One process runs the engine loop; the dashboard is a separate process/thread
that reads the same SQLite DB (WAL mode, safe concurrent readers).

## 2. Cycle order (engine.run_forever)

Every `bot.scan_interval_seconds` (default 30):

1. `manage_open_positions()` — exits run FIRST on freshest prices.
2. `scan_once()` — discovery → per-candidate evaluate → entries.
3. consume `scan_requested` flag (dashboard "Scan now" button).

## 3. Entry pipeline (Engine.scan_once → _evaluate → _enter)

**Candidate skips (cheap, before any API verification):** already-open
position · blacklisted (`blacklist` table, `until` in future) · re-entry
cooldown (< `risk.token_reentry_cooldown_hours` = 24h since last exit).

**_evaluate:**
1. `SafetyChecker.run()` → per-check results + verdict + safety_score.
   - Solana: RugCheck summary (LP lock, mint/freeze authority, danger/warn
     risks, insider/bundled) + Jupiter sell-simulation + flow-diversity guard.
   - EVM: GoPlus (honeypot sim, buy/sell tax, top-10 holders, single holder,
     creator share, open-source) + flow-diversity guard.
   - Any FAIL ⇒ REJECT + blacklist for 24h; safety_score capped ≤ 25.
   - Missing provider data ⇒ `safety_data_ok = False` (never BUY).
2. LLM narrative (only if `DEEPSEEK_API_KEY` set): narrative_score 0..1;
   `hype_vs_organic == "discordant"` caps it at 0.3 and adds a reason.
3. `Scorer.score()` → alpha 0..100 (all safety-passed tokens get a score).
4. Strategy match: best-fit among eligible enabled strategies.
5. BUY requires ALL of: not rejected · strategy eligible · `safety_data_ok` ·
   alpha ≥ `scoring.entry_threshold` (62).
6. Even a BUY still passes `_enter` gates: `RiskManager.can_enter()` →
   round-trip cost ≤ 14% → size ≥ $5. Any failure demotes to WATCH.

**_enter sizing:** `size = bankroll × risk_per_trade% / |stop_loss%|`,
capped at `max_position_pct%` of bankroll ($1000 @ 1.5% / −30% ⇒ $50).
Paper fills (`PaperBroker._fill_costs`): Solana tokens with a Jupiter route
get REAL route price impact for the traded amount (pool fees included in the
route, fee=0); everything else uses the CPMM estimate
`overhead 0.3% + 1.5 × size/(liquidity/2)` + 0.5% dex fee. Buy fills at
`price × (1 + slip + fee)`, sells at `price × (1 − slip − fee)`. Position
row is stamped with `stop_loss_price`, `liq_at_entry`, `tp_hit = [False × n]`.

## 4. Exit state machine (Engine._manage_one, evaluated per position/cycle)

Inputs refreshed from DexScreener: `price`, `liquidity`.

1. **Liquidity collapse** (ENFORCED): `liq < liq_at_entry × (1 − 60%)` → sell
   100% "liquidity collapsed".
2. **Stop family** (order of evolution):
   - hard stop: price ≤ `entry × (1 − 30%)`;
   - break-even: after ANY TP fires, stop ≥ entry (armed same cycle);
   - trailing moon bag: after ANY TP, stop ≥ `trailing_peak × (1 − 25%)`.
3. **Time stop** (ENFORCED): older than 180 min AND multiple < 1.10 → exit.
4. **TP ladder** (skipped if any full-exit above triggered):
   cumulative targets 50% @2x → 75% @4x → 100% @8x; levels already sold are
   marked in `tp_hit` JSON; a level with `frac_remaining ≤ 0` is just marked.

Between (1) and (2) sit two Helius-backed emergency checks (2026-12-27):
- **1b dev/whale sell**: at ENTRY a watch wallet is assigned from RugCheck's
  full report — token `creator` while holding supply > insider-flagged
  top-holder > largest top-holder (fields: `creator`/`creatorBalance`,
  `topHolders[].owner` + `insider` flag). Stored on the position
  (`watch_wallet`, `watch_wallet_since`). `Engine._manage_one` polls Helius
  at most every 60 s per position (`_watch_last_check`); an outgoing
  transfer of the held mint after `watch_wallet_since` ⇒ full exit
  "watch wallet sold (dev/whale exit)".
- **1c only-buys stall**: position older than
  `only_buys_no_sells_minutes` (5) with ZERO sells in m5+h1 while buys
  continue ⇒ exit "no sell-side activity … (possible sell-block)".
5. If nothing fired: persist `current_price`, `trailing_peak`, evolved stop.
6. After sells: `positions.realized_pnl += sell.pnl`; when
   `sold_fraction ≥ 0.999` → close row, `RiskManager.record_close()`, risk
   events → Telegram.

`trailing_peak = max(trailing_peak, price)` every cycle.

## 5. Risk state machine (RiskManager; persisted in `risk_state`)

- `bankroll = starting_bankroll_usd + realized_pnl`
- `peak_bankroll = max(peak, bankroll)`; `drawdown = (peak − bankroll)/peak`
- `can_enter` blocks in this order: drawdown ≥ 25% (KILL, sets
  `kill_switch_tripped=1`; clears flag on recovery) → daily pnl ≤
  −8% of bankroll → `now < cooldown_until` (loss-streak cooldown) →
  open positions ≥ 6 → post-fee-reserve floor.
- `record_close(pnl)` after each full exit: realized_pnl += pnl; peak update;
  daily pnl/trades update (rolled at UTC midnight via `daily_day` int);
  losses: `loss_streak += 1`, ≥ 5 → `cooldown_until = now + 120 min`;
  wins: streak reset; sets `kill_switch_tripped` from live drawdown.
- `position_size()` as in §3; `roundtrip_ok(cost%)` vs `max_roundtrip_cost_pct`.

## 6. Scoring formula (Scorer)

alpha = Σ weightᵢ × componentᵢ, clamped 0..100.

| Component | Weight | Normalization |
|---|---|---|
| safety | 40 | safety_score/100 (rejected ⇒ ≤ 0.25) |
| liquidity | 12 | log-ramp to $50k (1.0 at ≥ $50k), blended 70/30 with liq/mcap ratio /0.15 |
| volume | 16 | 45% vol24h ramp $100k + 25% vol5m ramp $2k + 30% buy pressure buys/(buys+sells) |
| holders | 10 | (50 − top10%)/40 clamped; 0.5 neutral when unknown (Solana) |
| momentum | 12 | (min(1, 1h%/30) + min(0.5, 5m%/10)) × 0.7 |
| social | 10 | 0.4 if links else 0, blended with narrative_score (weight `llm.narrative_weight` 0.6) or +0.2 neutral |

`_norm(v, target)` = clamp(log10(v/(target/2)) / log10(2)) — i.e. half credit
at target/2, full at target.

## 7. Safety checks & weights (SafetyChecker)

Every check: (name, status PASS/WARN/FAIL, weight 0..1, reason, source).
safety_score = Σ( PASS:w · WARN:w/2 ) / Σ(w over non-FAIL) × 100; FAIL cap 25.

| Check | Source | FAIL when (config key) | weight |
|---|---|---|---|
| lp_locked | RugCheck | LP% < 80 & reject_on_unlocked_lp | 1 |
| mint_authority | RugCheck | authority active & reject_on_bad_authority | 1 |
| freeze_authority | RugCheck | authority active & reject_on_bad_authority | 1 |
| risk:<name> | RugCheck | any danger-level risk & reject_on_danger_risk | 0 |
| risk:<name> warn | RugCheck | — (WARN) | 0.5 |
| insider_supply | RugCheck | insider flag & reject_insider (max_insider_pct 20) | 0 |
| bundled_supply | RugCheck | bundled flag & reject_bundled | 0 |
| honeypot_sim | Jupiter (SOL) / GoPlus (EVM) | sell fails or round-trip < 50% & reject_on_honeypot | 1 / 0 |
| taxes | GoPlus | buy > 10% or sell > 10% | 1 |
| holder_concentration | GoPlus | top10 > 35% | 1 |
| single_holder | GoPlus | top1 > 20% | 0 |
| dev_share | GoPlus | creator > 10% | 0 |
| contract_source | GoPlus | not verified (WARN only) | 0.5 |
| goplus/rugcheck no-data | — | — (WARN; forces WATCH via safety_data_ok) | 0.3 |
| flow_diversity | local | — (WARN; buys ≥ 10 with sells/buys < 0.2) | 0.4 |

## 8. Data store (SQLite, WAL)

| Table | Purpose | Key columns |
|---|---|---|
| reports | one row per evaluation | chain, address, symbol, decision, safety_score, alpha_score, narrative_score, strategy, reasons(JSON), checks(JSON) |
| trades | buy/sell records | side, size_usd, price_usd, pnl_usd (sells only), exit_reason, strategy, mode |
| positions | one per entry | entry/current price, stop_loss_price, trailing_peak, tp_hit(JSON), break_even, sold_fraction (of ORIGINAL, cumulative), closed, closed_at, exit_reason, realized_pnl, liq_at_entry |
| blacklist | rejects + cooldowns | chain, address, reason, until |
| risk_state | kv engine state | realized_pnl, peak_bankroll, daily_pnl, daily_day, daily_trades, loss_streak, cooldown_until, kill_switch_tripped, last_scan_ts, scan_requested |

Migrations: `_init` runs `CREATE TABLE IF NOT EXISTS` then idempotent
`ALTER TABLE ... ADD COLUMN` (OperationalError swallowed) — add new columns
THERE, not in application code.

## 9. External API contracts (verified live, December 2026)

**DexScreener** (no key):
- `GET /latest/dex/tokens/<comma-sep ≤30 addrs>` →
  `{pairs:[{chainId, dexId, pairAddress, baseToken{address,name,symbol},
  quoteToken, priceUsd, txns{m5,h1,h6,h24 each {buys,sells}},
  volume{h24,h6,h1,m5}, priceChange{m5,h1,h24}, liquidity{usd}, fdv,
  marketCap, pairCreatedAt(ms), info{socials[],websites[],imageUrl}}]}`
  — pick highest-liquidity pair per token.
- `GET /token-profiles/latest/v1`, `GET /token-boosts/latest/v1` →
  `[{chainId, tokenAddress, ...}]` (discovery seeds).

**RugCheck** (no key; optional X-API-KEY):
- `GET /v1/tokens/<mint>/report/summary` → `{tokenProgram, risks[{name,level,
  description,value}], score, score_normalised, lpLockedPct}`. levels:
  danger|warn. `/v1/tokens/new` → `[{mint,...}]` (discovery seed).
  `/v1/stats/trending` returns null — do not use.

**GoPlus** (no key):
- EVM `GET /api/v1/token_security/<chainId 1|8453|56>?contract_addresses=<addr>`
  → `{code:1, result:{"<lower addr>":{...}}}`. Values are FRACTION-STRINGS
  ("0.05" = 5%): buy_tax, sell_tax, creator_percent, holder_count,
  is_honeypot, cannot_sell, is_open_source, holders[{address,percent,
  is_locked}].
- Solana endpoint (`/api/v1/solana/token_security`) returned code 7012 on a
  test address — RugCheck is the Solana source of truth.

**Jupiter** (no key): hosts change — as of 2026-12-26 the primary is
`https://lite-api.jup.ag/swap/v1/quote?inputMint&outputMint&amount&slippageBps`
(legacy `https://quote-api.jup.ag/v6/quote` kept as fallback; the shared
client `src/sources/jupiter.py` tries both). Response:
`{outAmount, priceImpactPct(fraction string), routePlan, ...}` or 4xx
(`TOKEN_NOT_TRADABLE` etc.). Pre-graduation pump.fun mints have no route —
the honeypot sim falls back to a buys/sells heuristic and paper fills fall
back to the CPMM model.

**Helius** (key required, free tier): `GET
https://api.helius.xyz/v0/addresses/<wallet>/transactions?api-key=<KEY>&limit=25`
→ array of parsed txs `{type, timestamp, transactionError,
tokenTransfers[{mint, fromUserAccount, toUserAccount, tokenAmount}], ...}`.
Used for dev/whale-sell detection (`wallet_sold_token`: outgoing transfer of
the mint after a since-timestamp, type SWAP/TRANSFER, non-failed). Client:
`src/safety/helius.py`; shape verified live 2026-12-27.

## 10. LLM layer (src/llm/engine.py) — hardened against quota exhaustion

OpenAI-compatible chat client (`POST {base}/chat/completions`), default
Deepseek (`https://api.deepseek.com`, model `deepseek-chat`, temperature 0.3).
Disabled (no calls, no cost) when `DEEPSEEK_API_KEY` is absent.

**Call order in `_evaluate`:** strategy match runs BEFORE narrative — the
LLM is only asked about strategy-eligible candidates where it can change the
decision. Narrative results are cached per token (in-memory + reuse of a
recent `reports.narrative_score` row, `llm.cache_ttl_hours` = 6 h default),
so repeated scans never re-ask. Rationale fires once per actual entry and is
included in the Telegram trade alert.

**Quota protections (all in NarrativeEngine/LLMProvider):**
- Daily budget `llm.max_calls_per_day` (150) counts successful calls per UTC
  day (`risk_state.llm_calls_YYYYMMDD`); over budget ⇒ silent until midnight.
- Circuit breaker, ZERO HTTP when open:
  - 401/403 × `auth_failures_to_disable` (2) ⇒ `auth_disabled` until the key
    changes (env hot-reload rebuilds the engine, resetting the breaker);
  - 402 ⇒ `budget_exhausted` (provider balance), latched;
  - 429 ⇒ `cooling` for `rate_limit_cooldown_minutes` (60);
  - 5xx/timeouts ⇒ exponential backoff starting `transient_backoff_seconds`
    (30 s, doubling, 15 min cap); 5 consecutive ⇒ `cooling`.
  - `chat()` refuses calls inside the backoff window in ANY state; 200 resets
    all counters.
- State transitions log once, persist to the `llm_state` table (single row),
  and surface on the dashboard (`/api/status → llm_status`, LLM pill shows
  state + `calls/budget today` + reason tooltip).

**Contracts:** narrative (`json_mode`) input = compact candidate brief;
output `{narrative_score 0..1, hype_vs_organic organic|hype|discordant,
notes}`; unparseable ⇒ None (silent degrade). Rationale: 2–3 factual
sentences; never invents numbers.

## 11. Live scaffold & guard (src/execution/)

`LiveGuard.assert_live(family)` raises `LiveTradingRefused` unless
`ALLOW_LIVE_TRADING=true` AND `--i-understand-live` at startup AND the
chain's private key exists. `LiveExecutor.buy_solana` builds a Jupiter swap
transaction (quote → `POST /v6/swap`), then stubs at signing:
`NotImplementedError("live signing not implemented — scaffold only")`.
EVM path stubbed at router-call level. Engine catches NotImplementedError
and demotes to WATCH (never crashes the loop, never trades).

## 12. Dashboard (dashboard/server.py)

stdlib `ThreadingHTTPServer` on `0.0.0.0:8787` (`PORT` env override).
Single inline-CSS/JS page (works in sandboxed preview iframes; auto-refresh
10s). Endpoints: `GET /`, `/api/status`, `/api/reports?limit`,
`/api/positions`, `/api/trades?limit`, `/api/blacklist`; `POST /api/scan`
sets `risk_state.scan_requested=1` (consumed by the engine loop). No auth —
see `docs/AUDIT.md` § security.

Payload builders live in shared `json_payload(conn, path, qs)` and are
reused by the serverless functions (§13) — never fork the payloads.

## 13. Serverless cycle path (api/app.py + pyproject.toml) — Path A

The same codebase runs on Vercel as ONE Python backend Function (Flask,
WSGI, Fluid compute — requests run as threads on a warm instance).
Entrypoint: `[tool.vercel] entrypoint = "api.app:app"` in pyproject.toml;
vercel.json sets maxDuration 30 and excludes tests/docs/data from the
bundle. (The old per-file `api/*.py` model is DEAD — Vercel's current
Python runtime requires a single framework app; multiple `app` variables
fail the build with FLASK_ENTRYPOINT_NOT_FOUND.)

- `GET /api/cron-run` — the cycle trigger: validates `CRON_SECRET`
  (query `?secret=` takes precedence, then `x-cron-secret` header, then
  `Authorization: Bearer`) → single-flight locks (in-instance
  `threading.Lock` + DB `risk_state.cycle_lock_until` 90 s) so overlapping
  1-min pings return `{"skipped": true}` instead of double-buying →
  lazy-imports `Engine`, runs `run_cycle()` (digest → exits → scan) → JSON
  summary incl. LLM breaker state. `BOT_MAX_CANDIDATES` caps per-invocation
  discovery load. Engine is imported LAZILY so page/data requests never pay
  the import cost.
- `GET /` — the dashboard PAGE; `GET /api/{status,reports,positions,trades,
  stats,blacklist}` — shared `json_payload()`; `POST /api/scan` — friendly
  no-op (cloud scans are cron-driven); `GET /setup` — explains that cloud
  keys live in Vercel env vars.
- DB: `get_conn()` picks Turso when `TURSO_DATABASE_URL`/`TURSO_AUTH_TOKEN`
  are set (Vercel env vars); else SQLite at `BOT_DB_PATH` (Vercel default
  `/tmp/bot.db`, ephemeral — dev only). Triggered externally by cron-job.org
  every minute.
- Setup/keys: the /setup FORM exists only on the local dashboard; cloud
  secrets are Vercel environment variables (user-managed).
- GOTCHA: use `cfg()` (singleton) in request handlers — `load_config()`
  re-creates the Config on every call.

