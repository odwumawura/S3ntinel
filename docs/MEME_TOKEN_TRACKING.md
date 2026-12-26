# Meme-Token Tracking Lifecycle (⭐ Star / ⏭ Skip)

Implemented in `engine/s3ntinel/modes/sniper/tracking.py`, driven by
`worker.py` (`run_continuous_meme_worker`) and shared with
`alerts/telegram_bot.py` (`InteractiveTelegramBot`).

> Env vars referenced here (`DATABASE_URL`, `TELEGRAM_*`, `LLM_*`,
> `EXECUTION_MODE`, …) and where to set them (Render engine service,
> root directory `engine/`; Vercel dashboard) are documented in
> **README → Environment Variables**.

## Problem it fixes

The worker previously deduplicated meme alerts with an in-memory set
(`seen_tokens`, max 500). Every Render restart/redeploy — and every
eviction — forgot all seen tokens, so the same tokens were re-carded
as "new gems" forever. There was also no way to say "track this one"
or "never show me this again".

## Lifecycle

```
                 ┌──────────────────────────────────────────────┐
   hunter finds  │                                              │
   safe gem ───▶ alerted ──⭐ Star──▶ starred ──milestone──▶ alert sent
                 │  ▲            │        (2x/3x/5x/10x, -50%,
                 │  │            │         rug-death → archived)
                 │  │ re-alert   │
                 │  │ (once, AI- │ ⏭ Stop tracking (on milestone cards)
                 │  │  gated)    ▼
                 └── skipped ─── archived (terminal)
                      ▲
                      └── ⏭ Skip (from any card)
```

- **alerted** — card sent once (persist + Telegram both confirmed, the
  audit-B2 rule). Re-sightings refresh the record silently. Never a
  second discovery card.
- **starred** — tracked. Re-audited each worker cycle (throttled to
  `STARRED_REAUDIT_SECONDS` = 60s). Sends **milestone cards only**:
  2x / 3x / 5x / 10x vs the price when starred, −50% drawdown, and
  rug-death (archived). Each milestone fires once; a multi-milestone
  jump sends one combined update.
- **skipped** — suppressed. Re-audited at most every
  `SKIPPED_REAUDIT_SECONDS` = 600s (and whenever the hunter re-sights
  it). A re-alert requires **all** of:
  1. hunter-grade safety again (risk ≤ 25, not honeypot);
  2. a *material* improvement vs the frozen skip snapshot:
     risk ↓ ≥ 15 points, **or** liquidity ≥ 2× the skip value and
     ≥ $50k, **or** price ≥ 2× the skip price;
  3. hourly cooldown since the last re-alert attempt;
  4. **brain approval** when a real LLM is configured
     (`LLM_API_KEY` set, `LLM_PROVIDER=deepseek|openai`, via
     `brain/provider.py` — the same brain as the daemon copilot; the
     default provider is `deepseek` and the mock applies automatically
     when no key is set, so a configured key is never silently
     ignored). The LLM gets a skeptical second-opinion prompt plus
     rich context (current metrics, since-skip deltas/multiples,
     audit green/red flags, alert history) and answers
     APPROVE/VETO + confidence + rationale. APPROVE requires
     confidence ≥ 0.5; a veto — or any brain error (fail-closed,
     mirroring `AnalystAgent`) — suppresses the re-alert. The
     rationale is shown on the re-alert card (`🧠 Brain: …`), stored
     in `audit_details.last_realert_brain`, and every consultation is
     logged (`[worker brain] re-alert APPROVE (conf …, brain=…)`).
     With the mock provider (no key), criteria 1–3 alone decide.
  
  A re-alert returns the token to `alerted` (fresh ⭐/⏭ card stating
  why it resurfaced). At most one attempt per hour.
- **archived** — terminal (rugged/dead or tracking stopped). Never
  shown again.

## Buttons & callbacks

Discovery/re-alert cards carry `⭐ Star & Track` and `⏭ Skip` inline
buttons (`callback_data = meme:star:<address>` / `meme:skip:<address>`);
milestone cards carry `⏭ Stop tracking`. Pressing a button:

- answers the callback with a toast;
- applies the transition idempotently (Telegram replays after a
  restart are harmless) and **edits the original message in place**
  with a decision stamp (⭐ STARRED / ⏭ SKIPPED / TRACKING STOPPED),
  removing the buttons;
- only works from the configured operator chat
  (`TELEGRAM_CHAT_ID`); other chats get "Unauthorized chat."

The 24/7 worker drains `callback_query` updates every cycle
(`getUpdates` with `allowed_updates=["callback_query"]`, timeout 0).
`InteractiveTelegramBot` handles the same callbacks in its long-poll.
⚠️ Telegram allows only one `getUpdates` consumer per bot — run the
worker **or** the bot listener against a given bot token, not both.
(The production path is the worker.)

## Storage

`MemeTokenRegistry` (`tracking.py`):

- **Local JSON (primary)** — `settings.state_dir / "meme_tokens.json"`.
  Every write lands locally first (instant ⭐/⏭, works through Neon
  outages). Reads check local, then Neon (read-through backfill).
- **Neon (durable backup)** — table `meme_token_tracking`, `address`
  PRIMARY KEY, upsert via `ON CONFLICT` (created by
  `NeonClient.init_schema()`, mirrored in `db/neon_schema.sql`,
  drift-guarded by test). Dirty records batch-sync every
  `MEME_TRACK_SYNC_SECONDS` (default 600s — spaced past Neon's 5-min
  idle autosuspend so free-tier compute sleeps between syncs instead
  of burning CU-hours on the hunter's 25s cycle); operator decisions
  (⭐/⏭/stop) sync immediately. On startup and periodically the
  worker pulls Neon → local merged by recency, so stars/skips survive
  Render restarts despite the ephemeral filesystem. Without Neon
  configured the registry is local-only (previous fallback behavior).

Bot extras: manual audits (paste an address in Telegram) register the
token and gain the same ⭐/⏭ buttons; **`/tracked`** reports starred
tokens with current multiples and milestone history.

## Failure semantics (preserved from audit B2)

- A token is registered only after the Neon audit persist **and** the
  Telegram card both succeed; failures retry next cycle.
- Milestones/archive transitions are recorded only after their card
  sends; failures retry on the next tracking pass.
- One bad token never aborts a cycle.

## Tests

`engine/tests/test_meme_tracking.py` — milestone detection, re-alert
gate (incl. cooldown + brain veto), JSON-registry persistence across
instances (restart simulation), callback auth/idempotency/stamps,
card escaping/buttons, and worker-level starred-milestone +
skipped-suppression behavior.
