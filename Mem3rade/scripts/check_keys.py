#!/usr/bin/env python3
"""Key setup & validation — pulls secrets from .env and verifies each
provider LIVE (no secrets are ever printed, only masked previews).

Usage:
  python scripts/check_keys.py          # validate whatever is in .env
  python scripts/check_keys.py --fix    # also auto-write a discovered
                                        # Telegram chat id into .env

Per provider:
  Deepseek  GET {base}/models            200 = valid, 401 = rejected
  Telegram  getMe + getUpdates (+ test message when chat id is set)
  Helius    JSON-RPC getHealth           result "ok" = valid
  others    presence-only (no public validation endpoint)

Exit code is always 0 unless a provider you CONFIGURED fails hard — this is
a setup helper, not a gate.
"""
from __future__ import annotations

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests

from src.config import load_config
from src.execution.guard import LiveGuard


def mask(s: str) -> str:
    if not s:
        return ""
    return (s[:4] + "…" + s[-4:]) if len(s) > 10 else (s[:2] + "…")


def check_deepseek(cfg) -> tuple[str, str]:
    key = cfg.secrets.get("DEEPSEEK_API_KEY", "")
    if not key:
        return "missing", "narrative scoring + alert rationales stay off"
    base = (cfg.secrets.get("DEEPSEEK_BASE_URL") or
            "https://api.deepseek.com").rstrip("/")
    try:
        r = requests.get(f"{base}/models",
                         headers={"Authorization": f"Bearer {key}"}, timeout=15)
        if r.status_code == 200:
            models = [m.get("id") for m in r.json().get("data") or []]
            first = models[0] if models else "?"
            return "ok", f"key valid ({len(models)} models visible, e.g. {first})"
        if r.status_code in (401, 403):
            return "invalid", f"HTTP {r.status_code} — key rejected, re-check it"
        return "error", f"HTTP {r.status_code} (unexpected)"
    except Exception as e:
        return "error", str(e)[:80]


def telegram_probe(tok: str) -> dict:
    """getMe + getUpdates; returns {status, detail, discovered_chat_id}."""
    out = {"status": "error", "detail": "", "discovered": None}
    try:
        me = requests.get(f"https://api.telegram.org/bot{tok}/getMe",
                          timeout=15).json()
        if not me.get("ok"):
            out["status"] = "invalid"
            out["detail"] = f"getMe failed: {str(me.get('description'))[:60]}"
            return out
        username = me["result"].get("username", "?")
        out.update(status="ok", detail=f"bot @{username}")
        ups = requests.get(f"https://api.telegram.org/bot{tok}/getUpdates",
                           timeout=15).json()
        for u in reversed(ups.get("result") or []):
            msg = u.get("message") or u.get("channel_post") or {}
            chat = msg.get("chat") or {}
            if chat.get("id"):
                out["discovered"] = chat["id"]
                break
        return out
    except Exception as e:
        out["detail"] = str(e)[:80]
        return out


def check_telegram(cfg) -> tuple[str, str]:
    tok = cfg.secrets.get("TELEGRAM_BOT_TOKEN", "")
    chat = cfg.secrets.get("TELEGRAM_CHAT_ID", "")
    if not tok:
        return "missing", "alerts stay off (alerts are high-value — worth setting up)"
    probe = telegram_probe(tok)
    if probe["status"] != "ok":
        return probe["status"], probe["detail"]
    detail = probe["detail"]
    if not chat:
        if probe["discovered"]:
            detail += (f" | found chat id {probe['discovered']} — rerun with "
                       f"--fix to write it into .env")
        else:
            detail += (" | CHAT ID missing: send your bot any message "
                       '(e.g. "hi"), then rerun with --fix')
        return "warn", detail
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{tok}/sendMessage",
            json={"chat_id": chat, "text": "✅ memebot key check — alerts wired"},
            timeout=15).json()
        if r.get("ok"):
            return "ok", detail + " | test message SENT — check your Telegram"
        return "invalid", detail + f" | sendMessage failed: {str(r.get('description'))[:60]}"
    except Exception as e:
        return "error", detail + " | " + str(e)[:60]


def check_github(cfg) -> tuple[str, str]:
    """GitHub PAT + repo validation for the free-tier deployment path."""
    pat = cfg.secrets.get("GITHUB_PAT", "")
    repo = cfg.secrets.get("GITHUB_REPO", "")
    if not pat:
        return "missing", ("unlocks the free-tier cloud scanner "
                           "(GitHub Actions cron) — create a fine-grained "
                           "token with Contents read/write on one repo")
    h = {"Authorization": f"Bearer {pat}",
         "Accept": "application/vnd.github+json"}
    try:
        r = requests.get("https://api.github.com/user", headers=h, timeout=12)
        if r.status_code in (401, 403):
            return "invalid", f"HTTP {r.status_code} — token rejected, re-check it"
        login = (r.json() or {}).get("login", "?")
        detail = f"token valid (user @{login})"
        if repo:
            r2 = requests.get(f"https://api.github.com/repos/{repo}",
                              headers=h, timeout=12)
            if r2.status_code == 200:
                perms = (r2.json() or {}).get("permissions") or {}
                detail += (f" | {repo}: " +
                           ("push OK" if perms.get("push") else
                            "❌ NO push permission — fix the token's scope"))
            elif r2.status_code == 404:
                detail += f" | {repo}: not found — create it or check user/name"
            else:
                detail += f" | repo check HTTP {r2.status_code}"
        else:
            detail += " | repo not set yet"
        return "ok", detail
    except Exception as e:
        return "error", str(e)[:80]


def check_github2(cfg) -> tuple[str, str]:
    """Secondary repo (the 'both repos active' drill): GITHUB2_PAT +
    GITHUB2_REPO — this project is mirrored into <repo>/Mem3rade/ on every
    push; the target repo keeps its own project/history."""
    pat = cfg.secrets.get("GITHUB2_PAT", "")
    repo = cfg.secrets.get("GITHUB2_REPO", "")
    if not pat and not repo:
        return "missing", ("optional — paste a second PAT + repo on the 🔑 "
                           "page to mirror Mem3rade/ into your other "
                           "project on every push")
    if not pat or not repo:
        return "missing", "set BOTH GITHUB2_PAT and GITHUB2_REPO"
    h = {"Authorization": f"Bearer {pat}",
         "Accept": "application/vnd.github+json"}
    try:
        r = requests.get(f"https://api.github.com/repos/{repo}", headers=h,
                         timeout=12)
        if r.status_code == 404:
            return "invalid", f"{repo}: not found — check user/name"
        if r.status_code != 200:
            return "invalid", f"{repo}: HTTP {r.status_code} — token rejected?"
        perms = (r.json() or {}).get("permissions") or {}
        if not perms.get("push"):
            return "invalid", (f"{repo}: token has NO push permission — "
                               "fine-grained token needs Contents read/write")
        return "ok", f"{repo}: push OK — Mem3rade/ mirror will land here"
    except Exception as e:
        return "error", f"network: {type(e).__name__}"


def check_helius(cfg) -> tuple[str, str]:
    key = cfg.secrets.get("HELIUS_API_KEY", "")
    url = cfg.secrets.get("HELIUS_RPC_URL", "")
    if not key and not url:
        return "missing", ("unblocks P0 #1: dev-sell / only-buys emergency "
                           "exits via wallet monitoring")
    rpc = url or f"https://mainnet.helius-rpc.com/?api-key={key}"
    try:
        r = requests.post(rpc, json={"jsonrpc": "2.0", "id": 1,
                                     "method": "getHealth"}, timeout=15)
        if r.status_code == 200 and r.json().get("result") == "ok":
            return "ok", "RPC healthy (mainnet)"
        return "invalid", f"HTTP {r.status_code} {r.text[:60]}"
    except Exception as e:
        return "error", str(e)[:80]


def presence(name: str, cfg, unlocks: str) -> tuple[str, str, str]:
    val = cfg.secrets.get(name, "")
    if not val:
        return "missing", "—", name
    return "ok", f"set ({mask(val)}) — presence-only check", name


def fix_chat_id(new_id) -> None:
    path = ".env"
    lines = open(path).read().splitlines() if os.path.exists(path) else []
    out, done = [], False
    for ln in lines:
        if re.match(r"^TELEGRAM_CHAT_ID=", ln):
            out.append(f"TELEGRAM_CHAT_ID={new_id}")
            done = True
        else:
            out.append(ln)
    if not done:
        out.append(f"TELEGRAM_CHAT_ID={new_id}")
    with open(path, "w") as f:
        f.write("\n".join(out) + "\n")


MARK = {"ok": "✅", "warn": "🟡", "missing": "·", "invalid": "❌", "error": "❌"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fix", action="store_true",
                    help="write a discovered Telegram chat id into .env")
    args = ap.parse_args()

    cfg = load_config()
    print("KEY CHECK — memebot (.env)")
    print("=" * 64)

    rows = []
    s, d = check_deepseek(cfg)
    rows.append(("DEEPSEEK", s, d))
    s, d = check_telegram(cfg)
    rows.append(("TELEGRAM", s, d))
    s, d = check_helius(cfg)
    rows.append(("HELIUS", s, d))
    s, d = check_github(cfg)
    rows.append(("GITHUB", s, d))
    s, d = check_github2(cfg)
    rows.append(("GITHUB2", s, d))
    for name, unlocks in (("BIRDEYE", "optional price/holder enrichment"),
                          ("GMGN", "optional wallet/curve intel"),
                          ("RUGCHECK", "optional rate-limit headroom")):
        s, d, _ = presence(name, cfg, unlocks)
        rows.append((name, s, d))

    for name, status, detail in rows:
        print(f"{MARK.get(status, '?')} {name:<10} [{status:<7}] {detail}")

    # live guard status (informational)
    guard = LiveGuard(cfg, cli_flag=False)
    gs = guard.status()
    print("-" * 64)
    print(f"🔒 live mode: {'ARMED (env+flag)' if gs['live_possible'] else 'LOCKED (paper-only)'}"
          f" — env_allow_live={gs['env_allow_live']}, solana_key={gs['solana_key_present']},"
          f" evm_key={gs['evm_key_present']}")

    # optional fix
    if args.fix:
        tok = cfg.secrets.get("TELEGRAM_BOT_TOKEN", "")
        if tok:
            probe = telegram_probe(tok)
            if probe["discovered"] and not cfg.secrets.get("TELEGRAM_CHAT_ID"):
                fix_chat_id(probe["discovered"])
                print(f"\n✍️  wrote TELEGRAM_CHAT_ID={probe['discovered']} to .env")
                print("   rerun: python scripts/check_keys.py   (it will send a test message)")
            elif cfg.secrets.get("TELEGRAM_CHAT_ID"):
                print("\n(nothing to fix — chat id already set)")
            else:
                print("\nno chat id discovered yet — message your bot first, then rerun")

    print("-" * 64)
    print("next steps: save .env → rerun this check → restart the bot loop so")
    print("it picks the keys up (config is read at startup).")
    return


if __name__ == "__main__":
    main()
