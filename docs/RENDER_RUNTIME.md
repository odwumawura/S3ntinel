# Render runtime: resident tick, keepalive, GitHub cron demotion

**Why:** GitHub Actions scheduled workflows are best-effort — the first
feed-health run was created ~4h after its slot, and the majors tick
(`17,47 * * * *`) rode the same scheduler. Delays silently stretch the
30-min tick cadence and every run was a fresh process. The majors tick
now runs **inside the Render process** on a clock we control; GitHub
cron is a manual fallback only. (Meme worker and listing watcher were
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

## GitHub cloud runner: manual fallback

`.github/workflows/s3ntinel_cloud_runner.yml` schedule removed; it
remains dispatchable manually ("Run workflow") for disaster recovery
only. Re-adding a cron there would double-tick alongside Render. The
workflow still commits state/journal back to git when manually run;
the Render process persists via Neon (shared settings/journal sync)
+ ephemeral local files.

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
2. Optional: `MAJORS_TICK_INTERVAL_SECONDS` (default 1800 is the old
   cadence; shorter values tick more often — 1h candles make <15min
   mostly redundant), `KEEPALIVE_INTERVAL_MINUTES` (default 10).
3. Never set `S3NTINEL_SETUP_PAGE` on Render (setup-page flag).
4. Glance at Render **Usage** monthly: one always-on free service must
   stay under 750h.

## Evidence

11 new tests (`test_tick_loop.py`): interval/enable parsers, loop
status accounting (success + error paths with injected fakes),
keepalive interval clamp + URL resolution + loop cycles, health gating
(legacy unchanged without tick thread; fresh tick healthy; stale/dead
tick → 503). Full suite **234 OK**; critical ruff clean. Live preview
verified: `/health` and `/api/status` expose `majors_tick` from the
running process.
