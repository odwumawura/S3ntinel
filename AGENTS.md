# AGENTS.md — read this first

You are working on **S3ntinel** (agentic paper-trading system). Before
changing anything, read:

1. `docs/USER_INTENT.md` — canonical owner intent (§2 decisions,
   §6 quality gates). This document wins conflicts.
2. `PROJECT_CHARTER.md` — what the product is and is not.
3. `docs/TRADING_AI_VISION.md` — living Trading-AI plan (incl. verbatim
   owner raw-input appendix + refinement log).

## Permanent rule: idea capture (owner, 2026-12-30)

When the user brings an **idea** — a proposal, preference, decision,
correction, or new requirement, in any phrasing including questions
like "should we…?" — document it in the same turn:

- the user's raw words **verbatim** (appendix/log in the topic-owning
  doc; preserve typos; never rewrite their words into conclusions),
- a dated refinement-log entry,
- the affected plan/intent section updated, with status marked
  honestly: `proposed` / `confirmed` / `open`.

Do **not** capture routine instructions: "continue", "next", "merge
PR", status questions, approvals of already-documented items. Execute
those without doc churn. Pure fact questions ("what is X?") also skip
capture unless the answer creates a decision.

Capture ≠ permission to build. Plans still need owner approval
(USER_INTENT §6 gates 1, 8); canonical §2 decisions are added only on
explicit owner confirmation.

## Standing laws (summary — details in USER_INTENT §6)

- Plan before code; cite the intent section every task serves.
- Tests mandatory, network mocked with recorded real responses,
  fail-closed paths tested. Real data only — never invented values.
- Secrets never in code, docs, prompts, or logs. Run
  `python engine/scripts/secret_scan.py` before pushing.
- PRs only, CI green before merge. "Done" means evidence (test
  output, build, CI), never claims. Say plainly when something is
  wrong, blocked, or unknown.
