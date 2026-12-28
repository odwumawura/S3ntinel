"""Local secrets setup page logic (sandbox/preview only).

Mechanism (mirrors the proven pattern from the owner's earlier bot, adapted
to S3ntinel's layout):

    browser /setup form ──POST──▶ update_env() ──▶ engine/.env (git-ignored)
                                                     │
    config.py load_dotenv(BASE_DIR/".env") ◀─────────┘  (the bot's source of truth)

Design rules (see docs/SETUP_PAGE.md):
- **Allowlist only.** Only ``SETUP_FIELDS`` names can be written. Anything
  else in a submission (incl. ``EXECUTION_MODE``) is ignored — the page is
  for credentials, never for raising the execution ceiling.
- **Blank = unchanged; explicit clear checkbox = wipe** (``KEY=`` line).
- **Line-level rewrite:** only matching ``KEY=`` lines change; comments and
  unrelated lines are preserved byte-for-byte.
- **Values are never logged and never rendered back.** Status rendering
  shows masked previews only; the file is re-read on every render, so the
  page can never display stale placeholders (the override bug class).
- The HTTP routes are gated by the ``S3NTINEL_SETUP_PAGE`` flag in
  ``render_entry`` and must never be enabled on the public Render deploy.
"""
from __future__ import annotations

import html
import os
import re
from pathlib import Path
from urllib.parse import parse_qs

ENGINE_DIR = Path(__file__).resolve().parent.parent

# Canonical secrets file: the exact path config.py loads
# (load_dotenv(BASE_DIR / ".env") with BASE_DIR == engine/). Single source
# of truth — there is intentionally no second .env location.
def default_env_path() -> Path:
    return ENGINE_DIR / ".env"


# Allowlist of writable variables: exactly the credentials/settings that
# engine/s3ntinel/config.py actually reads, nothing more.
SETUP_FIELDS: list[dict] = [
    {"name": "LLM_API_KEY", "label": "LLM API key", "secret": True,
     "hint": "DeepSeek / OpenAI / custom-provider key (never shown back)"},
    {"name": "LLM_PROVIDER", "label": "LLM provider", "secret": False,
     "hint": "deepseek (default) · openai · mock"},
    {"name": "LLM_BASE_URL", "label": "LLM base URL (optional)", "secret": False,
     "hint": "blank = provider preset"},
    {"name": "LLM_MODEL", "label": "LLM model (optional)", "secret": False,
     "hint": "blank = provider preset"},
    {"name": "TELEGRAM_BOT_TOKEN", "label": "Telegram bot token", "secret": True,
     "hint": "from @BotFather (never shown back)"},
    {"name": "TELEGRAM_CHAT_ID", "label": "Telegram chat ID", "secret": True,
     "hint": "your chat with the bot — scripts/check_keys.py --fix can discover it"},
    {"name": "DATABASE_URL", "label": "Database URL (Neon)", "secret": True,
     "hint": "postgresql://… enables shared settings + sync (never shown back)"},
    {"name": "NEON_DATABASE_URL", "label": "Neon database URL (alias)", "secret": True,
     "hint": "fallback used when DATABASE_URL is empty"},
]
FIELD_NAMES: frozenset[str] = frozenset(f["name"] for f in SETUP_FIELDS)


def _clean_value(value: str) -> str:
    """Strip one pair of matching surrounding quotes a paste may carry."""
    v = value.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
        v = v[1:-1]
    return v


def read_env_file(path: Path) -> dict[str, str]:
    """Parse KEY=VALUE lines (comments/blanks ignored; later wins)."""
    out: dict[str, str] = {}
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return out
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        key, sep, val = line.partition("=")
        if not sep:
            continue
        key = key.strip()
        if key:
            out[key] = _clean_value(val)
    return out


def mask_value(value: str) -> str:
    """Masked preview that can never reveal the full secret.

    Short values are fully hidden; longer ones show only the first 4 and
    last 4 characters (the earlier system's convention), which for any
    value ≥12 chars still withholds the middle entirely.
    """
    if not value:
        return "empty"
    if len(value) < 12:
        return "set (•••)"
    return f"{value[:4]}…{value[-4:]}"


def update_env(path: Path, updates: dict[str, str] | None = None,
               clears=()) -> dict[str, int]:
    """Write allowlisted values into the env file (line-level rewrite).

    - Non-allowlisted names are ignored (counted, never written).
    - Clears win over updates for the same name and write ``KEY=``.
    - Values containing newlines are rejected (ValueError, no contents in
      the message) so a paste can never inject extra KEY= lines.
    Returns counts only — never echoes values.
    """
    path = Path(path)
    updates = updates or {}
    clears = set(clears or ())
    ignored = 0

    clean_updates: dict[str, str] = {}
    for key, val in updates.items():
        if key not in FIELD_NAMES:
            ignored += 1
            continue
        if "\n" in val or "\r" in val:
            raise ValueError("value contains a newline")
        clean_updates[key] = _clean_value(val)
    clean_clears = {k for k in clears if k in FIELD_NAMES}
    ignored += len(set(clears or ()) - clean_clears)

    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        lines = []

    def _find(key: str) -> int | None:
        pat = re.compile(r"^\s*(?:export\s+)?" + re.escape(key) + r"\s*=")
        for i, existing in enumerate(lines):
            if pat.match(existing):
                return i
        return None

    def _write(key: str, line: str) -> None:
        idx = _find(key)
        if idx is None:
            lines.append(line)
        else:
            lines[idx] = line

    cleared = 0
    for key in sorted(clean_clears):
        _write(key, f"{key}=")
        cleared += 1
    updated = 0
    for key in sorted(clean_updates):
        if key in clean_clears:
            continue
        _write(key, f"{key}={clean_updates[key]}")
        updated += 1

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return {"updated": updated, "cleared": cleared, "ignored": ignored}


def apply_env_file(path: Path, environ: dict | None = None) -> int:
    """Fill unset-or-empty environ entries from the env file.

    Kills the stale-placeholder bug explicitly: a process env that merely
    contains *empty* placeholders (``KEY=``) must not shadow real values
    saved in the file, while genuinely configured process values (e.g.
    Render's) are never trampled.
    """
    env = os.environ if environ is None else environ
    loaded = 0
    for key, val in read_env_file(Path(path)).items():
        if val and not env.get(key):
            env[key] = val
            loaded += 1
    return loaded


def parse_setup_form(body: bytes) -> tuple[dict[str, str], set[str]]:
    """Triage a urlencoded POST body into (updates, clears).

    Blank field = unchanged; ``CLEAR_<NAME>`` checkbox present = clear
    (wins over any typed value); non-allowlisted fields never appear.
    """
    qs = parse_qs(body.decode("utf-8", errors="replace"), keep_blank_values=True)
    updates: dict[str, str] = {}
    clears: set[str] = set()
    for field in SETUP_FIELDS:
        name = field["name"]
        if f"CLEAR_{name}" in qs:
            clears.add(name)
            continue
        raw = (qs.get(name) or [""])[0]
        if raw.strip():
            updates[name] = raw
    return updates, clears


def field_statuses(path: Path) -> dict[str, str]:
    """Display status per field, re-read from disk (never stale).

    Secrets → masked preview; non-secrets → current value (safe to show).
    """
    data = read_env_file(Path(path))
    out: dict[str, str] = {}
    for field in SETUP_FIELDS:
        val = data.get(field["name"], "")
        out[field["name"]] = mask_value(val) if field["secret"] else val
    return out


def render_setup_html(path: Path, message: str | None = None,
                      error: str | None = None) -> str:
    """Render the /setup page. Secret values are never embedded."""
    statuses = field_statuses(path)
    rows = []
    for field in SETUP_FIELDS:
        name, label, hint = field["name"], field["label"], field["hint"]
        status = statuses.get(name, "")
        if field["secret"]:
            status_html = (
                f'<span class="st">current: <b>{html.escape(status)}</b></span>'
            )
            input_html = (
                f'<input type="password" name="{name}" autocomplete="off" '
                f'placeholder="paste to set (blank = unchanged)">'
            )
        else:
            status_html = ""
            input_html = (
                f'<input type="text" name="{name}" autocomplete="off" '
                f'value="{html.escape(status, quote=True)}">'
            )
        rows.append(
            f'<div class="field"><label>{html.escape(label)} '
            f'<span class="hint">({html.escape(hint)})</span></label>'
            f"{input_html}{status_html}"
            f'<label class="clear"><input type="checkbox" name="CLEAR_{name}"> '
            f"clear saved value</label></div>"
        )
    banner = ""
    if message:
        banner += f'<div class="msg ok">{html.escape(message)}</div>'
    if error:
        banner += f'<div class="msg err">{html.escape(error)}</div>'
    return (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        "<title>S3ntinel — local secrets setup</title><style>"
        "body{background:#0b0e13;color:#dbe4f0;font-family:system-ui,sans-serif;"
        "margin:0;padding:24px}main{max-width:640px;margin:0 auto}"
        "h1{font-size:20px}.hint{color:#7d8aa0;font-size:12px}"
        ".field{border:1px solid #263145;border-radius:10px;padding:12px 14px;margin:12px 0}"
        ".field label{display:block;font-size:13px;margin-bottom:6px}"
        ".field input[type=password],.field input[type=text]{width:100%;box-sizing:border-box;"
        "background:#111826;color:#dbe4f0;border:1px solid #33445f;border-radius:6px;padding:9px}"
        ".st{display:block;font-size:12px;color:#8fd18f;margin-top:6px}"
        ".clear{font-size:12px;color:#ff9c9c;margin-top:8px}"
        ".clear input{vertical-align:middle}"
        "button{background:#1f6feb;color:#fff;border:0;border-radius:8px;padding:11px 22px;font-size:15px;cursor:pointer}"
        ".msg{border-radius:8px;padding:10px 14px;margin:12px 0;font-size:14px}"
        ".msg.ok{background:#12331d}.msg.err{background:#3d1717}"
        ".warn{background:#3a2c10;border-radius:8px;padding:10px 14px;font-size:13px;color:#f0d48a}"
        "code{background:#1a2436;padding:1px 5px;border-radius:4px}"
        "</style></head><body><main>"
        "<h1>S3ntinel — local secrets setup</h1>"
        '<div class="warn">Sandbox preview only. Values are written to '
        "<code>engine/.env</code> in this workspace (git-ignored), are never "
        "shown back, and never pass through chat. Blank = unchanged; tick "
        "“clear” to wipe a saved value.</div>"
        f"{banner}"
        '<form method="post" action="/setup">'
        + "".join(rows)
        + '<button type="submit">Save keys</button></form>'
        "</main></body></html>"
    )
