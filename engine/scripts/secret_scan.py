#!/usr/bin/env python3
"""Tracked-file secret scan (UI-3 guardrail, from docs/OPS_TRUTH_CHECK.md §5).

Fails (exit 1) when a REAL-LOOKING credential is present in tracked
files: a credentialed postgres DSN (postgres://user:pass@host) with a
non-placeholder password, a Telegram bot token, an OpenAI-style key,
or a libsql URL carrying a token. Placeholder passwords (pass, secret,
example, your-..., ***, ...) never fail. Findings print file:line and
pattern name only — secret values are never printed.

Historical context: the Dec-2026 tracker DSN flagged in
OPS_TRUTH_CHECK §5 was verified across all 358 commits to be the
placeholder postgres://user:pass@ep-xxx.neon.tech/neondb — no real
credential was ever committed. This scan keeps it that way.

Usage: python engine/scripts/secret_scan.py [--root DIR]
Allowlist: engine/scripts/secret_scan_allowlist.txt
  (one entry per line: `path` or `path<TAB>pattern-name`)
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ALLOWLIST_PATH = Path(__file__).with_name("secret_scan_allowlist.txt")

_EXACT_PLACEHOLDERS = {
    "password", "passwd", "pass", "secret", "example", "test", "testing",
    "demo", "fake", "placeholder", "redacted", "null", "none", "todo",
}
_PREFIX_PLACEHOLDERS = (
    "your", "change", "insert", "replace", "example", "test", "fake",
    "demo", "redacted", "placeholder", "todo", "xxx",
)


def is_placeholder_password(pw: str) -> bool:
    p = pw.strip().lower()
    if len(p) < 8:
        return True
    if p in _EXACT_PLACEHOLDERS:
        return True
    if p.startswith(_PREFIX_PLACEHOLDERS):
        return True
    if set(p) <= {"*", "x", "-", "_"}:
        return True
    return False


DSN_RE = re.compile(r'postgres(?:ql)?://([^/\s"\'`<>]+):([^/\s"\'`<>]+)@')
TELEGRAM_RE = re.compile(r'Bot\d{8,}:[A-Za-z0-9_-]{30,}')
SK_RE = re.compile(r'(?<![A-Za-z0-9_-])sk-(?:proj-)?[A-Za-z0-9_-]{32,}')
LIBSQL_RE = re.compile(r'libsql://[^\s"\'`<>]*token=([A-Za-z0-9][A-Za-z0-9_\-]{7,})', re.I)

PATTERNS = ("postgres-dsn", "telegram-token", "sk-key", "libsql-token")


def findings_for_text(text: str, rel_path: str, allow: frozenset | set = frozenset()):
    """Return [(path, line, pattern)] for real-looking credentials."""
    out = []
    for lineno, line in enumerate(text.splitlines(), 1):
        low = line.lower()
        if "postgres-dsn" not in allow:
            for m in DSN_RE.finditer(line):
                if not is_placeholder_password(m.group(2)):
                    out.append((rel_path, lineno, "postgres-dsn"))
        if "telegram-token" not in allow and TELEGRAM_RE.search(line):
            out.append((rel_path, lineno, "telegram-token"))
        if "sk-key" not in allow and SK_RE.search(line):
            if not any(w in low for w in ("test", "fake", "example", "placeholder", "your-")):
                out.append((rel_path, lineno, "sk-key"))
        if "libsql-token" not in allow:
            for m in LIBSQL_RE.finditer(line):
                if not is_placeholder_password(m.group(1)):
                    out.append((rel_path, lineno, "libsql-token"))
    return out


def load_allowlist(path: Path = ALLOWLIST_PATH) -> dict:
    allow: dict[str, set] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return allow
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        rel = parts[0].strip()
        pattern = parts[1].strip() if len(parts) > 1 else "*"
        allow.setdefault(rel, set()).add(pattern)
    return allow


def tracked_files(root: Path) -> list[str]:
    try:
        out = subprocess.run(
            ["git", "ls-files"], cwd=root, capture_output=True, text=True, timeout=60)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.splitlines()
    except Exception:
        pass
    # Fallback: walk the tree (CI always has git; local fallback only).
    files = []
    for p in sorted(root.rglob("*")):
        if ".git" in p.parts or "node_modules" in p.parts or p.is_dir():
            continue
        files.append(str(p.relative_to(root)))
    return files


def scan(root: Path = ROOT) -> list[tuple]:
    allow_map = load_allowlist()
    findings = []
    for rel in tracked_files(root):
        entry = allow_map.get(rel, set())
        if "*" in entry:
            continue
        try:
            text = (root / rel).read_bytes().decode("utf-8", errors="ignore")
        except OSError:
            continue
        findings.extend(findings_for_text(text, rel, frozenset(entry)))
    return findings


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    root = ROOT
    if "--root" in argv:
        root = Path(argv[argv.index("--root") + 1])
    findings = scan(root)
    for rel, lineno, pattern in findings:
        print(f"{rel}:{lineno}  {pattern}  (value withheld)")
    if findings:
        print(f"secret_scan: {len(findings)} real-looking credential(s) in tracked files — FAIL")
        return 1
    print("secret_scan: clean (no real-looking credentials in tracked files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
