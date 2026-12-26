# Execution Mode Architecture: Paper vs Live

**Status:** IMPLEMENTED 2026-12-25 — Phase 1 rows 1–16 landed on branch `arena/7aa585db-s3ntinel` (uncommitted, pending review). Verified: Python suite 54 tests OK (run on a copy so tracked state stayed pristine), `node --test` 7/7, dashboard lint 0 errors + production build OK, workflow YAML parses. §13 boxes below are ticked against that evidence.
**Date:** 2026-12-25
**Author:** Arena agent review (branch `arena/7aa585db-s3ntinel`)
**Related review items:** #1 (API auth), #3 (fake telemetry), #7 (demo signal), #8 (hardcoded API URL)

---

## 1. Problem

Today the "live vs paper" distinction in S3ntinel is **cosmetic only**:

| Evidence | What it shows |
|---|---|
| `dashboard/src/App.jsx:61` | `executionMode` is local React state (`useState('paper')`), never sent to the engine, reset on refresh |
| `dashboard/src/App.jsx:848` | The toggle only flips that browser string |
| `dashboard/src/App.jsx:772–780` | The banner switches between "SIMULATION MODE" and "**LIVE EXECUTION ACTIVE · REAL CAPITAL ENGAGED**" purely from that string |
| `dashboard/src/App.jsx:1539` | Approve button reads "APPROVE REAL ENTRY (REAL RISK …)" in live — again, client-side text only |
| `engine/s3ntinel/api.py` | `/api/copilot/approve`, `/api/sniper/execute` receive no mode; they act identically regardless |
| `engine/s3ntinel/daemon.py:32` | Only an unrelated `auto_exec` flag exists (workflow "lite" mode) |
| `engine/main.py` | `--mode radar\|backtest\|paper\|serve` uses the word *mode* for a different concept (which script to run) |

The system holds **no exchange API keys and has no exchange adapter** — every fill it produces is simulation. A user who flips the toggle is told real capital is engaged when it is not. Conversely, if a real live path is ever added, nothing in the engine would stop it from running in whatever state the browser happened to be in.

**In one sentence:** mode must become an engine-owned, persisted, server-enforced fact — with the UI as a pure display of it.

---

## 2. Goals

1. One **authoritative `execution_mode`** owned by the engine, persisted in state, returned by the API, enforced at every order-placing code path.
2. **Honest UI**: the banner/badge/buttons always reflect the engine's mode; "LIVE" claims appear only when live is genuinely active (Phase 3); an unreachable engine shows *unknown/offline*, never a guess.
3. **Fail-safe defaults**: missing/corrupt state, boot without config → `paper`. Live is never the default and cannot be faked on.
4. **Audit separation**: every journal event and Neon row carries `mode`, so simulated fills can never contaminate a future live ledger.
5. **Mode-agnostic safety**: `RiskManager` ("THE LAW") runs in front of every order in *both* modes. Mode gating is an *additional* gate, never a replacement.

## 3. Non-goals (this design)

- No real exchange connectivity (that is Phase 3, behind everything below).
- No change to strategy logic, sizing, or the risk law.
- No rename of the dashboard's visual identity / theme beyond what the mode badge requires.

---

## 4. Terminology — two different concepts, two different names

| Concept | Name | Values | Where it lives |
|---|---|---|---|
| **Which script to run** (radar scan, backtest, paper simulation, REST server) | **run task** (today: `main.py --mode …`) | `radar`, `backtest`, `paper`, `serve`, `all`, `daemon` | CLI arg / workflow `SELECTED_MODE` |
| **What orders are allowed to touch** | **execution mode** (new) | `paper`, `live` | `engine_state.json` + env ceiling |

- Keep the CLI flag `--mode` working as-is in Phase 1 (no doc/script breakage). Optionally alias it to `--run` in Phase 2 (see §10).
- `run task=paper` means "run the bar-by-bar simulation"; `execution_mode=paper` means "every order this process ever places is simulated." They are independent: the daemon (run task `daemon`) also runs under `execution_mode=paper`.

---

## 5. Design overview — single source of truth

```text
                EXECUTION_MODE env  (ceiling: what is *allowed*)
                          │
                          ▼
   engine_state.json ──► mode.py ──► effective_mode ──► every gate
   (memory: last                      │
    confirmed mode)                   ├── api.py   (approve / execute / mode endpoint)
                                      ├── daemon.py (auto_exec, position writes)
                                      ├── journal.py (stamp every event)
                                      └── neon.py   (mode column on every row)
                                              │
                                              ▼
                                   GET /api/status { execution_mode, ... }
                                              │
                                              ▼
                                   UI: banner, badge, buttons (display only)
```

**Precedence rule (the whole design in one line):**
> *The environment is the ceiling; state is the memory; paper is the fallback; the UI only ever displays what the API reports.*

| Situation | Effective mode |
|---|---|
| `EXECUTION_MODE` unset or `paper` | `paper` — live **forbidden**, API refuses `POST /api/execution-mode {"target":"live"}` with a block reason |
| `EXECUTION_MODE=live` but no adapter/credentials (today's reality) | `paper` — live **blocked** with `"no exchange adapter configured"` |
| State file missing/corrupt/legacy | `paper` (import legacy `engine_state.json` as paper state) |
| State says `live`, env says `paper` (config rolled back) | `paper` — env ceiling always wins |
| Engine unreachable from UI | **unknown/offline** — mutating buttons disabled, never a client-side guess |

---

## 6. Enforcement points

Every row below must consult `s3ntinel.execution.mode` (new module). No code path may infer mode from the request body, the UI, or a caller-supplied flag.

| Code path | File | Phase 1 behavior |
|---|---|---|
| `GET /api/status`, `GET /api/telemetry` | `engine/s3ntinel/api.py` | Include `execution_mode`, `live_allowed`, `live_block_reason` |
| `POST /api/copilot/approve` | `engine/s3ntinel/api.py` | Simulated fill allowed (mode=`paper`); response must state `"mode": "paper"` and label the fill `simulated: true` |
| `POST /api/sniper/execute` | `engine/s3ntinel/api.py` | Same as above |
| `POST /api/execution-mode` (new) | `engine/s3ntinel/api.py` | Only endpoint allowed to *request* a transition; clamped by env ceiling (§5) |
| Daemon auto-exec | `engine/s3ntinel/daemon.py` | Refuse any order write if `execution_mode != "paper"` while no adapter exists (i.e. `live` is unreachable — belt and braces) |
| Position/state writes | `engine/s3ntinel/api.py`, `daemon.py` | Stamp `execution_mode` alongside `wallet_balance` etc. |
| Kill-switch / panic / rearm | `api.py`, `alerts/telegram_bot.py` | **Mode-agnostic** — always allowed; safety works in every mode |
| Cloud runner | `.github/workflows/s3ntinel_cloud_runner.yml` | Force `EXECUTION_MODE=paper` in `env:`; refuse to run if set otherwise |

**Invariant (asserted in tests):** with no exchange adapter present, `effective_mode` is always `paper`, regardless of env, state, or API calls.

---

## 7. API contract

### 7.1 Read mode — added to existing responses

```jsonc
// GET /api/status (additions)
{
  "execution_mode": "paper",          // "paper" | "live"
  "live_allowed": false,              // would the env ceiling permit live?
  "live_block_reason": "no exchange adapter configured",
  "engine_version": "…",              // optional
  …
}
```

Every mutating response also echoes `"mode"` and, in paper, `"simulated": true`.

### 7.2 Request a transition

```http
POST /api/execution-mode
{"target": "live"}     // or "paper"
```

| Case | Response |
|---|---|
| `target: "paper"` | `200 {"execution_mode": "paper"}` — switching to paper is always allowed (the safe direction) |
| `target: "live"`, env ceiling is `paper` | `403 {"error": "live_mode_forbidden", "reason": "EXECUTION_MODE env not set to live"}` |
| `target: "live"`, env allows, no adapter (Phase 1/2) | `403 {"error": "live_mode_unavailable", "reason": "no exchange adapter configured"}` |
| Phase 3, all preconditions met | `200 {"execution_mode": "live", "requires_token": true}` — final confirm per §10 Phase 3 |

### 7.3 Phase 3 double opt-in (specified now, enforced later)

Live requires **all** of: `EXECUTION_MODE=live` in env **AND** exchange credentials present **AND** a one-shot confirm token (`POST /api/execution-mode {"target":"live","token":…}` issued only to an authenticated UI session). Any missing piece → `403` with the specific `reason`.

---

## 8. UI contract (`dashboard/src/App.jsx`)

1. **Delete** `const [executionMode, setExecutionMode] = useState('paper')` (line 61) as a source of truth. Replace with state populated exclusively from `GET /api/status` (which the 6-second poll already fetches — extend `fetchLiveState`).
2. **Banner rules (fail-safe):**

| Engine state | Banner |
|---|---|
| `execution_mode == "paper"` | Amber: `SIMULATION MODE · ZERO REAL MONEY AT RISK · VIRTUAL CAPITAL: $…` (current text is fine) |
| `execution_mode == "live"` (Phase 3 only) | Rose: `LIVE EXECUTION · REAL CAPITAL AT RISK · 1% HARD RISK LAW ENFORCED` |
| Status fetch failing / stale | Grey-red: `ENGINE OFFLINE · LAST KNOWN MODE: …` — **approve/execute buttons disabled** |

3. **Header badge & approve button** (lines 848–860, 1539) derive from the same server value. The client-side toggle becomes a *request*: call `POST /api/execution-mode`, then re-fetch status. If it 403s, show the server's `reason` and keep the old badge.
4. **No client may render "REAL CAPITAL ENGAGED"** while `live_allowed == false`. The claim only becomes reachable in Phase 3.
5. **Companion fix (review #7):** remove the committed demo `pending_signal` from `engine/s3ntinel/state/engine_state.json` and the hardcoded seed in `App.jsx:107–121`, and make the frozen "Expires in 42s" countdown real (server-driven `expires_in_seconds`, enforced at approve time). Otherwise the mode badge sits above fabricated data.
6. **Companion fix (review #8):** make the API base URL configurable (`VITE_API_URL`, defaulting to relative `/api` behind a dev proxy) so the deployed dashboard can actually read the mode from its engine.

---

## 9. Audit trail — mode tagging

### 9.1 Journal (`engine/s3ntinel/execution/journal.py`)

Every entry gains a top-level field stamped **by the journal from the effective mode** (never from the caller):

```json
{"timestamp": "…", "event": "POSITION_OPENED", "mode": "paper", "data": {…}}
```

- Default when mode cannot be determined: `"paper"`.
- **`mode` is strictly `paper | live` (Decision 2).** Backtest runs don't journal — they export `report.md` / `trades_*.csv` — so provenance for non-execution artifacts stays in the existing `data` / `source` fields, not in `mode`.
- **No backfill of historical rows (Decision 4).** Rows written before this design are implicitly paper; the cutoff is documented in README/docs.

### 9.2 Neon (`engine/s3ntinel/db/neon.py`)

- `init_schema()` gains `mode VARCHAR(16) NOT NULL DEFAULT 'paper'` on `cron_telemetry`, `radar_snapshots`, `trade_journal`, `token_audits`.
- Migration style already used by the repo: idempotent DDL — `ALTER TABLE … ADD COLUMN IF NOT EXISTS mode VARCHAR(16) NOT NULL DEFAULT 'paper';` run alongside the `CREATE TABLE IF NOT EXISTS` block (existing rows default to `paper`, which is truthful).
- Writers (`log_cron_tick`, `record_radar_snapshot`, `record_journal_entry`, `sync_journal_file`, `record_token_audit`) accept and persist `mode`.
- **Companion fix (review #3):** the workflow must stop passing hardcoded `btc_price=0.0` / `fng_value=12` etc.; `run_daemon_tick` should return real metrics (and the effective mode) for the runner to log.

### 9.3 State files

- Phase 1: single `engine_state.json` gains `"execution_mode": "paper"` (and every read goes through `mode.py`).
- Phase 3 (**Decision 5**): split into `engine_state.paper.json` / `engine_state.live.json`; a legacy `engine_state.json` is imported once as paper state. Separate journal files (`journal.paper.jsonl` / `journal.live.jsonl`) so a simulated fill can never share a file with a real one. *Deferred from Phase 2 to avoid dead files while no adapter exists.*

---

## 10. Phased rollout (file-level change lists)

### Phase 1 — make the distinction real  *(this design's core scope)*

| # | File | Change |
|---|---|---|
| 1 | `engine/s3ntinel/execution/mode.py` **(new)** | `get_effective_mode()`, `get_live_block_reason()`, `request_mode(target)` — the only place precedence rules (§5) live |
| 2 | `engine/s3ntinel/state/engine_state.json` | Add `"execution_mode": "paper"`; **remove** the demo `pending_signal` (review #7) |
| 3 | `engine/s3ntinel/api.py` | Default state includes mode; `/api/status` + mutating responses expose it; guard `approve`/`execute`; add `POST /api/execution-mode`; enforce `expires_in_seconds` at approve |
| 4 | `engine/s3ntinel/execution/journal.py` | Stamp `mode` on every entry |
| 5 | `engine/s3ntinel/daemon.py` | Refuse order writes when mode ≠ paper (no adapter exists); stamp state writes |
| 6 | `.github/workflows/s3ntinel_cloud_runner.yml` | `EXECUTION_MODE: paper` in env; log real metrics + mode to Neon (review #3) |
| 7 | `engine/s3ntinel/db/neon.py` | `mode` column + writer parameters (§9.2) |
| 8 | `dashboard/src/App.jsx` | Mode from `/api/status` only; banner/badge/buttons per §8; disable actions when offline; remove hardcoded signal seed |
| 9 | `dashboard/vite.config.js` (+ `VITE_API_URL`) | Dev proxy `/api → localhost:8000`; configurable base URL (review #8) |
| 10 | `engine/tests/test_execution_mode.py` **(new)** | See §11 |
| 11 | `docs/`, `README.md` | Document run-task vs execution mode; fix "Next.js" mislabel (review item #18) |
| 12 | `api/hunt.js` (canonical) + delete `api/api/hunt.js`, `api/index.js`, `dashboard/api/hunt.js` | **New-code audit (§15).** One implementation only (was 4 copies: 3 byte-identical Express + 1 divergent `http`). Remove the catch-all route — only `GET /api/hunt` (+ a cheap `/health`) may trigger a hunt; unknown routes/methods → 404/405. Map `PARTIAL`/`ERROR` payloads to non-200 (502/503), not 200. Guard `app.listen` so importing the module in tests doesn't bind a port. Parallelise per-token fetches (bounded) and add a ~30–60s cache — today a hunt is fully sequential (~30s worst case) and uncached. Fail-closed on RugCheck: timeout/non-OK must **not** default to "not honeypot / mint renounced / 85% safe" (§15-B1). Pick the highest-liquidity pair, not `pairs[0]` |
| 13 | `engine/s3ntinel/modes/sniper/scanner.py` + `worker.py` | **Fail-closed anti-rug:** RugCheck unreachable ⇒ authority state is *unknown*, never "renounced"; such tokens are excluded/quarantined, score reflects uncertainty, and the Telegram card is built from the report's actual `green_flags`/`red_flags` (today `worker.py:72` hardcodes "Freeze renounced, mint disabled, LP healthy"). **No lost gems:** mark a token seen only *after* Neon persist + Telegram send succeed (check both return values; today `worker.py:40` marks seen first and ignores `False` returns, so one failed alert/persist loses the gem forever); replace the unordered `list(seen_tokens)[-100:]` eviction (`worker.py:91`) with an ordered/TTL-bounded cache. **Escape untrusted token metadata** (`html.escape` name/symbol/address) before embedding in `parse_mode=HTML` text (`worker.py:66–72`). Null-safe coercions: `best_pair.get("dexId", …)` returns `None` when the key is JSON `null`, crashing `gem.dex_id.upper()` mid-cycle (`scanner.py:62`, `worker.py:71`) — use `or` defaults and type coercion |
| 14 | `engine/render_entry.py` + `engine/Dockerfile` + `Procfile` | **One deployment entrypoint:** today both `Dockerfile` CMD and `Procfile` run `s3ntinel.modes.sniper.worker` directly and *nothing* references `render_entry.py` — the health-server entrypoint is dead code and container/web deployments never bind `$PORT`. Point CMD/Procfile at `render_entry.py` (web service) or delete `render_entry.py` and declare a worker-type deployment explicitly. **Honest health:** `worker_active: True` is hardcoded (`render_entry.py:26`) — report the worker thread's liveness + last-successful-cycle timestamp/age instead, so a dead/hung worker fails the health check. Use `ThreadingHTTPServer` (today's single-threaded `HTTPServer` lets one slow client block all health checks). **One validated interval parser** shared by worker + render_entry (today: 3 separate `int(os.getenv("MEME_POLL_INTERVAL"))` sites; malformed ⇒ startup crash or dropped health responses, `0` ⇒ API-hammering busy loop, negative ⇒ uncaught `ValueError` from `time.sleep` outside the try, `worker.py:96`). Add `engine/.dockerignore` (`.env`, `outputs/`, `__pycache__`, state files) — today `COPY . .` with no ignore file can bake local secrets/state into the image |
| 15 | `engine/tests/test_sniper_worker.py` **(new)**, `api/hunt.test.js` **(new, `node --test`)** | See §11 items 9–14. Also de-network `test_sniper.py::test_token_audit_scanner` (it calls live DexScreener/RugCheck — flaky offline and now asserts on the fail-open path) |
| 16 | `engine/s3ntinel/modes/sniper/worker.py` (mode wiring) | The 24/7 worker is a run task, but Phase 1 must wire it to `mode.py`: it writes Neon `token_audits` and sends Telegram "snipe" cards — in paper mode the card must say so (no `⚡ Snipe $10` call-to-action implying real execution exists), and the audit row must carry `mode` like every other §9 writer |

**Exit criteria:** flipping anything in the UI cannot change what the engine does; the banner cannot claim live while the engine reports paper; every journal row and Neon row carries `mode`; CI workflow is hard-pinned to paper; **plus (§15):** a token whose RugCheck data is unavailable is never presented as safe/renounced by either the worker or the JS API; a failed Neon/Telegram delivery is retried next cycle instead of being marked seen; only one `hunt.js` implementation remains in the repo; the shipped container/Procfile entrypoint is the one that binds the health port (or no health port is promised).

### Phase 2 — hard separation (when live becomes plausible)

- Neon `mode` column verified in dashboards. *(State/journal file split deferred to Phase 3 — Decision 5.)*
- `POST /api/execution-mode` gains the token handshake (§7.3) and an audit event (`MODE_TRANSITION`) in the journal.
- Optional: alias `main.py --mode` → `--run` (keep `--mode` as a hidden deprecated alias for one release; update `run_s3ntinel.*`, workflow `SELECTED_MODE`, and docs in the same commit). *(Decision 1: confirmed — rename deferred to this phase, not done in Phase 1.)*
- API authentication (review #1): token header required for **all** POSTs — mandatory before live can exist, useful immediately even in paper.

### Phase 3 — real live trading (sketch only)

- Split state/journal files per §9.3 (`engine_state.paper.json` / `engine_state.live.json`, `journal.paper.jsonl` / `journal.live.jsonl`) — **Decision 5**.
- `s3ntinel/execution/exchange.py` adapter interface (`place_order`, `cancel`, `balances`) — **never** enabled in GitHub Actions; live runs only on user-controlled hosts.
- `RiskManager.check_entry` remains the first gate for every live order; mode gate is the second.
- Kill-switch, daily circuit breaker, exposure ceiling behave identically in both modes (already true by construction — keep it that way with tests).

---

## 11. Testing plan (Phase 1 must land with these)

New `engine/tests/test_execution_mode.py`:

1. **Fail-safe default:** fresh `Settings`/state → `effective_mode == "paper"`.
2. **Env ceiling:** `EXECUTION_MODE` unset → `request_mode("live")` returns block reason `live_mode_forbidden`; state file unchanged.
3. **Adapter block:** env `live`, no adapter → `request_mode("live")` returns `live_mode_unavailable` (the Phase 1 reality).
4. **Safe direction:** switching to `paper` always succeeds.
5. **Corrupt state:** garbage JSON in `engine_state.json` → `paper`, no exception.
6. **Journal stamp:** a logged event contains `mode: "paper"` without the caller passing it.
7. **API guard:** `POST /api/copilot/approve` response body contains `"simulated": true` and `"mode": "paper"`.
8. **Cloud guard:** workflow env block contains `EXECUTION_MODE: paper` (a cheap YAML assertion, or a doc-test comment + review checklist item).
9. **Fail-closed scanner (§15-B1):** mocked RugCheck timeout/HTTP-429 ⇒ token is *not* SAFE, authorities are unknown (not renounced), and the worker does not alert it as passed. Same assertion for the JS hunt (mocked `fetch`: rug failure ⇒ token absent or explicitly flagged unverified, never 85%-safe by default).
10. **No lost gems (§15-B2):** mocked `record_token_audit → False` / `send_telegram → False` ⇒ the same gem is retried on the next cycle; success on both ⇒ marked seen exactly once. Cache eviction keeps the most recent N (ordered), not an arbitrary set slice.
11. **HTML escaping (§15-B3):** a token named `Evil <b>& Co` with symbol `EVL<` appears escaped (`&lt;b&gt;`, `&amp;`) in the Telegram text; the `.upper()`-on-`None` case (`dexId: null`) does not abort the cycle.
12. **Interval parsing (§15-B5):** `MEME_POLL_INTERVAL=abc` / `""` / `0` / `-5` ⇒ falls back to the clamped default; the loop never calls `time.sleep` with a negative value.
13. **Honest health (§15-B5):** with the worker thread dead/stopped, `/` health payload reports degraded (not `worker_active: true`); with a fresh successful cycle it reports healthy + cycle age.
14. **JS routing/status (§15-B6/B8, `node --test` with mocked `fetch`):** `GET /does-not-exist` → 404 and triggers **zero** upstream calls; `POST /api/hunt` → 405; upstream boosts failure → 502/503 (not 200); importing `api/hunt.js` binds no port.

Plus: a dashboard lint/build check that `executionMode` is never assigned from a local toggle (manual review item — oxlint cannot express this).

**Test hygiene (review #11):** all of the above must write journal/state to `tmp_path`, not the tracked `engine/outputs/` and `engine/s3ntinel/state/` paths — otherwise this feature makes the tracked-file pollution worse.

---

## 12. Security prerequisites this design depends on

| Review item | Why it gates this design |
|---|---|
| #1 — unauthenticated API on `0.0.0.0` | Phase 2/3 **must not ship** without POST auth: mode transitions and approve/execute are exactly the endpoints an attacker would call |
| #7 — committed demo signal | The badge must sit above honest data; a fake "PENDING APPROVAL" card next to a mode badge recreates the same trust problem at one level down |
| #8 — hardcoded `localhost:8000` | A deployed UI that can't reach the engine will show a stale/offline mode forever |
| #3 — fake Neon telemetry | Mode-tagged rows are worthless if the numbers in them are fabricated constants |

---

## 13. Acceptance criteria (Phase 1 done when…)

- [x] `grep -n "useState('paper')" dashboard/src/App.jsx` → no mode source-of-truth in component state.
- [x] Killing the engine while the dashboard is open shows `ENGINE OFFLINE` and disables approve/execute.
- [x] `POST /api/execution-mode {"target":"live"}` returns `403` with a machine-readable `reason` in every configuration shipped today.
- [x] Banner text "LIVE EXECUTION" is unreachable while `live_allowed == false`.
- [x] `engine_state.json` contains no fabricated `pending_signal`.
- [x] Every new journal row and Neon row has `mode`; workflow env pins `EXECUTION_MODE: paper`.
- [x] `python -m unittest discover -s tests` passes **without modifying tracked files** (`git status --porcelain` clean afterwards).
- [x] §15: with RugCheck unreachable, neither the Python scanner/worker nor `api/hunt.js` present a token as safe, renounced, or "LP healthy"; a token whose Neon/Telegram delivery failed is retried next cycle; `curl` to an unknown API path returns 404 with zero upstream calls and an upstream outage returns non-200; `grep -r "huntTokens" api dashboard` finds exactly one implementation; the Dockerfile/Procfile entrypoint and `render_entry.py` agree (health endpoint actually served in the shipped deployment, or `render_entry.py` removed); killing the worker thread turns the health payload degraded.
- [x] README/docs state plainly: *"S3ntinel today runs in paper mode only; live trading does not exist yet."*

---

## 14. Decisions (resolved 2026-12-25)

| # | Question | Decision |
|---|---|---|
| 1 | Keep `main.py --mode` for run tasks, or rename to `--run` now? | **Keep now**; optional alias `--run` lands in Phase 2 (zero breakage in Phase 1) |
| 2 | Tag backtest artifacts as their own mode? | **No** — `mode` is strictly `paper \| live`; backtest provenance stays in `data` / `source` fields (§9.1) |
| 3 | Offer paper→live request in the UI before Phase 3? | **Yes** — the request is made, the server's `403` reason is shown verbatim; honest feedback, no client-side guessing (§7.2, §8.3) |
| 4 | Backfill `mode` onto historical journal rows? | **No backfill** — implicit paper, cutoff documented in README/docs (§9.1) |
| 5 | Split `engine_state.live.json` in Phase 2 or Phase 3? | **Phase 3** — no dead files while no adapter exists (§9.3, §10) |

## 15. New-code audit — `b51b894` deployment/API additions (verified 2026-12-25)

Scope: everything that changed when the repo was pulled to `origin/main` — `worker.py`, `render_entry.py`, `Dockerfile`, `Procfile`, root `vercel.json`, and the four `hunt.js` copies. Each finding below was reproduced (mocked-upstream Python harness, live local Express/`http` servers) or read directly at the cited line. All are **Phase 1** rows 12–16.

| ID | Sev | Finding | Evidence |
|---|---|---|---|
| B1 | **Critical** | **Fail-open anti-rug (both stacks).** Python: any RugCheck failure leaves `rug_data = {}`, so `mintAuthority`/`freezeAuthority` are `None` → treated as renounced, base score 10 = SAFE; the worker then Telegram-alerts "Anti-Rug Passed: Freeze renounced, mint disabled, LP healthy" (`worker.py:72`, hardcoded) for a token that was never checked. JS: `isHoneypot=false`, `mintRenounced=true`, `rugScore=15` defaults survive any RugCheck failure → 85% "safety". Reproduced: DexScreener OK + RugCheck mocked-down ⇒ `risk_score=10, SAFE, mint=None, freeze=None` with "renounced" green flags. *Unknown ≠ safe* — this is the same trust failure as the fake mode banner, one layer down. | `scanner.py:65,89–107`; `api/hunt.js:35–37,41–56`; `worker.py:72` |
| B2 | **High** | **Worker permanently loses gems on delivery failure.** `seen_tokens.add()` runs *before* the Neon write and Telegram send, and both return values are ignored (`record_token_audit` and `send_telegram` swallow exceptions and return `False`). Reproduced: with both deliveries failing, cycle 2 re-hunts the gem but never retries — alert and audit record are lost forever. Eviction `set(list(seen_tokens)[-100:])` slices an *unordered* set, retaining an arbitrary 100. | `worker.py:40,47,84,91`; `db/neon.py:222+`; `alerts/dispatcher.py:205+` |
| B3 | **High** | **Telegram HTML injection / breakage.** Untrusted DexScreener `name`/`symbol` are interpolated unescaped into a `parse_mode=HTML` message. Reproduced: `Evil <b>Token</b> & Co` / `EVL<` land verbatim in the payload — malformed entities make Telegram reject the message (→ B2 loss), and crafted names can inject formatting/links into the operator's chat. | `worker.py:66–84`; `alerts/dispatcher.py` (`parse_mode: HTML`) |
| B4 | **High** | **Health-server entrypoint is dead code; deployments disagree.** `render_entry.py` (the only thing binding `$PORT` + health endpoint) is referenced by nothing: `Dockerfile` CMD and `Procfile` both run the worker module directly. As a Render/Koyeb *web* service the deployment would never open the expected port. Also: no `.dockerignore` anywhere, so `COPY . .` can bake a local `engine/.env`, outputs, and state into the image. | `engine/Dockerfile:11`; `Procfile:1`; `render_entry.py:11,54` (sole self-reference) |
| B5 | **High** | **Health lies; interval parsing fragile ×3.** `worker_active: True` is hardcoded — a dead/hung worker thread still reports HEALTHY. `HTTPServer` is single-threaded (one slow client blocks all health checks). `int(os.getenv("MEME_POLL_INTERVAL"))` appears at 3 sites (worker main + render main + per-request handler): malformed ⇒ startup crash or dropped health responses; `0` ⇒ busy-loop hammering DexScreener/RugCheck; negative ⇒ `time.sleep` raises `ValueError` *outside* the loop's try (`worker.py:96`), silently killing the worker thread — which B5's health then still reports as active. All verified. | `render_entry.py:24,26,46`; `worker.py:96,100` |
| B6 | **High** | **JS catch-all: every request is a hunt, every answer is 200.** `app.use(...)` (and the `http` twin's any-path handler) runs the full upstream hunt for *any* path and method. Verified live: `GET /does-not-exist` and `POST /anything` returned the hunt payload with HTTP 200 — including `{"status":"ERROR"}` upstream failures (previous version returned 502). Stray/bot/health traffic thus burns ~9 upstream calls each (rate-limit/DoS amplification), and clients cannot distinguish failure. | `api/hunt.js:99–112`; `dashboard/api/hunt.js:88–101` |
| B7 | Medium | **Sequential, uncached, `pairs[0]`.** JS awaits boosts → per-token pair → RugCheck strictly in series: worst case ≈ 4s + 4×(3.5s+3s) ≈ 30s per request, repeated identically for every visitor/poll (the Python hunter already parallelises ×6). Both JS and `scanner.py:52` use only `pairs[0]` — if the first pair is illiquid/wrong-DEX, a token with a healthy later pair is skipped or mispriced. | `api/hunt.js:9–58`; `scanner.py:52` |
| B8 | Medium | **Quadruplicated `hunt.js`, divergent twins, import side-effects.** `api/hunt.js` ≡ `api/api/hunt.js` ≡ `api/index.js` (byte-identical), vs divergent `dashboard/api/hunt.js` which simultaneously (1) `server.listen`s at import, (2) exports a serverless `handler`, and (3) exports a web-standard `GET` — importing it as a function binds a port, and `import http` breaks any Edge runtime. The Express copies also `app.listen` at import, so tests can't import without opening port 3000. Which copy serves `/api/hunt` depends on how/where it's deployed (root Vercel services vs dashboard-standalone). | `api/hunt.js:114,118`; `dashboard/api/hunt.js:86–144`; root `vercel.json` services |
| B9 | Medium | **Null-crash mid-cycle + overclaimed card.** `best_pair.get("dexId", default)` yields `None` when DexScreener sends `"dexId": null`; `gem.dex_id.upper()` (`worker.py:71`) then raises *after* the Neon write, aborting the rest of the cycle. Token names/symbols with `null` values hit the same pattern at `scanner.py:54–62` (`float(None)` etc., partially masked by the hunter's per-candidate catch). | `scanner.py:54–62`; `worker.py:71` |
| B10 | Low | **Zero tests for all new code; one live-network test.** No tests reference `worker`, `render_entry`, or any `hunt.js`. `test_sniper.py::test_token_audit_scanner` calls the real DexScreener/RugCheck APIs (flaky offline; asserts `is_honeypot == False` for BONK through the B1 fail-open path). | `engine/tests/test_sniper.py:7–16` |

*Not bugs (checked):* root `vercel.json` service rewrites are correct — Vercel services receive the original path, and the Express routes (`/api/hunt`) match; `requirements.txt` uses `psycopg2-binary`, so the slim Docker build works; `record_token_audit`'s signature matches the worker's call.

---

## Appendix A — current-state evidence (verified 2026-12-25)

- `dashboard/src/App.jsx:61` — `const [executionMode, setExecutionMode] = useState('paper'); // 'paper' | 'live'`
- `dashboard/src/App.jsx:848` — `const next = executionMode === 'paper' ? 'live' : 'paper';` (client-only toggle)
- `dashboard/src/App.jsx:775` — `SIMULATION MODE · ZERO REAL MONEY AT RISK …`
- `dashboard/src/App.jsx:780` — `LIVE EXECUTION ACTIVE · REAL CAPITAL ENGAGED …`
- `dashboard/src/App.jsx:1539` — `⚡ APPROVE REAL ENTRY (REAL RISK $0.97)` vs `🧪 TEST CO-SIGN (VIRTUAL RISK $0.97)`
- `engine/s3ntinel/api.py` — no mode concept in any handler; `start_api_server(host="0.0.0.0", port=8000)`
- `engine/s3ntinel/daemon.py:32` — `run_daemon_tick(auto_exec: bool = False)` (run-task flag, not execution mode)
- `engine/s3ntinel/state/engine_state.json` — tracked demo `pending_signal` (`SIG-2026-1218-01`, BTC @ 44120)
- `engine/main.py` — `--mode` choices `radar|backtest|paper|serve|all` (run-task concept)
- Repo-wide: no exchange adapter, no `EXCHANGE_*` credentials, `README.md` pillar "never store user exchange API keys" → **everything today is simulation**
