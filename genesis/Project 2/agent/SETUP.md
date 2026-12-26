# Alerting setup — Telegram + GitHub Actions

Total time: about 15 minutes. No server, no cost, no API keys beyond a Telegram bot.
Accra is **UTC+0 year-round**, so every time in this system is both UTC and your local time.

---

## Step 1 — Create your Telegram bot (2 min)

1. Open Telegram, search for **@BotFather**, start a chat.
2. Send: `/newbot`
3. It asks for a **name** (anything, e.g. `Trader Companion`) → send it.
4. It asks for a **username**, which must end in `bot` (e.g. `my_trader_companion_bot`) → send it.
5. BotFather replies with a token like:

   ```
   7712345678:AAH9xK2mPqR7vT4nL8wZ3yB6cD1eF5gH0jK
   ```

   **That is `TELEGRAM_TOKEN`. Keep it secret** — anyone with it controls your bot.
6. Now open a chat with **your** new bot (BotFather gives you the link) and send it `/start`.
   *This step is required.* A bot cannot message you until you have messaged it first.

---

## Step 2 — Get your chat ID (1 min)

With the token from step 1, open this URL in a browser (replace `<TOKEN>`):

```
https://api.telegram.org/bot<TOKEN>/getUpdates
```

Look for `"chat":{"id":` and copy the number. It will be positive for a personal chat.

```
{"ok":true,"result":[{"message":{"chat":{"id":123456789, ...
```

**That number is `TELEGRAM_CHAT_ID`.**

---

## Step 3 — Test it locally before anything else (2 min)

```bash
cd /path/to/your/project

export TELEGRAM_TOKEN="7712345678:AAH9xK..."
export TELEGRAM_CHAT_ID="123456789"

python3 agent/run_alerts.py --test
```

You should get a Telegram message within a few seconds. **If you don't, stop and fix this before
continuing** — everything downstream depends on it.

Common failures:

| Error | Cause |
|---|---|
| `401 Unauthorized` | Wrong token. Re-copy it from BotFather. |
| `400 Bad Request: chat not found` | You never sent `/start` to the bot (step 1.6), or the chat ID is wrong. |
| `RuntimeError: TELEGRAM_TOKEN ... not set` | The `export` didn't apply — you're in a different shell. |
| Nothing at all | The bot is in your Telegram but notifications are muted for that chat. |

Then verify the detection logic with no credentials at all:

```bash
python3 agent/test_pipeline.py      # 6 tests, should print all PASS
python3 agent/run_alerts.py         # a dry run — checks, prints, sends nothing
```

---

## Step 4 — Put it on GitHub (5 min)

If your project isn't a repo yet:

```bash
git init
git add .
git commit -m "crypto alerts agent"
git branch -M main
git remote add origin https://github.com/<YOU>/<REPO>.git
git push -u origin main
```

Make sure these files exist at the repo root — the workflow expects them:

```
.github/workflows/alerts.yml
agent/run_alerts.py
agent/config.py
agent/alerts.py
agent/alert... (all the agent/*.py files)
data/btc_daily_drawdown_2011_2026.csv
```

---

## Step 5 — Add your secrets (2 min)

In your repo: **Settings → Secrets and variables → Actions → New repository secret**

| Name | Value |
|---|---|
| `TELEGRAM_TOKEN` | the token from BotFather |
| `TELEGRAM_CHAT_ID` | the number from step 2 |

Secrets are encrypted and never appear in logs. **Never commit the token to a file.**

---

## Step 6 — Turn it on (1 min)

1. Go to the **Actions** tab. If prompted, click **"I understand my workflows, go ahead and enable them."**
2. Select **Crypto alerts** in the left sidebar.
3. Click **Run workflow → Run workflow** (the `workflow_dispatch` trigger).
4. Wait ~60 seconds, then check Telegram.

On the first run it will also send a **daily briefing** — that's expected, it's the digest seeding itself.

After that it runs on its own every 15 minutes.

---

## The GitHub minutes math — read this before you leave it running

GitHub gives **unlimited** Actions minutes on **public** repos and **2,000/month** on **private** ones.
Each run costs roughly 2 billed minutes (GitHub rounds up per job; checkout + Python + pandas install + run).

| Cadence | Runs/month | Private-repo minutes | Verdict |
|---|---|---|---|
| Every 15 min | ~2,900 | ~5,800 | ✗ over the 2,000 free tier |
| Every 30 min | ~1,460 | ~2,900 | ✗ still over |
| **Hourly** | **~730** | **~1,460** | **✓ safe on private** |
| Every 15 min | ~2,900 | — | ✓ fine on **public** |

**If your repo is private, edit `.github/workflows/alerts.yml` and change the cron to hourly:**

```yaml
  schedule:
    - cron: '0 * * * *'
```

That is completely fine for this use case. The entire analysis this system is built on uses **daily
closes** — a crossing detected up to 60 minutes late changes nothing about a decision made on a daily
chart. Don't burn quota chasing minutes you don't need.

---

## Step 7 — Confirm it's healthy

- **Actions tab → Crypto alerts**: recent runs should be green.
- Each run commits to `agent/state/`. If you see commits titled `state: 2026-09-28T...`, the loop is alive.
- `agent/state/alert_state.json` holds which alerts are armed and when each last fired.
- `agent/journal/alerts.jsonl` is an append-only history of everything that fired. **Keep this** — it's
  how you'll learn which rules are noise.

---

## Tuning it (edit `agent/config.py`, nothing else)

```python
MIN_SEVERITY = "info"      # everything, immediately  <- you are here
#              "watch"     # act + watch interrupt, info waits for the digest
#              "act"       # only the 3 high-consequence rules interrupt

DIGEST_HOUR_UTC = 8        # 08:00 Accra
QUIET_HOURS = None         # try (22, 7) to mute info/watch overnight; "act" always gets through
CUSTOM_LEVELS = [(80000,"below"), (85000,"below"), (95000,"above"), (100000,"above")]
```

**You chose full volume, and I think that's the right way to start.** Run loud for 2–3 weeks. Read
`agent/journal/alerts.jsonl` at the end of it and ask which alerts you actually acted on. Then raise
`MIN_SEVERITY` and let the rest sink into the digest. Every rule also has its own cooldown (24h–168h), so
no single rule can repeat more than once a day even at 15-minute cadence.

---

## Adding a rule

Append to `RULES` in `agent/alerts.py`:

```python
dict(id="my_rule", severity="watch", direction="above", metric="price",
     level=95000, level_name="my level $95,000",
     hysteresis=0.02,      # must retreat 2% before it can fire again
     cooldown=72,          # hours before it may repeat
     msg="BTC crossed above $95,000."),
```

Then run `python3 agent/test_pipeline.py` to confirm nothing broke.

---

## Known limitations, so you're not surprised

- **GitHub cron is not precise.** Scheduled runs are commonly delayed 5–15 minutes under load, and are
  skipped entirely during platform incidents. This is a monitoring tool, not an execution system.
- **Scheduled workflows pause after 60 days of repo inactivity.** Your own state commits keep it alive,
  so in practice this won't trigger.
- **Secrets never reach your machine** — the bot token lives only in GitHub and your local shell.
- **The agent cannot see what causes crashes.** It monitors funding rates for crowding, but
  off-balance-sheet leverage and failing counterparties are invisible until they break.
- **Everything is read-only.** No orders, no keys, no funds. The bot token can only send messages.

---

## Turning it off

- Pause: **Actions → Crypto alerts → ⋯ → Disable workflow**
- Stop the bot entirely: revoke the token with BotFather (`/revoke`)
