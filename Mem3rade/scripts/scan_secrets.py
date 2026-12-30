#!/usr/bin/env python3
"""Secrets-in-docs scanner (S3ntinel LESSONS A-3 + OPS_TRUTH_CHECK lesson:
credentials leak through committed DOCS, not just code).

Scans text files (md/yaml/yml/json/txt) for high-confidence secret SHAPES —
credentialed database URLs, API-key/token prefixes — and reports FILE +
PATTERN + COUNT only (never the value). Exit 1 on any hit.

Used by: scripts/git_push.py (push preflight) and .github/workflows/ci.yml
(secret-free gate). NEVER paste a found value anywhere; rotate + redact.

Usage:
  python scripts/scan_secrets.py [--path ROOT] [--allow NAME]...
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

SUFFIXES = {".md", ".yaml", ".yml", ".json", ".txt"}
SKIP_DIRS = {".git", "node_modules", "data", "__pycache__", ".venv",
             "archive", ".arena", ".cache"}
MAX_BYTES = 2_000_000   # skip pathological lockfiles

PATTERNS = [
    ("credentialed-db-url", re.compile(
        r"(?i)\b(postgres|postgresql|mysql|mongodb(\+srv)?|redis|amqp|rediss)"
        r"://[^\s'\"<>@/]{1,64}:[^\s'\"<>@]{1,128}@[^\s'\"<>]+")),
    ("openai-style-key", re.compile(r"\bsk-[A-Za-z0-9]{16,}\b")),
    ("telegram-bot-token", re.compile(
        r"\bBot\d{6,}:[A-Za-z0-9_-]{30,}\b|\b\d{8,10}:[A-Za-z0-9_-]{35}\b")),
    ("github-token", re.compile(
        r"\b(?:ghp|gho|ghu|ghs)_[A-Za-z0-9]{30,}\b"
        r"|github_pat_[A-Za-z0-9_]{22,}\b")),
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
]


def iter_files(root: pathlib.Path):
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.suffix.lower() not in SUFFIXES:
            continue
        try:
            if p.stat().st_size > MAX_BYTES:
                continue
            yield p
        except OSError:
            continue


def scan(root: str = ".",
         allow: set | None = None) -> list[tuple[str, str, int]]:
    """Returns violations as (relative_file, pattern_name, count)."""
    allow = allow or set()
    hits: list[tuple[str, str, int]] = []
    base = pathlib.Path(root)
    for p in iter_files(base):
        try:
            text = p.read_text(errors="ignore")
        except OSError:
            continue
        for name, rx in PATTERNS:
            if name in allow:
                continue
            n = len(rx.findall(text))
            if n:
                hits.append((str(p.relative_to(base)), name, n))
    return hits


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--path", default=".",
                    help="root to scan (default: current dir)")
    ap.add_argument("--allow", action="append", default=[],
                    help="pattern name to allow (repeatable)")
    a = ap.parse_args()

    hits = scan(a.path, set(a.allow))
    if not hits:
        print("✔ secrets scan clean "
              f"({len(PATTERNS)} patterns over text files)")
        return
    total = 0
    print(f"✖ SECRET SHAPES FOUND ({len(hits)} file/pattern hits) — "
          "values NOT printed; rotate + redact, or --allow the pattern "
          "after human review:")
    for f, name, n in hits:
        total += n
        print(f"   {f}: {name} ×{n}")
    print(f"   total matches: {total}")
    sys.exit(1)


if __name__ == "__main__":
    main()
