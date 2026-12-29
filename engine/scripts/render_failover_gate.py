#!/usr/bin/env python3
"""Smart failover gate for the GitHub cloud-runner fallback.

Runs first in s3ntinel_cloud_runner.yml (triggered every ~30 min by the
owner's external cron dispatch). It asks Render's /health whether the
resident majors tick is fresh:

- fresh  -> decision=render_fresh: the workflow stands down (no tick,
  no Telegram, no DB writes from GitHub — Render is sole driver).
- stale / absent / unreachable -> decision=fallback: the workflow runs
  the tick itself and (deduped) alerts Telegram that failover is active.
- recovery (fallback -> fresh) -> one recovery notice, then silence.

Alert dedupe state persists in engine/s3ntinel/state/
fallback_alert_state.json, which the workflow commits back to git —
so dedupe survives across ephemeral runners. See docs/RENDER_RUNTIME.md.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_HEALTH_URL = "https://s3ntinel.onrender.com/health"
DEFAULT_FRESH_MAX_AGE_SECONDS = 3600  # 2x the 1800s tick interval
ALERT_COOLDOWN_SECONDS = 6 * 3600
UA = {"User-Agent": "S3ntinel-FailoverGate/1.0"}
STATE_PATH = (Path(__file__).resolve().parents[1] / "s3ntinel" / "state"
              / "fallback_alert_state.json")


def decide_from_health(payload: dict[str, Any] | None,
                       fresh_max_age: int = DEFAULT_FRESH_MAX_AGE_SECONDS
                       ) -> tuple[str, str]:
    """(decision, reason) from a /health payload (or None if unreachable)."""
    if not isinstance(payload, dict):
        return "fallback", "render_unreachable"
    if not payload.get("majors_tick_expected"):
        return "fallback", "render_tick_absent"
    age = payload.get("majors_tick_last_success_age_seconds")
    cycles = payload.get("majors_tick_cycles_completed") or 0
    if age is None:
        return "fallback", "render_tick_starting"
    if cycles >= 1 and age <= fresh_max_age:
        return "render_fresh", "tick_age_ok"
    return "fallback", "tick_stale"


def plan_alerts(state: dict[str, Any] | None, decision: str, now: float
                ) -> tuple[bool, bool, dict[str, Any]]:
    """(should_alert_failover, should_alert_recovery, new_state).

    Failover alerts dedupe to one per 6h episode; recovery alerts fire
    once on the fallback->fresh transition.
    """
    new_state = dict(state or {})
    should_alert = False
    should_recovery = False
    if decision == "fallback":
        last = float(new_state.get("last_alert_at") or 0)
        if now - last >= ALERT_COOLDOWN_SECONDS:
            should_alert = True
            new_state["last_alert_at"] = now
    if decision == "render_fresh" and new_state.get("last_decision") == "fallback":
        should_recovery = True
    new_state["last_decision"] = decision
    new_state["updated_at"] = now
    return should_alert, should_recovery, new_state


def load_health(url: str, timeout: float = 15.0, _open=None) -> dict[str, Any] | None:
    """Fetch /health JSON; HTTPError bodies (503 DEGRADED) still parse."""
    opener = _open or urllib.request.urlopen
    try:
        req = urllib.request.Request(url, headers=dict(UA))
        with opener(req, timeout=timeout) as resp:
            body = resp.read()
    except urllib.error.HTTPError as e:
        try:
            body = e.read()
        except Exception:
            return None
    except Exception:
        return None
    try:
        payload = json.loads(body.decode("utf-8"))
        return payload if isinstance(payload, dict) else None
    except (ValueError, UnicodeDecodeError):
        return None


def _parse_fresh_max_age(raw: str | None) -> int:
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        return DEFAULT_FRESH_MAX_AGE_SECONDS
    return max(600, min(21_600, value))


def _load_state(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def main() -> int:
    url = os.getenv("RENDER_HEALTH_URL", DEFAULT_HEALTH_URL)
    fresh_max_age = _parse_fresh_max_age(os.getenv("RENDER_FRESH_MAX_AGE_SECONDS"))
    payload = load_health(url)
    decision, reason = decide_from_health(payload, fresh_max_age=fresh_max_age)
    now = time.time()
    should_alert, should_recovery, new_state = plan_alerts(
        _load_state(STATE_PATH), decision, now)
    try:
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        STATE_PATH.write_text(json.dumps(new_state), encoding="utf-8")
    except OSError:
        pass  # state persistence is best-effort; decision still stands
    tick_age = (payload or {}).get("majors_tick_last_success_age_seconds")
    outputs = {
        "decision": decision,
        "reason": reason,
        "should_alert": "true" if should_alert else "false",
        "should_alert_recovery": "true" if should_recovery else "false",
        "tick_age_seconds": "" if tick_age is None else str(tick_age),
    }
    print(f"[failover-gate] decision={decision} reason={reason} "
          f"tick_age={tick_age} alert={should_alert} recovery={should_recovery}")
    gh_output = os.getenv("GITHUB_OUTPUT")
    if gh_output:
        with open(gh_output, "a", encoding="utf-8") as fh:
            for key, value in outputs.items():
                fh.write(f"{key}={value}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
