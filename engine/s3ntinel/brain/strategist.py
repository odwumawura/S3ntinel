"""Strategist miner (§12 backlog #4): proposes hypotheses for
the owner to adopt or reject — the loop's hypothesise step.

Until now every hypothesis in the Research ledger was typed by
the owner by hand. The Strategist closes the loop the §12 way:
the HOST assembles deterministic facts (typed tools over the
journal: stats, reflection, calibration, shadow evaluation),
sanitises owner-authored text, and the LLM proposes up to three
testable hypothesis statements with rationales. Numbers in
proposals are pinned to the facts exactly like S4 narration
(any unpinned number drops that proposal). Detectors are
coerced to the known registry or "" — an LLM cannot invent a
detector the engine cannot run.

Nothing self-applies (§2.10): proposals sit in
``outputs/strategist_proposals.json`` until the owner adopts
(create_hypothesis, actor stamped ``strategist:<provider>``) or
rejects via the Research UI. Mock abstains (S1/S4 precedent);
the role can be kill-switched (S3NTINEL_DISABLE_ROLES).
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from s3ntinel.brain.provider import MockProvider, get_llm_provider
from s3ntinel.brain.reflector import collect_allowed_numbers, find_unpinned_numbers
from s3ntinel.brain.safety import role_disabled, sanitize_untrusted
from s3ntinel.config import settings

STRATEGIST_SYSTEM_PROMPT = """You are the Strategist of S3ntinel, a paper-trading research system.
You receive deterministic facts computed from the trading journal and the list of hypotheses already in the ledger.
Propose up to 3 NEW testable hypotheses worth shadow-testing. A good hypothesis is a specific, falsifiable claim about market behaviour (e.g. about a setup, regime, exit reason, or token profile), not a trading instruction.
CRITICAL RULES:
- Every number you write MUST be copied from the facts exactly. Never invent or recompute a number.
- detector must be one of the known detectors listed in the facts, or "" if none fits. Never invent a detector name.
- Do not repeat or rephrase a hypothesis already in the ledger.
- No sizing advice, no predictions, no instructions to trade. Hypotheses only.
- If the facts are too thin to support a honest proposal, return an empty proposals list.
Reply with ONLY valid JSON in this exact schema:
{"proposals": [{"statement": "...", "detector": "...", "rationale": "..."}]}"""

MAX_PROPOSALS_PER_RUN = 3
MAX_STORED_PROPOSALS = 500

_LOCK = threading.Lock()


def _store_path(store_path: str | Path | None = None) -> Path:
    if store_path is not None:
        return Path(store_path)
    return settings.output_dir / "strategist_proposals.json"


def _load(store_path: str | Path | None = None) -> dict[str, Any]:
    try:
        data = json.loads(_store_path(store_path).read_text(encoding="utf-8"))
        proposals = data.get("proposals") if isinstance(data, dict) else None
        return {"proposals": proposals if isinstance(proposals, dict) else {}}
    except Exception:
        return {"proposals": {}}


def _save(state: dict[str, Any], store_path: str | Path | None = None) -> None:
    path = _store_path(store_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(
        {"version": 1, "proposals": state["proposals"]}, indent=2),
        encoding="utf-8")
    tmp.replace(path)


def _normalize(statement: str) -> str:
    return re.sub(r"\s+", " ", str(statement or "").strip().lower()).rstrip(".")


def build_facts(entries: Any) -> dict[str, Any]:
    """Host-assembled mining facts via the typed tools (§12 #3)."""
    from s3ntinel.brain.tools import run_tool
    from s3ntinel.execution.research import get_research_state
    from s3ntinel.modes.sniper.detectors import DETECTORS

    def _result(name: str, **kw: Any) -> dict[str, Any]:
        out = run_tool(name, entries, **kw)
        return out.get("result") if out.get("ok") else {}

    stats = _result("journal_stats") or {}
    reflection = _result("reflection_summary") or {}
    calibration = _result("calibration") or {}
    shadow = _result("shadow_evaluation") or {}

    existing: list[str] = []
    try:
        state = get_research_state()
        for hyp in (state.get("hypotheses") or {}).values():
            if str(hyp.get("status") or "") == "killed":
                continue
            existing.append(sanitize_untrusted(hyp.get("statement") or "", 500))
    except Exception:
        existing = []

    return {
        "journal_stats": stats,
        "reflection_summary": {
            "summary": reflection.get("summary"),
            "weekly_digest": reflection.get("weekly_digest"),
        },
        "calibration": {
            "signal": calibration.get("signal"),
            "paired": calibration.get("paired"),
            "win_rate_pct": calibration.get("win_rate_pct"),
            "expectancy_usd": calibration.get("expectancy_usd"),
        },
        "shadow_evaluation": {
            "signal": shadow.get("signal"),
            "joined": shadow.get("joined"),
            "cohorts": shadow.get("cohorts"),
        },
        "known_detectors": sorted(DETECTORS.keys()),
        "existing_hypothesis_statements": existing[:20],
    }


def _unavailable(reason: str, provider_name: str,
                 error_type: str | None = None) -> dict[str, Any]:
    return {
        "available": False, "reason": reason, "provider": provider_name,
        "error_type": error_type, "proposals_created": [],
        "dropped_invalid": 0, "dropped_duplicate": 0,
    }


def list_proposals(store_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Stored proposals, newest first (copies)."""
    with _LOCK:
        proposals = list(_load(store_path)["proposals"].values())
    proposals.sort(key=lambda p: str(p.get("created_at") or ""), reverse=True)
    return [dict(p) for p in proposals]


def mine_proposals(entries: Any, provider: Any = None,
                   store_path: str | Path | None = None) -> dict[str, Any]:
    """One Strategist mining run. Never raises; proposals are
    stored (status=proposed) only after pinning validation."""
    provider_name = "unknown"
    try:
        if not isinstance(entries, (list, tuple)) or not entries:
            return _unavailable("no_journal_evidence", provider_name)
        prov = provider if provider is not None else get_llm_provider()
        provider_name = str(getattr(prov, "name", "") or "unknown")
        if role_disabled("strategist"):
            return _unavailable("role_disabled", provider_name)
        if isinstance(prov, MockProvider) or provider_name == "mock":
            return _unavailable("no_llm_provider", provider_name)

        facts = build_facts(entries)
        try:
            out = prov.complete_json(
                STRATEGIST_SYSTEM_PROMPT, json.dumps(facts, default=str))
        except Exception as e:
            return _unavailable("provider_error", provider_name,
                                error_type=type(e).__name__)
        if not isinstance(out, dict):
            return _unavailable("bad_payload", provider_name)
        raw = out.get("proposals")
        if not isinstance(raw, list):
            return _unavailable("bad_payload", provider_name)

        known_detectors = set(facts.get("known_detectors") or [])
        allowed_numbers = collect_allowed_numbers(facts)
        existing_norm = {_normalize(p.get("statement"))
                         for p in list_proposals(store_path)}
        try:
            from s3ntinel.execution.research import get_research_state
            for hyp in (get_research_state().get("hypotheses") or {}).values():
                existing_norm.add(_normalize(hyp.get("statement")))
        except Exception:
            pass

        created: list[dict[str, Any]] = []
        dropped_invalid = 0
        dropped_duplicate = 0
        now_iso = datetime.now(timezone.utc).isoformat()
        with _LOCK:
            state = _load(store_path)
            proposals = state["proposals"]
            for item in raw[:MAX_PROPOSALS_PER_RUN]:
                if not isinstance(item, dict):
                    dropped_invalid += 1
                    continue
                statement = sanitize_untrusted(item.get("statement") or "", 500).strip()
                rationale = sanitize_untrusted(item.get("rationale") or "", 500).strip()
                detector = str(item.get("detector") or "").strip().lower()
                if detector not in known_detectors:
                    detector = ""
                if not statement:
                    dropped_invalid += 1
                    continue
                if _normalize(statement) in existing_norm:
                    dropped_duplicate += 1
                    continue
                if find_unpinned_numbers([statement, rationale], allowed_numbers):
                    dropped_invalid += 1
                    continue
                pid = "prop-" + hashlib.sha256(
                    f"{now_iso}|{statement}".encode("utf-8")).hexdigest()[:10]
                record = {
                    "id": pid,
                    "statement": statement,
                    "detector": detector,
                    "rationale": rationale,
                    "provider": provider_name,
                    "validator_ok": True,
                    "status": "proposed",
                    "created_at": now_iso,
                    "updated_at": now_iso,
                    "hypothesis_id": None,
                }
                proposals[pid] = record
                existing_norm.add(_normalize(statement))
                created.append(dict(record))
            # Bound growth: prune oldest rejected first.
            while len(proposals) > MAX_STORED_PROPOSALS:
                rejected = [p for p in proposals.values()
                            if p.get("status") == "rejected"]
                if not rejected:
                    break
                oldest = min(rejected, key=lambda p: str(p.get("created_at") or ""))
                proposals.pop(oldest["id"], None)
            if created:
                _save(state, store_path)

        if created:
            try:
                from s3ntinel.execution.journal import ExecutionJournal
                for record in created:
                    ExecutionJournal().log("STRATEGIST_PROPOSED", {
                        "proposal_id": record["id"],
                        "detector": record["detector"],
                        "statement": record["statement"][:200],
                        "provider": provider_name,
                    })
            except Exception:
                pass  # journaling is audit trail, never load-bearing

        return {
            "available": True, "reason": None, "provider": provider_name,
            "error_type": None, "proposals_created": created,
            "dropped_invalid": dropped_invalid,
            "dropped_duplicate": dropped_duplicate,
        }
    except Exception as e:  # miner must never raise into callers
        return _unavailable("internal_error", provider_name,
                            error_type=type(e).__name__)


def transition_proposal(proposal_id: str, action: str,
                        store_path: str | Path | None = None) -> dict[str, Any]:
    """Owner decision: adopt (creates a ledger hypothesis, actor
    stamped) or reject. Raises ValueError with a machine reason."""
    action = str(action or "").strip().lower()
    if action not in ("adopt", "reject"):
        raise ValueError("unknown_action")
    with _LOCK:
        state = _load(store_path)
        record = state["proposals"].get(str(proposal_id or ""))
        if record is None:
            raise ValueError("unknown_proposal")
        if record.get("status") != "proposed":
            raise ValueError("already_decided")
        now_iso = datetime.now(timezone.utc).isoformat()
        if action == "adopt":
            from s3ntinel.execution.research import create_hypothesis
            hyp = create_hypothesis(
                record["statement"], record.get("detector") or "",
                actor=f"strategist:{record.get('provider') or 'unknown'}")
            record["hypothesis_id"] = hyp.get("id")
            record["status"] = "adopted"
        else:
            record["status"] = "rejected"
        record["updated_at"] = now_iso
        _save(state, store_path)
        result = dict(record)
    try:
        from s3ntinel.execution.journal import ExecutionJournal
        ExecutionJournal().log(
            "STRATEGIST_ADOPTED" if action == "adopt" else "STRATEGIST_REJECTED",
            {"proposal_id": result["id"],
             "hypothesis_id": result.get("hypothesis_id")})
    except Exception:
        pass
    return result
