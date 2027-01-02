# Render runtime: resident tick, keepalive, GitHub cron demotion

**Why:** GitHub Actions scheduled workflows are best-effort — the first
feed-health run was created ~4h after its slot, and the majors tick
(`17,47 * * * *`) rode the same scheduler. Delays silently stretch the
30-min tick cadence and every run was a fresh process. The majors tick
now runs **inside the Render process** on a clock we control; GitHub
cron survives only as a *smart fallback* (below). (Meme worker and listing watcher were
already Render-resident threads; feed-health stays on GitHub — reporting
only, delays harmless.)

## Topology (one service, four threads)

`engine/render_entry.py` — the single `s3ntinel-worker` service — now runs:

| Thread | Cadence | Gated by |
|---|---|---|
| Meme hunter | ~25s (existing) | always |
| Listing-watch | 30s poll (existing, M6) | `LISTING_WATCH_ENABLED` |
| **Majors tick** | `MAJORS_TICK_INTERVAL_SECONDS` (default 1800s, clamp [60,3600]) | `MAJORS_TICK_ENABLED` (default **on**; `0/false/no/off` disables) |
| **Keepalive self-ping** | `KEEPALIVE_INTERVAL_MINUTES` (default 10, clamp [1,14]) | `RENDER_EXTERNAL_URL` present (Render-only; no-op locally) |

The tick thread calls the existing `start_daemon()` → `run_daemon_tick()`
with `auto_exec=False`: execution authority is the engine's own gate
(Autonomous + spot enabled + paper ceiling, M4), so behaviour matches the
old cloud runner without the legacy request flag's refusal-journal noise.
Kill-switch and operating-mode handling are unchanged (same code path).

**Do not create a second Render service for any of this** — one service,
one set of threads. Two services = duplicate meme hunters + double the
instance-hours (see free-tier math below).

## Keepalive vs Render free-tier spin-down

Render spins free web services down after 15 minutes without inbound
traffic; a spun-down service pauses *all* threads and loses local
filesystem changes. The keepalive thread pings the service's own public
`/health` (via `RENDER_EXTERNAL_URL`, through Render's proxy so it counts
as inbound) every 10 minutes — under the 15-minute threshold, so the
instance stays up. A 503 DEGRADED response still counts (request reached
the service). No external pinger (cronjob.org etc.) is required; one may
be added purely as redundancy.

Free-tier math (Render docs, Dec 2026): **750 instance-hours/workspace/
month**, charged per running service (not per thread). One always-on
service ≈ 720–744h/month — fits alone; a second always-on free service
would exceed the allowance and suspend until month reset. Threads inside
the one service add CPU/memory bursts (tick collectors), not hours.

## Honest health

- `/health` now also requires the tick thread (when expected) to be
  alive **and** ticking within ~2 intervals (startup grace mirrors the
  meme worker). Payload carries `majors_tick_*` ages/cycles/errors —
  lag is visible, never silent. `tick_thread=None` preserves legacy
  behaviour for tests/local callers.
- `/api/status` carries `majors_tick` (same status dict).
- Loop errors are recorded by exception *type* only (consecutive-error
  counter in status), consistent with the setup page's logging hygiene.

## GitHub cloud runner: smart failover (not a second driver)

The workflow has no schedule; an external cron dispatches it every
~30 min. Its first step is now the **failover gate**
(`engine/scripts/render_failover_gate.py`), which reads Render's
`/health` (`RENDER_HEALTH_URL`, repo-variable overridable):

| Render tick state | Gate decision | GitHub behaviour |
|---|---|---|
| Fresh (age ≤ 3600s, cycles ≥ 1) | `render_fresh` | **Stands down** — no tick, no Telegram, no DB writes. Render is sole driver |
| Stale / starting / tick absent / unreachable | `fallback` | Runs the tick itself; alerts Telegram (deduped: ≤1 per 6h episode, state persisted via the workflow's git state-commit) |
| Fresh again after a fallback episode | `render_fresh` + recovery | One "RENDER RECOVERED" notice, then silence |

Manual override: dispatch input `force_tick=true` runs the tick even
when Render is fresh. If the gate step itself errors, its outputs are
empty, which the tick step's condition treats as fallback (paper-safe
direction). Overlap race: if Render recovers mid-fallback-tick, one
cycle may double-tick in GitHub+Render — paper-only today; a Neon
lease/heartbeat would be required before any live pilot (M9/M10).

Scope limits: the fallback covers the **majors tick only**. Meme
worker and listing watcher remain Render-resident; their staleness
surfaces via `/health` (DEGRADED + ages) and the failover alert text
directs checking them, but GitHub does not run their loops.

**Owner setup:** keep the external cron dispatching the workflow every
~30 min — it is now the fallback's heartbeat trigger, and it standing
down silently when Render is healthy is the design, not a fault.

## Persistence caveat (unchanged, now more relevant)

Render's filesystem is ephemeral: redeploys/restarts/spin-downs lose
local files. The resident tick reduces fresh-process amnesia while the
service stays up, but durable truth remains Neon (`DATABASE_URL`) for
settings/journal sync — another reason that env var matters in prod.
Start-of-day equity in-process now survives across ticks *while the
service stays awake*; full cross-restart persistence remains the
previously deferred item (owner word pending).

## Owner checklist

1. Render env: verify `DATABASE_URL`, `TELEGRAM_BOT_TOKEN`,
   `TELEGRAM_CHAT_ID`, `LLM_API_KEY` set (blueprint secrets).
   **F1 API token (required since PR #63):** generate a long random
   secret locally — `openssl rand -hex 32` (or
   `python3 -c "import secrets; print(secrets.token_hex(32))"`) —
   set it as `S3NTINEL_API_TOKEN` here (Render restart picks up env),
   then paste the same value into the dashboard's Settings →
   Engine access token on each device (device-local storage, tested
   against the engine on save; rotations need no redeploy). Legacy
   fallback: `VITE_S3NTINEL_API_TOKEN` on Vercel still works when a
   device has no saved token, but it bakes the secret into public
   JS — remove it once every device carries its own. Unset
   ⇒ the engine refuses non-loopback `/api/*` calls (401, fail
   closed); loopback/local dev needs neither (for local dev
   *unset* the variable entirely — a set-but-blank token fails
   closed everywhere, loopback included, by design). **Configured ⇒ the
   token is required on every call, loopback included** — do not
   reintroduce a loopback exemption for the configured case: on
   Render all requests arrive via a local proxy as `127.0.0.1`, so
   exempting loopback silently disabled the gate for the whole
   internet (live-verified 2027-01-01; fixed same day). Quick check
   after any deploy: `curl -s -o /dev/null -w '%{http_code}'
   https://<service>.onrender.com/api/status` must print `401`
   without the header. Never paste the value
   into chat/git/issues. Rotate on suspected leak: generate a new
   value, update both platforms, redeploy both. Note the `VITE_*`
   copy ships in the dashboard bundle — this is an owner shared
   secret, not per-user auth (accounts are the F2 design track,
   `docs/ACCOUNTS_AND_SHARING_DESIGN.md`).
2. Optional LLM-role kill switches: `S3NTINEL_DISABLE_ROLES`
   (comma list, e.g. `reviewer,reflector,strategist,reporter`)
   makes those roles abstain entirely — same as the mock path,
   nothing logged/enforced. The deterministic core (sizing,
   stops, execution, reflection math) has no switch by design.
3. Optional: `MAJORS_TICK_INTERVAL_SECONDS` (default 1800 is the old
   cadence; shorter values tick more often — 1h candles make <15min
   mostly redundant), `KEEPALIVE_INTERVAL_MINUTES` (default 10).
3. Never set `S3NTINEL_SETUP_PAGE` on Render (setup-page flag).
4. Glance at Render **Usage** monthly: one always-on free service must
   stay under 750h.

## Evidence

11 new tests (`test_tick_loop.py`) + 10 failover-gate tests (`test_failover_gate.py`: decision table, 6h alert dedupe, recovery transition, 503-body parsing, GITHUB_OUTPUT/state writing); full suite **248 OK**: interval/enable parsers, loop
status accounting (success + error paths with injected fakes),
keepalive interval clamp + URL resolution + loop cycles, health gating
(legacy unchanged without tick thread; fresh tick healthy; stale/dead
tick → 503). Critical ruff clean. Live preview
verified: `/health` and `/api/status` expose `majors_tick` from the
running process.
