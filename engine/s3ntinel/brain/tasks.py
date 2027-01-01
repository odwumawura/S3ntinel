"""Sidecar task queue (§12 backlog #7): budgeted background agent
jobs with a full audit trail.

LLM-backed jobs (Strategist mining, daily digest) must not run
inside request handlers or the trading tick: they are enqueued
as durable records (``outputs/agent_tasks.json``), executed by
the worker's sync cycle, and every transition is persisted —
the job record itself is the audit trail (status, timestamps,
result summary, error type). Enqueue is idempotent by
``dedupe_key`` (a pending/running twin is returned, not
duplicated); a job left ``running`` by a crash is reset to
pending on the next run (attempts capped, then failed).
Executors never raise into the worker: abstentions (mock,
kill-switch, provider error) complete as ``done`` with the
reason in the result summary — only true internal failures
mark ``failed``.
"""
from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from s3ntinel.config import settings

TASK_KINDS = ("strategist_mine", "daily_digest")
MAX_JOBS = 200
MAX_ATTEMPTS = 3

_LOCK = threading.Lock()


def _store_path(store_path: str | Path | None = None) -> Path:
    if store_path is not None:
        return Path(store_path)
    return settings.output_dir / "agent_tasks.json"


def _load(store_path: str | Path | None = None) -> dict[str, Any]:
    try:
        data = json.loads(_store_path(store_path).read_text(encoding="utf-8"))
        jobs = data.get("jobs") if isinstance(data, dict) else None
        return {"jobs": jobs if isinstance(jobs, dict) else {}}
    except Exception:
        return {"jobs": {}}


def _save(state: dict[str, Any], store_path: str | Path | None = None) -> None:
    path = _store_path(store_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(
        {"version": 1, "jobs": state["jobs"]}, indent=2), encoding="utf-8")
    tmp.replace(path)


def _prune(state: dict[str, Any]) -> None:
    jobs = state["jobs"]
    while len(jobs) > MAX_JOBS:
        finished = [j for j in jobs.values()
                    if j.get("status") in ("done", "failed")]
        if not finished:
            break
        oldest = min(finished, key=lambda j: str(j.get("enqueued_at") or ""))
        jobs.pop(oldest["id"], None)


def enqueue(kind: str, payload: Any = None, dedupe_key: str | None = None,
            store_path: str | Path | None = None) -> dict[str, Any]:
    """Persist a job. Idempotent by dedupe_key among active jobs.
    Raises ValueError(unknown_kind|payload_invalid)."""
    kind = str(kind or "").strip().lower()
    if kind not in TASK_KINDS:
        raise ValueError("unknown_kind")
    clean_payload: dict[str, Any] = {}
    if payload is not None:
        if not isinstance(payload, dict):
            raise ValueError("payload_invalid")
        try:
            dumped = json.dumps(payload, allow_nan=False)
        except (TypeError, ValueError):
            raise ValueError("payload_invalid") from None
        if len(dumped) > 2000:
            raise ValueError("payload_invalid")
        clean_payload = payload
    dedupe = str(dedupe_key)[:128] if dedupe_key else None
    now_iso = datetime.now(timezone.utc).isoformat()
    with _LOCK:
        state = _load(store_path)
        jobs = state["jobs"]
        if dedupe:
            for job in jobs.values():
                if (job.get("kind") == kind
                        and job.get("dedupe_key") == dedupe
                        and job.get("status") in ("pending", "running")):
                    return dict(job)
        job_id = "task-" + hashlib.sha256(
            f"{kind}|{dedupe or ''}|{now_iso}".encode("utf-8")).hexdigest()[:10]
        job = {
            "id": job_id, "kind": kind, "status": "pending",
            "enqueued_at": now_iso, "started_at": None,
            "finished_at": None, "attempts": 0,
            "dedupe_key": dedupe, "payload": clean_payload,
            "result": None, "error_type": None,
        }
        jobs[job_id] = job
        _prune(state)
        _save(state, store_path)
        return dict(job)


def list_jobs(store_path: str | Path | None = None,
              limit: int = 20) -> list[dict[str, Any]]:
    """Newest-first job records (copies)."""
    with _LOCK:
        jobs = list(_load(store_path)["jobs"].values())
    jobs.sort(key=lambda j: str(j.get("enqueued_at") or ""), reverse=True)
    try:
        limit = max(0, int(limit))
    except (TypeError, ValueError):
        limit = 20
    return [dict(j) for j in jobs[:limit]]


def ensure_daily_strategist(store_path: str | Path | None = None,
                            now: datetime | None = None) -> dict[str, Any] | None:
    """Enqueue today's Strategist mining run if none exists yet
    (bounded: one LLM mining call per UTC day, auto-scheduled)."""
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    key = f"daily:{moment.date().isoformat()}"
    with _LOCK:
        jobs = _load(store_path)["jobs"]
        for job in jobs.values():
            if (job.get("kind") == "strategist_mine"
                    and job.get("dedupe_key") == key):
                return None
    return enqueue("strategist_mine", dedupe_key=key, store_path=store_path)


def _execute_strategist(entries: Any, provider: Any,
                        strategist_store: Any) -> dict[str, Any]:
    from s3ntinel.brain.strategist import mine_proposals
    out = mine_proposals(entries, provider, store_path=strategist_store)
    return {
        "available": out.get("available"), "reason": out.get("reason"),
        "created_ids": [p.get("id") for p in out.get("proposals_created") or []],
        "dropped_invalid": out.get("dropped_invalid"),
        "dropped_duplicate": out.get("dropped_duplicate"),
        "provider": out.get("provider"),
    }


def _execute_digest(entries: Any, provider: Any, _store: Any,
                    now: datetime | None = None) -> dict[str, Any]:
    from s3ntinel.brain.digest import journal_daily_digest
    out = journal_daily_digest(entries, provider, now=now)
    return {"journaled": out.get("journaled"), "reason": out.get("reason"),
            "date": out.get("date")}


_EXECUTORS = {
    "strategist_mine": _execute_strategist,
    "daily_digest": _execute_digest,
}


def run_due_tasks(entries: Any, provider: Any = None,
                  store_path: str | Path | None = None,
                  strategist_store: str | Path | None = None,
                  now: datetime | None = None) -> list[dict[str, Any]]:
    """Execute pending jobs oldest-first; returns executed records.

    Crash recovery: jobs left ``running`` reset to ``pending``
    (attempts incremented; beyond MAX_ATTEMPTS they fail closed
    as ``failed`` with error_type AttemptsExceeded, never
    re-run forever). Every transition is persisted immediately.
    """
    if provider is None:
        from s3ntinel.brain.provider import get_llm_provider
        provider = get_llm_provider()
    executed: list[dict[str, Any]] = []
    with _LOCK:
        state = _load(store_path)
        jobs = state["jobs"]
        changed = False
        for job in jobs.values():
            if job.get("status") == "running":
                job["attempts"] = int(job.get("attempts") or 0) + 1
                timestamp = datetime.now(timezone.utc).isoformat()
                if job["attempts"] > MAX_ATTEMPTS:
                    job.update(status="failed", finished_at=timestamp,
                               error_type="AttemptsExceeded")
                else:
                    job.update(status="pending", started_at=None)
                changed = True
        due = [j for j in jobs.values() if j.get("status") == "pending"]
        due.sort(key=lambda j: str(j.get("enqueued_at") or ""))
        if changed:
            _save(state, store_path)

    for job in due:
        kind = job.get("kind")
        executor = _EXECUTORS.get(str(kind))
        started = datetime.now(timezone.utc).isoformat()
        with _LOCK:
            state = _load(store_path)
            current = state["jobs"].get(job["id"])
            if current is None or current.get("status") != "pending":
                continue
            current.update(status="running", started_at=started)
            _save(state, store_path)
        finished = datetime.now(timezone.utc).isoformat()
        try:
            if executor is None:
                raise ValueError("unknown_kind")
            if kind == "daily_digest":
                result = executor(entries, provider, None, now=now)
            else:
                result = executor(entries, provider, strategist_store)
            status, error_type = "done", None
        except Exception as e:  # executor blew up: fail the job, keep going
            result, status, error_type = None, "failed", type(e).__name__
        with _LOCK:
            state = _load(store_path)
            current = state["jobs"].get(job["id"])
            if current is None:
                continue
            current.update(status=status, finished_at=finished,
                           result=result, error_type=error_type)
            _save(state, store_path)
            executed.append(dict(current))
    return executed
