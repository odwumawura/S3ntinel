# M0 Ops Truth-Check (Dec 2026)

Scope: Milestone M0 of `docs/MILESTONE_PLAN.md` — PR quality gate + free-tier
ops verification + docs-hygiene findings. Methods: GitHub CLI, repo config
review, local test/lint/build runs, pattern counts (values never printed).
Sandbox limits are stated honestly where a check could not be completed.

## 1. PR quality gate — was missing, now added

**Before M0:** the only workflow was `s3ntinel_cloud_runner.yml` (the 30-min
market runner). No PR test/lint gate existed.

**Added:** `.github/workflows/pr_checks.yml` — on every PR to `main`:
Python suite (96 tests) + critical ruff lint, JS API tests (7), dashboard
oxlint (errors fail) + vite build. No direct-to-main merges from here on.

**Local evidence (pre-PR runs, this branch):**

| Check | Result |
|---|---|
| Python `unittest discover` | 96 tests OK, exit 0 (3.5s) |
| Ruff critical (`E9,F63,F7,F82`) | All checks passed |
| Ruff full-rules baseline | 233 findings (BLE001 broad-except ×120, I001 ×44, S110 ×29, F401 ×13…) — burn-down target, not yet gated |
| API `node --test` | 7 pass / 0 fail |
| Dashboard oxlint | 0 errors, 34 warnings (exit 0) |
| Dashboard `vite build` | Success |

## 2. GitHub Actions cloud runner — healthy

Last 8 runs (schedule + manual dispatch) all `completed / success`,
~35s–1m11s each (`gh run list`). Cron `17,47 * * * *` per workflow.

**Could not verify:** repo secret *names* — `gh secret list` returns 403
(integration permission). Owner to confirm in GitHub → Settings → Secrets:
`DATABASE_URL` (or `NEON_DATABASE_URL`), `TELEGRAM_BOT_TOKEN`,
`TELEGRAM_CHAT_ID`, `LLM_API_KEY`. Note: a green runner does **not** prove
`DATABASE_URL` is set — the code falls back to local files when it is not.

## 3. Render (meme worker + API) — owner dashboard check required

Repo config (`render.yaml`): exactly **one** service (`s3ntinel-worker`,
branch `main`, Docker context `./engine`, health `/health`, secrets
`sync: false`). Sandbox fetch of `https://s3ntinel-worker.onrender.com/health`
failed at transport level — **inconclusive, not evidence of downtime**
(the owner confirmed the dashboard working in Dec 2026).

Owner to verify in the Render dashboard (2 minutes):
- [ ] Exactly **one** `s3ntinel-worker` service/instance running (duplicates
      = duplicate hunters/Telegram cards).
- [ ] Env set: `DATABASE_URL`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`,
      `LLM_API_KEY` (if used), `EXECUTION_MODE=paper`.
- [ ] Latest deploy is from `main`; `/health` shows healthy + worker active;
      logs show worker cycles without duplicate Telegram cards.

## 4. Vercel (dashboard) — reachable; env is build-time

`https://s3ntinel.vercel.app` served the dashboard app when fetched.
Owner to verify in Vercel → Settings → Environment Variables:
- [ ] **Production** `VITE_API_URL=https://s3ntinel-worker.onrender.com`
      (URL per tracker docs) — and a **redeploy happened after** it was set
      (Vite env is build-time; setting without redeploy changes nothing).
- [ ] In a browser the dashboard shows the engine **ONLINE** (not
      `ENGINE OFFLINE`), snipe enabled.

## 5. Docs hygiene — duplicates, conflicts, one exposed-looking value

Findings (fresh scan, Dec 2026; sensitive values never printed, counts only):

- `AGENT_BRIEF.md` and `docs/00_AGENT_PRIMARY_DIRECTIVE_AND_FAQ.md` are
  **byte-identical duplicates**.
- Root and `docs/` copies of `INFRASTRUCTURE_AND_OPERATIONS_TRACKER.md`
  **diverge** (two maintained copies of the same tracker).
- The `docs/` tracker contains **5 unresolved merge-conflict blocks**
  (starting lines 4, 24, 66, 75, 98; markers against commit `92f891b`).
- Pattern counts per tracker copy: **1 `postgres://` URL match in each copy**;
  0 telegram-token / `sk-` / key-assignment matches (these patterns). If that
  DSN is real, treat it as an exposed credential: **rotate the Neon password
  regardless of which cleanup option is chosen** — rotation is the real fix.

**Resolution (Dec 2026, UI-3 guardrail): verified END-TO-END across all
358 commits** — every credentialed DSN ever committed (both tracker copies,
49 commits before the Dec-27 Option-A scrub) is the identical placeholder
`postgres://user:pass@ep-xxx.neon.tech/neondb` (user `user`, 4-char password,
host `ep-xxx`). No real Neon endpoint host and no Telegram token exists
anywhere in history. **No credential was ever exposed; no rotation or
history purge is required.** The Option-A tree scrub (commit `07d49bb`) is
the correct and sufficient remedy. Prevention going forward:
`engine/scripts/secret_scan.py` (tracked-file scan, reviewed-placeholder
allowlist, `sk-`/Telegram/libsql patterns included) runs in CI
(`pr_checks.yml`) and as a unit test (`tests/test_secret_scan.py`).

**Cleanup options — owner's decision required (not executed in M0):**

- **A. Tree-only scrub (recommended now):** keep the `docs/` copies canonical,
  delete the root duplicates, resolve the 5 conflict blocks (owner glances at
  each), redact the DSN to a placeholder. Fast, safe; pushed history unchanged.
- **B. A + history purge:** rewrite `main` to remove the DSN from all commits,
  force-push (lease), coordinate redeploys. Old values still exist in any
  clone/fork — hence rotation first either way. Decide B only after confirming
  whether the DSN was ever real.

## 6. Verdict

M0 gate is in place (pending this PR going green). Runner healthy. Render/
Vercel/Neon settings need the owner's 2-minute dashboard confirmations above —
the sandbox cannot see them, and this doc does not pretend otherwise.
