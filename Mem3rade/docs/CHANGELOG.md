# CHANGELOG

Format: keep-an-ansible-style, newest first. Dates are UTC.

## Unreleased (2026-12-31, later) — TRIAL RUN 1: ONE bot restarts at $100

### Changed
- **Fresh start, ONE engine (user law — no second anything):** the same
  bot, same Vercel project, same cron URL restarts with the disciplined
  $100 profile: starting_bankroll_usd 100, risk 6%, position cap 20%
  (~$20), max 3 open, Hands-Free, brutal cost stack + S3ntinel holder
  gates + min-order $10. Run state zeroed; `risk_state.run_epoch_ts` set
  (2026-12-31 11:11 UTC → 14-day run ends ~Jan 14); stats are epoch-
  filtered so the new run reads clean while old rows stay for the
  restraining-vs-discipline comparison.
- **$1,000 control RETIRED** with its frozen record: 72 closed, 36% WR,
  PF 1.03, +$15.18, peak $1,049.69 (record scrubbed of 42 accidental test
  rows — DB hygiene law in IMPROVEMENTS.md).
- **Dual-ledger machinery reverted same day** (BOT_TRIAL_MODE, ?ledger=
  trial, trial:-prefixed state, mode-filtered reads) — "trial" is the
  name of this run, not a mode. Kept: cost stack, S3ntinel checks,
  gate_report (now run-epoch based), DB local-pinning fixes, and the CI
  suite-list indentation fix (3 suites had silently never run in CI).
- `require_sell_route: warn` documented in config.yaml — "block" would
  reject every pump.fun bonding-curve candidate (Jupiter can't quote
  pre-graduation mints); discipline comes from cost stack + holder gates
  + held-guard instead.

## Unreleased (2026-12-31) — brutal cost stack, $100 trial ledger, S3ntinel checks

### Added
- **Brutal cost stack** (`paper_costs:` in config.yaml): per-fill chain tx
  fees (Solana $0.25 / base $0.10 / eth $3 / bsc $0.20), ATA rent on Solana
  buys, 5% failed-tx allowance, buy-side MEV +0.30%, venue fee table for
  the CPMM fallback path. Entry costs persist on positions
  (`entry_costs_usd`, ALTER-migrated) and are allocated proportionally
  across partial exits; each sell pays its own exit fee. Everything hits
  `pnl_usd` — the paper bankroll now bleeds exactly like real money.
- **Min-order law**: `risk.min_order_usd` (10) — fee-eaten sizes refused.
- **Trial ledger — ONE project, TWO cron jobs**: `/api/cron-run?ledger=trial`
  (or X-Ledger header) flips a single invocation into the isolated $100
  ledger (env flip + config rebuild + restore; `trial:`-prefixed state,
  `mode='trial'` rows, separate locks). No second Vercel project (user
  decision): control cron URL unchanged; trial numbers live in the
  `trial:` yaml section; a temp-yaml test proves the profile follows the
  file. Dashboard/API accept `?ledger=trial` (page JS forwards it) so both
  ledgers are watchable on the same deployment.
- **S3ntinel-derived checks**: RugCheck topHolders concentration
  (top10 ≥75 FAIL / ≥55 or top1 ≥20 WARN / unavailable WARN) and the
  "unverified blocks" law (`safety.require_sell_route`: unknown exit route
  ⇒ block in strict/trial mode, warn in control).
- **scripts/gate_report.py**: epoch-aware micro-live pilot gate report
  (14d / 50-100 trades / positive expectancy after costs / PF ≥ 1.15) —
  instrumentation only, enables nothing.
- **DB isolation law**: explicit `get_conn(path)` always opens that local
  file; `BOT_DB_LOCAL=1` pins a process local (tests) — Turso env keys can
  no longer hijack named test DBs after the .env gained TURSO_* keys.
- Tests: +3 suites (cost_stack 7, trial_ledger 5, sentinel_checks 6) →
  **16 suites** in CI + verify_all, ALL PASS. test_vercel_app/test_copilot
  hardened against env leakage (BOT_DB_LOCAL pin, BOT_ENTRY_MODE pop).

## Unreleased (2026-12-29, later still) — held-token guard, Telegram commands, retention

### Added
- **Held-token guard (IMPROVEMENTS P1-1)** — periodic RugCheck re-parse of
  OPEN Solana positions, throttled to one check per
  `held_guard_recheck_seconds` (300) per trade_id. Emergency-exits on:
  LP-locked drop ≥ `held_guard_lp_drop_pts` (20) vs baseline, RUGGED flag,
  newly-active mint/freeze authority, Token-2022 danger. Missing data is
  never treated as a rug. Exit reasons "guard: …" + Telegram `risk_event`.
  `rugcheck.parse` gained `has_rugged_flag` ("rugged" name match, excluding
  creator *history*). New config keys under `exits.emergency_exit_on`.
- **Telegram command receiver (IMPROVEMENTS P1-4)** — `/status /positions
  /pause /resume /help`, owner-only (chat+from strict check). Shared
  getUpdates offset (`Notifier._poll_updates`) between the approval waiter
  and command drain — no polling conflicts. Locally the loop sleeps in ~5s
  chunks and drains commands continuously (instant); cloud polls once per
  cron cycle (≤ ~1 min latency). `/pause` blocks new ENTRIES while exits
  keep running (NOT the kill switch).
- **Reports retention (IMPROVEMENTS P2-1)** — on each UTC day roll, reports
  older than `bot.report_retention_days` (default 14; 0 = keep all) are
  deleted; trades/positions/risk_state are never pruned. Protects the Turso
  free tier from unbounded growth (~3–5k report rows/day).
- Tests: test_held_guard.py (7), test_telegram_commands.py (6),
  test_retention.py (5) → **13 suites** in CI + verify_all, ALL PASS.
  (test_copilot/test_offline/test_emergency_exits harnesses updated for the
  new signatures/state; no behavior change.)

## Unreleased (2026-12-29, even later) — trading modes configurable on the dashboard

### Added
- **Trading mode selector on the 🔑 setup page** — new field
  `BOT_ENTRY_MODE` rendered as a dropdown: **Hands-Free** ("trades on its
  own") vs **Ask First** ("every buy needs your ⚡ tap on Telegram") —
  human names per the S3ntinel UX research (protective language, no
  jargon). Plus `BOT_COPILOT_WAIT_SECONDS` (numeric, 10–240, engine clamps
  5–240). Both flow as env vars → local dashboard saves to .env (engine
  hot-reload picks it up within one cycle); cloud: set the same vars in
  Vercel + Redeploy.
- **`normalize_entry_mode()` in src/config.py** — THE canonical resolver
  (single copy per AGENTS law): engine, dashboard payload and api all call
  it. Aliases accepted (autopilot/copilot/handsfree/askfirst…); UNKNOWN
  values FAIL CLOSED to "ask" (a typo makes the bot ASK, never silently
  trade); empty = auto (yaml fallback). Engine reads env first, yaml
  `bot.entry_mode` fallback (default auto — behavior unchanged).
- **Dashboard UX** — setup page: select preselects the active mode; new
  NON_SECRET_FIELDS rule shows real values for settings (mode) while
  credentials stay masked; main dashboard stats grid gained an Entries
  pill (ASK FIRST / HANDS-FREE) fed by `/api/status:entry_mode`; the
  cron-run JSON reports `entry_mode` too.
- **tests/test_dashboard_modes.py** — select rendering + preselection,
  password fields unaffected, masking rules, update_env save/clear
  round-trip (real .env backed up/restored; load_dotenv lingers-in-os.environ
  gotcha handled), status payload. CI list + verify_all updated (10 suites).

## Unreleased (2026-12-29, late night) — S3ntinel adopt-now trio SHIPPED

### Added
- **Copilot mode (1-tap Telegram Opportunity Cards)** — `bot.entry_mode:
  autopilot (default) | copilot` + `bot.copilot_wait_seconds: 45`. In
  copilot, every entry that passes ALL gates sends a card (symbol/chain/
  strategy/alpha/safety/mcap/liq/size/full exit plan) with ⚡ Approve /
  ✕ Dismiss buttons; approved ⇒ entry, dismissed/timeout ⇒ WATCH, any
  Telegram failure ⇒ FAIL-CLOSED no-entry. Poll security: only callbacks
  from the configured chat id AND account are honored (stranger/group/
  forwarded taps ignored — tightened after test 6 caught the weak `in`
  check). Exits stay machine-enforced in BOTH modes (S3ntinel LESSONS A-1,
  behavioral-finance grounded). Covered by tests/test_copilot.py (7
  scenarios). NOTE: exactly ONE running instance (getUpdates conflict).
- **CI quality gate** — `.github/workflows/ci.yml` on push+PR: compileall,
  9 offline test suites, AST config.get scan, secrets-in-docs scan.
  SECRET-FREE by design (event-triggered Actions is reliable; scheduling
  stays banned). S3ntinel LESSONS A-2.
- **`scripts/scan_secrets.py`** — secrets-in-docs scanner (6 high-
  confidence shapes: credentialed DB URLs, sk-, Telegram bot tokens,
  GitHub PATs, AWS AKIA, Slack xox). Reports file+pattern+COUNT only,
  never values. Wired into `git_push.py` as a push preflight (both push
  paths; `--allow-secrets` after human review) and CI. Covered by
  tests/test_scan_secrets.py (5 scenarios, fake shapes only).
- **`scripts/verify_all.py`** — one-command verification (compileall + 9
  suites + AST scan + secrets scan; `--live` adds one real cycle).
  AGENTS §5 rewritten around it (10 steps + live).
- **AGENTS hard-won laws** — LLM gates FAIL CLOSED; failures never
  masquerade as success + ONE canonical copy of any logic; secrets-scan-
  gates-push convention.

## Unreleased (2026-12-29) — secondary-repo drill + both-repos-active

- **Secondary-repo push ("the drill", generalized): `git_push.py
  --to-secondary [--dry-run]`** — copies the tracked project into
  `<GITHUB2_REPO>/Mem3rade/` of a repo that already has its own project
  (only that folder is replaced; target history untouched). Token comes
  from `GITHUB2_PAT` (new 🔑 page fields + Config whitelist), lives only in
  a TEMP clone deleted in `finally`, is never printed. Dry-run does
  clone+copy+stage and pushes nothing (61-file staging verified against
  the primary repo as target).
- **BOTH-REPOS-ACTIVE default (user decision)** — every primary push now
  AUTO-mirrors into `<GITHUB2_REPO>/Mem3rade/` when GITHUB2 keys are set
  (`--no-secondary` opts out); secondary failure/warning never fails the
  primary push (SystemExit + Exception both caught — tested with an
  invalid token). `check_keys.py` gained a GITHUB2 row (preflight: repo
  exists + push permission). Until the user pastes GITHUB2_PAT/GITHUB2_REPO
  on the 🔑 page, pushes report "secondary repo not configured".
- **Token-2022 dangerous-extension gate** (`reject_token_2022_danger`,
  default ON) — RugCheck risks scanned for transfer fee/hook, permanent
  delegate, pausable, non-transferable, default-frozen; covered by
  `tests/test_token2022_gate.py` (3 scenarios). WHY + full backlog:
  **docs/IMPROVEMENTS.md** (DYOR: Turso free overages DISABLED ⇒ DB blocked
  if limits blown; Vercel Hobby 4 CPU-hrs/mo Active CPU ⇒ dashboard refresh
  10s→30s, maxDuration 30→120s).

## Unreleased (2026-12-29, night) — learned from S3ntinel (sibling repo study)

### Added
- **docs/S3NTINEL_LESSONS.md** — full read-only study of
  `Odwumawura/S3ntinel` (charter, execution-mode audit, ops truth-check,
  competitive analysis, playbook, psychology research, engine package).
  Adopt-NOW list: Copilot 1-tap Telegram cards (exits stay machine-
  enforced), Actions CI gate (event-triggered ≠ scheduling), docs/secret
  pattern scan in git_push, cycle telemetry rows, verify_all.py, fail-
  closed LLM-gate law, API-honesty + single-canonical-copy rules.
  After-n≥30 list: R-multiple journaling, ATR-aware sizing, market-regime
  capital shield, contradiction checks, JournalLearner (PROPOSED→ADOPTED
  with sample-size gates). Owner action flagged: rotate S3ntinel's Neon
  password (DSN sits in that repo's docs).

## Unreleased (2026-12-29, later) — CUTOVER COMPLETE: cloud-only live

### Achieved
- **First mirror landed in `Odwumawura/S3ntinel`** (user configured
  GITHUB2 keys on the 🔑 page): dry-run (63 files staged) → real push →
  verified via API — S3ntinel's own project (PROJECT_CHARTER, Procfile,
  render.yaml, run_s3ntinel scripts, engine/genesis dirs) untouched at
  root; Mem3rade/ folder holds the full snapshot; latest commit touches
  only Mem3rade/. Both repos active from here on: every primary push
  auto-mirrors.
- **cron-job.org → Vercel cycle CONFIRMED WORKING** (user fixed a secret
  MISMATCH — special characters in the query-string secret; URL-encoding /
  alphanumeric secrets are the fix). Verified objectively: `last_scan_ts`
  advancing minute-over-minute on mem3rade.vercel.app + reports populating
  in Turso.
- **Run topology switched to CLOUD ONLY** (user decision): local loop
  stopped permanently (restart only if the user asks). Run-2 archived to
  `data/archive/paper-run-2-20261229.db` (+wal/shm): 1,053 reports / 15
  positions / 29 trade rows; final 14 closed, 3 wins (21%), realized
  −$102.47, 1 position left open (REKT) — frozen in the archive, local
  experiment ends as-is. The local dashboard stays up for browsing run-2
  history + the /setup keys page.
- Temporary `debug=1` cron diagnostic REMOVED (kept: unset-vs-mismatch 403
  detail).

## Unreleased (2026-12-29) — duplicate-entry risk gate (before cloud trading starts)

### Decisions (user-selected via ask_user)
- **Run topology: CLOUD ONLY.** Once cron-job.org drives the Vercel bot, the
  local loop is no longer restarted; the Turso cloud DB becomes the single
  experiment of record. Local run-2 (data/bot.db) is preserved as-is for
  later analysis. Until the user confirms the cron works, the local loop
  keeps running as the fallback.
- **Repo visibility: PRIVATE** (user decision). NOTE: the fine-grained PAT
  lacks the Administration scope to change visibility via API (PATCH /repos
  → 403) — the user flips it manually in GitHub UI (Settings → Danger Zone).

### Added
- **Duplicate-position guard in `Engine._enter`** — a BUY is refused with
  `risk gate: duplicate position already open` when an OPEN position on the
  same chain+address exists. Seen live in run-2 (2026-12-29): "Max" was
  entered twice within seconds — nothing checked concurrent same-token
  exposure. This is a risk-management gate (exempt from the n≥30 tuning
  freeze), shipped BEFORE the cloud cron starts trading so the fresh Turso
  run has it from trade #1.
- **`tests/test_duplicate_guard.py`** — control enter (different token →
  BUY), duplicate refuse (same chain+address → WATCH, no new position/
  trade rows), chain-identity check (same address string on another chain
  → allowed). AGENTS verification list updated.

## Unreleased (2026-12-28, night) — CLOUD LIVE: Turso runtime fixes + self-diagnosing entrypoint

### Achieved
- **mem3rade.vercel.app is live and fully serving**: dashboard, /setup
  explainer, all 6 data APIs, and the CRON_SECRET-guarded `/api/cron-run`
  (403 without secret) — on the Turso cloud DB (schema auto-created on
  first request). User set `TURSO_DATABASE_URL` + `TURSO_AUTH_TOKEN` in
  Vercel env vars themselves. Remaining: `CRON_SECRET` check + cron-job.org
  1-min GET.

### Fixed (debugged LIVE via the self-diagnosing entrypoint — see Added)
1. **Vercel installs deps from pyproject.toml (uv) when it exists —
   requirements.txt is silently ignored.** Our pyproject had only
   `[tool.vercel]` → zero deps installed → every route 500'd
   `FUNCTION_INVOCATION_FAILED` (import of `flask` failed). Fix: full
   `[project]` table (name/version/requires-python/dependencies) +
   `[tool.uv] package = false` + committed `uv.lock`. requirements.txt kept
   for local/Actions; SYNC WARNING comment in both files.
2. **`libsql://` scheme unsupported by `requests`** — Turso hands out
   `libsql://` URLs; the shim now rewrites to `https://` (same host) in
   TursoConn.__init__ (also `wss://`).
3. **Turso platform exposes ONLY `POST /v2/pipeline`** — `/v2/execute`
   returns 404 `route not found`. execute() now sends one self-contained
   pipeline (execute + close op, no baton continuity). Integer args are
   JSON **strings** per Hrana v2 (floats are numbers).
4. **`TursoError` now subclasses `sqlite3.OperationalError`** — the `_init`
   migration loop (`except sqlite3.OperationalError: pass` for duplicate
   columns) works transparently on the remote backend.
5. **`TursoRow` (dict subclass) supports BOTH dict and positional access** —
   `row[0]` (used by src/stats.py) worked on sqlite3.Row, crashed with
   KeyError on plain dicts.

### Added
- **Self-diagnosing entrypoint**: `api/app.py` wraps ALL imports; on import
  failure `app` becomes a raw WSGI app whose every route returns the real
  traceback + bundle listing (root/src/dashboard). This converted an opaque
  `FUNCTION_INVOCATION_FAILED` into a one-curl diagnosis (found bug #1).
  Data routes also surface `error_type` + short message in 500 bodies
  (full trace to stdout logs).
- `tests/test_db_remote.py` updated: libsql→https rewrite, pipeline-only
  mock (matches real platform), TursoError-as-OperationalError assertion,
  positional row access.

### Docs
- AGENTS.md serverless row: pyproject-wins-deps lesson + self-diagnosis
  tool; pyproject/requirements SYNC WARNING comments.

## Unreleased (2026-12-28, evening) — Vercel build fix: ONE Flask entrypoint

### Fixed
- **Vercel runtime 500 `FUNCTION_INVOCATION_FAILED` on EVERY route** (build
  green, `/`, `/setup`, all APIs crashed instantly): the deployed function
  bundle did not carry the project modules even though the BUILD imports
  the entrypoint in the full repo successfully. Repro'd offline with the
  excluded-bundle layout (worked — code fine), so the cause was the bundle
  contents. Fix: `includeFiles` `{src/**,dashboard/**,config.yaml}` in the
  functions config (includeFiles/excludeFiles are mutually exclusive —
  excludeFiles dropped). Lesson mirrored in DEPLOY.md code map.
- **Vercel build failure `FLASK_ENTRYPOINT_NOT_FOUND`** — the current Vercel
  Python runtime builds backend projects as ONE framework app; our 8 raw-ASGI
  `api/*.py` files (plus dashboard/server.py's `Handler`) were detected as 9
  competing entrypoints and the build refused to pick. Verified against
  vercel.com docs (frameworks/backend/flask): only Flask (WSGI) / FastAPI
  (ASGI) instances named `app` are accepted; entrypoint auto-locations are
  app.py/index.py/server.py/main.py in root+src/+app/, custom via
  `[tool.vercel] entrypoint` in pyproject.toml.

### Changed
- **Consolidated `api/` into ONE Flask app** (`api/app.py`) — routes `/`
  (dashboard page), `/setup` (cloud explainer — keys live in Vercel env
  vars, no key form), the 6 data APIs (shared `json_payload()`), `POST
  /api/scan` (friendly no-op: cloud scans are cron-driven), and `GET
  /api/cron-run` (CRON_SECRET-guarded cycle). Deleted api/_lib.py + the 8
  thin endpoint files (build ambiguity source).
- **`pyproject.toml`** — declares `[tool.vercel] entrypoint = "api.app:app"`.
- **`vercel.json`** — functions key is the entrypoint FILE (`api/app.py`):
  maxDuration 30 + `includeFiles` `{src/**,dashboard/**,config.yaml}`
  (runtime-bundle fix — see Fixed below; data/ is NOT bundled, which also
  keeps the local DB out of the cloud bundle).
- **`requirements.txt`** — added `flask>=3.0.0` (entrypoint-only dep; local
  dashboard still runs on stdlib http.server, unchanged).
- **`src/db.py get_conn()`** — `BOT_DB_PATH` env override for the local-file
  fallback; `api/app.py` defaults it to `/tmp/bot.db` (serverless has no
  writable project dir; real deployments use Turso and never hit this).
- Handler uses `cfg()` (singleton) not `load_config()` (re-creates Config
  per call) + a same-instance `threading.Lock` alongside the DB
  `cycle_lock_until` lock (Fluid compute runs requests as threads on one
  warm instance; DB lock covers cross-instance overlap).

### Added
- **`tests/test_vercel_app.py`** — 8 offline scenarios via Flask test
  client: page + no-store, cloud /setup explainer, all 6 data endpoints,
  POST /api/scan no-op, secret gate (absent/wrong/precedence/unset ⇒ 403),
  single-flight lock ⇒ `{"skipped": true}` with proof Engine was NEVER
  imported, 404s. AGENTS verification list now has 6 test commands.

## Unreleased (2026-12-28, later) — Path A build: Vercel + Turso + cron-job.org

### Decision
- **Deployment path A chosen via user selection** after DYOR killed the
  GitHub-Actions scheduler idea (platform-side delays of hours, dropped
  runs). Architecture: cron-job.org 1-min GET → Vercel function runs ONE
  engine cycle → Turso cloud libSQL DB → hosted dashboard reads the same
  DB. All free tier. `docs/DEPLOY.md` rewritten around Path A; Actions
  scan.yml demoted to a screening/alerting fallback only.

### Added
- **`src/db_remote.py`** — sqlite3-compatible Turso client speaking
  Hrana-over-HTTP v2 with plain `requests` (zero new dependencies):
  `execute` (dict rows), `executescript` (pipeline; PRAGMA swallowed),
  autocommit-compatible `commit()`, arg encode/decode (null/int/float/
  bool/text/blob), `make_turso_conn()` with SELECT-1 sanity check.
- **Backend dispatch in `src/db.py:get_conn()`** — when
  `TURSO_DATABASE_URL` + `TURSO_AUTH_TOKEN` are set ⇒ Turso cloud DB;
  otherwise the local SQLite file, unchanged. Schema init runs on both
  (idempotent). Local run of record (data/bot.db) is untouched until the
  user pastes Turso keys on the 🔑 page.
- **`src/engine.py:run_cycle()`** — one full cycle (digest → manage exits →
  scan → last_scan_ts) extracted from the loop; shared by the local loop,
  `bot.py --once`, and the serverless endpoint.
- **Daily digest made DB-guarded** (`risk_state: digest_sent_YYYYMMDD`,
  confirmed on notifier success) — exactly-once per UTC day even on
  stateless serverless where the old in-memory `_digest_day` would fire
  every invocation. Local behavior unchanged.
- **Vercel functions** — `api/_lib.py` (ASGI bootstrap reusing dashboard
  payload builders) + `api/cron-run.py` (CRON_SECRET-guarded, single-flight
  lock `cycle_lock_until` in DB so overlapping 1-min pings never double-buy;
  caps candidates per invocation via BOT_MAX_CANDIDATES) + thin endpoints
  `dashboard.py` (the page) and `status/reports/positions/trades/stats/
  blacklist` (read APIs). `dashboard/server.py` payload builders refactored
  into shared `json_payload()` (local server routes unchanged).
- **`vercel.json`** — 30 s function cap, `/` → dashboard rewrite,
  `/api/scan` → cron-run rewrite.
- **`tests/test_db_remote.py`** — 6 scenarios against an in-process MOCK
  Turso server (no network/account): connectivity+arg round-trip, dict-row
  cursor API, PRAGMA swallow, executescript pipeline, provider-error
  surfacing, and get_conn backend dispatch both ways. ASGI smoke: dashboard
  page, /api/status, /api/stats, cron-run 403 on wrong secret, 404 unknown.

### Docs
- DEPLOY.md fully rewritten: Path A architecture diagram, code map, 5-step
  cutover checklist (Turso → 🔑 page → Vercel → cron-job.org), two-DB
  warning (local file DB vs shared cloud DB — don't run both on one DB),
  Actions demoted to fallback, cheat-sheet updated.
- README deployment pointer now names Path A (Vercel+Turso+cron-job.org).

## Unreleased (2026-12-28) — free-tier deployment path

### Fixed
- `Config.secrets` whitelist was missing the new `GITHUB_PAT`/`GITHUB_REPO`
  keys — dashboard saved them to .env but nothing could READ them
  (check_keys showed "missing"). Lesson mirrored in AGENTS: new SETUP_FIELDS
  entries MUST also be added to Config.secrets.

### Added
- **GitHub PAT + repo fields on the 🔑 keys page** (hidden like all keys:
  password inputs, masked status, allowlisted write path to .env). Never
  logged, never committed, never sent back unmasked.
- **`scripts/git_push.py`** — pushes the repo using the PAT from .env; the
  token-bearing remote exists ONLY during the push and is removed
  afterwards (sanitized); token never printed; preflights repo existence +
  push permission via the GitHub API; auto-sets repo-local git identity.
- **`check_keys.py` GITHUB row** — validates the token (GET /user), the
  repo (GET /repos/{repo}), and reports push permission explicitly.
- **`.github/workflows/scan.yml`** — free-tier cloud scanner: GitHub Actions
  cron every 15 min runs `python bot.py --once` (exits + one cycle); the
  SQLite paper DB persists between runs via actions/cache
  (restore → run → save-back); keys come from repo secrets (workflow file
  contains none); concurrency-serialized. Tracked by git, secret-free.
- **`docs/DEPLOY.md`** — the full free-tier plan: Phase 1 (Actions cron,
  active) and Phase 2 (Turso DB + Vercel serverless + external 1-min cron
  + hosted dashboard); cost notes (private repo ≈ 1.4k of 2k free
  Actions-minutes at */15; public = free); what was deliberately NOT done
  (live trading on shared infra; secrets outside secrets stores).

## Unreleased (2026-12-27, live-fire fixes)

Operator's Telegram screenshots validated the whole chain live (TP ladder →
moon-bag trail alerts; dev/whale exits fired on CLAVICULAR and WORK within
minutes) and exposed three fixes:

### Fixed
- **Test suites texted real Telegram** (duplicate BUY MOON / SELL WATCH
  alerts): offline tests constructed a live Notifier once keys were set.
  Tests now hard-disable the notifier (`enabled=False`); AGENTS convention
  added.
- **Falling-knife buy (WRAW, −53.7% 1h, $19.5k mcap)**: bonding_curve had no
  mcap floor and no crash guard. Added `min_market_cap_usd: 50000` +
  `max_1h_drawdown_pct: -15` to bonding_curve and migration (qualitative
  safety gates, NOT alpha tuning — the n≥30 tuning rule still stands).
  Verified: a WRAW-shaped candidate is now rejected by every strategy.
- **Bot token leaked into logs via requests exception URLs** (transient SSL
  failure printed the full Telegram URL). `Notifier.send` now scrubs the
  token before logging; AGENTS convention added.

## Unreleased (2026-12-27, later)

### Added — keys live + P0 #1 emergency exits
- **All three operator keys validated live**: Deepseek (key valid), Telegram
  (bot @radikal_order_bot, chat id auto-discovered, test message sent),
  Helius (RPC healthy). Bot hot-reloaded them without restart; first real
  LLM narrative call happened through the hardened pipeline (1 of 150 daily
  budget — strategy gating + cache keeping the rest at zero).
- **Dev/whale-sell emergency exits** (P0 #1, previously RESERVED):
  `src/safety/helius.py` (Enhanced API `/v0/addresses/{wallet}/transactions`,
  shape verified live) + `Engine._assign_watch_wallet` (creator holding
  supply > insider-flagged holder > largest holder — from RugCheck full
  report, 1 extra call per ENTRY) + exit-engine checks 1b (watch wallet sold
  ⇒ full exit, ≤60 s poll per position) and 1c (only-buys stall ⇒ "possible
  sell-block" exit). Parser ignores incoming transfers (buys), pre-entry
  sells and failed txs. Config comments updated RESERVED → ENFORCED.
- `positions.watch_wallet` / `watch_wallet_since` columns (+ migrations).
- `tests/test_emergency_exits.py`: 4 scenarios, 7 assertions, all offline
  (stubbed Helius + faked pairs).

## Unreleased (2026-12-27)

### Added — git readiness
- Repo initialized (`main`), production-grade `.gitignore` (secrets, DBs,
  caches, editor noise). Verified with git itself: 48 trackable files, all
  code/docs; `.env` + `data/` provably ignored (`git check-ignore`,
  `git ls-files --others`). Secret-pattern scan over trackable files: clean
  (`.env.example` value-free; the `"test-key"` stub in tests is an
  intentional, documented non-secret).

### Added — LLM quota hardening (`src/llm/engine.py`, tests/test_llm_hardening.py)
Goal: a real Deepseek key can NEVER be exhausted by known error patterns.
- **Call reduction**: narrative now runs ONLY for strategy-eligible candidates
  (evaluation reordered: strategy match before LLM) and is cached per token —
  in-memory plus reuse of recent `reports.narrative_score` (survives
  restarts), TTL `llm.cache_ttl_hours` (default 6 h). Rationale fires once
  per actual entry, wired into the Telegram trade alert.
- **Daily budget**: `llm.max_calls_per_day` (150 default) counts successful
  API calls per UTC day in `risk_state` (`llm_calls_YYYYMMDD`); over budget ⇒
  zero calls until midnight, logged once.
- **Circuit breaker** (zero HTTP when open): 401/403 ×
  `auth_failures_to_disable` (2) ⇒ disabled until the key changes (env
  hot-reload rebuilds the engine); 402 ⇒ latched (balance empty);
  429 ⇒ cooldown `rate_limit_cooldown_minutes` (60); 5xx/timeouts ⇒
  exponential backoff (`transient_backoff_seconds` 30 → 15 min cap), 5
  consecutive ⇒ cooldown. Transitions logged once, persisted to the new
  `llm_state` table, shown on the dashboard LLM pill (state + calls/budget
  + reason tooltip).
- **7 offline hardening tests** (HTTP stubbed): auth breaker, budget, cache,
  429 cooling, 402 latch, backoff-then-recovery, no-key no-op. Found & fixed
  a real flaw: the transient-backoff window was only honored in COOLING
  state — now `chat()` refuses calls inside the window regardless of state.

## Unreleased (2026-12-26, night)

### Fixed
- **CRITICAL — dashboard key saves appeared to "not save / reset"**:
  `load_dotenv()` ran with default `override=False`, and `.env` ships with
  keys as EMPTY STRINGS — those placeholders entered `os.environ` at first
  load, so every later `load_dotenv` (dashboard render, bot hot-reload,
  check_keys) silently kept the stale empty value INSTEAD of the newly saved
  file contents. Writes were always landing on disk; the dashboard status
  render and the running bot just never re-read them. Fix: `override=True`
  in `Config.__init__` — keys present in `.env` now always win over process
  env; keys absent from the file still respect explicit process-env exports.
  Verified end-to-end: save via /setup → status shows masked value → bot
  logs "env changed → hot-reloaded" within one cycle → clear → reverts.

### Added
- `/setup` POST now returns fresh masked status (the page re-renders the
  status table without a reload), sends `X-Requested-With: fetch`, falls
  back to native form submission if fetch fails, shows visible errors, and
  HTML responses carry `Cache-Control: no-store`. Server logs field counts
  per save (never values).

## Unreleased (2026-12-26, evening)

### Added
- **Key setup page** (`dashboard /setup`): paste keys into the browser (password
  fields, masked status, per-field clear) — writes ONLY to workspace `.env`,
  never logged/echoed. No file-editing access needed.
- **Key hot-reload** (`Engine._maybe_reload_env`): the running loop watches
  `.env` mtime/size and rebuilds LLM/notifier/guard within one cycle of a
  save; logs "env changed → hot-reloaded".
- **Real-quote fills** (`risk.use_real_quotes: true`, default): Solana paper
  fills + round-trip guard use Jupiter's actual route `priceImpactPct` for
  the traded amount (pool fees included in route → fee=0 on that path);
  falls back to the CPMM model when no route (pre-graduation) or on EVM.
  Sells use the value-equivalent route's impact (symmetry approximation).

### Fixed
- **Jupiter host migration**: `quote-api.jup.ag/v6` went dark mid-session
  (connection refused). New shared client `src/sources/jupiter.py` tries
  `lite-api.jup.ag/swap/v1` first, keeps v6 as fallback; honeypot simulator
  and paper fills both use it. Verified live: SOL→WIF $50 quote returns
  real impact (0.094%); honeypot round-trip back on real quotes.
- `_maybe_reload_env` missing `load_config` import (caught by test before it
  could affect production reload; old loop survived it via the cycle guard).

## Unreleased (2026-12-26, afternoon)

### Added
- **Liquidity-aware slippage model** (`src/execution/paper.py::estimate_slippage_pct`):
  constant-product impact `size/(liquidity/2)` × `risk.slippage_impact_multiplier`
  (1.5) + routing overhead `risk.slippage_overhead_pct` (0.3), clamped; falls
  back to fixed `slippage_pct_each_way` when liquidity is unknown. Used by
  paper buys/sells AND the round-trip cost guard (which now takes position
  size, not a fixed 1.5% assumption). Addresses AUDIT.md limitation #1.
- **Key checker** (`scripts/check_keys.py`): pulls secrets from `.env`,
  live-validates Deepseek (`/models`), Telegram (`getMe`/`getUpdates` + test
  message), Helius (`getHealth`); masks all values; `--fix` writes a
  discovered Telegram chat id into `.env`; prints live-guard status.
- **Ready-to-edit `.env`** ships with the repo (was example-only).
- **Performance stats module** (`src/stats.py`): one source of truth for win
  rate, expectancy, profit factor, max drawdown (realized equity curve),
  per-strategy and per-day breakdowns; shared by dashboard and reports.
- **Report generator** (`reports/daily.py`): `python reports/daily.py
  [--days N] [--send]` — windowed + all-time digest, risk-state section,
  optional Telegram delivery.
- **Dashboard `/api/stats`** endpoint + Performance section (metrics table +
  per-strategy table) on the web UI.

### Fixed
- Exit-reason labeling: when multiple exits trigger the same cycle (e.g.
  liquidity collapse + stop), the position's `exit_reason` and CLOSE log now
  record the reason of the FIRST fill, not the last trigger.

### Live evidence (paper, 2026-12-26)
- First real lifecycle: 6 bonding_curve entries aged in the market; 5 hit the
  liquidity-collapse emergency exit within ~45 min (micro-caps died) →
  loss-streak cooldown (5) → 120-min cooldown → daily loss cap (−$244 vs
  −$60 limit) correctly blocked all further entries. FORK still open, +$42.66
  unrealized. This is the risk system working as designed — and a first
  signal that bonding_curve gates are loose for micro-caps (see ROADMAP).

## v0.1.0 — 2026-12-26 — foundation complete (paper-first)

### Added
- **Pipeline engine** (`src/engine.py`): scan loop (30 s), exit management
  first, then discovery→safety→strategy→score→risk→paper-entry; per-token
  re-entry cooldown; blacklist integration; dashboard scan-trigger flag.
- **Discovery** (`src/sources/`): DexScreener client (token-profiles,
  token-boosts, batched pair lookups ≤30 addrs) + RugCheck `/tokens/new`;
  market gates (mcap $5k–$5M, liq $8k, vol $5k, age 10 min–7 d).
- **Safety engine** (`src/safety/`): RugCheck client (summary parse: LP lock,
  authorities, danger/warn risks, insider/bundled) · GoPlus client (EVM
  honeypot/tax/holders/creator, fraction→percent normalization at the parse
  boundary) · honeypot checker (Jupiter SOL→token→SOL round-trip with
  buys-only fallback heuristic) · orchestrating checker with PASS/WARN/FAIL,
  weights, safety score (FAIL cap 25), flow-diversity guard, and the
  "no verification data ⇒ never BUY" policy (`safety_data_ok`).
- **Scoring** (`src/scoring/scorer.py`): 6 weighted components (safety 40,
  volume 16, liquidity 12, momentum 12, holders 10, social 10), log-ramp
  normalization, entry threshold 62, optional narrative blend.
- **Strategies** (`src/strategies/strategies.py`): momentum, bonding_curve
  (Solana), migration (graduated-pool window), copy_trade (inert until a
  wallet feed exists); each with config gates and a 0..1 fit score.
- **Risk manager** (`src/risk/manager.py`): %-risk position sizing, kill
  switch (25% drawdown, persisted flag), daily loss cap (8%, UTC roll),
  loss-streak cooldown (5 × 120 min), max open positions, fee reserve floor,
  round-trip cost guard (14%). All state in `risk_state`.
- **Execution** (`src/execution/`): paper broker (realistic slippage 1.5% +
  dex fee 0.5% per side, fraction-of-remaining sells, per-sell realized P&L) ·
  LiveGuard (env + CLI flag + key checks ⇒ `LiveTradingRefused`) · live
  scaffold (Jupiter swap build stub, EVM router stub, NotImplementedError
  at signing).
- **LLM layer** (`src/llm/engine.py`): OpenAI-compatible client (Deepseek
  default), narrative scorer with hype/organic/discordant classification,
  alert rationale writer; fully disabled without an API key.
- **Telegram notifier** (`src/notify/telegram.py`): recommendation / trade /
  risk-event / status messages; no-ops without credentials.
- **Web dashboard** (`dashboard/server.py`): stdlib HTTP server on 8787 —
  status cards (bankroll, P&L, drawdown, streak, kill switch, LLM/Telegram
  pills), open positions with live multiples, evaluations, trades, blacklist,
  "Scan now"; inline CSS/JS only; reads SQLite directly.
- **Offline E2E test** (`tests/test_offline.py`): full lifecycle incl. TP
  ladder, break-even arming, moon-bag trail-out, P&L accounting, kill switch.
- **Docs**: README, ARCHITECTURE, RUNBOOK, AUDIT, ROADMAP, CHANGELOG, AGENTS.

### Fixed (bugs caught during build/testing — see AGENTS.md §4)
- `Config.get` positional-default misuse (AST-scanned repo clean).
- GoPlus fraction-vs-percent units (a 50% tax would have passed a 10% limit).
- TP ladder cumulative-target bug that produced negative sell sizes.
- `sold_fraction` of-remaining vs of-original mismatch between engine and
  broker.
- Break-even/trailing stop now armed in the same cycle as the TP fill
  (no one-cycle gap for fast markets).
- `positions` schema extended with migration-safe ALTERs (closed,
  sold_fraction, closed_at, exit_reason, realized_pnl, liq_at_entry).
- YAML `86400 * 7` string literal → `604800`.
- Dashboard `kill_switch_tripped` now reads the persisted risk flag instead
  of conflating loss-streak cooldown with kill switch.

### Verified live (December 2026)
- Real scan: 15 candidates evaluated, 6 paper BUYs, 9 WATCH — 3.4 s cycle.
- Parser cross-check vs raw RugCheck (LP 100%, score 1, no risks) matched.
- Dashboard API + page served; status payload marked 6 positions to market.
- Known external constraints: pump.fun/GMGN Cloudflare-blocked for plain
  HTTP; Solana public RPC blocks getTokenLargestAccounts; RugCheck trending
  endpoint returns null (unused).
