#!/usr/bin/env python3
"""Verify the keys saved in engine/.env — masked output only.

Run from the engine dir:  python scripts/check_keys.py [--fix]

Reads the same file the /setup page writes (engine/.env, git-ignored) and
live-tests each configured credential WITHOUT ever printing a full value:
- LLM key   → GET {base}/models (provider preset or LLM_BASE_URL)
- Telegram  → GET bot<token>/getMe; --fix discovers TELEGRAM_CHAT_ID from
              getUpdates and writes it back via the same allowlisted
              line-rewrite used by the setup page
- Neon URL  → NeonClient table-count read (SELECT-only; counts, no data)

Errors are reported as exception type (+HTTP status where available) —
URLs embedding secrets are never printed. Note: from sandboxes with
restricted egress these live calls may report unreachable; the saved
values themselves are unaffected.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from s3ntinel.setup_page import (  # noqa: E402
    SETUP_FIELDS,
    default_env_path,
    mask_value,
    read_env_file,
    update_env,
)

PRESETS = {
    "deepseek": "https://api.deepseek.com/v1",
    "openai": "https://api.openai.com/v1",
}
UA = {"User-Agent": "s3ntinel-check-keys/1.0"}


def _get_json(url: str, headers: dict | None = None, timeout: float = 8.0):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def _err(e: Exception) -> str:
    code = getattr(e, "code", None)
    return f"HTTP {code}" if isinstance(code, int) else type(e).__name__


def check_llm(data: dict[str, str]) -> str:
    key = data.get("LLM_API_KEY", "")
    provider = (data.get("LLM_PROVIDER") or "deepseek").strip().lower()
    if provider == "mock":
        return "LLM: mock provider (no key needed)"
    if not key:
        return "LLM_API_KEY: empty"
    base = (data.get("LLM_BASE_URL") or "").strip() or PRESETS.get(provider) or PRESETS["deepseek"]
    try:
        status, _ = _get_json(base.rstrip("/") + "/models",
                              headers={"Authorization": f"Bearer {key}"})
        return f"LLM_API_KEY: {mask_value(key)} — /models HTTP {status} OK"
    except Exception as e:  # never leak URL/key in the report
        return f"LLM_API_KEY: {mask_value(key)} — FAILED ({_err(e)})"


def check_telegram(data: dict[str, str], fix: bool, path: Path) -> str:
    token = data.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = data.get("TELEGRAM_CHAT_ID", "")
    if not token:
        return "TELEGRAM_BOT_TOKEN: empty"
    lines = []
    try:
        status, payload = _get_json(f"https://api.telegram.org/bot{token}/getMe")
        username = ((payload or {}).get("result") or {}).get("username")
        lines.append(f"TELEGRAM_BOT_TOKEN: {mask_value(token)} — getMe HTTP {status} "
                     f"OK (@{username})" if username else
                     f"TELEGRAM_BOT_TOKEN: {mask_value(token)} — getMe HTTP {status} OK")
    except Exception as e:
        lines.append(f"TELEGRAM_BOT_TOKEN: {mask_value(token)} — FAILED ({_err(e)})")
        return " | ".join(lines)
    if chat_id:
        lines.append(f"TELEGRAM_CHAT_ID: {mask_value(chat_id)} — set")
    elif fix:
        try:
            _, updates = _get_json(f"https://api.telegram.org/bot{token}/getUpdates")
            found = None
            for item in (updates or {}).get("result") or []:
                msg = item.get("message") or {}
                cid = (msg.get("chat") or {}).get("id")
                if cid is not None:
                    found = cid  # latest wins
            if found is not None:
                update_env(path, {"TELEGRAM_CHAT_ID": str(found)})
                lines.append(f"TELEGRAM_CHAT_ID: discovered + saved {mask_value(str(found))}")
            else:
                lines.append("TELEGRAM_CHAT_ID: empty — message your bot first, then run --fix")
        except Exception as e:
            lines.append(f"TELEGRAM_CHAT_ID: discovery FAILED ({_err(e)})")
    else:
        lines.append("TELEGRAM_CHAT_ID: empty (run with --fix after messaging your bot)")
    return " | ".join(lines)


def check_neon(data: dict[str, str]) -> str:
    url = data.get("DATABASE_URL") or data.get("NEON_DATABASE_URL") or ""
    if not url:
        return "DATABASE_URL/NEON_DATABASE_URL: empty (Neon sync disabled)"
    try:
        from s3ntinel.db.neon import NeonClient
        client = NeonClient(url)
        if not client.is_configured:
            return f"DATABASE_URL: {mask_value(url)} — client reports unconfigured"
        with client.connection() as conn:
            if conn is None:
                return f"DATABASE_URL: {mask_value(url)} — client reports unconfigured"
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
        return f"DATABASE_URL: {mask_value(url)} — connected (SELECT 1 OK)"
    except Exception as e:
        return f"DATABASE_URL: {mask_value(url)} — FAILED ({type(e).__name__})"


def main() -> int:
    fix = "--fix" in sys.argv[1:]
    path = default_env_path()
    data = read_env_file(path)
    print(f"Checking {path} (values masked; missing file = all empty)")
    print(check_llm(data))
    print(check_telegram(data, fix, path))
    print(check_neon(data))
    others = [f["name"] for f in SETUP_FIELDS
              if f["name"] not in ("LLM_API_KEY", "LLM_PROVIDER", "LLM_BASE_URL",
                                   "LLM_MODEL", "TELEGRAM_BOT_TOKEN",
                                   "TELEGRAM_CHAT_ID", "DATABASE_URL", "NEON_DATABASE_URL")]
    for name in others:  # future fields stay visible in the report
        print(f"{name}: {mask_value(data.get(name, ''))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
