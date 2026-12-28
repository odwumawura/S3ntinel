# Local secrets setup page (`/setup`)

**Purpose:** paste credentials (LLM key, Telegram token/chat, Neon URL)
into a masked form in the browser; they are written to the workspace's
local `engine/.env` (git-ignored) — the exact file the bot loads — so
tests and local runs can use real credentials **without keys ever
passing through chat**. Mechanism adapted from the owner's earlier bot,
fixed for the two bugs that bit there (stale placeholders, dishonest
status rendering). Code: `engine/s3ntinel/setup_page.py` (logic),
`engine/render_entry.py` (routes), `engine/scripts/check_keys.py`
(verification).

## The path a key travels

```
browser /setup form ──POST──▶ render_entry do_POST ──▶ setup_page.update_env()
        │                                                        │
        │                                          engine/.env (git-ignored)
        │                                                        │
        │                                   config.py load_dotenv(override=True)
        └─ statuses re-read from disk each render (masked previews only)
```

## Load-bearing details

1. **Canonical file = `engine/.env`** — the path `config.py` loads
   (`BASE_DIR` is `engine/`). One file, no ambiguity. Already covered by
   `*.env` (root) + `engine/.gitignore` — verify anytime with
   `git check-ignore -v engine/.env`; if `git status` ever shows it, stop.
2. **`override=True` fix** (`config.py`): with the dotenv default
   (`override=False`), empty placeholders in the process env (`KEY=`)
   silently shadow real file values — the exact bug that made saved keys
   look unsaved before. File values now win over empty/unset process
   values; genuinely set platform values are never trampled
   (`apply_env_file` gap-fill semantics). On Render no `.env` ships, so
   platform env is unaffected there.
3. **Truthful rendering:** every GET/POST response re-reads the file from
   disk and shows masked previews (`sk-t…ue99`) or `empty`. No in-memory
   placeholders exist to go stale.

## Write-path rules (`update_env`)

- **Allowlist only** — exactly the credentials `config.py` reads:
  `LLM_API_KEY`, `LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_MODEL`,
  `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `DATABASE_URL`,
  `NEON_DATABASE_URL`. Anything else submitted is ignored (counted, not
  written). **`EXECUTION_MODE` is deliberately not on the page** — this
  form is for credentials, never for touching the execution ceiling.
- **Blank = unchanged** (saving one key never erases another);
  **clear checkbox = explicit wipe** (`KEY=` line).
- **Line-level rewrite:** only matching `KEY=` lines change; comments and
  unrelated lines are preserved.
- **Newline injection rejected:** a pasted value containing a newline
  (which could forge extra `KEY=` lines) is refused with a 400.
- Quotes from a paste (`"sk-…"`) are unwrapped once, for convenience.

## Security properties

- Secret inputs are `type="password"`; values are **never rendered back**
  (masked previews only, full-hide under 12 chars), **never logged**
  (server logs counts per save; errors report exception type only), and
  never printed by `check_keys.py`.
- **Sandbox-gated:** routes exist only when `S3NTINEL_SETUP_PAGE=1` is set
  in the server process environment (done by the operator for preview
  servers). The flag is **never** set on the public Render deployment —
  there `/setup` 404s both GET and POST. Do not add it to Render env.
- Keys live only in this workspace's git-ignored `engine/.env`. They are
  not committed, not pushed, and not part of any PR. If the workspace is
  reset, re-paste via the page.

## Verification

```
cd engine && python scripts/check_keys.py          # masked live tests
cd engine && python scripts/check_keys.py --fix    # also discovers Telegram chat ID
```

Live-tests each saved credential (LLM `/models`, Telegram `getMe`, Neon
SELECT-only table counts) and prints masked results. From egress-
restricted sandboxes these calls report `FAILED (URLError)` — that means
"unreachable from here", not "bad key"; the same saved values work
wherever the bot can reach the provider.

## Tests

`engine/tests/test_setup_page.py` (14): allowlist rejection incl.
`EXECUTION_MODE`, injection rejection with file untouched, blank/clear
semantics, comment preservation, masking invariants, gap-fill loading.
Live-verified end-to-end against the preview server with a fake key
(masked round-trip, injection ignored, clear works, git-ignored).
