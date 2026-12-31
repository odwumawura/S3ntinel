# F2 — Accounts & Sharing Design (M10 design track)

**Status: DESIGN ONLY — no build authorised.** Per frozen roadmap
§14-F2 this slice is trigger-based and design-first: work starts
only when the Day-90 alpha-group gate approaches *and* the owner
approves a build plan from this document. F1 (shared-secret API
token) is the placeholder that must not be mistaken for accounts.

## Where we are today (single-tenant facts)

- One process (`engine/render_entry.py` on Render) serves one user.
  State lives in singleton files/jsonl under the engine state dir:
  engine state + wallet, execution journal, season state, futures
  paper state, listing-watch state, notification reads, price
  alerts, watch prefs. `settings` is a process-wide singleton.
- Telegram is bound to one chat-id; the dashboard has no login;
  F1's `S3NTINEL_API_TOKEN` is one shared secret for the owner.
- Market data (collectors, scanner, probes) is global and cacheable
  across users — execution/learning state is what must isolate.

## Goals when triggered

1. Multiple accounts can use the dashboard/engine without ever
   seeing each other's state, journal, approvals, or keys.
2. Per-user settings (risk profile, operating mode, enabled types,
   watch prefs, notification channels) with server-side hard
   ceilings unchanged — isolation never weakens risk law.
3. Non-custodial stance preserved: S3ntinel holds no user exchange
   keys unless/until a BYOK design (§12-S5) is explicitly approved;
   paper-first remains the default for every new account.
4. An admin view over accounts/hypotheses/approvals (M10) that
   cannot be abused to impersonate users.

## Auth evolution (F1 → accounts)

| Stage | Mechanism | Notes |
|---|---|---|
| F1 (now) | One shared `S3NTINEL_API_TOKEN`, loopback exempt | Owner-only; token embedded in owner's dashboard bundle |
| F2a | Per-user API tokens (hashed at rest, rotatable) | Smallest step: header auth already exists; tokens map to `user_id` resolved server-side — never from client-supplied ids |
| F2b | Sessions: passwordless email link **or** OAuth (Google) **or** passkeys — owner decision | Prefer passwordless/passkey: no password database to breach. If passwords are ever chosen: argon2id/bcrypt only, never plaintext/reversible |
| F2c | Optional MFA for admin/owner account | Triggered by admin panel (M10), not by ordinary users |

Rules at every stage: authorisation is checked server-side per
request; cross-user access attempts are denied *and* audit-logged;
the F1 loopback exemption must be revisited (it is a dev affordance,
not a production feature — production loopback callers must still
present a user identity once accounts exist).

## Isolation architecture

Recommended path (smallest honest step first):

- **Accounts registry** in the existing Neon Postgres option
  (or a local sqlite/file registry for the alpha cohort):
  `users(id, email, created_at, role)`, `user_api_tokens(user_id,
  token_hash, created_at, last_used_at, revoked_at)`.
- **Per-user state dir**: `state/users/<user_id>/...` mirroring
  today's singleton files (engine state, futures paper, season,
  alerts, prefs). Journal becomes per-user jsonl (or one jsonl with
  mandatory `user_id` on every row — per-user files are simpler to
  reason about and to export/delete per user).
- **`settings` becomes a per-user context**: a factory/`ContextVar`
  supplying the requesting user's risk/mode/type settings; hard
  ceilings stay global constants. Every consumer of the singleton
  must be audited — this is the riskiest refactor and needs its own
  slice + cross-user leakage tests.
- **Shared market-data plane stays global**: collectors/scanners/
  probes run once; per-user execution reads them. The daemon tick
  iterates users for per-user decisions (entries, approvals,
  exits) while ingestion happens once.
- **Learning/research plane** (§9) stays global and unattributed —
  it learns from market data, never from a user's private state,
  unless a future design says otherwise.

Rejected for now: per-user processes/containers (operational cost
with no alpha-stage benefit) and a rewrite to a web framework
(the current handler + auth gate is sufficient once identity exists).

## Ghana VASP checkpoint (before any public build)

Design questions for Ghanaian counsel — **this doc makes no legal
conclusions**:

1. Does operating signal/paper/live-execution software for the
   public constitute a Virtual Asset Service Provider activity
   under Ghana's regime (Bank of Ghana / MoF oversight), and does
   the answer change for (a) paper-only, (b) non-custodial BYOK
   where keys never touch our servers, (c) hosted keys?
2. What registration/licensing, AML/KYC, and reporting duties
   would attach at alpha scale (5–20 invited users) vs public?
3. Marketing/solicitation limits while unlicensed; sandbox or
   regulatory-engagement options.
4. Data-protection duties (Ghana Data Protection Act): account
   data, deletion/export per user, breach notification.

No public signup, payments, or hosted-key feature ships before
this checkpoint is answered in writing.

## Spend plan (trigger-time costing)

- **Shared costs** (paid once): Render service, Vercel, domain,
  Neon free/cheap tier, feed APIs (free tiers probed in Phase E).
- **Per-user costs**: LLM tokens for brain reviews (cap per user
  per day server-side), Telegram/email delivery, storage growth
  of per-user journals (retention/rotation policy needed).
- **Controls**: per-user daily LLM/action quotas mirroring the
  Autonomous caps philosophy (%-of-allowance, adjustable, hard
  ceilings), kill-switchable spending, monthly budget alert.
- Revisit numbers at trigger time with real alpha usage; do not
  bake pricing decisions into the build.

## Build order if triggered (each its own PR, evidence-gated)

1. **F2a** Accounts registry + per-user API tokens; dashboard
   login screen; F1 shared token becomes the owner bootstrap.
   Cross-user denial tests first.
2. **F2b** Per-user settings context (`settings` audit + factory).
3. **F2c** Per-user paper state + journal isolation; daemon
   per-user tick iteration; export/delete-per-user endpoints.
4. **F2d** Admin panel (accounts, hypotheses, approvals audit).
5. **F2e** BYOK key slots (§12-S5) — only with counsel sign-off
   from the VASP checkpoint.

## Open owner decisions (needed before F2a)

1. Auth method: magic-link email vs Google OAuth vs passkeys
   (recommendation: passkeys/magic-link, no passwords).
2. Custody stance: confirm non-custodial BYOK-only, forever
   paper-first for new accounts.
3. Alpha cohort mechanics: invite-only codes (recommended) vs
   open signup behind the VASP checkpoint.
4. Counsel engagement for the Ghana checkpoint + budget.
5. Pricing/quota posture (free alpha vs paid) and spend caps.

## Non-goals until triggered

No accounts code, no signup, no payments, no hosted keys, no
per-user anything in the engine. F1's shared token + loopback
dev exemption is the entire auth story until the trigger fires.
