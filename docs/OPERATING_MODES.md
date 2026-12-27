# Operating modes & trading types — server-side authority (M4)

Intent: `docs/USER_INTENT.md` §2.11 (three modes are real engine behaviour),
§2.12 (spot/futures/memes in scope), §2.23 (availability governed by mode +
user settings), §2.21 (legacy UI levels mapped, not deleted). Quality
gate 6: server-side enforcement — UI hiding is not enforcement.

Paper only: the execution-mode ceiling (`EXECUTION_MODE` env + adapter,
`execution/mode.py`) is unchanged by M4. Live remains unavailable.

## The two axes

**Autonomy** (`operating_mode` in `engine_state.json`): who may transact.

| Mode | Daemon behaviour | Approval |
|---|---|---|
| `autonomous` | Engine may auto-execute **spot** signals that pass brain + risk law (paper gate applies) | Memes still ALWAYS need the approval-token flow |
| `copilot` (default) | Engine proposes (`pending_signal`); never auto-executes | Human approves via `POST /api/copilot/approve` and may set `trade_type` |
| `expert` | Engine proposes (never auto-executes); human drives | Copilot approval flow **plus** manual paper entry `POST /api/expert/manual-entry` |

Default when unset/corrupt/invalid: **copilot** (fail closed to human
approval; also matches the scheduled cloud runner, which never auto-executed).

Legacy UI names map to canonical: `lite`/`autopilot` → `autonomous`,
`pro` → `expert`, `co-pilot` → `copilot`.

**Types** (`enabled_types`): `spot` (on), `futures` (off), `meme` (on).
`supported_types` is reported honestly alongside: futures is **not**
supported until M7 — the preference can be stored, the engine never
pretends to trade it. Disabling a type blocks *new* entries only; open
positions keep their stops/trailing management.

## Mode × type matrix (all cells enforced server-side, all tested)

|  | spot | futures | meme |
|---|---|---|---|
| autonomous | auto-executes (brain+risk+paper gates) | not supported (M7) | **approval token required** |
| copilot | pending → user approves (+ picks type) | approve/manual refuse `type_not_supported` | **approval token required** |
| expert | pending → approve, or manual entry | refuse `type_not_supported` | **approval token required** (manual entry refuses memes) |

Any type disabled in settings refuses with `type_disabled` in every mode.

## Endpoints

- `GET /api/status` (+ telemetry): stamps `operating_mode`,
  `operating_mode_label`, `enabled_types`, `supported_types`,
  `settings_source` (`neon`|`local`) from the engine. The dashboard
  displays these; it never decides locally.
- `POST /api/operating-mode` `{mode?, enabled_types?}` — partial updates,
  strictly validated (unknown mode/type, non-boolean flags ⇒ 400, state
  untouched). Changes are journalled (`OPERATING_MODE_CHANGED`,
  `TYPE_SETTINGS_CHANGED`); the journal also stamps `operating_mode` on
  **every** entry.
- `POST /api/copilot/approve` `{trade_type?}` — validates the picked type:
  invalid ⇒ `invalid_type`, unimplemented ⇒ `type_not_supported`,
  disabled ⇒ `type_disabled`, ≠ signal's type ⇒ `type_mismatch`. Refusals
  do not consume the pending signal. Positions are stamped with
  `trade_type`, `operating_mode`, `approval_source`.
- `POST /api/sniper/approve` `{address, amount_usd}` → step 1: engine
  audit/risk preparation must pass, then a single-use token (10 min TTL,
  bound to address+amount) is minted. Journalled `MEME_APPROVAL_GRANTED`
  — the token itself is **never** journalled.
- `POST /api/sniper/execute` `{address, amount_usd, approval_token}` →
  step 2: consumes the token (single-use; the handler's local state copy
  is cleared too so its save cannot resurrect it). Missing/expired/
  mismatched ⇒ 403 (`meme_approval_required` / `_expired` / `_mismatch`).
- `POST /api/expert/manual-entry` `{symbol, trade_type:"spot"}` — Expert
  only (`expert_mode_required` otherwise), kill-switch respected, real
  candles required (503 `market_data_unavailable` fail-closed), size/stop
  from `RiskManager`. Journalled with source `MANUAL_EXPERT_ENTRY`.

The daemon's legacy `--auto` flag / cloud-runner `lite` dispatch is now a
*request*: `auto_exec_allowed()` (pure, unit-tested matrix) decides, and a
refused request is journalled `AUTO_EXEC_REFUSED_MODE` and demoted to a
pending signal. Spot-disabled candidates are withheld before the brain
spend (`SIGNAL_WITHHELD`).

## LLM boundary (gate 6, proven by test)

`brain/analyst.py` extracts only `decision`/`confidence`/`rationale` from
provider output (anything else is dropped; invalid/failure ⇒ VETO).
`engine/tests/test_operating_modes.py::TestLLMBoundary` proves: extra
fields (risk %, orders, stop overrides) cannot change settings or the
`RiskManager` decision, and the brain modules contain no reference to
risk-profile mutation, mode requests, sniper execution, order placement,
or exchange endpoints. The LLM holds no exchange keys (provider source
only ever calls the configured LLM endpoint with its own API key).

## Where the state lives (M4.1: one shared copy via Neon)

Before M4.1 there were two notebooks: the Render server's
`engine_state.json` (dashboard/API/meme worker) and the repo-committed
copy the GitHub Actions cloud runner ticks against — flipping Autonomous
in the dashboard did not reach the cloud loop. Now `operating_mode` +
`enabled_types` live in Neon's `engine_settings` table (key/value,
last-write-wins per key) as the **single source of truth** for every
deployment; the local `engine_state.json` is the fallback when Neon is
unconfigured or unreachable (fail-closed semantics unchanged: fallback,
then Co-Pilot default — never more-autonomous-by-accident).

- Reads are cached 30s in-process (keyed by state-file path) so journal
  stamps don't query Neon per entry; a write refreshes the cache at once.
- Writes mirror to Neon *and* the local file. If the Neon write fails,
  the owner's request still succeeds locally and the response reports
  `neon_sync: "failed"` honestly (status exposes `settings_source`).
- Meme approval tokens deliberately stay local-only (minutes-lived,
  single-deployment flow).
- Requires `DATABASE_URL`/`NEON_DATABASE_URL` set in each deployment
  (Render env + the cloud runner's existing secret wiring). Without it
  the system behaves exactly as pre-M4.1 (per-deployment local files).

Known follow-up (not M4.1): the risk manager's start-of-day equity
memory resets per cloud tick, so the daily-loss breaker mainly bounds a
single cloud tick. Persisting day-start equity through the same shared
channel is the natural next hardening step.

## Open owner questions touched (not guessed)

- USER_INTENT §4.1 (Autonomous stake caps): **not invented**. Autonomous
  auto-executes under the existing risk law (1%/trade, 20% exposure, 3%
  daily loss — §2.21 kept defaults) via `RiskManager`, exactly as the old
  Lite flag did. Any tighter per-mode caps await the owner's answer.
- §4.6 (mode naming): labels renamed to owner names (Autonomous /
  Co-Pilot / Expert) with legacy values mapped; no UX redesign.
