# AGENTS.md — playbook for AI agents working on this repo

> Read this BEFORE changing anything. It encodes decisions, verified facts and
> mistakes already made once so you don't make them again. For human operators
> see `docs/RUNBOOK.md`; for reviewers see `docs/AUDIT.md`; for the system
> design see `docs/ARCHITECTURE.md`.

## 1. What this project is

A **paper-first meme-coin screener/trader** for Solana + EVM (ethereum, base,
bsc) with layered scam verification, 4 strategies, hard risk discipline, an
optional Deepseek narrative layer, Telegram alerts and a stdlib web dashboard.

Current status: **v0.1.0 foundation complete** (see `docs/CHANGELOG.md`).
Paper mode is fully functional end-to-end and tested. Live execution is a
deliberately unimplemented scaffold behind a hard guard.

## 2. Non-negotiables (do not weaken these, ever)

1. **Safety dominates alpha.** A rejected token's safety score is capped at 25
   so the alpha score can never rescue it. Never raise that cap to make more
   tokens pass.
2. **No verification data = no BUY.** Tokens without RugCheck (Solana) or
   GoPlus (EVM) data stay WATCH (`c.extra["safety_data_ok"]`). Do not bypass.
3. **Paper-first.** Do not implement live transaction signing/submitting unless
   the user explicitly asks in this conversation. Keep `LiveGuard` intact; any
   live path must call `guard.assert_live()` first.
4. **Risk gates are upstream of every entry.** Every new entry path must go
   through `RiskManager.can_enter()` and `position_size()`.
5. **Sells are fraction-OF-REMAINING.** `PaperBroker.sell(fraction=...)` and
   the TP ladder in `Engine._manage_one` both use this semantics; the broker
   converts to of-original. Do not change one side without the other.
6. **stdlib-first.** No Flask, no heavy deps for the dashboard; keep
   `requirements.txt` minimal (requests, pyyaml, python-dotenv).

## 3. Where things live (and what to touch for what)

| To change… | Edit… | Also update… |
|---|---|---|
| safety checks / thresholds | `src/safety/checker.py`, `config.yaml` (`safety:`) | `docs/AUDIT.md` claims, `tests/test_offline.py` if behavior changes |
| a new verification provider | new file in `src/safety/`, call it from `checker.py` | set `c.extra["safety_data_ok"]` appropriately |
| alpha scoring weights | `config.yaml` (`scoring:`) only | nothing (scorer reads config) |
| scoring formula | `src/scoring/scorer.py` | `docs/ARCHITECTURE.md` § scoring |
| strategies | `src/strategies/strategies.py` + `config.yaml` (`strategies:`) | register in `ALL_STRATEGIES`; engine auto-evaluates |
| discovery sources | `src/sources/discovery.py` `_collect_addresses()` + `config.yaml` (`discovery.sources`) | `docs/ROADMAP.md` if keyed feed |
| exits / TP ladder / moon bag | `config.yaml` (`exits:`) for params, `Engine._manage_one` for logic | `tests/test_offline.py` end-to-end expectations |
| risk rules | `config.yaml` (`risk:`) for params, `src/risk/manager.py` for logic | `docs/AUDIT.md` invariant list |
| Telegram messages | `src/notify/telegram.py` | — |
| LLM prompts / quota rules | `src/llm/engine.py` + `config.yaml` (`llm:`) | keep `tests/test_llm_hardening.py` green; breaker/budget/cache semantics documented in ARCHITECTURE §10 |
| performance stats / reports | `src/stats.py` + `reports/daily.py` | dashboard `/api/stats` uses the same module — never fork the math |
| slippage model | `src/execution/paper.py::estimate_slippage_pct` + `config.yaml` (`risk.slippage_*`) | AUDIT.md §5 item 1 if assumptions change |
| LLM prompts | `src/llm/engine.py` (`SYSTEM_NARRATIVE`, `SYSTEM_RATIONALE`) | `docs/ARCHITECTURE.md` § LLM |
| dashboard UI | the `PAGE` html string in `dashboard/server.py` | inline styles/JS only (preview sandbox: no external resources) |
| key entry / secrets UX | `dashboard/server.py` SETUP_FIELDS + `update_env` + `scripts/check_keys.py` | keys are masked everywhere; never log or echo values; blank=unchanged, clear-checkbox clears; **RESTART the dashboard process after any SETUP_FIELDS/PAGE change — it loads the page definition once at startup** (new fields invisible until restart; gotcha hit live 2026-12-29) |
| git push / PAT | `scripts/git_push.py` (reads GITHUB_PAT/GITHUB_REPO from .env) | token-bearing remote must be REMOVED after push (sanitized); PAT never printed; `.github/workflows/scan.yml` must stay secret-free (keys = repo secrets); **every primary push ALSO auto-mirrors into <GITHUB2_REPO>/Mem3rade/ when GITHUB2 keys are set (user decision: BOTH repos stay active) — a secondary failure must never fail the primary push; `--no-secondary` opts out; `--to-secondary` runs the mirror alone**; token lives in a TEMP clone deleted in finally; dry-run first |
| secondary repo | `GITHUB2_PAT` / `GITHUB2_REPO` (🔑 page + Config.secrets) | target repo keeps its own project; only Mem3rade/ folder replaced; NEVER paste either PAT in chat — setup page only |
| Turso / cloud DB | `src/db_remote.py` + `get_conn()` dispatch in `src/db.py` | backend switches ONLY on `TURSO_DATABASE_URL`+`TURSO_AUTH_TOKEN` env; Turso HTTP API is **/v2/pipeline ONLY** (no /v2/execute; integer args as JSON strings); `libsql://` must be rewritten to `https://`; `TursoError` subclasses `sqlite3.OperationalError` (catch-compatible); rows support BOTH dict and positional access; schema init must stay idempotent — it runs on both backends; local `data/bot.db` stays the run of record until cutover |
| serverless cycle | `api/app.py` (ONE Flask entrypoint) + `pyproject.toml` + `vercel.json` | Vercel Python runtime requires a SINGLE framework app named `app` — never add another `app` variable in api/ or the build fails (FLASK_ENTRYPOINT_NOT_FOUND); **Vercel installs deps from pyproject [project] dependencies (uv) when it exists — requirements.txt is silently ignored then; keep both in sync**; endpoint must stay CRON_SECRET-guarded; single-flight locks (threading + `cycle_lock_until`) prevent overlapping 1-min pings from double-buying; Engine imported lazily; use `cfg()` not `load_config()` in handlers; the import-failure self-diagnosis mode (raw WSGI app printing traceback + bundle listing) is the tool for any future FUNCTION_INVOCATION_FAILED |
| daily digest | `engine._daily_digest_if_new_day` | guard is DB-persisted (`digest_sent_YYYYMMDD`, set only on notifier success) — never go back to in-memory day tracking (breaks stateless serverless); tests must hard-disable the notifier |
| copilot entries | `BOT_ENTRY_MODE` env (dashboard 🔑 select: Hands-Free / Ask First) → `normalize_entry_mode()` in src/config.py (THE canonical resolver) → `engine._enter` + `notifier.send_opportunity_card/wait_for_approval` | human approves ENTRIES via 1-tap Telegram card; EXITS stay machine-enforced in BOTH modes; every card/poll failure is FAIL-CLOSED (no entry); unknown mode values fail CLOSED to ask; only taps from the configured chat id AND account are honored; exactly ONE running instance (getUpdates conflict); wait via `BOT_COPILOT_WAIT_SECONDS` (5–240s clamp); `bot.py --once` in ask-mode waits up to the wait seconds |
| telegram commands | `Notifier.poll_commands` + `Engine._handle_telegram_command` (drained in run_cycle + between sleep chunks) | `/status /positions /pause /resume /help`, owner-only (strict chat+from == configured chat id); ONE shared getUpdates offset (`_poll_updates`) for approval-waiter AND command drain — never two pollers; `/pause` blocks ENTRIES only (exits continue — NOT the kill switch); every handler exception is caught (bot never dies on a command) |
| held-token guard | `engine._manage_one` stage 1d + `rugcheck.parse.has_rugged_flag` + config `exits.emergency_exit_on.held_guard*` | Solana-only; throttled `held_guard_recheck_seconds` (300) per trade_id; exits on LP drop ≥ `held_guard_lp_drop_pts` (20), RUGGED flag, active authorities, Token-2022 danger; **missing/failed RugCheck data is NOT evidence — hold**; creator rug HISTORY stays pre-entry-only (never trips the guard); throttle dicts `_guard_last_check`/`_guard_last_lp` must be initialized wherever `Engine.__new__` harnesses are built (tests) |
| reports retention | `engine._prune_old_reports` on the `_daily_digest_if_new_day` UTC day roll | DELETE reports older than `bot.report_retention_days` (14 default, 0=off); trades/positions/risk_state NEVER pruned (experiment of record); runs once/day like the digest guard |
| brutal cost stack | `paper_costs:` config + `paper.py::_extra_costs/_venue_fee/_mev_extra` | fills charge tx fees (per chain), ATA rent (Solana buys), failed-tx allowance, MEV extra (buys), venue fee table (CPMM fallback only — real Jupiter routes already include pool fees); entry costs stored on `positions.entry_costs_usd` and allocated proportionally on partial exits; EVERY cost flows into pnl_usd |
| trial ledger | `/api/cron-run?ledger=trial` (ONE Vercel project, TWO cron-job.org jobs; X-Ledger header also accepted) + `trial:` section in config.yaml | `db.active_mode()` read per call; risk_state keys auto-prefixed `trial:` (set_risk/get_risk), rows stamped `mode='trial'`, stats/dashboard/API reads filtered; profile applied in `load_config()` from the yaml `trial:` block — trial NUMBERS are git tunables, NOT env (user law); the cron route flips `BOT_TRIAL_MODE` per invocation in try/finally and INVALIDATES the config singleton both ways (a rebuilt Config re-reads env — tests must pin os.environ, dict-level values die); dashboard/API accept `?ledger=trial` (page JS forwards QS on every fetch); gate law: `scripts/gate_report.py` reports, NEVER enables |
| DB backend pinning | `get_conn(path)` in src/db.py | EXPLICIT path → always local SQLite (tests); `BOT_DB_LOCAL=1` → process-wide local pin; ONLY bare `get_conn()` with TURSO_* env (or .env) goes cloud. Tests MUST use explicit paths or the pin — a leaked cloud connection in a test WRITES TO PRODUCTION |
| paper fill costs | `src/execution/paper.py::_fill_costs` + `src/sources/jupiter.py` | Jupiter hosts change — client tries lite-api then legacy v6; real-quote path must NOT add dex fee (pool fees are inside the route) |
| DB schema | `src/db.py` `_init` + the ALTER TABLE migration block | bump `docs/CHANGELOG.md`; never ship a breaking migration without the ALTER fallback |

## 4. Hard-won conventions (violating these = re-introducing fixed bugs)

- **LLM gates FAIL CLOSED** (S3ntinel LESSONS A-7): if the LLM ever becomes
  a gate (today it is narrative-only, a secondary signal), every failure
  mode (exception, timeout, unparseable output, unknown decision) must
  produce a VETO — never trade blind on an error.
- **Failures never masquerade as success; ONE canonical copy of any logic**
  (S3ntinel LESSONS A-8, their audit B6/B8): failing API paths return real
  error statuses (never 200-with-error-bodies); when two copies of logic
  appear, delete all but one and import the canonical module.
- **Secrets-in-docs scan gates every push** (`scripts/scan_secrets.py`,
  run by git_push.py and CI): credentials leak through committed DOCS.
  Values are never printed; rotate + redact, or `--allow-secrets` after
  human review.

- **`Config.get()` always uses the `default=` keyword** for defaults:
  `cfg.get("risk", "max_open_positions", default=6)`.
  `Config.get(*keys, default=None)` treats a third POSITIONAL arg as a key, not
  a default — this already produced silent `None`s and one crash. Verify with
  the AST scan in §6.
- **Fractions vs percents**: GoPlus returns fraction-strings (`"0.05"` = 5%).
  Convert at the parse boundary (`GoPlusClient.parse` does
  `v*100 if v<=1.0`). The checker works in PERCENT everywhere.
- **TP ladder `pct_of_position` is per-tranche** (50%/25%/25%), NOT cumulative.
  `_manage_one` computes cumulative targets itself and skips a level if
  `frac_remaining <= 0`.
- **Break-even must arm in the same cycle** as the TP sell (the `else` branch
  at the end of `_manage_one` re-raises the stop with the NEW tp_hit state).
  Fast markets leave no second cycle.
- **YAML is not a calculator**: `86400 * 7` parses as a STRING. Use literals
  (`604800`).
- **Git hygiene is a secret-protection invariant**: `.env` and `data/` are
  ignored by `.gitignore` and must STAY ignored (never `git add -f` them;
  never loosen the rules). `.env.example` must remain value-free. Before any
  push, re-verify: `git ls-files --others --exclude-standard | grep -E "\.env$|\.db"` → must print nothing.
- **`load_dotenv` MUST use `override=True`** (see `src/config.py`). With the
  default `override=False`, the empty-string placeholders in the shipped
  `.env` enter `os.environ` at first load and every later read keeps them —
  dashboard saves then appear to "not save / reset" (this shipped as a real
  bug on 2026-12-26). Never "simplify" it back.
- **Empty-string env values are values**: `TELEGRAM_BOT_TOKEN=` in .env means
  `os.environ["TELEGRAM_BOT_TOKEN"] == ""`, not unset. Truthiness checks
  (`bool(...)`) handle it — never use `is not None`.
- **Jupiter hosts move**: always go through `src/sources/jupiter.py`
  (lite-api.jup.ag/swap/v1 primary, quote-api.jup.ag/v6 fallback). Do not
  hardcode one host — the v6 host died mid-session on 2026-12-26.
- **Dashboard `/setup` writes `.env`** via `update_env()` — allowed keys are
  the SETUP_FIELDS allowlist; never extend it to arbitrary keys.
- **LLM calls go through NarrativeEngine only** (breaker + budget + cache).
  Never call `LLMProvider.chat` from engine/strategy code, and never add an
  LLM call inside a per-scan loop without going through `narrative()`'s
  cache guards — that is how a key gets exhausted.
- **Tests NEVER send real notifications**: every test constructing a
  `Notifier` must set `notifier.enabled = False` immediately (once, on
  2026-12-27, offline tests texted the operator's real Telegram because the
  key had just been configured). Same rule for any future alerting channel.
- **Never log secret-bearing URLs**: requests exceptions embed full URLs
  (Telegram bot token lives in the URL path). Scrub with
  `str(e).replace(token, "***")` before logging — see `Notifier.send`.
- **No-data WARNs still count as unverifiable**: returning early with a WARN
  from `_check_solana`/`_check_evm` is allowed ONLY if
  `c.extra["safety_data_ok"] = False` is set, which forces WATCH.
- **sqlite3.Row**: use `row["col"]`; scalar queries use `fetchone()[0]`.
- **Logging**: use `from .log import logger`; never log secrets (keys, tokens).
- **DB path**: `data/bot.db` (gitignored). Tests create their own DBs in
  `data/` — clean them up.

## 5. How to verify your changes (do ALL of it before claiming done)

One command runs compileall + all suites + AST scan + secrets scan:
```bash
python scripts/verify_all.py        # add --live for one real bot.py --once
```
Individual steps (source of truth):
```bash
cd /home/user/memecoin-bot
python -m compileall -q src dashboard bot.py tests api   # 1. compiles
python tests/test_offline.py                          # 2. end-to-end offline (no network)
python tests/test_emergency_exits.py                  # 3. dev-sell/stall exits (stubbed Helius)
python tests/test_llm_hardening.py                    # 4. LLM breaker/budget/cache
python tests/test_db_remote.py                        # 5. Turso shim + backend dispatch (mock server)
python tests/test_vercel_app.py                       # 6. Vercel Flask entrypoint (offline, test client)
python tests/test_duplicate_guard.py                  # 7. no two concurrent positions on one token
python tests/test_token2022_gate.py                   # 8. Token-2022 extension gate
python tests/test_copilot.py                          # 9. copilot cards + fail-closed
python tests/test_scan_secrets.py                     # 10. secrets-in-docs scanner
python tests/test_held_guard.py                       # 11. held-token guard (LP/rug/authority exits, data-gap hold)
python tests/test_telegram_commands.py                # 12. /pause /resume /status /positions (owner-only)
python tests/test_retention.py                        # 13. reports retention pruning
python tests/test_cost_stack.py                       # 14. brutal cost stack math + min-order gate
python tests/test_trial_ledger.py                     # 15. trial ledger isolation (trial: prefix, mode rows)
python tests/test_sentinel_checks.py                  # 16. holder evidence + unverified-blocks law
python bot.py --once                                  # 17. one REAL scan (hits live APIs)
# 4. config.get misuse scan (must print nothing):
python - <<'EOF'
import ast, pathlib
for f in pathlib.Path(".").rglob("*.py"):
    if "test" in str(f): continue
    try: tree = ast.parse(f.read_text())
    except Exception: continue
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
           and node.func.attr == "get" and len(node.keywords) == 0 \
           and len(node.args) >= 3 and isinstance(node.args[-1], ast.Constant):
            print(f"BAD DEFAULT {f}:{node.lineno} {ast.unparse(node)[:90]}")
EOF
```

Expected offline test outcome: BUY → TP1 at 2.2x (50% sold, break-even armed)
→ TP2 at 6x (75% sold) → trail closes moon bag on fade → realized pnl > 0 →
kill switch blocks entries after forced losses. If your change alters these
semantics INTENTIONALLY, update the test AND `docs/CHANGELOG.md`.

## 6. Verified environment facts (don't re-discover)

- Python 3.13 runtime in the sandbox; `requests`, `pyyaml`, `python-dotenv`
  are the only deps; installed via pip on demand (not persisted between
  sessions — reinstall if imports fail).
- Network works for: DexScreener (`api.dexscreener.com`), RugCheck
  (`api.rugcheck.xyz`), GoPlus (`api.gopluslabs.io`), Jupiter
  (`quote-api.jup.ag`). **Cloudflare-blocked for plain HTTP**: pump.fun,
  GMGN unofficial endpoints. Public Solana RPC blocks
  `getTokenLargestAccounts` — use RugCheck/Helius for holder data.
- RugCheck `/v1/stats/trending` returns null — use `/v1/tokens/new` +
  `/report/summary`. GoPlus Solana endpoint returned code 7012 on a test
  address — RugCheck is the Solana source of truth.
- Dashboard port 8787 (`0.0.0.0`); `PORT` env overrides.

## 7. Priority backlog for a new agent

See `docs/ROADMAP.md` for the full list with acceptance criteria. Top three:
(1) nothing — paper-validate first; (2) dev-sell / no-sells emergency exits
need a wallet-activity feed; (3) copy_trade needs a smart-money feed
(Helius webhooks). Do NOT start with live execution.

## 8. Things already deliberately NOT done

- Live signing/submitting (stubbed with `NotImplementedError`, guarded).
- Dev-sell and only-buys emergency exits (config-declared, marked RESERVED).
- Holder-count / unique-buyer soft checks (config-declared, RESERVED).
- Backtesting, X/Reddit/Telegram alpha ingestion, dashboard auth (ROADMAP).
