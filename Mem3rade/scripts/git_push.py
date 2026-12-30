#!/usr/bin/env python3
"""Push this repo to GitHub using the PAT from .env — then SANITIZE.

Safety properties:
  - the PAT is read from .env only (never chat, never args)
  - the token-bearing remote URL exists ONLY during the push; the remote is
    removed afterwards so no credential lingers in .git/config
  - the token is never printed (masked in summaries)
  - .env and data/ are gitignored — nothing secret can be committed

Usage:
  python scripts/git_push.py            # commit pending changes (if any) + push
  python scripts/git_push.py --message "..."
  python scripts/git_push.py --no-commit   # push existing HEAD only
  python scripts/git_push.py --to-secondary [--dry-run]
        # copy THIS project into <GITHUB2_REPO>/Mem3rade/ (the target repo
        # keeps its own project + history; only the Mem3rade/ folder is
        # replaced) using GITHUB2_PAT — saved on the dashboard 🔑 keys page.
        # Same safety drill: token-bearing remote lives only inside a TEMP
        # clone that is deleted afterwards; token never printed.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)

import requests

from src.config import load_config


def sh(cmd: list, check: bool = True, cwd: str | None = None) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    if check and r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd[:3])}… failed: {r.stderr.strip()[:300]}")
    return (r.stdout + r.stderr).strip()


def mask(s: str) -> str:
    return (s[:4] + "…" + s[-4:]) if len(s) > 10 else "…"


def push_secondary(dest_repo: str, dest_pat: str, dry_run: bool = False) -> None:
    """Copy THIS project into <dest_repo>/Mem3rade/ (replaces that folder,
    touches nothing else in the target repo). Temp clone is fully removed
    afterwards; the token never appears in output or in any git config."""
    print(f"✔ preflight {dest_repo} (token {mask(dest_pat)})")
    h = {"Authorization": f"Bearer {dest_pat}",
         "Accept": "application/vnd.github+json"}
    r = requests.get(f"https://api.github.com/repos/{dest_repo}", headers=h,
                     timeout=12)
    if r.status_code == 404:
        sys.exit(f"✖ repo {dest_repo} not found — check GITHUB2_REPO (user/name)")
    if r.status_code != 200 or not (r.json().get("permissions") or {}).get("push"):
        sys.exit(f"✖ token cannot push to {dest_repo} (HTTP {r.status_code}) — "
                 "fine-grained token needs Contents read/write")

    tmp = tempfile.mkdtemp(prefix="mem3rade-dest-")
    try:
        print("· cloning target repo (temp dir, deleted afterwards)…")
        sh(["git", "clone", "--quiet",
            f"https://x-access-token:{dest_pat}@github.com/{dest_repo}.git",
            tmp])
        dest_dir = os.path.join(tmp, "Mem3rade")
        if os.path.isdir(dest_dir):
            shutil.rmtree(dest_dir)          # replace, don't merge
        os.makedirs(dest_dir)

        # tracked files only (gitignore respected: .env, data/ never travel)
        out = subprocess.run(["git", "ls-files", "-z"], capture_output=True,
                             check=True).stdout.decode()
        files = [f for f in out.split("\0") if f.strip()]
        for f in files:
            dst = os.path.join(dest_dir, f)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(os.path.join(ROOT, f), dst)
        print(f"· copied {len(files)} tracked files into Mem3rade/")

        sh(["git", "config", "user.email", "memebot@local"], cwd=tmp)
        sh(["git", "config", "user.name", "memecoin-bot"], cwd=tmp)
        sh(["git", "add", "Mem3rade"], cwd=tmp)
        msg = f"Mem3rade snapshot {time_utc()}"
        if dry_run:
            n = sh(["git", "diff", "--cached", "--name-only"], cwd=tmp)
            print(f"✔ DRY RUN: would commit {len(n.splitlines())} files "
                  f"as '{msg}' and push to {dest_repo} (nothing written)")
            return
        sh(["git", "commit", "-m", msg], cwd=tmp)
        branch = sh(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=tmp)
        sh(["git", "push", "--quiet", "origin", branch], cwd=tmp)
        print(f"✔ pushed Mem3rade/ snapshot to {dest_repo} ({branch})")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)   # SANITIZE: token-bearing clone gone
        print("✔ sanitized: temp clone removed (token existed only inside it)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--message", default=None, help="commit message")
    ap.add_argument("--no-commit", action="store_true",
                    help="push HEAD without committing pending changes")
    ap.add_argument("--to-secondary", action="store_true",
                    help="push a copy into <GITHUB2_REPO>/Mem3rade/ using "
                         "GITHUB2_PAT (target keeps its own project)")
    ap.add_argument("--no-secondary", action="store_true",
                    help="skip the automatic secondary-repo mirror that "
                         "normally follows the primary push")
    ap.add_argument("--dry-run", action="store_true",
                    help="with --to-secondary: build + stage the copy but "
                         "do NOT push")
    ap.add_argument("--allow-secrets", action="store_true",
                    help="skip the secrets-in-docs preflight (ONLY after a "
                         "human reviewed the flagged values)")
    args = ap.parse_args()

    # docs/secret preflight (S3ntinel LESSONS A-3): credentials leak through
    # committed DOCS, not just code. Runs before ANY push path.
    if not args.allow_secrets:
        r = subprocess.run([sys.executable,
                            os.path.join(os.path.dirname(__file__),
                                         "scan_secrets.py"), "--path", ROOT],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print(r.stdout)
            sys.exit("✖ secrets scan flagged the tree — fix/rotate/redact, "
                     "or re-run with --allow-secrets after human review")

    if args.to_secondary:
        cfg = load_config()
        pat = (cfg.secrets.get("GITHUB2_PAT") or "").strip()
        repo = (cfg.secrets.get("GITHUB2_REPO") or "").strip()
        if not pat or not repo:
            sys.exit("✖ GITHUB2_PAT / GITHUB2_REPO missing — save them on the "
                     "dashboard 🔑 keys page first")
        push_secondary(repo, pat, dry_run=args.dry_run)
        return

    cfg = load_config()
    pat = (cfg.secrets.get("GITHUB_PAT") or "").strip()
    repo = (cfg.secrets.get("GITHUB_REPO") or "").strip()
    if not pat or not repo:
        sys.exit("✖ GITHUB_PAT / GITHUB_REPO missing — save them on the "
                 "dashboard 🔑 keys page first")

    # preflight: token + push permission
    h = {"Authorization": f"Bearer {pat}",
         "Accept": "application/vnd.github+json"}
    r = requests.get(f"https://api.github.com/repos/{repo}", headers=h, timeout=12)
    if r.status_code == 404:
        sys.exit(f"✖ repo {repo} not found — create it on github.com first")
    if r.status_code != 200 or not (r.json().get("permissions") or {}).get("push"):
        sys.exit(f"✖ token cannot push to {repo} (HTTP {r.status_code}) — "
                 "fine-grained token needs Contents read/write")
    is_private = bool((r.json() or {}).get("private"))

    # git identity (repo-local only, set once if missing)
    if not sh(["git", "config", "user.email"], check=False):
        sh(["git", "config", "user.email", "memebot@local"])
        sh(["git", "config", "user.name", "memecoin-bot"])

    if not args.no_commit:
        pending = sh(["git", "status", "--porcelain"])
        if pending:
            msg = args.message or f"memecoin-bot update {time_utc()}"
            sh(["git", "add", "-A"])
            sh(["git", "commit", "-m", msg])
            print(f"✔ committed {len(pending.splitlines())} files: {msg}")
        else:
            print("· nothing new to commit")

    sh(["git", "remote", "remove", "origin"], check=False)  # start clean
    try:
        # token-bearing remote exists ONLY for these two commands
        sh(["git", "remote", "add", "origin",
            f"https://x-access-token:{pat}@github.com/{repo}.git"])
        sh(["git", "push", "-u", "origin", "HEAD", "--quiet"])
    finally:
        # SANITIZE: remove the credential from git config no matter what
        sh(["git", "remote", "remove", "origin"], check=False)

    print(f"✔ pushed to {repo} ({'private' if is_private else 'PUBLIC'}) "
          f"branch {sh(['git', 'rev-parse', '--abbrev-ref', 'HEAD'])}")
    print("✔ sanitized: token-bearing remote removed; token lives only in "
          f".env ({mask(pat)}) and was never printed")

    # BOTH REPOS ACTIVE: when secondary keys are configured, mirror the
    # project into <GITHUB2_REPO>/Mem3rade/ right after every primary push.
    # A secondary failure must NEVER fail the primary push.
    if not args.no_secondary:
        pat2 = (cfg.secrets.get("GITHUB2_PAT") or "").strip()
        repo2 = (cfg.secrets.get("GITHUB2_REPO") or "").strip()
        if pat2 and repo2:
            print("· secondary repo configured — mirroring Mem3rade/…")
            try:
                push_secondary(repo2, pat2)
            except SystemExit as e:
                print(f"⚠ secondary push skipped (primary unaffected): {e}")
            except Exception as e:
                print(f"⚠ secondary push FAILED (primary unaffected): {e}")
        else:
            print("· secondary repo not configured (GITHUB2_PAT/GITHUB2_REPO "
                  "on the 🔑 page) — primary repo only")


def time_utc() -> str:
    import time
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime())


if __name__ == "__main__":
    main()
