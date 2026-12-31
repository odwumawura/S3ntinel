#!/usr/bin/env python3
"""One-command verification (AGENTS §5 wrapper) — S3ntinel LESSONS A-5.

Runs: compileall, all offline test suites, the AST config.get scan and the
secrets-in-docs scan. `--live` additionally runs ONE real scan
(`python bot.py --once`, hits live APIs and may paper-trade).

Exit 1 on any failure. Usage:
  python scripts/verify_all.py          # everything offline
  python scripts/verify_all.py --live   # + one real cycle
"""
from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

TESTS = [
    "tests/test_offline.py",
    "tests/test_emergency_exits.py",
    "tests/test_llm_hardening.py",
    "tests/test_db_remote.py",
    "tests/test_vercel_app.py",
    "tests/test_duplicate_guard.py",
    "tests/test_copilot.py",
    "tests/test_token2022_gate.py",
    "tests/test_scan_secrets.py",
    "tests/test_dashboard_modes.py",
    "tests/test_held_guard.py",
    "tests/test_telegram_commands.py",
    "tests/test_retention.py",
"tests/test_cost_stack.py",
"tests/test_trial_ledger.py",
"tests/test_sentinel_checks.py",
]

AST_SCAN = r'''
import ast, pathlib, sys
bad = []
for f in pathlib.Path(".").rglob("*.py"):
    if "test" in str(f):
        continue
    try:
        tree = ast.parse(f.read_text())
    except Exception:
        continue
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "get" \
           and getattr(node.func, "value", None) is not None \
           and getattr(node.func.value, "id", "") == "cfg":
            if len(node.args) >= 3:
                bad.append(f"{f}:{node.lineno}")
print("positional-default violations:", bad or "NONE")
sys.exit(1 if bad else 0)
'''


def run(step: str, cmd: list, shell: bool = False) -> bool:
    print(f"▶ {step}")
    r = subprocess.run(cmd, shell=shell)
    ok = r.returncode == 0
    print(("✔ " if ok else "✖ ") + step + "\n")
    return ok


def main() -> None:
    live = "--live" in sys.argv
    failures = []

    if not run("compileall", ["python", "-m", "compileall", "-q",
                              "src", "dashboard", "bot.py", "tests", "api"]):
        failures.append("compileall")

    for t in TESTS:
        if not os.path.exists(t):
            failures.append(f"missing {t}")
            print(f"✖ {t} MISSING\n")
            continue
        if not run(t, ["python", t]):
            failures.append(t)

    if not run("AST config.get scan", [sys.executable, "-c", AST_SCAN]):
        failures.append("ast-scan")

    if not run("secrets-in-docs scan",
               ["python", os.path.join("scripts", "scan_secrets.py"),
                "--path", "."]):
        failures.append("secrets-scan")

    if live:
        if not run("ONE REAL SCAN (bot.py --once)", ["python", "bot.py", "--once"]):
            failures.append("live-scan")

    print("=" * 60)
    if failures:
        print(f"✖ FAILURES ({len(failures)}): " + ", ".join(failures))
        sys.exit(1)
    print("✔ ALL VERIFICATIONS PASSED")


if __name__ == "__main__":
    main()
