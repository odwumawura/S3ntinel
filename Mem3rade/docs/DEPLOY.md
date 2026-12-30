# DEPLOY.md — free-tier deployment (while developing)

> Goal: run the paper experiment 24/7 at ~1-minute cadence without paying.
>
> **Why not GitHub Actions for scheduling?** DYOR (Dec 2026): GitHub's
> `on.schedule` has a known platform-side reliability problem — median delay
> was measured at ~8–13 HOURS late, only ~21% of runs landed within 15 min,
> and queued runs are silently dropped (see CHANGELOG 2026-12-28). Never use
> it for time-sensitive execution. It is kept only as a screening/alerting
> fallback (see bottom).

## Path A (chosen): Vercel + Turso + cron-job.org

```
cron-job.org (every 1 min, GET + secret)
        │
        ▼
Vercel function  /api/cron-run      ← validates CRON_SECRET
        │                             runs ONE engine cycle
        ▼                             (exits → discovery → safety → entries)
Turso cloud DB (libSQL, free tier)  ← same schema as local SQLite
        │
        ▼
Vercel dashboard  /  /api/status …  ← reads the same DB
        │
        ▼
Telegram alerts (same notifier as local)
```

- **Turso** = managed libSQL (SQLite over HTTP). Free tier is ample for a
  paper run (5 GB, plenty of row reads).
- **Vercel** Hobby hosts the whole app as ONE Python Function (Flask, WSGI,
  Fluid compute — concurrent requests share a warm instance). A cycle takes
  ~3–10 s — comfortably inside the 30 s cap set in `vercel.json`.
- **cron-job.org** pings the endpoint every minute (Vercel's own Hobby cron
  runs only daily). Overlapping pings are safe: the cycle takes a
  `cycle_lock_until` single-flight lock in the DB (plus an in-instance
  thread lock) — a second ping while one cycle runs returns
  `{"skipped": true}`.

### Code map (already built)

| Piece | File | Notes |
|---|---|---|
| Turso client (sqlite3-compatible shim, HTTP) | `src/db_remote.py` | activated by env vars, zero new deps |
| Backend dispatch | `src/db.py:get_conn()` | `TURSO_DATABASE_URL` set ⇒ Turso; else SQLite file (`BOT_DB_PATH` override; `/tmp/bot.db` on Vercel) |
| Shared one-cycle runner | `src/engine.py:run_cycle()` | used by local loop, `bot.py --once`, and the cloud endpoint |
| **Vercel entrypoint (ONE Flask app)** | `api/app.py` | routes: `/` (dashboard), `/setup` (explainer), 6 data APIs, `POST /api/scan` (no-op), `GET /api/cron-run` (secret-guarded cycle) |
| Entrypoint declaration | `pyproject.toml` | `[tool.vercel] entrypoint = "api.app:app"` — REQUIRED or the build fails with FLASK_ENTRYPOINT_NOT_FOUND |
| Function config | `vercel.json` | `functions.api/app.py`: maxDuration 30, `includeFiles` `{src/**,dashboard/**,config.yaml}` — REQUIRED or the runtime bundle lacks the project modules (build imports fine in the full repo, but every request then 500s `FUNCTION_INVOCATION_FAILED`; include/exclude are mutually exclusive) |

On the cloud dashboard, "Scan now" is a friendly no-op (returns ok, refreshes
data) — cloud scans are cron-driven. `/setup` exists as a key-entry form only
on the LOCAL dashboard; on cloud it explains that keys live in Vercel's
environment variables.

### Cutover checklist (one time, ~15 minutes)

1. **Turso**: sign up at turso.dev (free, GitHub login works) → create a
   database (any name, e.g. `mem3rade`) → create a database **token** →
   copy the **libsql URL** (`libsql://<name>-<org>.turso.io`) and the token.
2. **Save both on the local dashboard 🔑 keys page** (`TURSO_DATABASE_URL`,
   `TURSO_AUTH_TOKEN`) — this makes LOCAL runs read/write the SAME cloud DB
   when you want them to; until you paste them, the local run keeps its own
   file DB and nothing changes. (Never paste keys into chat.)
3. **Vercel**: sign up (GitHub login) → import the `odwumawura/Mem3rade`
   repo → framework preset "Other" → add Environment Variables:
   - `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN`, `CRON_SECRET`
     (make one up, e.g. a long random string — it guards the cycle endpoint),
   - `BOT_ENTRY_MODE` = `auto` (Hands-Free) or `ask` (Ask First: every buy
     waits for your ⚡ Telegram tap; unknown values fail closed to ask),
   - plus the API keys: `DEEPSEEK_API_KEY`, `TELEGRAM_BOT_TOKEN`,
     `TELEGRAM_CHAT_ID`, `HELIUS_API_KEY` (same values as your `.env`).
   - Deploy. (Changing env vars later requires a Redeploy to take effect.)
4. **cron-job.org**: sign up free → new cron job → URL
   `https://<your-app>.vercel.app/api/cron-run?secret=<YOUR_CRON_SECRET>`
   → schedule "every 1 minute" → save + "Run now" to test.
5. **Verify**: you should get the Telegram "engine starting" summary from
   the first Vercel invocation; `https://<app>.vercel.app/` shows the
   dashboard reading the shared DB; the first cycle creates the schema in
   Turso automatically.

### Two-DB note (IMPORTANT — decision made 2026-12-29)

**Decision: CLOUD ONLY.** Once cron-job.org is confirmed working, the local
loop is no longer restarted and the Turso cloud DB is the single experiment
of record; local run-2 (`data/bot.db`) stays archived for analysis. Until
then the local loop runs as the fallback. Do NOT paste Turso keys on the
local 🔑 page while the cloud cron is active — two runners on one DB would
double-trade. If you ever want a local experiment again, give it its own
fresh DB (rename `data/bot.db`) and expect separate Telegram alerts.

## GitHub Actions — demoted to fallback

`.github/workflows/scan.yml` stays, but is a SAFETY NET only (screening +
Telegram alerting; its cached DB is disposable). Because Actions cannot
guarantee timing, never rely on it for exits/entries.

## What we deliberately did NOT do
- Deploy live trading to any shared/free infra (keys in someone else's
  runtime = no). Live stays local-only behind the double guard.
- Put secrets in the repo, Actions logs, workflow files, or Vercel logs —
  secrets only ever travel as repo secrets / `.env` / Vercel env vars.
- Pay for anything. Every piece above is free tier.

## Operations cheat-sheet
| Task | Command / place |
|---|---|
| Push + sanitize | `python scripts/git_push.py --message "..."` |
| Verify token scope | `python scripts/check_keys.py` |
| Trigger a cloud cycle now | browser: `.../api/cron-run?secret=…` or cron-job.org "Run now" |
| Cloud function logs | Vercel dashboard → project → Deployments → Functions |
| Reset the cloud experiment | Turso: delete tables (or the DB) → next cycle recreates schema |
| Kill the cloud bot for the night | pause the cron-job.org job (no pings ⇒ no cycles) |
