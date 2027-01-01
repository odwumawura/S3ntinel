"""Agentic team S0: fused-brain inventory + role contracts.

Vision §12 slice S0 (behaviour-neutral sidecar): maps today's
single fused brain-analyst prompt as code — exact evidence
inputs, output schema, call sites, consumers — and freezes the
target role contracts (in/out/permissions per role) that S1's
shadow Reviewer will be built against.

Nothing here is called by any trading path. The inventory is
read-only data plus one deterministic validator
(:func:`validate_citations`) implementing the §12 rule that a
role claim citing a number that does not match its source record
voids that role's output. Enforcement of any contract stays
behind the §12 gates (S2/S3 evidence), never in this module.
"""
from __future__ import annotations

import copy
import hashlib
import math
from typing import Any

SCHEMA_VERSION = 1

# ------------------------------------------------------------------
# Role contracts (§12 roster). `kind` is the enforcement-relevant
# fact: deterministic/code roles are ordinary code; llm roles are
# prompt+context+tool specialisations of a provider. Execution is
# never an LLM.
# ------------------------------------------------------------------
ROLE_CONTRACTS: tuple[dict[str, Any], ...] = (
    {
        "role": "scout",
        "kind": "deterministic",
        "purpose": "Ingest feeds; freshness and source-health tracking.",
        "inputs": ["feed payloads", "source config"],
        "outputs": ["evidence records with ids + timestamps",
                    "freshness/source-health flags"],
        "permissions": ["fetch", "record"],
        "forbidden": ["judge signals", "execute"],
        "failure_mode": "record gap honestly; never fabricate a record",
    },
    {
        "role": "researcher",
        "kind": "llm",
        "purpose": "Form a thesis from evidence: regime, catalysts, positioning.",
        "inputs": ["evidence bundle (record ids + values)"],
        "outputs": ["thesis {claim, evidence_ids, counter_evidence_ids, "
                    "confidence}"],
        "permissions": ["propose"],
        "forbidden": ["execute", "size positions", "override risk gates"],
        "failure_mode": "no thesis (validator rejects uncited claims)",
    },
    {
        "role": "reviewer",
        "kind": "llm",
        "purpose": "Attack the thesis: contradictions, manipulation tells, "
                   "why this fails.",
        "inputs": ["evidence bundle", "thesis claim only "
                   "(never the researcher's reasoning — fresh context)"],
        "outputs": ["verdict APPROVE|VETO", "confidence",
                    "cited contradictions"],
        "permissions": ["propose", "veto thesis (enforcement gated at S3)"],
        "forbidden": ["execute", "see researcher reasoning", "override risk gates"],
        "failure_mode": "fail closed: unavailable reviewer = no new signal (S2+)",
    },
    {
        "role": "risk_officer",
        "kind": "code",
        "purpose": "Sizing, stops, gates, kill rules (\"THE LAW\").",
        "inputs": ["approved signal", "account/exposure state"],
        "outputs": ["allow/refuse", "stop price", "size"],
        "permissions": ["allow", "refuse execution"],
        "forbidden": ["be overridden by any role (incl. owner chat)"],
        "failure_mode": "refuse",
    },
    {
        "role": "strategist",
        "kind": "llm",
        "purpose": "Mine the hypothesis ledger + journal stats for new "
                   "money-making mechanics.",
        "inputs": ["hypothesis ledger", "journal statistics"],
        "outputs": ["shadow-sleeve proposals with rationale"],
        "permissions": ["propose shadow sleeves"],
        "forbidden": ["promote sleeves (evidence gates + owner decide)",
                      "execute"],
        "failure_mode": "no proposal",
    },
    {
        "role": "reflector",
        "kind": "llm",
        "purpose": "Postmortems and weekly synthesis over computed facts "
                   "(low frequency).",
        "inputs": ["deterministic postmortem facts (A2)"],
        "outputs": ["labelled narration", "adaptation proposals with evidence"],
        "permissions": ["propose lessons to owner"],
        "forbidden": ["adopt its own lessons", "invent numbers"],
        "failure_mode": "stay silent; facts stand alone",
    },
    {
        "role": "reporter",
        "kind": "llm",
        "purpose": "Daily digest narration from computed numbers.",
        "inputs": ["computed digest numbers"],
        "outputs": ["narration only"],
        "permissions": ["narrate"],
        "forbidden": ["introduce numbers", "recommend actions"],
        "failure_mode": "no digest",
    },
    {
        "role": "operator",
        "kind": "llm",
        "purpose": "Dashboard chat: parse owner instructions against an "
                   "allowlisted snapshot.",
        "inputs": ["user instruction", "allowlisted snapshot"],
        "outputs": ["structured action drafts for the confirm path"],
        "permissions": ["draft actions for confirm tap"],
        "forbidden": ["execute", "read beyond the allowlist"],
        "failure_mode": "refuse gracefully; read-only otherwise",
    },
    {
        "role": "executor",
        "kind": "deterministic",
        "purpose": "Paper/live order execution after Researcher + Reviewer "
                   "+ Risk Officer pass (owner adoption gates rule changes).",
        "inputs": ["risk-approved signal"],
        "outputs": ["orders", "journal rows"],
        "permissions": ["execute approved signals only"],
        "forbidden": ["accept LLM-originated sizing/execution"],
        "failure_mode": "refuse unapproved execution",
    },
)

# ------------------------------------------------------------------
# Fused-brain map (today, as code). Line numbers rot — call sites
# are named by module + function so the map survives refactors.
# ------------------------------------------------------------------
FUSED_BRAIN: dict[str, Any] = {
    "prompt_source": "s3ntinel/brain/analyst.py::SYSTEM_PROMPT",
    "prompt_addon_source": "s3ntinel/brain/learner.py::JournalLearner.get_learned_prompt_addon "
                           "(adopted lessons only; learning gated off by default)",
    "fused_roles": ["researcher", "reviewer"],
    "inputs": {
        "strategy": "str (e.g. momentum_breakout, trend_following, user_instruction)",
        "signal": "int (+1 BUY_LONG / -1 SELL_SHORT; 0 never reaches the brain)",
        "regime": "str from core.radar.classify_regime",
        "candle_stats": {
            "close": "float, rounded 2dp",
            "rsi": "float, rounded 1dp (default 50.0)",
            "zscore": "float, rounded 2dp (default 0.0)",
            "vol_spike": "float, rounded 2dp (default 1.0)",
        },
        "contradictions": "list[str] — conflict strings only; source "
                          "evidence records are NOT passed (no record ids)",
    },
    "output_schema": {
        "decision": "APPROVE | VETO (anything else coerced to VETO)",
        "confidence": "float 0.0-1.0 (default 0.5; unvalidated range)",
        "rationale": "str, truncated to 300 chars",
    },
    "failure_mode": "fail closed: exception or invalid payload -> VETO "
                    "with confidence 0.0 (AnalystAgent.review)",
    "providers": {
        "mock": "deterministic rules (brain/provider.py::MockProvider): "
                ">=2 contradictions -> VETO; breakout/trend approve only "
                "in strong trends; used when LLM_PROVIDER=mock or no key",
        "openai_compatible": "env-driven (LLM_API_KEY/BASE_URL/MODEL); "
                             "presets deepseek (deepseek-chat) and openai "
                             "(gpt-4o-mini); temperature 0.1; JSON mode "
                             "with one retry without it; robust JSON "
                             "extraction from fences/preambles",
    },
    "call_sites": [
        {
            "module": "s3ntinel/daemon.py",
            "context": "majors tick: strategy signal + radar contradictions "
                       "-> brain gate -> RiskManager.check_entry -> pending "
                       "signal / auto-exec write",
        },
        {
            "module": "s3ntinel/execution/paper.py",
            "context": "paper engine loop: same brain-then-risk ordering "
                       "before opening a paper position",
        },
        {
            "module": "s3ntinel/api.py",
            "context": "manual/user-instruction execute path: strategy "
                       "'user_instruction', signal +1; review availability "
                       "(non-mock provider) surfaced to the owner",
        },
    ],
    "separate_touchpoints": [
        {
            "module": "s3ntinel/modes/sniper/worker.py::_brain_realert_approval",
            "context": "meme re-alert second opinion (own prompt "
                       "_REBRAIN_SYSTEM_PROMPT): MockProvider -> abstain "
                       "(None, deterministic criteria decide); real LLM "
                       "fail-closed; APPROVE needs confidence >= 0.5; "
                       "advisory to the human only",
        },
        {
            "module": "s3ntinel/api.py (chat)",
            "context": "dashboard chat via provider.complete_json over an "
                       "allowlisted snapshot — Operator v0, read-only",
        },
    ],
    "consumers": [
        "pending signal fields deepseek_decision/confidence/rationale "
        "(Co-Pilot card)",
        "journal BRAIN_REVIEW rows (daemon, paper engine, api paths)",
        "JournalLearner (lessons mined from trades + BRAIN_REVIEW rows)",
        "gate ordering: RiskManager only consulted after APPROVE",
    ],
    "known_gaps_vs_contracts": [
        "contradictions arrive as bare strings — no evidence record ids "
        "to cite or validate against (S1 must bundle records)",
        "confidence is uncalibrated: never compared against outcomes",
        "researcher+reviewer fused in one prompt/context (no fresh-"
        "context skepticism) — the S1 split fixes exactly this",
        "no per-role model routing yet (single provider for all calls)",
    ],
}


def prompt_fingerprint(text: str) -> str:
    """Stable sha256 fingerprint of a prompt text (change detector)."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _tool_catalog() -> list:
    try:
        from s3ntinel.brain.tools import catalog
        return catalog()
    except Exception:
        return []


def _analyst_prompt_fingerprint() -> str:
    try:
        from s3ntinel.brain.analyst import SYSTEM_PROMPT
        return prompt_fingerprint(SYSTEM_PROMPT)
    except Exception:
        return "unavailable"


def _rebrain_prompt_fingerprint() -> str:
    try:
        from s3ntinel.modes.sniper.worker import _REBRAIN_SYSTEM_PROMPT
        return prompt_fingerprint(_REBRAIN_SYSTEM_PROMPT)
    except Exception:
        return "unavailable"


def validate_citations(claims: Any, evidence_by_id: Any) -> tuple[bool, list[str]]:
    """§12 hand-off validator: every cited number must match its record.

    ``claims``: iterable of {evidence_id, value} mappings (a thesis's
    citations). ``evidence_by_id``: mapping id -> numeric value, or
    id -> record dict carrying a numeric ``value``. Returns
    (ok, errors) with one error string per problem: unknown id,
    non-numeric claim value, or value mismatch beyond a tight
    relative tolerance (rounding in transit is tolerated, invention
    is not). Pure and fail-soft on malformed shapes — bad shapes
    are errors, never exceptions.
    """
    errors: list[str] = []
    if not isinstance(evidence_by_id, dict):
        return False, ["evidence_by_id is not a mapping"]
    if not isinstance(claims, (list, tuple)):
        return False, ["claims is not a list"]
    for i, claim in enumerate(claims):
        if not isinstance(claim, dict):
            errors.append(f"claim[{i}] is not a mapping")
            continue
        cid = claim.get("evidence_id")
        if not isinstance(cid, str) or cid not in evidence_by_id:
            errors.append(f"claim[{i}] cites unknown evidence id {cid!r}")
            continue
        record = evidence_by_id[cid]
        expected = record.get("value") if isinstance(record, dict) else record
        value = claim.get("value")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            errors.append(f"claim[{i}] value is not numeric")
            continue
        if isinstance(expected, bool) or not isinstance(expected, (int, float)):
            errors.append(f"evidence {cid!r} has no numeric value")
            continue
        # NaN compares False to everything, so the tolerance check
        # below would wave non-finite values through. Reject them
        # explicitly on both sides (corrupt journal floats are the
        # realistic source).
        if not math.isfinite(float(value)):
            errors.append(f"claim[{i}] value is not finite")
            continue
        if not math.isfinite(float(expected)):
            errors.append(f"evidence {cid!r} value is not finite")
            continue
        if expected == 0:
            if float(value) != 0.0:
                errors.append(f"claim[{i}] value {value} != evidence {cid} value {expected}")
            continue
        if abs(float(value) - float(expected)) > abs(float(expected)) * 1e-6 + 1e-9:
            errors.append(f"claim[{i}] value {value} != evidence {cid} value {expected}")
    return (not errors), errors


def build_inventory() -> dict[str, Any]:
    """Full S0 inventory payload (JSON-serializable, read-only)."""
    return {
        "schema_version": SCHEMA_VERSION,
        "slice": "S0",
        "prompt_fingerprints": {
            "analyst_system_prompt": _analyst_prompt_fingerprint(),
            "meme_rebrain_prompt": _rebrain_prompt_fingerprint(),
        },
        # Deep copies: callers must never be able to mutate the
        # frozen module-level contracts through a returned payload.
        "fused_brain": copy.deepcopy(FUSED_BRAIN),
        "roles": copy.deepcopy(list(ROLE_CONTRACTS)),
        # Typed host-side tools (§12 #3): roles receive validated
        # tool outputs as cited facts; they never call functions.
        "tools": _tool_catalog(),
        "notes": [
            "Behaviour-neutral: nothing in the trading paths calls this module.",
            "Enforcement (advisory display, veto) is S2/S3, gated on S1 shadow evidence.",
            "Meme lane: Reviewer stays advisory; human approval remains the gate.",
        ],
    }
