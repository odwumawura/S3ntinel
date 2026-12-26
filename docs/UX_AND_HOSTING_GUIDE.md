# S3NTINEL UX + Hosting Guide

> Status: **proposals only — no code was changed for this document.**
> Env-var contract: README → Environment Variables.
> Meme lifecycle design: `docs/MEME_TOKEN_TRACKING.md`.

## 0. The goal (as understood)

- **Dashboard = glanceable truth**: execution mode (paper/live), PnL, open positions, radar regime — answerable in 5 seconds, on mobile too.
- **Telegram = the command desk**: alerts arrive once, decisions (⭐ star / ⏭ skip / 🛑 panic) are one tap, and the bot acts like it *remembers*.
- **System promise**: no token is ever shown twice as "fresh". Memory lives server-side (Neon), not in chat scrollback or process RAM.

---

## 1. "Telegram still spamming — starred tokens show as fresh scans"

### How it is supposed to work

Worker → hunter finds gem → registry lookup:
`none` → card once → `alerted` · `alerted/starred` → silent refresh ·
`skipped` → silent unless brain-approved re-alert · `archived` → never.
Milestone cards for starred tokens say **🎉 TRACKED TOKEN HIT 2x** — if you're
seeing **🚀 GEM DISCOVERED**, the registry had **no record** of that address.
Ranked causes, most likely first:

### Cause 1 — Render is not running the tracking code and/or has no `DATABASE_URL` ⭐ most likely

- PR #2 (tracking) merged 2026-12-26. If the Render service didn't redeploy
  from latest `main`, the old in-memory-only worker is still spamming.
- Even on new code: if `DATABASE_URL` is **unset on Render**, the registry
  falls back to a local JSON file on the container filesystem. Render free
  services **sleep and restart**, and that filesystem is **wiped** — every
  restart forgets all stars/skips → fresh cards forever. This matches the
  symptoms exactly.
- **Confirm in 2 minutes:**
  1. Render → service → Logs. New code prints
     `Token tracking: ⭐ star = milestones · ⏭ skip = suppress (AI re-alert gate)`
     at startup. Absent → old code → trigger a deploy from latest `main`.
  2. Render → Environment: is `DATABASE_URL` set (same Neon string as the
     GitHub Actions secrets)? Voice `TELEGRAM_BOT_TOKEN` alone is not enough.
  3. In Telegram send `/tracked` twice across a worker restart — if it
     empties, storage is ephemeral.
  4. Neon console → `meme_token_tracking` table: rows appearing = registry alive.
- **Fix (config only, no code):** deploy latest `main` + set `DATABASE_URL`
  on the Render service. That alone should end the spam.

### Cause 2 — Split-brain between Neon and the JSON fallback (code flaw, fix proposed)

When Neon hiccups, writes fall back to local JSON; when Neon recovers, reads
hit Neon only and can't see those JSON records → registry miss → fresh card.
Proposed fix (needs code approval): on a Neon miss, also check the local
store and backfill Neon; or write-through to both. Until then, frequent Neon
outages + restarts can reproduce the symptom even with correct config.

### Cause 3 — Two `getUpdates` consumers (Render worker + a locally-run bot listener)

Telegram delivers each update to **one** poller. If you also run
`telegram_bot.py` on your PC, your ⭐ press may land there — and if that
process's registry is its local JSON/Neon differs, the Render worker never
learns you starred it. **Run exactly one consumer: the Render worker.**
Stop any local listener.

### Cause 4 — Perception

Milestone cards (🎉/📉/☠️ TRACKED…) are the tracker working. Fresh 🚀 cards
are causes 1–3. Quick tell: a starred token's milestone card shows
"Starred at $x → Now $y (2.50x)".

### If it still spams after Cause 1 is fixed — code fixes to approve

1. Registry read-through merge (Cause 2).
2. Discovery cards gain a history footer: `Seen 2× before · last alert 3h ago · ⭐ starred` — transparency kills perceived spam even when a card is legit.
3. Worker log line per re-sighting decision (`skip: already alerted`, `skip: archived`) so Render logs prove dedupe.
4. Optional: digest mode — if >N meme cards/hour, batch into one summary.

---

## 2. Telegram bot — UX improvement proposals (no code changed yet)

Current: /start /status /radar /pnl /panic /rearm /tracked, address-paste
audit, ⭐/⏭ cards. Proposals, highest value first:

1. **Edit-in-place for slow ops.** Audits and /radar currently post a new
   message then a result. Post "⏳ Auditing…" once and **edit** it with the
   result — halves chat clutter (do the same for milestone refreshes).
2. **Two-tap panic.** /panic (and its button) → "Tap 🛑 Confirm within 60s"
   state → executes. Prevents fat-finger disasters; /rearm gets a button too.
3. **Keyboards on status cards.** /status gains [🛑 Panic] [🔄 Refresh]
   [📈 Open Terminal]; /tracked gains [🔄 Refresh] and is sorted by current
   multiple desc with `▲2.34x · starred $0.0042 · 3h ago` lines — progress at a glance.
4. **History transparency on every card.** Discovery cards: "First seen 09:41 UTC · alerted 1×";
   re-alerts already state why (incl. 🧠 Brain rationale). Starred state should
   be visible/pressed-state on cards in case of long scrollback.
5. **Quiet hours / digest.** Setting (env or /quiet 8h): suppress non-urgent
   milestone cards, send one digest. Meme tokens move fast — default off, opt-in.
6. **Numbers reply.** "Reply with a number to ⭐/⏭" for clients/keyboards that
   miss buttons; plus `/star <address>` and `/skip <address>` commands as fallback
   (also fixes "button press lost" frustration — typed commands are unambiguous).
7. **BotFather polish.** Set bot description, short description, profile photo,
   and the command menu (`/tracked`, `/status`, `/radar`, `/panic`, `/help`) —
   most users never discover commands otherwise. Add a pinned "how to use" card.
8. **Consistent card grammar.** Every card: header → token → key numbers →
   mode watermark (PAPER) → actions. Icons + colour by severity already
   partially there; extend to /tracked and audits (🟢/🟡/🔴 already in audit).

## 3. Web dashboard — UX improvement proposals

Current: single 2980-line `App.jsx` (+ `Handbook.jsx`), tab = `?tab=` param
persisted in localStorage, mode-from-API + OFFLINE banner (Phase 1), Database
inspector modal.

1. **Add a "Tracked Tokens" view** (the missing mirror of Telegram): starred
   list with live multiples, milestone timeline, skip count, web-side
   ⭐/⏭ buttons (needs a small read/write API over the registry). This is the
   screen that proves "it remembers" — and ends fresh-scan confusion.
2. **Alert/activity feed**: unified timeline (alerted → starred → milestone →
   skipped → brain re-alert with rationale) from journal + `token_audits`.
   Dedupe made visible.
3. **Header chrome always answerable**: mode chip (PAPER/LIVE) + engine
   ONLINE/OFFLINE + last-updated seconds-ago + PnL — persistent on every tab,
   not just Overview. (OFFLINE logic exists; make it a header citizen.)
4. **Split the monolith** into Overview / Radar / Sniper / Journal / Tokens /
   Settings components. UX payoff: faster loads, per-view skeletons, deep-link
   per tab (Telegram links already use `?tab=sniper&token=` — keep that contract).
5. **Mobile-first pass**: Telegram deep-links open on phones — sniper wizard
   and tracked-tokens must be thumb-first (sticky bottom actions, big touch
   targets ≥44px, no hover-only affordances).
6. **Every view gets empty/loading/error states** (skeletons > spinners;
   OFFLINE banner is a good start — extend the pattern).
7. **Settings view (read-only)**: shows which env vars are configured
   (DATABASE_URL ✓, LLM: deepseek ✓…) without values — kills "is it set on
   Render/Vercel?" guesswork. Links to README → Environment Variables.
8. **Tokens explorer**: search by address/symbol/state, copy-address buttons,
   DexScreener links — parity with the Database inspector but human-readable.
9. **Contextual help over a separate Handbook page**: "?" tooltips inline;
   keep Handbook as long-form, link from tooltips.
10. **Polish**: ⌘K command palette, keyboard shortcuts, aria-labels/focus
    states, tabular numbers for prices, consistent `▲▼` deltas.

---

## 4. Where to host the bot — tutorial

### Architecture you'll run (same for every option)

```
Telegram ◄──┌─ Render (root: engine/, Dockerfile) ── API/health + 24/7 meme worker + bot handling
            │        │  DATABASE_URL
            │        ▼
            │      Neon (Postgres)
            └─ Vercel ─ dashboard (VITE_API_URL → Render) + api/hunt.js (no env)
   Optional: GitHub Actions cloud runner (30-min market daemon) via cron-job.org
```

### Option A — Render free + Neon (current setup, fixed) — $0

1. **Neon:** create project → copy connection string (`postgresql://…`).
2. **Telegram:** @BotFather → `/newbot` → save token; message the bot once,
   get your chat ID (via `getUpdates` or `@userinfobot`).
3. **Render:** New Web Service → connect repo → **Root Directory `engine/`** →
   Runtime: Docker (uses `engine/Dockerfile`, entrypoint `render_entry.py`) →
   Environment variables (Render dashboard → Environment):
   `DATABASE_URL`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`,
   `LLM_PROVIDER=deepseek`, `LLM_API_KEY=<your key>`, `EXECUTION_MODE=paper`.
   (Full list: README → Environment Variables.)
4. **Deploy**, then verify: open the service URL → health JSON `HEALTHY`;
   Logs show the ⭐-tracking banner; Telegram `/tracked` replies.
5. **Keep-alive (free tier sleeps):** cron-job.org → ping your Render URL
   every 10 min (as in the infra tracker).
6. **Vercel:** import same repo (root `vercel.json` wires dashboard + api
   services) → set `VITE_API_URL=https://<your-render-service>.onrender.com`
   → Deploy. Dashboard should show engine ONLINE.
7. **Smoke test:** paste a token address in Telegram → audit card with
   ⭐/⏭ → press ⭐ → `/tracked` shows it → wait cycles: re-sightings stay silent.

⚠️ On free Render the filesystem is ephemeral — **without `DATABASE_URL`
the registry (and stars) reset on every restart** (Cause 1). The DB is not
optional for sane dedupe.

### Option B — Render paid (~$7/mo)

Same as A, minus sleep/ephemeral worries (instance always on, disk persists).
Still set `DATABASE_URL` (multi-process safety + backups). Best effort/reward
if you live in Telegram alerts.

### Option C — Fly.io

`fly launch` with the existing `Dockerfile`, `fly secrets set …` for the same
env vars, volumes if you want local state. Always-on small machines are cheap;
more moving parts than Render for a solo operator.

### Option D — Hetzner VPS + Docker (~€4–5/mo)

One small VM, `docker compose up` the engine Dockerfile, Caddy/Traefik for
TLS, same env vars in an `.env` on the box. Cheapest always-on + persistent
disk, but **you** own updates, backups (dump Neon or volume), and hardening.
Pick this if you'll run it for years.

### Option E — Keep it at home / always-on PC or Raspberry Pi

Runs `python render_entry.py` + `InteractiveTelegramBot` locally. Zero cost,
but your home IP/power becomes the uptime — and remember Cause 3: only **one**
`getUpdates` consumer (local listener XOR Render worker, not both).

### Decision matrix

| | Cost | Sleep/latency | Persistent disk | Ops effort | Bot+worker together |
|---|---|---|---|---|---|
| A Render free + Neon + keep-alive | $0 | sleeps w/o ping (≤1 min wake) | ephemeral (Neon covers state) | low | ✅ |
| B Render paid | ~$7/mo | none | ✅ | low | ✅ |
| C Fly.io | ~$2–7/mo | none | volume optional | medium | ✅ |
| D Hetzner VPS | ~€4–5/mo | none | ✅ | high (self-managed) | ✅ |
| E Home/Pi | $0 | none (if power stays) | ✅ | medium | ✅ (sole consumer) |

**Recommendation:** A now (with `DATABASE_URL` fixed — likely your whole
spam problem), B if alerts-during-sleep matter, D if you want it forever-cheap.

### Hosting pitfalls checklist

- [ ] Latest `main` deployed (check the ⭐ banner in Render logs)
- [ ] `DATABASE_URL` set **on the Render service** (not just GitHub secrets)
- [ ] Exactly **one** Telegram `getUpdates` consumer running
- [ ] `LLM_PROVIDER` not stuck on `mock`; `LLM_API_KEY` present (watch for `[worker brain]` log lines)
- [ ] `EXECUTION_MODE=paper` until a live adapter exists
- [ ] Vercel: `VITE_API_URL` = Render URL, then **redeployed**
- [ ] Smoke test: audit → ⭐ → `/tracked` → silence on re-sightings

---

## 5. Suggested implementation order (on your approval)

1. **Config only (now):** redeploy latest `main` on Render + set `DATABASE_URL` (likely ends the spam).
2. **Small code:** registry Neon↔JSON read-through merge; discovery-card history footer; `/star` `/skip` typed commands; audit/track edit-in-place.
3. **Telegram UX batch:** two-tap panic, status/tracked keyboards, BotFather polish (tutorial screenshots).
4. **Dashboard:** Tracked Tokens view + registry API; component split; header chrome polish.
5. **Hosting:** move to paid/always-on only if free-tier sleep still hurts after step 1.

*No code was modified in producing this guide.*
