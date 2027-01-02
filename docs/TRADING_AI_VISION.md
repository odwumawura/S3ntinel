# Trading AI Vision — Owner Additions (Dec 2026) & Build Proposal

**Status:** PROPOSAL for owner approval. Source: owner's message, 2026-12-30
(morning thoughts). Nothing here overrides `docs/USER_INTENT.md`; where this
proposal touches §2 decisions, it flags the decision point explicitly
(quality gate 1: intent check). Build starts only on owner go-ahead, one
PR per slice, each with tests + evidence (quality gates 2, 3, 8).

---

## 1. Two-way Copilot

**Today:** Copilot is one-way — the bot proposes, the human approves or
dismisses. Human-initiated trading exists only in Expert (manual paper
entry). The chat is read-only Q&A.

**Proposal — instructions with the same safety checks:**
- In Copilot, the human can also *instruct*: pick token + side + size, or
  plain actions ("close BTC position", "watch this token", "alert me at
  $X"). The bot runs the identical gauntlet as for its own suggestions —
  contradiction check, brain verdict with reasons, deterministic risk law —
  and shows the verdict *before* anything happens. Confirm = executed on
  paper, then managed by the daemon like any position (stops, trailing,
  kill switch, panic all apply).
- Meme instructions still require the human approval step (USER_INTENT
  §2.11 law) — an instruction *is* the approval for majors; for memes the
  safety gate card still shows and must be confirmed.
- Chat stays read-only until instructions can be parsed into structured
  actions with a mandatory confirm tap. No silent execution from chat, ever.

## 2. Is the bot already trading real values for weeks?

Precise answer, per lane:

- **Majors:** the paper engine runs 24/7 against real prices. In Co-Pilot
  (default) entries wait for your tap. In **Autonomous** mode the engine
  already auto-enters within the risk rules (`auto_exec_allowed` gate) —
  unattended, real market data, fake money. What does *not* exist yet is a
  formal majors evidence gate (the meme gate and listing judge have one;
  majors expectancy is tracked in the journal summary without a verdict
  date). The Training Season (§5) formalizes it.
- **Memes:** paper trades happen on real tokens, each human-approved.
  Gate clock (7-day shakedown, then 14–30 days + ≥50 closed + expectancy
  > 0) starts at the first approved trade.
- **Listings:** watcher enabled by owner 2026-12-30; 30 closed paper
  trades produce the verdict.

So: real-data paper trading is happening now; the missing piece is one
unified season with verdict dates per strategy. §5 supplies it.

## 3. Signals for memes / new coins

Exists today: the sniper worker scans discoveries with cooldown-gated
Telegram alerts and brain re-alert approvals (with quantitative reasons);
the dashboard adds hunt/scan, tracked tokens, and journal-derived
notifications. Upgrade (in build order): surface the *reasons* behind
re-alerts in the dashboard signal feed — why a token fired, not just that
it fired.

## 4. The Reflection Engine ("Trading AI", not just a trading bot)

Today's learner reads closed trades and proposes 3 fixed pattern lessons
for human adoption. The proposal extends it into a three-layer system.
The standing law does not move: **the bot may notice, test and propose —
only the owner adopts** (USER_INTENT §2.10). Discovery is autonomous;
promotion is not.

**Layer 1 — Postmortems with reasons (deterministic, no LLM).**
Every closed trade gets a structured postmortem stored beside it: signals
that fired, contradictions present/absent, brain verdict + reason, entry
vs plan, exit cause, outcome in R. The LLM may *narrate* weekly summaries
from these facts, but every number comes from the journal. This is the
"give reasons why it should adapt" layer: adaptation proposals cite
postmortem evidence (sample size, expectancy delta, drawdown impact),
never vibes.

**Layer 2 — Hypothesis ledger + shadow sleeves.**
The system notices candidate edges in the data it already reads (funding
extremes, whale accumulation patterns, listing-premium decay curves,
liquidation-cascade signatures, new mechanics appearing in news/feeds).
Each candidate becomes a ledger entry: statement, evidence so far,
status. Promising hypotheses get a **shadow sleeve** — a virtual
sub-portfolio trading that idea alone, on real data, with realistic
costs. Sleeves auto-die on negative expectancy after enough trades;
survivors graduate to "proposed to owner" with their full track record.
Killed hypotheses stay in the ledger permanently (all variants counted —
quality gate 4). This is how the bot "catches a new way to make money":
propose → shadow-prove → owner decides. An admin panel (later, with the
multi-user milestone) is the ledger + approvals queue made visible.

**Layer 3 — Governed adaptation.**
Weekly reflection cycle (and on-demand) emits adaptation proposals:
new/changed rules with cited evidence. Owner adopts or rejects in the
Learning lab (already built). Adopted lessons affect the prompt the
brain receives — never the code, never risk settings.

Anti-self-deception laws for all layers: out-of-sample evaluation before
promotion, fees+slippage on every sleeve, lookahead checks (completed
candles only), expectancy-first reporting with trade counts.

## 5. Training Season — refined timeline

Your draft: 30–60d training on $1,000 virtual → signals → pilot money →
alpha group. Refined to reconcile with the already-approved gates
(USER_INTENT §2.24: 14–30 days **and** 50–100 trades, positive expectancy
after costs, before any micro-live; M9 auth before any real money or
other humans). Changes from your draft are flagged.

- **Days 0–7 — Shakedown.** Mechanics only (already the meme-gate law):
  kills, stops, panic, journal integrity proven. No verdicts, no shame
  in weird numbers — plumbing bugs found here are cheap.
- **Days 7–30 — Evidence Season.** A season ledger with a $1,000 virtual
  wallet (separate from the trading wallet; risk *percentages* unchanged
  so behaviour scales). Majors run **Autonomous**; listings run
  automatically (already built that way); meme candidates are prepared
  continuously. Alerting: daily digest + risk events only (matches the
  Charter's notification discipline). Weekly reflection reports (§4).
  **DECIDED (owner, 2026-12-31):** during the Season, meme paper
  entries **auto-fire** for evidence — tagged `season-evidence` and
  *not* counted toward the meme gate (which requires human-approved
  trades). Season auto entries run inside the season sleeve's risk
  rules (B2 slice defines them; defaulting to the Autonomous
  hard-limit discipline until then). This does not affect §9's
  Explorer decision (shadow-trade without approvals; gate evidence
  remains approval-only there too).
- **Day 30 — Verdict 1.** Per strategy: expectancy after costs, trade
  count, worst drawdown. Winners graduate to Signal Mode; losers are
  killed in writing. Majors gate formalized here (same pattern as
  meme/listing gates).
- **Days 30–45 — Signal Mode.** Two-way Copilot (§1) becomes the primary
  surface: bot proposes with reasons, human instructs and approves.
  Meme gate clock runs (≥14 more days + ≥50 human-approved closes).
  Listing judge completes its 30.
- **Days 45–60 — Pilot readiness.** Thresholds from §2.24 verified;
  **M9 auth hardening lands** (login, per-user keys) — hard prerequisite
  for real money and for any other human touching the system.
- **Days 60–90 — Micro-live pilot** *(only if every gate passes +
  separate written approval)*: tiny fixed real stake, majors only first,
  daily loss cap, predefined kill criteria, 30 days.
- **Day 90+ — Alpha group** *(only if pilot is satisfactory)*: 5–20
  invited users, non-custodial, admin panel over the hypothesis ledger
  and approvals (M10 trigger-based, per milestone plan).

Your draft had pilot money at day 60 and alpha at day 90 — same shape;
the refinement inserts the auth/evidence prerequisites your own intent
doc already requires, so the dates stay honest.

## 6. What the bot actually reads — and why to trust any of it

Verified by live probe, 2026-12-29 (13/13 feeds OK; twice-daily scheduled
probe + on-demand in Settings):

| Lane | Reads | From |
|---|---|---|
| Majors prices | BTC/ETH/SOL spot candles | Bitget + OKX, cross-confirmed (deviation check; disagree ⇒ unknown) |
| Market-wide | BTC price, total market cap, BTC dominance | CoinGecko |
| On-chain | BTC hashrate, active addresses, tx volume, miner revenue, mempool, fees, difficulty | public blockchain stats |
| Sentiment/derivatives | Fear & Greed index, BTC funding rate | alternative.me, OKX |
| Macro | DXY, US 10Y yield, S&P 500, gold | Yahoo Finance |
| News | Headline topic counts (regulation, hacks, flows…) | 5 RSS feeds |
| Memes | Pair data, liquidity, trending; risk score, mint/freeze authorities | DexScreener, RugCheck |
| Listings | Announcement lists (new/delist kinds) | official Binance/Bitget/OKX endpoints only |
| Whales (meme side) | Holder/cluster signals in sniper scoring | on-chain token data via meme lane |

**How a recommendation is formed:** collectors → evidence bundle →
contradiction engine (flags divergences) → signal engine → LLM brain
(APPROVE/VETO with reasons, shown to you) → deterministic risk law →
execution. The LLM never fetches data itself, holds no keys, and cannot
place orders or change risk settings (quality gate 6).

**Trust model:** no single source is trusted. Prices are cross-checked
between two venues; stale or disagreeing data becomes "unknown" and the
signal is withheld; every feed's health is probed and published; meme
tokens fail closed on unverifiable safety. In a shady space, trust comes
from redundancy + refusal, not from believing anyone.

**Honest gaps (proposed upgrades in §8):** news is the thinnest feed
(headline *counts* from 5 RSS feeds — no article comprehension, no
per-source scoring); majors on-chain is network aggregates, not
wallet-level whale watching (free APIs; meme-side whale signals exist);
derivatives depth is funding-only (no open interest / liquidations feed
wired). Each upgrade must pass the same verification probe before it may
influence a signal.

## 7. The "shady" doctrine — straight answer

Asked directly whether being "shady too" is a problem, without
swallowing-and-lying: **partly yes, and here is the line.**

**Built already, and will be strengthened (advantage without crime):**
- Refusing to be exit liquidity: cabal/whale-cluster and wash-volume
  detection so manufactured pumps don't bait the bot (Charter's Pro
  Desk already envisions holder-cluster reads).
- Trading *around* known mechanics instead of pretending they don't
  exist: reacting to official listing announcements in seconds (built),
  funding-rate timestamps, liquidation-cascade signatures, thin-liquidity
  traps — all public information, traded faster and more skeptically.
- Adversarial data hygiene: assuming feeds can be spoofed, hence
  cross-checks, outlier rejection, fail-closed unknowns. Manipulators'
  tells are inputs; their tactics are not.

**Will not be built:** market manipulation, wash trading, spoofing,
pump schemes, trading on non-public tips, evading exchange controls.
Three plain reasons: (1) illegal in Ghana's VASP regime and everywhere
the product would operate — the docs already flag this caution;
(2) strategically self-defeating — in manipulated markets the bigger
manipulator eats the smaller one, and a $100–1,000 bot is never the
bigger one; (3) it breaks the product's own charter (non-custodial,
evidence-gated, shareable with ~1,000 users) that makes it worth
building at all.

The edge this design bets on is not cheating — it's **seeing the cheat
coming** (contradictions, clusters, fake volume) and being positioned
before the crowd on *public* signals. That is playing the game as it
actually is, which is the part of "shady" worth having. If the illicit
part is non-negotiable, then yes — another agent is the right choice,
and this doc says so plainly rather than pretending otherwise.

## 8. Proposed build order (one PR per slice)

1. **Transparency slice:** "Why this suggestion?" evidence panel on
   Copilot cards (contradictions, brain verdict + reason, risk calc);
   feed inventory + freshness in Settings → Technical. Small, immediate
   trust payoff; answers "what affects recommendations" inside the UI.
2. **Reflection Report v1:** deterministic per-trade postmortems +
   weekly digest endpoint, displayed in Journal. Foundation for
   learn-with-reasons.
3. **Two-way Copilot:** human instruct path (§1) with bot checks shown.
4. **Training Season mode:** engine-owned season state (start date,
   $1,000 virtual sleeves, autonomous entries, digest-only alerting,
   majors gate + Day-30 verdict). Flipped via the same request pattern
   as execution mode — engine owns the truth, UI displays.
5. **Hypothesis ledger + shadow sleeves** (Reflection Engine layer 2),
   incl. feed watchers for new mechanics.
6. **Feed upgrades:** richer scored news, derivatives depth
   (open interest / liquidations from free sources), majors-side whale
   signals where a reliable free source verifies. Each gated by the
   probe + fail-closed tests before influencing signals.

Open owner decisions: (a) Season meme entries — **DECIDED
2026-12-31: auto (tagged season evidence)**; (b) confirm build order 1→6 or
reprioritize; (c) Season start trigger (manual flip vs auto-start when
shakedown criteria met).


## 9. Addendum — decoupled dual learning engines (owner, later 2026-12-30)

Owner refinement of §4/§8: the learning/strategy system must not be coupled
to the user-facing modes or approval blockers. Modes govern how the bot
works *for users*; learning governs how it *gets better*. Coupling them
means evidence accumulates at approval speed (months); the owner wants
market speed from day one.

### Two planes

- **Trading Plane (user-facing, unchanged):** operating modes, human
  approvals, evidence gates, risk law. Governs anything claimed as gate
  evidence — and, someday, real orders.
- **Research Plane (always-on):** experiments continuously in shadow
  sleeves with virtual money, riding the existing daemon tick regardless
  of operating mode. Output is recommendations and evidence packs to the
  owner (Learning lab today; admin panel at M10), never unilateral
  changes (§2.10 stands).

### Two temperaments

- **Engine A — Governed (careful):** today's laws end-to-end — full risk
  law, costs, stops — but approval-independent shadow entries. Produces
  evidence-grade results.
- **Engine B — Explorer (careless but bounded):** looser signal criteria,
  more hypotheses, earlier and wider probes, its own virtual budget
  (proposed $1,000 season ledger) with hard drawdown stops. Its job is
  discovery: strategies the careful engine would never try.
- **Graduation path: B discovers → A re-tests under full laws → owner
  promotes.** B never feeds the product directly.

### What "not affected by blockers" means precisely

- Independent of: operating mode, human approvals, evidence-gate counters.
- **Not** independent of hard safety floors: no verified-toxic tokens
  (honeypot/rug-confirmed) even in shadow; unknown/stale price ⇒ no entry;
  sleeve budget caps with auto-kill; realistic cost accounting in *both*
  engines. B is looser in *signals*, never in bookkeeping — otherwise its
  discoveries are fiction.
- Shadow results never count toward meme/listing/majors gates. Gate
  evidence stays human-approved (majors in Copilot, memes always) and
  automatic (listings), per existing laws.

### Risks named

- **Noise mining:** B tries many hypotheses, so false positives multiply.
  Mitigations: every variant counted (killed hypotheses stay in the
  ledger), minimum trade counts before "proven", out-of-sample retest
  in A before anything reaches the owner.
- **Paper-fill optimism:** shadow fills assume cleaner prices than real
  illiquid markets give. Costs are modelled; A-validation and the
  micro-live pilot exist precisely to catch the gap.
- **Free-tier compute:** sleeves ride existing ticks (no new spend,
  §2.25); B is capped to tick cadence.

### Owner decisions

1. **CONFIRMED (owner, 2026-12-30):** Explorer may shadow-trade memes
   without approvals; gate evidence remains approval-only and hard
   safety floors stay.
2. **CONFIRMED (owner, 2026-12-30):** Explorer budget $1,000 virtual
   with hard kill rules (exact drawdown thresholds set in its slice PR).
3. **Sequencing:** the dual-engine design folds into build slice 5
   (hypothesis ledger gains two temperaments + always-on runner) by
   default. Owner asked to keep refining plans before building —
   revisit sequencing in the next refinement round (§10).


## 10. Refinement log

- **2026-12-30 (morning):** owner raw inputs (Appendix A, Raw 1) →
  §§1–8 drafted. Owner questions answered from live repo evidence
  (feeds probe 13/13, daemon autonomous path, meme alerting).
- **2026-12-30 (later):** owner dual-engine refinement (Appendix A,
  Raw 2) → §9 added; understanding reflected back and confirmed.
- **2026-12-30:** owner confirms §9 decisions 1–2 and instructs:
  keep refining plans, document raw inputs, more refinement coming
  (Appendix A, Raw 3). Building waits for the plan to freeze.
- **2026-12-30 (later):** owner clarifies the core idea as an *agentic*
  team — specialised AI roles (researcher, reviewer, …), model-per-task
  question, BYOK in later phases (Raw 4) → §12 added.
- **2026-12-30 (later):** owner establishes the permanent idea-capture
  rule (Raw 5) → USER_INTENT §6 gate 10 + root `AGENTS.md`. This entry
  is the rule's first application; routine instructions are excluded
  by design.
- **2026-12-30 (later):** mobile polish round from owner phone
  screenshots → PR #33 (feed-check path fix on Render, header/chat/nav
  overflow, badge caps, full-app responsiveness incl. chart touch
  scrolling). Owner asks: hamburger needed? (assessed unnecessary —
  bottom tab bar + header star cover destinations; optional mobile
  quick-actions button open); PWA installability (basics completed
  same day: PNG icon set + app-shell service worker, /api never
  cached); light/dark/other theme toggle (idea logged here; scope
  and sequencing vs the rebrand open — surfaces are currently
  dark-only with hardcoded slate classes, so themes need a token
  migration first); rebrand commissioned via a separate agent →
  factual brief at `docs/REBRAND_BRIEF.md` (facts only, no direction).
- **2026-12-30 (later):** owner decisions — theme work deferred until
  after the rebrand lands (token migration + light/dark built against
  the final palette); mobile navigation gets no hamburger: Watchlist,
  Quick actions, and Settings move into a bottom-bar "More" sheet
  (the header mode chip remains the one-tap path to Settings).
- **2026-12-30 (later):** owner reveals a parallel sister project,
  `Mem3rade/` (built with another agent): a standalone multi-chain
  meme bot, ~7.2k LOC, paper-first with a guarded live scaffold,
  24/7 Turso+Vercel paper run, deeper safety stack (GoPlus, Jupiter
  sell-sim, Token-2022 gate), bonding-curve/migration strategies,
  Helius dev-sell emergency exits; its `docs/S3NTINEL_LESSONS.md`
  studies this repo and back-ports lessons (copilot Telegram cards,
  CI gate, secret scans, cycle telemetry). Verified 2026-12-30:
  12/13 offline test suites pass (dashboard_modes needs a local
  .env). Relationship to S3ntinel's meme lane open — back-port
  candidates map to §9 Explorer sleeves and the feed-upgrade slice.
- **2026-12-30 (later):** owner intent for Mem3rade: proving ground
  for S3ntinel's meme engine, to be merged/absorbed ("same app, same
  engine"); the outside-agent perspective is explicitly valued.
  Agent recommendation → §13: phased absorption (safety probes →
  slippage model → Explorer strategy sleeves → emergency exits →
  retire/keep gate), Mem3rade running paper in parallel as shadow
  donor; big-bang merge and permanent siblings both rejected with
  reasons. Status PROPOSED pending owner confirmation.
- **2026-12-30 (later):** owner confirms the absorption direction
  and adds the boundary: pick the best mechanisms from Mem3rade
  into S3ntinel; Mem3rade's own code/folder untouched by this side
  (it keeps running independently as shadow donor until the §13
  retire/keep gate). §13 status updated to CONFIRMED.
- **2026-12-30 (later):** owner answers USER_INTENT §4 (asks for
  agent recommendations where noted): both Autonomous caps adopted,
  %-of-equity based (recommended defaults 25% per-trade / 50% daily,
  adjustable); futures platform-agnostic (OKX → Bitget → Binance);
  paper leverage 1× default / 3× ceiling (recommended); meme
  approval screen adds holders + dev holdings + Jupiter sell-sim
  (recommended, = §13 phase 1); live pilot decided at gate time;
  feeds = known gaps first (news comprehension, OI/liquidations,
  majors whales), probe-gated. Full text in USER_INTENT §4.
- **2026-12-30 (later):** owner freezes the plan ("phase everything
  now and start building") → §14 phased roadmap: A transparency/
  reflection → B two-way Copilot + season → C dual engines +
  Mem3rade absorption → D futures M7 → E feed gap-fillers → F
  hardening/sharing M9/M10; themes after rebrand on a parallel
  track. Slice A1 ("Why this suggestion?" panel) builds now.
- **2026-12-30 (later):** owner requests agentic-mode planning now
  (ahead of its Phase C slot) → §12 implementation plan (S0
  inventory + role contracts → S1 shadow Reviewer → S2 split behind
  flag → S3 evidence-gated veto enforcement → S4 Reflector
  narration over A2 facts → S5 measured routing/BYOK slots);
  mapping refreshed for shipped A2 postmortems; five owner
  decisions recorded OPEN. Planning only — no build started,
  §14 order unchanged.
- **2026-12-31:** owner says "go" for Phase B. **B1 Two-way Copilot
  instruct path shipped** (§1, §8.3, §14): `POST /api/copilot/instruct`
  on the Copilot page — two-step assess → execute for paper spot LONG
  on majors (BTC/ETH/SOL). Assess runs the daemon's identical chain
  (evidence → contradictions → Brain review → risk law) and places
  nothing; execute re-runs every check fresh server-side and opens
  `UserInstructedEntry` only on a real-provider APPROVE with the risk
  law satisfied. Fail-closed throughout: mock brain (no provider),
  VETO, unavailable evidence, kill switch, and non-majors symbols all
  block with reasons shown; the Expert manual-entry gate is untouched
  (instruct lives on its own endpoint reusing the same server-side
  gates). Memes stay on the human-approved sniper lane; SHORT/futures
  are later slices. 8 new tests; suite 308 OK.
- **2026-12-31:** owner answers all five §12 open decisions (roster
  approved as-is; shadow-eval-first routing; BYOK slots-now/open-M10;
  veto only after S1 evidence; meme Reviewer advisory-only) —
  recorded DECIDED in §12. Owner adds: memes seek human approval
  faster in Autonomous mode → sniper worker discovery throttle now
  tightens dynamically in Autonomous (60s cooldown · 20/hr · 60s
  pending retry vs 300s/6/300s base), re-read per cycle so mode
  flips apply live; env can still tighten further; human approval
  remains the meme gate. Unit-tested via the pure throttle helpers.
- **2026-12-31 (evening):** owner revises the meme law — memes may
  trade autonomously in Autonomous mode **with hard limits**
  (slippage risk cited). Implemented as a bounded paper-only lane:
  `meme_auto_entry_decision` (operating_mode.py) gates every limit
  independently — $10/trade, ≤3 entries/day, $30 day exposure, $20
  realized-loss cap (journal-derived), risk ≤25, liquidity ≥$10k,
  single open moonbag slot, paper execution only, kill-switch/type
  gates intact. Worker enters via the existing executor (fresh
  Anti-Rug pre-flight re-run; 2.5% slippage + 1% fee haircut),
  journals `MEME_AUTO_ENTRY` (`AUTO_LIMITED`), marks the record
  delivered, and sends an informational card. Any breach/unknown
  falls back to the human card + approval-token flow; the HTTP
  endpoint law is unchanged. USER_INTENT §2.11 annotated. Jupiter
  sell-sim/impact gating stays Phase C1.
- **2026-12-31 (evening, later):** owner resolves the Training
  Season meme sub-decision: **in Training/Season mode memes are
  auto** — season meme entries auto-fire as tagged
  `season-evidence` (not counted toward the human-approved meme
  gate), inside the season sleeve's risk rules (B2 defines them;
  Autonomous hard-limit discipline by default). Recorded in §3,
  §8(a), and §14-B2. Season mode itself remains slice B2, next up.
- **2026-12-31 (evening, later):** owner says go for B2. **Training
  Season shipped** (§3/§11/§14-B2): engine-owned `season_state.json`
  (start/end/day counters, lifecycle via `/api/season/*`, 409 guards,
  Settings card); $1,000 virtual sleeve accounted purely from
  season-stamped journal rows; journal stamps `season`/`season_day`
  on every row while active and the trading summaries, meme gate,
  and Reflection all exclude season rows (evidence never counts as
  gate/wallet performance); season memes auto-fire in any operating
  mode under the Autonomous hard limits tagged `SEASON_AUTO`,
  digest-only (no per-trade cards — digest computed on read);
  Day-30 verdicts per strategy (expectancy/count/label:
  graduate/kill/flat/insufficient) frozen into state + journal at
  season end. 16 new tests; suite 335 OK.
- **2026-12-31 (night):** owner says go for Phase C. **C1 safety
  probes shipped** (§13.1): Jupiter sell-sim round-trip probe
  (buy quoted, sell must quote and return >50% — fail/unknown hard-
  blocks via score/is_honeypot; sell impact ≥5% flagged), Token-2022
  dangerous-extension gate from RugCheck risks (+70 hard block),
  holder/creator evidence (top-10 concentration, creator share;
  unverified distribution scored) — all as labelled fields on the
  scan report, approval screens (dashboard Memes page + Telegram
  cards), unknown ⇒ blocked per law. Mechanisms absorbed from
  Mem3rade (donor untouched). 20 new tests; suite 362 OK.
  Slippage-realism quotes stay C2 at the next epoch boundary.
- **2026-12-31 (night):** owner says go for the next slice. **C2
  slippage realism shipped** (§13.2): the flat 2.5% + 1% meme
  haircut is replaced by Mem3rade's liquidity-aware model — exact-
  size Jupiter route impact when quotable (Solana; fee inside the
  route, so none charged again), else the CPMM estimate
  (0.3% overhead + 1.5× size/(liquidity/2) impact, clamp 0.1–50%),
  else the legacy flat fallback when liquidity is unknown.
  Per-position entry costs are stored and charged on exits
  (positions stored before C2 keep the flat defaults). **Epoch
  boundary (flagged in §13.2, applied here):** meme-gate evidence
  before this slice was recorded under flat costs; evidence after
  carries `slippage_model=c2-liquidity-aware` on entry/exit journal
  rows — pre/post rows are not like-for-like and gate analyses must
  slice on the stamp. Listing and majors paper lanes unchanged.
  23 new tests (estimator math/clamps, quote resolution, stored-
  cost exits, legacy compat); suite 389 OK.
- **2026-12-31 (night):** **C2 post-task hardening** (owner:
  "harden it") — adversarial review of the C2 diff before moving
  on. Fixes: SOL price now only reads pairs whose base token is
  SOL itself (DexScreener `priceUsd` prices the base token; the
  donor's any-pair read could return a memecoin price as SOL/USD);
  all `MEME_PAPER_*` knobs sanitized at construction (malformed
  env, NaN, negative, fee ≥100% degrade to defaults instead of
  crashing or poisoning fill math); `execute_snipe` tolerates
  garbage prep costs; stored exit costs clamp to [0, 100] so a
  poisoned value zeroes proceeds instead of inverting the
  haircut; zero/non-finite token estimates now block at prepare;
  NaN liquidity filtered from the API prep payload. +7 tests;
  suite 396 OK.
- **2026-12-31 (night):** owner says go for the next slice. **C3
  hypothesis ledger + dual engines shipped** (§13.3/§9/§14):
  `execution/research.py` — seeded ledger (bonding-curve,
  migration, momentum, copy-trade) with owner adopt/reject/pause/
  kill transitions, journal changelog, no-self-apply (adoption
  never touches governed lanes; test-pinned); Explorer Engine B
  shadow sleeves ($1,000 virtual, $10/trade, TP +100%/SL −30%/4h,
  CPMM costs both ways) with slice-set kill rules (−25% peak
  drawdown, −$250, ≥20 trades expectancy ≤ 0) and graduate
  candidates at ≥50 trades expectancy > 0. Mem3rade's
  bonding-curve/migration detectors ported pure in
  `modes/sniper/detectors.py` (unknown inputs ineligible) fed by
  new scanner micro-data (5m buys/sells/volume, 1h change, pair
  age). Momentum assessed-not-ported (existing discovery already
  covers it — would double-count); copy-trade blocked (no wallet
  feed, Phase E probe-gated) — both recorded as ledger hypotheses
  with `start_shadow` refused. Worker research pass (60s throttle,
  log-only) rides the discovery cycle; shadow rows stamped
  `shadow_sleeve` and excluded from wallet/gate/Reflection exactly
  like season rows. Research dashboard page + status/create/
  transition endpoints live. 42 new tests; suite 438 OK.
- **2026-12-31 (night):** **C3 post-task hardening** (owner:
  "harden first") — adversarial review of the C3 diff before
  advancing. Fixes: worker research pass restructured to
  state-first apply-then-journal via locked reload-and-recheck
  apply points (a mid-pass crash or journal failure can no longer
  duplicate an exit or clobber an owner transition made mid-pass);
  sleeve kill/graduate accounting now merges journal rows with a
  checkpointed prior so the rules stay correct after the journal's
  rolling read window scrolls old exits away; research state
  load normalizes corrupt shapes/statuses/numbers instead of
  wedging (unknown status recovers to proposed); module RLock
  serializes API vs worker state writes; scanner gains true
  `marketCap` (adapter prefers it over the fdv proxy); unpersisted
  seed timestamps are honest `None`. +10 tests; suite 448 OK.
- **2026-12-31 (night):** **C4 emergency exits, advisory-first**
  (Phase C; §13.4). Mechanism absorbed from Mem3rade's Helius
  client (fresh S3ntinel implementation in
  `modes/sniper/devwatch.py`; donor untouched): at entry the
  executor assigns a **watch wallet** from data the scan already
  carries — token creator while it still holds supply > flagged
  insider > largest holder (Solana only; probes now surface
  `top_holder_address`/`insider_address`) — and stamps
  `watch_wallet`/`watch_reason` on the journal entry row. The
  worker polls the Helius Enhanced API for that wallet (60s
  throttle per token, signature-deduped, key-gated: no
  `HELIUS_API_KEY` ⇒ inert, nothing fabricated; fetch errors are
  "unknown", never a signal). A detected sell (outgoing
  SWAP/TRANSFER of the held mint after entry; failed txs excluded,
  incoming transfers never trigger) fires a **Telegram +
  `DEV_SELL_ADVISORY` journal advisory only — no auto-exit**:
  Moonbag Law still governs exits while the shadow observation
  period accumulates evidence for the later enforcement decision
  (§13.4), tallied by `devwatch.advisory_stats`. +26 tests;
  suite 474 OK.
- **2026-12-31 (night):** **C4 post-task hardening** (owner:
  "harden"). Adversarial review of the C4 diff. Fixes: fetch
  URL-quotes the wallet path segment and sanitizes/clamps the
  limit (garbage limit previously raised before the try);
  detection rejects bool amounts and coerces wallet/mint;
  `advisory_stats` tolerates non-dict `data` rows; worker poll
  now runs in its own fail-soft try so an advisory-path failure
  can never abort Moonbag persistence; corrupt `dev_sell_seen`
  shapes reset instead of char-list dedupe loops; whitespace
  wallets inert; a missing `watch_since_ts` opens the window at
  first poll instead of matching pre-entry history; fetch limit
  raised to 50 (donor 25 scrolls off fast on active wallets);
  `probes._float_or` rejects bools (a `pct:true` holder could
  otherwise become watch/creator evidence); executor creator
  tier rejects bool pct; holder owners stripped. Verified
  `DEV_SELL_ADVISORY` rows inert on wallet summary, merged
  summary/equity curve, meme gate, and Reflection (all
  event-exact). +13 tests; suite 487 OK.
- **2026-12-31 (night):** **C5 gate deferred** (owner): Mem3rade
  is still being improved under its own agent; revisit later.
  Isolation re-verified in code — S3ntinel references Mem3rade
  only in donor-credit comments, reads none of its runtime
  state, and shares no ledger/DB either direction; its paper
  trading cannot affect S3ntinel evidence.
- **2026-12-31 (night):** **D1 futures paper foundation**
  (Phase D; §14-D1). Venue abstraction (`execution/venues.py`):
  OKX primary (funding shape production-proven via collectors;
  ticker/OI standard v5), Bitget per-field failover (v2 mix
  shapes labelled unverified-live — sandbox exchange egress is
  blocked, so live shape confirmation rides the Render feed
  probe; every miss degrades to None with a `sources` label,
  never a fabricated number). Paper simulator
  (`execution/futures.py`): 1x default / 3x ceiling leverage
  (§4), $1k margin cap, taker-fee + 8h-step funding accrual
  (rate-at-mark simplification + flat fee/maintenance
  assumptions, all labelled in code), liquidation-distance
  guardrail with auto-liquidation on mark (a manual close
  through the liquidation price settles at liquidation).
  State-first applies + journal-after-success; rows stamped
  `futures_paper` and excluded from wallet/gate/Reflection
  exactly like season/shadow. API: status/open/close/mark
  (mark is the driver endpoint; unattended daemon-tick wiring
  lands with D2 panels — deliberately zero-risk to the
  health-gated majors tick). **Basis/cash-and-carry
  evaluated:** snapshot already computes perp−spot `basis_bps`
  at zero marginal cost; a cash-and-carry paper candidate is
  deferred until the futures evidence loop runs (needs
  spot-leg fee/margin modelling beyond this simulator).
  +36 tests; suite 523 OK. Live futures remain locked.
- **2026-12-31 (night):** **D1 post-task hardening** (owner:
  "harden"). Adversarial review of the D1 diff. Fixes: venue
  snapshot acceptance rejects zero/negative marks as implausible
  (a 0.0 price previously counted as "filled"/available) and
  funding rates beyond a 5%-per-interval sanity bound (catches
  %-vs-fraction unit confusion before it poisons accrual);
  fetch timeout tightened 6s→4s (8 sequential calls worst-case
  on the status read); corrupt `next_id` now floors above the
  largest existing position suffix instead of `len+1` (sparse
  ids made eventual id collisions — and misdirected closes —
  inevitable); a corrupt status on a row carrying close
  artifacts stays CLOSED (no resurrection → double-close →
  double-counted evidence); empty instrument refused at open
  (previously saved then dropped on next load); PnL/funding
  math finite-guarded (absurd marks could overflow to `inf`
  and serialize invalid JSON into the journal); position view
  flags `liquidation_crossed` for crossed-but-unmarked rows;
  close payloads carry `venue`; status evidence reads the
  100k-line decision-grade journal window. +8 tests (one
  pre-existing assertion updated to the corrected next_id
  floor); suite 531 OK.
- **2026-12-31 (night):** **Mobile overflow + listing-venues
  truthfulness fixes** (owner screenshots): the Copilot chat
  grid had no base column template, so its implicit auto track
  sized to content and overflowed narrow viewports (clipped
  cards/header squeeze) — now explicit `grid-cols-1` base;
  quick-action chips wrap instead of a clipped nowrap scroll
  strip; Panic/Stop-all get their own full-width header row on
  mobile; journal message column flexes (`flex-1 min-w-0`) and
  listing-detection rows now show venue + title (repeated
  identical-looking rows were distinct detections rendered
  indistinguishable). Venues: `parse_venues` already defaulted
  blank/unset to all known venues; it now also honours the
  intent tokens all/default/*, while a non-blank list matching
  no known venue still fails closed to [] — but the Listings
  page now says exactly that (and, when the watcher switch is
  off, that the configured venues will auto-watch once
  LISTING_WATCH_ENABLED=true) instead of a misleading "No
  venues configured". Owner action remains: set
  LISTING_WATCH_ENABLED=true in Render and leave LISTING_VENUES
  unset/blank (or `all`). Verification note: headless-browser
  check attempted at owner's request (Puppeteer installed);
  the Chromium download is blocked by sandbox egress
  (ECONNRESET to googlechromelabs.github.io — only
  github/npm/pypi reachable), so no screenshots could be taken
  from here; fixes verified by code audit + lint/build + tests
  (suite 532 OK).

This doc is the living Trading-AI plan until the owner declares it
frozen and green-lights build slices (§8 order, §9 sequencing).


## 12. Agentic team architecture (owner, 2026-12-30 later)

The core idea, in the owner's words (Appendix A, Raw 4): an *agentic*
trading bot — a team of specialised AIs (researcher, reviewer, …),
each doing the task it is genuinely good at; possibly one key fanned
out across roles; bring-your-own-keys in later phases. Externally one
bot; internally a small team with hand-offs, checks, and a boss (the
owner, via adoption gates).

### Where we are today (honest mapping)

- **Scouts** exist: the collectors (deterministic, no LLM).
- **Skeptic** exists deterministically: the contradiction engine.
- **Researcher + Reviewer are fused** into today's single brain-analyst
  prompt (evidence in → APPROVE/VETO + reasons out).
- **Reflector v0** exists: deterministic postmortems shipped (slice
  A2, §14 Phase A) over journal facts; the learner still proposes
  lessons for owner adoption. LLM narration over those facts is
  future work (S4 below).
- **Operator** exists read-only: dashboard chat over an allowlisted
  snapshot.
- **Risk Officer** is and stays code, not AI ("THE LAW").

### Proposed roster

| Role | Job | Type | May |
|---|---|---|---|
| Scouts | Ingest feeds, freshness, source health | deterministic | fetch/record only |
| Researcher | Thesis from evidence: regime, catalysts, positioning | LLM | propose |
| Reviewer/Skeptic | Attack the thesis: contradictions, manipulation tells, "why this fails" | LLM (independent context) | veto (thesis dies; risk law still rules) |
| Risk Officer | Sizing, stops, gates, kill rules | deterministic code | allow/refuse execution — nobody overrides |
| Strategist | Mine hypothesis ledger; watch for new money-making mechanics | LLM + deterministic miners | propose shadow sleeves |
| Reflector | Postmortems, weekly synthesis, adaptation proposals with evidence | LLM (low frequency) | propose to owner |
| Reporter | Daily digest narration from computed facts | LLM (cheap/fast) | narrate only |
| Operator | User chat; parse instructions into structured actions | LLM (tool-restricted) | draft actions for confirm tap |

Execution itself is never an LLM: only the deterministic paper engine
executes, only after Researcher + Reviewer + Risk Officer all pass,
and only the owner adopts rule changes (§2.10).

### One model, many models, or one key?

- **Roles first, models second.** Specialisation by prompt, context,
  tools and permissions delivers most of the value immediately — on
  today's single provider/key (provider-agnostic per §2.6). Roles run
  sequentially inside a tick, so one key fans out fine at current
  scale (rate-limit aware, decisions logged).
- **Model routing comes with volume/cost:** high-volume/low-stakes
  work (headline triage, tagging, reporter drafts) → cheapest fast
  model; low-volume/high-stakes work (reviewer vetoes, reflector
  synthesis, graduation reviews) → strongest affordable reasoning
  model. Config: a role→model map, changed by config, not code.
- **Choosing models is an evidence task, not hype:** candidates are
  benchmarked on recorded tasks (past evidence bundles judged against
  outcomes; past journals for reflection quality) before adoption.
- **BYOK (later, M10):** users supply their own LLM (and exchange)
  keys into the same role→model slots; keys live only in secret
  storage, never in the DB, prompts, or logs (Charter law). A capped
  platform key remains the default for the owner's own deployment.

### Safeguards against the telephone game

Multiple AIs can compound each other's inventions if hand-offs are
free-text. Defences: structured hand-offs carrying evidence record
ids and numbers (claims must cite records); the Reviewer gets a fresh
context and the raw evidence, not the Researcher's conclusion first;
deterministic validators sit between roles; every LLM input/output is
logged for audit; the Risk Officer and all accounting stay outside
AI entirely.

### Implementation plan (owner-requested planning, 2026-12-30)

How the team gets built — shadow-first and evidence-gated, in the
same discipline as every other slice. Slices S0–S5 slot into §14
Phase C unless noted; S0/S1 are behaviour-neutral sidecars that may
run earlier. Planning only — no build starts until its §14 slot.

1. **Inventory the fused brain (S0).** Map today's single
   brain-analyst prompt as code: exact evidence inputs, output
   schema (decision / confidence / rationale), call sites in the
   tick, and consumers (pending signal, Co-Pilot card, journal).
   No redesign until this map exists.
2. **Role contracts (S0).** Strict in/out per role: Researcher emits
   a thesis {claim, cited evidence ids, counter-evidence,
   confidence}; Reviewer receives evidence + claim only — never the
   Researcher's reasoning (fresh context is what makes the skeptic
   independent); Reflector narrates only over A2-computed facts;
   Reporter drafts from computed numbers; Operator parses
   instructions into structured drafts for the B1 confirm path and
   never executes. Deterministic validators sit between roles: any
   cited number that does not match its source record voids that
   role's output.
3. **Shadow first (S1).** The split Reviewer runs in shadow —
   verdicts logged, zero behaviour change — on the same signals as
   the fused brain. Judged later against outcomes: agreement rate,
   and whether its vetoes catch trades the fused brain approved
   that went on to lose. Enforcement is earned by this evidence.
4. **Split behind a flag, enforce at a gate (S2–S3).** Advisory
   Reviewer verdicts surface on Co-Pilot cards ("Reviewer:
   skeptical — 2 contradictions"). Veto enforcement only in
   Autonomous mode, only after S1 evidence, with kill criteria
   (flag off ⇒ fused brain resumes). Fail-closed throughout:
   Reviewer unavailable ⇒ no new signal, never fail-open. Meme
   lane unchanged: human approval remains the gate; the Reviewer
   is advisory to the human there.
5. **Reflector narration (S4)** over A2 postmortems — labelled
   commentary, numbers pinned to computed facts (§11), weekly
   cadence (low volume ⇒ strong-model routing candidate later).
6. **Routing by measurement (S5).** Offline eval set from recorded
   evidence bundles and journals; role→model map in config, never
   in code; BYOK slots designed now, opened at M10 (secrets only).

**Risks named:** correlated error when Researcher and Reviewer
share a model family (mitigated by fresh context, evidence-only
inputs, deterministic validators; true independence improves if
routing later assigns different families); cost/latency (Reviewer
runs only on gate-passing signals — majors ticks are 30-minute,
and the meme lane is human-gated regardless); prompt injection via
untrusted news/text evidence (evidence is data, never instructions;
structured extraction and sanitisation at the Scout boundary).

### Decisions (owner, 2026-12-31 — all five answered)

1. **Roster approved as tabled** (Strategist/Reporter included;
   both separable later if cost bites).
2. **Shadow-eval-first routing** (agent recommendation adopted):
   shadow evaluation first, then measured role→model assignment —
   not day-one multi-model routing.
3. **BYOK confirmed:** slots designed now, opened to users at M10.
4. **Enforcement bar confirmed:** Reviewer veto only after S1
   shadow evidence proves out.
5. **Meme lane confirmed:** Reviewer advisory-only; human approval
   remains the gate. Owner adds (2026-12-31): in Autonomous mode
   memes should seek human approval *faster* — implemented same
   day as a tightened discovery-alert throttle (60s cooldown, 20/hr
   cap, 60s pending retry; env values remain the base and can only
   be tightened further). Alert speed only — the human-approval
   gate itself is unchanged. **Owner revision (same evening):**
   memes in Autonomous may instead *trade autonomously within hard
   limits* — paper-only bounded lane ($10/trade · ≤3/day · $30 day
   exposure · $20 realized-loss cap · risk ≤25 · liquidity ≥$10k ·
   one open slot; journal source `MEME_AUTO_ENTRY` /
   `approval_source=AUTO_LIMITED`). Any breach falls back to the
   human card + token flow; the HTTP execute endpoint still always
   requires a token. Slippage is modelled by the executor's
   conservative haircut (2.5% buy/sell + 1% fee); a Jupiter
   sell-sim/impact gate remains Phase C1.

### What "agentic" means here + additions to consider (owner, 2026-12-31)

Owner clarification recorded: when building the agentic layer, the
recommendations that make the bot *smarter* must be considered
explicitly — not bolted on later. Working definition adopted for
this project: **agentic = the system can perceive new evidence,
remember outcomes, form a hypothesis, gather/check more evidence
with tools, have its thesis challenged, act only inside explicit
permissions, then compare what it did against what would have
happened otherwise and propose improvements for the owner to
adopt.** It does *not* mean an LLM everywhere, confident chat as
evidence, self-modifying rules, or unsupervised live trading.
"Smarter" means better-calibrated decisions measured against
outcomes (shadow-vs-realised, vetoes that helped, confidence that
matched reality), never more fluent text.

The loop this implies: perceive → remember → hypothesise →
check with tools → propose → challenge (Reviewer) → Risk Officer
allow/block (code) → deterministic paper execution → reflect with
counterfactuals → owner adopts or rejects. Candidate additions to
weigh into S0–S5 builds (considered backlog, not approved builds;
each still needs its own probe/gate before influencing signals):

1. **Wider perception, probe-gated.** Meme-lane sources audited
   2026-12-31: DexScreener boosted/latest + pump.fun creations;
   RugCheck/Jupiter probes; smart-money only via the owner
   watchlist scored from Helius history. No news/social ingestion
   in the meme lane today. Future candidates (mention velocity,
   social-link presence, creator history, auto-discovered expert
   wallets still verified from chain history) enter as labelled
   evidence fields only — never direct triggers.
2. **Memory with citations.** The journal is episodic memory;
   add retrievable case memory ("similar past setups and their
   outcomes") feeding Researcher/Reviewer, every claim citing
   record ids so memory can be audited, not vibes.
3. **Typed tool registry.** Agents act through contracted tools
   (scan, replay, compute stats, backtest) with validators
   between roles — the §12 hand-off discipline generalised.
4. **Experiment loop.** Strategist mines the hypothesis ledger →
   shadow sleeve → evidence review → graduation gates (the
   research plane + evidence review now exist; the miner is the
   missing piece).
5. **Counterfactual/regret engine.** Generalise the evidence
   review's time-stop pairing: what would veto/hold/exit rules
   have done? Agent scorecards (Reviewer veto accuracy,
   Researcher calibration) judged before more autonomy is granted.
6. **Calibration & drift.** Confidence-vs-outcome tracking per
   role/model, regime-change alerts, stale-evidence expiry.
7. **Task queue for sidecars.** Background agent jobs with
   budgets, rate limits, idempotency and a full audit trail —
   the S1 shadow-Reviewer delivery mechanism.
8. **Owner-in-the-loop UX.** Approval tiers, "why" explanations
   pinned to computed numbers, one-tap adopt/reject of lessons;
   chat Operator remains read-only/draft-only.
9. **Evaluation harness.** Offline replay sets gate every role,
   prompt, model or tool promotion (extends S5 beyond routing).
10. **Safety boundary.** Prompt-injection defence for untrusted
    news/social text (data, never instructions), fail-closed
    fallbacks per role, per-role kill switches, BYOK secrets law.
11. **Listing paper-state durability (added 2027-01-02, PR #75
    hardening).** PaperTracker positions (`listing_paper.json`) and
    the candidate log live on ephemeral disk; deploys reset listing
    paper state/report even though enter/exit/detect rows are
    journaled (and the journal is Neon-restored). Build: rebuild
    tracker positions by replaying `LISTING_PAPER_ENTERED` /
    `LISTING_EXITED` / `LISTING_DETECTED` journal rows when the
    state file is missing/empty (idempotent, fail-closed on
    conflict), and consider Neon-backed candidate-log restore.
    PR #75's journal-seeded seen-set stops re-detection bursts;
    position continuity across deploys still needs this slice.

Explicitly not goals: LLM position sizing or execution, rules
changing without owner adoption (§2.10), or autonomy granted on
articulation rather than measured evidence.

### S0 built: fused-brain inventory + role contracts (2026-12-31)

`brain/inventory.py` (behaviour-neutral; no trading path calls it)
+ `GET /api/agentic/inventory` (fail-soft, read-only) + tests.
The fused-brain map records as-code facts: one `AnalystAgent.review`
prompt fusing Researcher+Reviewer; inputs are strategy/signal/
regime + rounded candle stats + contradiction *strings* (no
evidence record ids — the key S1 gap); output
{decision, confidence, rationale<=300} with fail-closed VETO on
any failure; providers Mock (deterministic rules) and
OpenAI-compatible env presets (DeepSeek/OpenAI), temperature 0.1;
call sites daemon tick, paper engine, api user-instruction path;
separate meme re-brain (abstains on Mock, fail-closed, advisory
only) and read-only chat Operator; consumers are the pending-signal
Co-Pilot fields, BRAIN_REVIEW journal rows, the learner, and the
brain-then-risk gate ordering. Prompt sha256 fingerprints detect
drift. Role contracts freeze the §12 roster in/out/permissions:
Risk Officer stays code, Executor stays deterministic (LLM
sizing/execution forbidden), Reviewer never sees Researcher
reasoning. `validate_citations` implements the §12 hand-off rule
(claims citing numbers that don't match source records are void).
Next: S1 shadow Reviewer against these contracts.

### S1 built: shadow Reviewer logging (2026-12-31)

`brain/reviewer.py` + wiring in the daemon tick and paper engine
(the two systematic signal paths; the api user-instruction path is
excluded — human-instructed one-offs, advisory display is S2).
On every fused-brain APPROVE (the §12 cost guard), a fresh-context
Reviewer receives only {claim, evidence bundle} — deterministic
record ids (regime, candle stats when finite, numbered
contradictions with pair+conflict) — never the fused decision,
confidence, or rationale. Output schema-validated (decision
APPROVE|VETO, finite confidence in [0,1], cited ids checked
against the bundle; violations flagged `validator_ok=false` with
offending citations, verdict still recorded in shadow for later
judgement). Every failure degrades to a recorded UNAVAILABLE —
the call is isolated in try/except at both call sites and can
never break a tick or gate an entry. MockProvider abstains
silently (rebrain precedent) so mock-mode deployments log nothing
and evidence only accumulates under a real provider. Rows are
journaled as REVIEWER_SHADOW {fused_*, reviewer_*, agreement,
cited/invalid citations, provider, evidence_ids};
`summarize_shadow_reviews` gives agreement/veto/unavailable
counts. Judging vetoes against eventual trade outcomes is the
S1 evaluation step before any S2 advisory display or S3 veto
enforcement. +10 tests (incl. paper-engine integration proving a
shadow VETO is logged yet the approved entry still opens).

### S1 evaluation built: shadow verdicts vs outcomes (2026-12-31)

`evaluate_shadow_reviews` (brain/reviewer.py) joins each
decisioned, validator-ok REVIEWER_SHADOW row FIFO to the first
later POSITION_CLOSED on its lane key (symbol for daemon rows,
strategy for paper rows — disjoint shapes, no cross-lane pairing;
each close consumed once; season/shadow/futures-stamped and
non-finite-PnL closes excluded). Cohorts: reviewer-APPROVE vs
reviewer-VETO expectancy/win-rate over joined outcomes.
Signal `vetoes_help` requires >=10 joined outcomes per cohort
(labelled review judgement), negative veto-cohort expectancy,
and veto underperforming approve — i.e. vetoed-but-executed
trades actually lost more. Surfaced in the evidence review as
the `reviewer_shadow` section (DECISION_READY only on
`vetoes_help`, meaning: owner may consider S2 advisory display;
S3 enforcement remains separately gated). Nothing enforces.
+8 tests. Suite 777 OK.

### S4 built: Reflector narration over A2 facts (2027-01-01)

`brain/reflector.py` adds the step-5 narration layer as a strict
separate from the deterministic A2 reflection module (whose
docstring law it honours: no LLM in that layer; narration is
labelled commentary over its facts). The narrator sees ONLY a
condensed facts dict derived from the A2 report — never the raw
journal. **Numbers are pinned**: a manual-scan validator extracts
every numeric token from the prose (`1.5R` counts, `1000PEPE`
symbol digits don't, unicode minus handled) and requires each to
match a fact number within display-rounding tolerance
(max 0.01 / 0.5%, sign-insensitive for "lost $X" phrasing). Any
unpinned number voids the narration and it is withheld
(`validator_failed`) — fail-closed. MockProvider abstains
(`no_llm_provider`, mirroring the S1 precedent); no closed trades
abstains; provider errors degrade to `provider_error`. Nothing
reads narration to trade: advisory only. Successful narrations
are memoized by facts hash (low-frequency by construction —
repeat dashboard loads cost zero LLM calls until facts change);
failures are never cached. Surfaced as `narration` on
`GET /api/reflection/report` (attached fail-soft; the
deterministic report is byte-untouched on any narration failure)
and rendered in the Journal ReflectionCard under an "AI
commentary" label with the unavailable reason shown honestly.
+13 tests (validator units, pinning/withhold, cache, endpoint).



---

## 13. Mem3rade convergence (owner, 2026-12-30 later) — PROPOSED

**Owner intent:** Mem3rade was built (with another agent) as a
proving ground for S3ntinel's meme engine, and the outside
perspective proved valuable. The goal is S3ntinel absorbing the
best of it — same app, same engine — not two permanent products.

**Verified state (2026-12-30):** standalone multi-chain meme bot
(~7.2k LOC Python, 53 files; Solana + EVM), paper-first end-to-end,
24/7 Turso+Vercel paper run since 2026-12-28, 12/13 offline test
suites pass (dashboard_modes needs a local `.env`). Live execution
is a guarded scaffold that refuses unless deliberately unlocked.
Its `docs/S3NTINEL_LESSONS.md` already back-ports S3ntinel lessons
one way (copilot Telegram cards, CI gate, secret scans, cycle
telemetry) — absorption is the natural return flow.

**Recommendation: converge by phased absorption** — not a big-bang
merge, not permanent siblings.

- *Why not big-bang:* wholesale import drags in a second config
  system, DB (SQLite/Turso vs Neon), dashboard, Telegram bot, and
  runtime shape (1-minute cron vs the Render resident loop) — the
  highest-risk way to move code that is currently tested and
  running. Logic ports cleanly; infrastructure does not need to.
- *Why not permanent siblings:* two paper ledgers fragment the
  evidence the meme gate demands (one lane, 50–100 trades, positive
  expectancy after costs); two key surfaces if live ever opens;
  doctrine drift under two agents.
- *Why phased absorption fits the laws:* S3ntinel's interfaces stay
  (collectors → contradiction engine → risk law → execution →
  journal evidence); Mem3rade contributes proven modules behind
  them. Mem3rade keeps running paper in parallel as a free shadow —
  its fills on the same tokens validate each port. Retire-or-keep
  is decided at a gate on evidence, not by default.

**Phases** (each its own slice, tests mandatory, paper-first):

1. **Safety probes** into the S3ntinel meme scan: Jupiter sell-sim
   honeypot probe, Token-2022 extension gate, deeper authority /
   LP-lock fields — as additional labelled evidence in the existing
   scan report (unknown ⇒ blocked, law unchanged). No approval
   behaviour changes until probes prove out on real scans.
2. **Slippage realism:** replace the flat 2.5% meme assumption with
   Mem3rade's liquidity-aware estimate. Flagged: this changes
   evidence comparability for the running meme gate — apply at the
   next epoch/season boundary and document it.
3. **Strategy detectors as Explorer sleeves (§9):** bonding-curve
   and migration detectors ported as shadow sleeves in the Research
   Plane (virtual budget, hard kills). Momentum/copy-trade assessed
   against existing signals before any port. Governed-lane
   evidence untouched.
4. **Emergency exits:** dev-watch-wallet sell detection (Helius) as
   an advisory exit signal on open meme paper positions; enforcement
   decided after a shadow observation period.
5. **Decision gate:** with 1–4 proven inside S3ntinel, choose —
   retire the Mem3rade runtime (repo kept as donor/archive) or
   retain it as a pure research sibling writing to the shared
   journal. Either way: one governed meme lane, one evidence
   ledger, one key surface if live ever opens.

**Status: CONFIRMED (owner, 2026-12-30)** — pick the best of
Mem3rade and absorb it into S3ntinel. **Mem3rade's own code and
folder are not touched by this convergence**: ports are new
S3ntinel code implementing proven mechanisms in S3ntinel's
conventions (collectors → contradiction engine → risk law →
journal), with Mem3rade credited as donor. Mem3rade continues
independently under its own agent/owner — paper-running in
parallel as shadow validation — until the phase-5 retire/keep
gate. Mem3rade's live scaffold stays off; paper-first discipline
unchanged (§7). No build slice starts until the overall plan
freezes.

---

## 14. Phased roadmap — FROZEN (owner, 2026-12-30)

Owner instruction: "phase everything now and start building". Every
previously proposed item is sequenced below; one PR per slice;
plan-before-code still applies per slice (short spec in the PR).
Default order A→B→C→D→E→F; E2 pulls forward if D1 needs open
interest. Evidence clocks (meme gate 50–100 trades; listing judge
30 trades; majors 14–30 days) run continuously underneath. Live
trading stays locked until gates + written approval — the freeze
changes build order only, no safety law.

**Phase A — See why (trust & reflection foundation)**
- A1. Transparency: "Why this suggestion?" evidence panel on
  Co-Pilot cards (§8.1). (Settings feed inventory/freshness already
  shipped in UI-1.)
- A2. Reflection Report v1: deterministic per-trade postmortems +
  weekly digest in Journal (§8.2, Reflection Layer 1).

**Phase B — Two-way control**
- B1. Two-way Copilot instruct path (§8.3/§1): human instructions
  run identical checks; verdicts shown before acting.
- B2. Training Season mode (§8.4/§3/§11): engine-owned season
  state, $1,000 virtual sleeves, digest-only alerting, Day-30
  verdicts. Season memes auto-fire as tagged `season-evidence`
  (owner DECIDED 2026-12-31; not gate-counted).

**Phase C — Learning engines + Mem3rade absorption**
- C1. Safety probes (§13.1): Jupiter sell-sim, Token-2022 gate,
  holder/dev fields → scan report + approval screens (dashboard
  and Telegram).
- C2. Slippage realism (§13.2) at a meme-gate epoch boundary.
- C3. Hypothesis ledger + dual engines (§8.5/§9): governed Engine A
  hardened into the M8 proposal queue (hypothesis format, owner
  adopt/reject, changelog, no-self-apply tests); Explorer Engine B
  shadow sleeves ($1,000 virtual, confirmed kills, meme shadow
  without approvals) incl. bonding-curve/migration detectors
  (§13.3). Learning-as-own-view UI lands here (M8).
- C4. Emergency exits (§13.4): Helius dev-sell watch, advisory
  first, enforced after a shadow period.
- C5. Retire/keep gate for the Mem3rade runtime (§13.5).

**Phase D — Futures (M7; unblocked by §4 answers)**
- D1. Venue abstraction + OKX adapter (Bitget second): futures
  data verification (price/funding/open interest), paper simulator
  with funding, fees, liquidation-distance guardrails (1× default,
  3× ceiling), funding-costed evidence report. Basis/cash-and-carry
  candidate evaluated here.
- D2. Futures UI panels on the verified paper loop. ✅ Built:
  dedicated Futures page (venue snapshots, marked positions with
  funding/liquidation views, paper open/close/mark controls,
  funding-costed evidence) + unattended daemon-tick marking of open
  positions. Governed futures execution (`SUPPORTED_TYPES`) stays
  locked — panels drive the D1 paper endpoints only.

**Phase E — Feed gap-fillers (§4 answer 6; probe-gated)**
- E1. News comprehension + source-trust scoring. ✅ Built:
  title+description parsing, boundary-aware topics, 72h freshness,
  cross-feed dedupe/corroboration, editorial trust priors (labelled
  as priors); all-feeds-down = unavailable, never "quiet".
- E2. Derivatives depth: open interest / liquidations (free,
  verified sources). ✅ Built (evidence only): OI BTC/ETH per venue
  + sampled 24h liquidations aggregates (Bitget v3 live-verified
  2026-12-31; OKX defensive, probe row arbitrates live). Probe rows
  added to `probe_feeds.py`; no signal/risk wiring until they pass.
- E3. Majors-side whale signals where a reliable free source
  verifies. ✅ Built as honesty fix: free mempool data has no entity
  labels, so direction/sentiment are now honestly UNKNOWN (the old
  size-guessed bullish/bearish labels are gone). Display only until
  a labelled free source passes the probe. Rule stands: no feed
  influences a signal until its probe passes fail-closed tests.

**Phase F — Hardening & sharing (M9/M10)**
- F1. M9: API authentication, manipulation defences (stale /
  outlier / disagreement halts, wash sanity), secrets re-audit;
  delete the dead `/api/report` endpoint. ✅ Built: shared-secret
  API token (`S3NTINEL_API_TOKEN`, loopback exempt, fail-closed
  remotely); stale-bar + outlier-bar halts added to confirmed
  candles (`halt_reason` surfaced to scanner/daemon); wash-sanity
  flag on token audits (evidence only, unscored); secrets re-audit
  clean; `/api/report` deleted. **Rollout requires setting
  `S3NTINEL_API_TOKEN` (Render) + `VITE_S3NTINEL_API_TOKEN`
  (Vercel) — unset refuses non-loopback API calls.**
- F2. M10 design track: accounts, per-user settings/isolation,
  Ghana VASP checkpoint, spend plan (trigger-based, design first).
  ✅ Design doc: `docs/ACCOUNTS_AND_SHARING_DESIGN.md`. No build
  until the Day-90 alpha trigger + owner approval.

**Parallel owner track (not engine slices):** rebrand via the
separate agent (`docs/REBRAND_BRIEF.md`) → theme token migration +
light/dark/other modes after the palette lands (deferred decision).

**Status: FROZEN 2026-12-30 by the owner.** Slice A1 builds
immediately.

---

## Appendix A — Owner raw inputs (verbatim, 2026-12-30)

Preserved unedited (including typos) per owner request. Proposals and
responses live in §§1–10; this appendix is the record they came from.

### Raw 1 — morning thoughts

```text
Copilot mode should be two ways bot can suggest and human too can tell the bot what to do

I want the bot to be trading against real values of the world for some weeks to see if it will be profitable or we need more or new strategies… is that happening? At least should happen in auto mode

Also it should at least give signals or something useful in memes new coins etc etc

We need to have a reflection, learn engine for the bot to give reasons why it should adapt in away or something… or something better(be creative and think hard of what we should do).. we move it from trading Bot to Trading AI-esque(how AI works) or something(self learning the market and new things that improves it's accuracy… will be a huge task but it's doable i think).. if there's a new way to make money in crypto it should catch it and alert the devs or something ( we will be adding admin panel later when it's a product for other users)

Does this bot read real life news, onchain wallet movements, etc that affects cryptocurrencies from real sources? Can we let the LLM filter them or check against proper sources? Also how do we trust any source in crypto(it's a shady space…)… you need to tell me what it reads or what affects it recommendations

See Crypto is shady… I need my bot to be SHADY too… the winners in crypto cheats all the time. I won't be anyone's liquidity… we don't have to play by their rule or playbooks (if you find this as a problem let me know, I'll find another willing agent instead of swallowing it and lying to me)

Can we have a 30 to 60 days training mode for the bot? Where it tests strategies and comes up with them etc and the whole system learns from them… in this mode give it virtual money like 1000 dollars so it trades like it would if it were real against real world data.. it learns from its mistakes etc autonomously for now.. then later we wire the system on these strategies or something what do you think? So it's running 24/7 checking and doing its things no alerts now except daily reports and summary of what was learnt mistakes etc etc… then after day 30 of proven data it can start giving signals for memes, trading etc etc then after 45 it can start something else.. then 60 we give it real pilot money for another 30 days then after 90 if it's satisfactory, we release it to an alpha test group for 30 days then we improve it from thrre(create this timeline or something better if you have any in mind)
```

### Raw 2 — dual learning engines

```text
Okay should we have a strategies and learning engine that runs 27/4 testing things a recommending? That doesn't get affect by the mode or meme trading blockers? The modes are for users and how the bot works for real users not how it learns or strategize(or else we may get good data after months) when it can learn … maybe 2 learning engines one with our careful laws and risk management and another more careless but not too risky so, I'm sure we will find more strategies like this what do you think?  Do you understand what I just said? Let me know how you understood it please
```

### Raw 3 — confirmation

```text
Yes confirmed but let's still refine the plans but document these things along with my raw chat inputs from today … more refinement will come
```

### Raw 4 — agentic team

```text
Okay I think that's better



The mainidea was agentic trading bot, AI-esque trading bot. Like agentic grokbot with reviewer, researcher etc etc that's how we should have ours or what do you think? Maybe multiple AIs for a tasks they are genuinely good at. Maybe in later phases the bot can be bring your own keys or something



We need to know which AI model is good for what or if one can be enough



If one LLM keys we can split them into those workers, researchers,etc etc etc or whatever we come up with



 

Is that how you got it too?
```

### Raw 5 — permanent idea-capture rule

```text
Can we make a permanent rule that anytime the user brings an idea any agent working with him documents like you are doing? Only on ideas not “okay, next, merge PR etc” 



What do you think?
```


---

## 11. Season mechanics — clarifications (owner questions, 2026-12-30)

### Who writes the reports?

Two writers, deliberately separated:

- **The numbers are written by code, not by AI.** Every entry, exit and
  cost is journalled by the execution engine at the moment it happens
  (the same record the existing gates use). Daily/weekly report figures
  are computed from that journal by deterministic code; the LLM never
  does arithmetic.
- **The commentary is optional narration.** The brain may draft the
  "what I learned / mistakes" prose, but only from the computed facts,
  clearly labelled as commentary, with every claim citing counts or
  record ids. If the LLM is unavailable, reports still generate —
  numbers-only edition. Bookkeeper vs commentator: you can audit one
  against the other.

Reports are produced by a scheduled end-of-day engine job, stored as
records, served via API, shown in the dashboard, and summarised in the
daily digest.

### How reliable are the reports?

- **Arithmetic:** deterministic — recomputing from the journal always
  yields the same numbers. Costs (fees + slippage) are modelled on
  every trade, so profit figures are after-costs. The verdict math
  (expectancy after costs + trade count + worst drawdown) is the same
  tested pattern as the existing meme/listing gates.
- **Known limits, stated in every report:** paper fills are cleaner
  than real fills (no latency, partial fills, or market impact) — the
  micro-live pilot exists to measure exactly that gap. Prices come
  from free feeds, cross-checked between venues; stale/missing data
  shows up as an explicit "unknowns" line (trades skipped, never
  silently mispriced, never zero-filled).
- **Prose is never trusted over numbers.** A lesson cannot be promoted
  on a story; proposals must cite sample sizes and cited records.
  Single-trade anecdotes inform the narrative, never the verdict.

### How long does a season exist?

A season is a **bounded campaign, not a permanent mode**:

- Structure: ≤7 days shakedown (mechanics only) + 30 days evidence +
  verdict day. Owner-started, owner-stopped, one at a time (no overlap),
  abortable any time.
- Seasons are **repeatable** (Season 2 after strategies are killed or
  new hypotheses graduate), each with its own dated ledger and verdicts.
- Between seasons the bot lives in whatever operational mode the owner
  chooses (Signal/Copilot/Autonomous); the season only governs evidence
  campaigns and reporting discipline.

### Season Mode vs the dual learning engines

They nest; they don't compete. The engines are permanent residents;
the season is a periodic arena:

- **Engines run always** (Research Plane, §9): shadow experiments at
  tick cadence, before, during, and after seasons.
- **During a season**, the engines run *as the season's sleeves* with
  season budgets and daily reporting; the season adds the scorebook,
  the digest discipline, and the day-30 verdicts.
- **Between seasons**, engines keep quiet shadow work feeding the
  hypothesis ledger; graduates queue for the next season or Signal Mode.
- **Graduation path unchanged:** Explorer discovers → Governed re-tests
  under full laws → owner promotes. Mid-season discoveries enter only
  as Explorer shadow entries; nothing skips validation.
- Removing Season Mode would slow proof and reporting, not learning.
  Removing the engines would make a season a mere re-run of old
  strategies. The system wants both: engines to discover, seasons to
  prove.

### Listing page data-wiring fix + mobile notifications panel (2026-12-31 night)

Two defects from owner screenshots after PR #45: the Listing page
still showed "No venues configured / none recorded yet" and the
notifications sheet flew off-screen left on mobile. The live probe
of `/api/listing-watch/status` proved the Render watcher healthy
(enabled, 3 venues, WATCHING, 31 cycles, 171 detections, zero poll
errors) — the page read its data from `/api/status`, whose handler
only attaches persisted `get_engine_state()` (which nothing reliably
keeps listing_watch in) plus the majors tick. Fix: `/api/status`
now attaches the live `get_watch_status()` block exactly like
`majors_tick` does fail-soft (enabled/venues/phase/poll interval/
recent candidates/counts/venue runtime/paper positions); the
Copilot `/api/system/health` slice gains `recent_candidates` +
`venue_runtime` so briefings can name what's being watched.
`CandidateLog.records()` now reads with `errors="ignore"` (journal
reader precedent) so a torn multibyte byte degrades one line
instead of raising UnicodeDecodeError into every status read.
Notifications panel: removed the bell-button `relative` anchor,
added `relative` to the header chip cluster (screen-edge ancestor)
so `right-0` anchors inside the viewport on narrow screens.
Regression tests: HTTP-level `/api/status` + `/api/system/health`
payloads carry the live listing block incl. recent candidates;
invalid-UTF-8 log tolerance. Suite 535 OK.

### Notifications full-width mobile + engine-side stars (2026-12-31 night)

Two owner-reported follow-ups to the PR #46 panel fix. (1) The
notifications panel now uses the full mobile width: `w-[calc(100vw-32px)]`
on small screens (anchored to the header cluster's right edge, 16px
header padding → matching gutters), with `sm:` restoring the exact
330px desktop dropdown — desktop layout unchanged; list grows to
60vh on mobile. (2) Watchlist stars moved engine-side
(`execution/watch_prefs.py`, `watch_prefs.json` beside
`price_alerts.json`; GET `/api/watch-prefs`, POST
`/api/watch-prefs/star`): stars no longer live only in per-device
localStorage. Reads fail soft to the BTC/ETH starred defaults;
explicit unstars persist; ids/values strictly validated; atomic
unique-tmp writes under a lock. The dashboard treats the engine map
as truth, keeps localStorage as offline cache, migrates pre-existing
device stars up once (union of trues only), posts every toggle, and
preserves in-flight toggles across poll adoption. Root cause of
"starred 3, shows 2": starred ids whose source list moved on — a
listing candidate aged out of the watcher's last-8 recent
detections, a meme token starred from a scan but never tracked —
silently vanished from the items the count reads. Starred ids now
always render an item (placeholder rows included), so the count can
never drop a persisted star. Telegram-tracked tokens keep their
default-starred semantics (shared registry). The Expert page's
device-local alert bell is unchanged (the Watchlist bell already
uses engine price alerts). Suite 548 OK.

### Notifications panel: full-width below lg + SW cache v2 (2026-12-31 night)

Owner still saw the panel not filling the space after the first
full-width attempt. Two causes addressed: the 330px cap restored at
`sm:` (≥640px — tablets, landscape phones, foldables all got the
narrow dropdown), and a stale-shell risk from the PWA service
worker still on cache v1. The panel is now full-width at every
size below `lg` (32px total gutter under 640px matching `px-4`,
48px from `sm:` matching `px-6`), with the original 330px/86vw
dropdown only at `lg:`+ where the desktop shell lives. SW cache
bumped to `s3ntinel-app-v2` to purge v1 shells on installed PWAs.
Verified in the production build CSS (base/sm/lg width rules under
their correct media queries) — the sandbox has no browser binary
and Chromium downloads remain blocked, so no Puppeteer screenshot
is possible from here; owner screenshot after deploy is the visual
check. Suite unchanged 548 OK (no engine changes).

### Chat declutter: footer/disclaimer out, composer pinned, chips one row (2026-12-31 night)

Owner: the text under/around the Autonomous composer was clumsy
dead space. Removed completely from the UI: the chat disclaimer
line ("Autonomous trades only inside your risk rules…") and the
global footer ("S3ntinel UI-5 · paper rehearsal build · every
figure comes straight from the engine…"). The build identity now
lives only in Settings → Technical details (new "Build" row);
guardrail behaviour is unchanged — only the on-screen copy went.
The chat card no longer stops mid-screen: its height is
`100dvh − measured header − main padding − bottom nav − safe-area
− 12px gap` (App measures the sticky header via ResizeObserver
into `--hdr-h`, so any header wrap — banners included — keeps the
composer pinned just above the bottom nav; the old fixed 235px
reserve left ~100px of dead space). Suggestion chips are now a
single horizontally scrollable row on small screens (edge fade,
hidden scrollbar) instead of a two-row stack eating message
space; they wrap as before at lg. Desktop card sizing unchanged.
Verified in built CSS (base/sm height rules with var()+env(),
lg rule untouched). Suite unchanged 548 OK (no engine changes).

### Chat card: JS-measured height + header mode pill removed (2026-12-31 night)

Owner screenshot after the previous slice: footer/disclaimer gone
and chips in one row (that part landed), but the chat card still
stopped short with dead space above the bottom nav and the page
scrolled — the CSS `calc(100dvh − var(--hdr-h) …)` sizing did not
produce a full-height card on device, despite being correctly
formed in the built stylesheet. Lesson recorded: stylesheet
inspection is not on-device verification (no browser exists in
the sandbox; this keeps being the owner's only visual check).
Structural fix, no viewport-unit arithmetic left in the path:
the card height is now measured in JS from the real DOM chrome
(sticky header offsetHeight + bottom-nav offsetHeight + main
top padding + visualViewport height, re-measured on resize/
orientation/visualViewport/header changes) and set as an explicit
pixel height; the CSS calc remains only as the pre-JS fallback,
and desktop (no bottom nav) keeps its existing lg: height. Per
the owner's fallback suggestion, the Autonomous/Co-Pilot/Expert
mode pill is removed from the header entirely (it forced the
second header row at tablet widths): mode is chosen in Settings,
still labelled in the home views and ⌘K palette. Header measure
switched to useLayoutEffect (no wrong-height first paint). SW
cache v3 + registration.update() so stale shells purge. Suite
unchanged 548 OK (no engine changes).

### Open-position visibility: meme/listing/futures were invisible (2026-12-31 night)

Owner: opened a meme coin paper trade, Autonomous chat answered
"You have no open positions right now." Reproduced before fixing:
engine state held `active_moonbag` ACTIVE while `_chat_context()`
(the only facts the chat LLM may use) carried majors
`active_positions` only — the model answered truthfully from an
incomplete snapshot. The same blind spot existed on every
dashboard surface (all read majors positions only), and the
Memes page showed no live moonbag position at all. Fix:
`/api/status` now carries fail-soft `meme_position` (allowlisted
slice of active_moonbag, open statuses ACTIVE/FREE_MOONBAG only),
`listing_paper_positions` and `futures_paper_positions`;
`_chat_context()` carries the same three plus a system rule that
any of them present means positions ARE open. Dashboard maps them
into state with a client-side open-status gate and renders them
in the chat briefing/card/intro, the At-a-glance panel, Copilot's
"Your money", Expert's Open positions (whose empty state falsely
claimed "nothing is being hidden"), the sidebar paper card, and a
new "Your open meme paper trade" card on the Memes page. Majors
exposure maths stays majors-only by design (separate sleeves,
labelled now). Regression tests: context + HTTP payloads incl.
CLOSED/corrupt shapes and per-source fail-soft (8 tests). Repro
script flips from BUG REPRODUCED to position-visible. Suite 556 OK.

### Deep audit follow-up: silent notifications + chat-context gaps (2026-12-31 night)

Owner: "What else??? please investigate" after the positions fix.
Reproduced-first audit (script flips every item from CONFIRMED GAP
to CLEAR after fixes): (A) The notifications inbox silently dropped
MEME_AUTO_ENTRY (Autonomous + season auto meme trades — Telegram
cards exist, inbox had nothing), FUTURES_OPENED/CLOSED and funding
carry events. Builders added for all five; MEME_SNIPE_ENTERED is
deliberately unmapped (executor logs it on every lane alongside a
richer lane event — mapping it would double-notify). Season auto
entries surface labelled as season evidence in the pull inbox;
Telegram stays digest-only per B2. (B) Journal summary mixing
investigated and CLEAR by design (majors POSITION_CLOSED only;
futures/season/shadow excluded) — pinned by test. (C) Chat
context gained: listing recent candidates + paper counts (health
had them, chat didn't), majors_tick timing slice, price alerts
(active + fired count), enabled trading types, season state, and
notifications_unread (computed from the same journal read as
recent_activity); recent_activity symbol now falls back to
instrument/token. All fail-soft per slice, allowlisted fields.
(D) Dashboard local answers: briefing listing count now uses
candidate_counts.detected (was the last-8 recent list labelled
"candidates seen" — a false undercount once detections pass 8);
meme intent mentions the open meme trade; stop-loss math answers
with the moonbag trailing-stop rule when only a meme trade is
open. Cleared without change: Telegram auto-entry cards exist,
journal summary isolation, manual snipe notifications. Suite 566 OK.

### Memes page: scan tiles on-demand, hunt auto-loads top 5, copy de-revealed (2026-12-31 night)

Owner screenshots of the Memes page: (1) the pre-scan tiles
(Safety light "No scan yet", Liquidity/Contract safety "Unknown")
are dead space — removed; tiles now render only with a completed
scan's real numbers. (2) Trending hunt auto-loads on page open
(top 5 shown, Hunt button remains as refresh). (3) User-copy
rule restated by owner — modes are for users, devs read docs:
removed the tracked-tokens registry footnote, the "(same ⭐ as
Telegram)" header, the Telegram/registry empty-state wording,
the hunt footnote about device-vs-shared stars, "engine audits
boosted tokens" mechanism copy, and "worker manages exits"
wording on the new open-trade card. Replacement copy is plain
user language; safety honesty kept ("nothing is pre-approved",
approval-first). Verified in built chunk: revealing strings
absent, top-5 slice present. No engine changes.

### Hunt shows SAFE coins only (2026-12-31 night)

Owner: the auto-loaded trending hunt mixed CAUTION tokens in with
SAFE ones ("show only proper coins"). `/api/sniper/hunt` now
filters to risk_level SAFE before responding (case-insensitive;
missing level excluded), so the dashboard top-5 is never diluted;
the dashboard re-filters display-side (covering the backup hunt
source) and says so honestly when a round yields only cautious
tokens ("none are shown — tap Hunt to try a fresh round") rather
than claiming nothing passed. Telegram radar uses the hunter
module directly and is unaffected. Regression tests pin the
endpoint filter incl. lowercase/missing levels. Suite 568 OK.

### Funds always visible + unified all-modes trade history (2026-12-31 night)

Owner: "Where can I see the funds left? Also where can I see
history of all trades taken by the bot in all modes... don't you
think that's good UX?" Audit said no: the balance lived only in
the desktop sidebar card (invisible on phones), and the Journal's
"Total PnL (all)" silently counted majors + meme only — listing,
shadow and futures closes were excluded from totals and ungrouped
in the stream. Fixed: (1) a funds chip now sits in the app header
at every size — icon + amount, tap opens the Journal; desktop
keeps its sidebar card. (2) New `/api/trade-history` normalizes
every close lane (majors POSITION_CLOSED, meme MOONBAG_EXITED,
listing LISTING_EXITED, futures FUTURES_CLOSED, shadow
SHADOW_EXITED) into one labelled history with per-kind
aggregates; bad/missing PnL rows are skipped, never zeroed.
Journal gains a "Trade history — all modes" section (per-mode
tiles + filter chips + rows; shadow rows marked research-only),
honest "(majors + meme)" labels on the old cards/curve, and the
raw stream below is now titled "Activity log". Meme/listing exit
emitters now stamp symbol/stake so future rows are identifiable
(legacy meme exits show a labelled fallback). Also fixed a latent
crash: Journal's ReflectionCard used ErrorNote without importing
it. Suite 573 OK.

### Profit hunt: safety gates, momentum orders (2026-12-31 night)

Owner asked what the meme hunt is for — trending, safe, or
profitable — and chose profit hunt: rank by real momentum among
safety-passing tokens. The scanner now records DexScreener pair
momentum (price change h1/h6/h24, 1h volume vs 24h pace, 1h buy
pressure) and folds it into a capped `momentum_score` (price
trend renormalized over present components; missing/non-finite
inputs drop out; no inputs -> None = unknown, ranked last, never
guessed). The hunter keeps its absolute safety gates (honeypot
out, risk >35 out, liquidity <$8k out) but sorts survivors by
momentum descending instead of safest-first, so movers surface
and dumpers sink. The dashboard endpoint requests the full
passing pool (max_results=8) before its SAFE filter so the
top-5 stays full of SAFE movers; hunt rows show a momentum chip
(score + 1h %). The sniper worker shares the hunter (its top-3
SAFE gem alerts now also follow momentum; its stricter gates
unchanged). Copy says plainly that momentum is not a profit
promise. Suite 584 OK.

### Two hunts: Profit hunt + Trending tabs (2026-12-31 night)

Owner: "Can we have two then?? Trending and then this new one."
The Memes hunt section is now "Meme hunt" with two tabs sharing
one row component. Profit hunt (default, auto-loads) is unchanged
from the previous entry: SAFE-only, momentum-ranked. Trending is
the opposite lens: DexScreener's hot list in source order (boosted
rank, then newest), each token still audited so its risk chip is
honest, but no momentum sort and no risk/liquidity gates —
CAUTION-and-worse rows show, labelled, for the user to judge. The
one shared hard line: confirmed honeypots (failed sell-sim) are
excluded in both views via new `hunt_trending_tokens` +
`/api/sniper/trending` (order preserved with executor.map; no
SAFE filter on that endpoint). Trending loads lazily on first tab
open (fresh audits), has no backup source, and its copy says the
order is DexScreener's, not ours. Suite 587 OK.

### Meme upgrade Phase 1: moonbag exit ladder v2 (2026-12-31 night)

Owner: "make the meme fully functional and complete... research
ways people make profit from meme... it's not luck alone right?"
Research (CoinGecko/Dune wallet data, Bitquery bundle accounting,
Turkawka's honest-cost sniper backtests, profitable-wallet
studies) says: most meme wallets lose (85-90% negative; viral
sniper recipes lose 8.6%/trade once costs count), but a persistent
minority profits via selectivity (entering ~5-10% of evaluated
tokens), early structural position, tiny sizing, and above all
laddered exits — recover principal at 2x, scale at 5x/10x, trail
the rest ("the exit is where the edge lives"). Devs+bundles took
$579M vs snipers' $31.5M: refusing to be insider exit-liquidity
is itself an edge. Audit: our detection/audit/sizing already
match the playbook; the exit was binary (50% at 2x, all-or-nothing
20% trail) with an arming flaw — at exactly 2x, haircut proceeds
land cents under stake and the trail never armed, leaving a
doubled winner riding to the -25% hard stop. Phase 1 (this PR):
ladder v2 — 2x/50% principal rung unchanged, 5x/10x scale-outs of
10% of original each, final 30% trails; trail arms when the 2x
rung fires; recovered_usd cumulative; per-rung journal
(MOONBAG_TRANCHE_SOLD + notification); legacy positions
self-migrate. Paper-only; entry/exit law stamped moonbag-ladder-v2
on entry rows. Roadmap: Phase 2 entry eligibility (MC band +
holder/bundle hard gates), Phase 3 early detection widening,
Phase 4 smart-money shadow evidence. Suite 594 OK.

### Meme edge research documented (2026-12-31 night)

Owner asked us to research how people profit from memes ("not
luck alone right?") and make the lane fully functional. Full
findings, lane audit vs the documented playbook, and the phased
plan now live in `docs/MEME_EDGE_RESEARCH_AND_PLAN.md`: base
rates (85-90% of wallets lose; viral sniper recipes lose under
honest costs), where money concentrates (devs+bundles $579M vs
snipers $31.5M), the profitable mechanics (selectivity, tiny
sizing, laddered exits, fast cuts), audit table, and Phases 1-5
(1 exit ladder shipped in PR #54; 2 entry eligibility; 3 early
detection; 4 smart-money shadow; 5 candidate time-stop) with
evidence gates and open owner decisions.

### Meme Phase 2 built + owner decisions recorded (2026-12-31 night)

Owner decisions (chat): phase order 2→3→4→5; autonomous MC
ceiling $2M; top-10 holder >30% refuses autonomous; governed
lane warns (human decides); PR #39 approval split kept — auto
lane stays no-wait inside caps, widening revisited with shadow
evidence. Built: pure `assess_eligibility` (MC ceiling with FDV
fallback, holder gate, momentum >=0 confirmation; unknowns fail
closed for auto) wired into the worker auto-entry (refusal ->
human card + MEME_AUTO_REFUSED_ELIGIBILITY journal evidence) and
prepare_snipe (governed warnings -> dashboard approval card;
never blocks). Bundle-proxy deferred to Phase 3 (needs
holder-graph data not probed today). Research doc §4 records
decisions; new §5 lists parked threads (D2 futures UI, C5
Mem3rade, PR #50 device confirmation) per owner directive not
to lose them. Suite 603 OK.

### Phase 2 hardening pass (2026-12-31 night)

Owner: "harden it." Deep-audit of the Phase 2 diff with
reproduce-first scripts; five defects confirmed and fixed:
(1) negative market cap passed the $2M ceiling (garbage <= limit);
(2) zero market cap skipped the FDV fallback; (3) negative
top-10 % passed the holder gate; (4) pending-retry cycles could
duplicate MEME_AUTO_REFUSED_ELIGIBILITY journal rows (now deduped
per (address, reasons) per process); (5) eligibility drift —
the prep-time fresh scan could find a gem ineligible (MC pumped
past ceiling between hunt and prep) yet the auto lane still
entered; now honoured via prep eligibility. Also: assess wrapped
fail-to-human-card in the worker, refusal events grouped under
Journal Decisions. Fixes: MC must be >0 (else FDV fallback, else
unknown), holder % valid range 0-100 else unknown. Suite 607 OK.

### Meme Phase 3 built: creation feed + research wiring (2026-12-31 night)

Newest pump.fun creations (still bonding) join the profit-hunt
audit pool (top-6 boosted + up to 6 creations, deduped) behind
the same safety gates with a $2,500 creation liquidity floor;
hunt_early_candidates audits up to 6 more creations for the
research plane only (excluding already-audited governed gems),
feeding bonding/migration shadow detectors every research pass.
Trending tab order unchanged. Honest latency: polling +
indexing lag = minutes-early, not slot-0; audit still decides.
Dashboard chips pairs <1h as "new · Nm". Bundle-proxy still
deferred (no holder graph in creation payloads). Suite 612 OK.

### Owner bugfix: paper cash never deducted for meme trades (2026-12-31)

Owner report: picked meme tokens for paper trading (own scanned
tokens, Autonomous mode) but the $100 never moved and trade
outcomes were hard to find. Root causes, reproduced before fixing:
(1) stored wallet_balance only moved on majors closes — meme
stakes were never reserved while open and realized meme PnL never
landed, so the header sat at $100 forever; (2) the open-moonbag
card showed entry/stop but no live outcome (multiple, banked cash,
approx result); (3) the post-execute toast's "Open journal" action
was a no-op () => {}); (4) stake inputs promised up to $50/$100
while the executor silently filled the $10 micro-risk cap.
Fix: derived spot paper portfolio on /api/status (+ chat context,
Telegram /status): equity_at_cost = stored wallet (realized
majors) + realized meme PnL from journal (season/shadow/futures
excluded) + banked tranche proceeds above stake; cash = equity -
open majors sizes - open meme stake still at risk. Header/sidebar/
chat show cash with deployed+equity breakdown; risk denominators
keep equity. Moonbag card adds multiple/banked/remaining-value/
approx-result rows (modelled exit costs, labelled). Toast action
scrolls to the open-trade card. Stake clamped to $10 in Memes +
Settings; approve token/response/journal now name the capped
amount that actually fills (requested kept alongside). Existing
closed meme PnL self-heals from the journal on deploy.
test_paper_portfolio.py (8) + approve-cap test; suite 621 OK.

### Meme Phase 4 built: smart-money scoring + shadow copy (2026-12-31)

smartmoney.py: owner-watchlisted Solana wallets scored from the
existing key-gated Helius feed — FIFO realized PnL (SOL) after a
3.5% copy-cost haircut, dead bags deducted in full in the adjusted
expectancy gating the tier (candidate needs >=20 closed round
trips and adjusted expectancy > 0). Unknown legs skipped, never
guessed; inert without HELIUS_API_KEY. Worker research pass
refreshes scores (900s cadence, tier-change journals) and flags
recent candidate-wallet buys onto candidates; copy_trade detector
registered (hypothesis startable on the Research page, shadow
only, §12 gates govern any promotion; copy entries journal wallet
+ expectancy). Research-page watchlist panel + /api/smartmoney
status/wallets endpoints. Auto-harvest of wallets from holder
sets deferred (needs holder-graph probe; uncritical harvesting
would copy insiders). test_smartmoney.py (13) + research ledger
tests updated (copy_trade now available; momentum still
assessment-only). Suite 636 OK.

### Phase 4 hardening: smart-money fetch bounds + scoring hygiene (2026-12-31)

Reproduce-first audit of the Phase 4 diff (6 defects confirmed by
script, all clear after): (1) USDC/USDT legs counted as meme dead
bags — cash-equivalent mints now skipped like SOL; (2) failed
score fetches retried every research pass and rewrote the store —
attempts now stamp last_attempt_at and throttle to the 900s
cadence on success and failure alike; (3) buy signals refetched
every pass per candidate — cached 300s per (store, candidate set,
window); (4) a wallet removed mid-fetch still journaled a tier
change — save now no-ops when the row is gone; (5) week-old
candidate scores kept signaling — scores older than 7d stop;
(6) one refresh could score all 20 wallets inside a worker cycle
— bounded to 5/pass, oldest-attempt first, 6s fetch timeout.
Plus: signals only fetched when the copy sleeve is active (not
paused/killed), duplicate wallet adds journal once, stored scores
sanitized on load (unknown tier / non-numeric expectancy reads as
no score), detector bool-expectancy guard. Suite 643 OK.

### Meme Phase 5 built: time-stop shadow evaluation (2026-12-31)

Executor now journals one-shot `MOONBAG_TIME_STOP_SHADOW` evidence
for stagnant moonbags: aged >=4h, currently underwater, still has
tokens, capital not recovered, and highest price never reached
1.5x entry. The row records age, current/highest multiples, and
hypothetical proceeds/net after the modelled exit haircut, plus
sanitized momentum/volume evidence from the worker's fresh scan.
Momentum/volume do not gate this slice; unknown age/entry/price
never fires. Governed ladder/trailing/stop exits are unchanged.
Persisted `time_stop_shadow_fired` / `time_stop_shadow_at` fields,
status exposure, Journal labelling/grouping, and the moonbag card
note make the shadow state visible without implying a real exit.
`test_time_stop_shadow.py` (6). Suite 649 OK.

### Phase 5 hardening: fail-closed shadow trigger + state-first journal (2026-12-31)

Reproduce-first audit of the Phase 5 diff (script-confirmed, all
clear after): (1) invalid highest prices (negative/NaN/zero/below
entry) defaulted to entry and could fire — highest must now be
finite and >= entry; (2) NaN/inf initial/recovered amounts poisoned
hypothetical PnL and oversized ints overflowed float conversion —
trigger validates a sanitized accounting snapshot (initial > 0,
recovered >= 0, 0 < remaining <= total) and suppresses non-finite
hypothetical totals; (3) a position with rungs fired / proceeds
banked could fire if its highest price was corrupt-low — now
blocked; (4) date-only entry timestamps aged from midnight — now
unknown-age, never fires; (5) negative 5m volume was recorded as
evidence — sanitizes to unknown; (6) one-shot flags flipped before
journal.log succeeded — now flip only after the write (direct path)
or after the worker's state save (production path, via
defer_shadow_journal + pending event, so a failed save retries
without duplicating rows); (7) the worker accepted NaN/inf scan
prices (NaN would sell ladder rungs at a NaN price) — finite-only
guard, and update_moonbag itself no-ops bad prices. API surfaces
legacy shadow defaults (False/"") instead of None. +11 tests
(time-stop hardening, worker save-ordering/finite-price, status
defaults). Suite 660 OK.

### Phase D2 built: futures panels + unattended daemon marking (2026-12-31)

Dashboard: new dedicated Futures page (`pages/Futures.jsx`, lazy
chunk) — OKX/Bitget-failover venue snapshot cards (mark, funding
rate/next funding, open interest, basis, per-field sources/errors),
open-position views from `futures_view` (mark, liquidation price +
distance/crossed flag, unrealized/est-net/funding), paper ticket
(instrument/side/leverage ≤3×/margin ≤$1,000 with client validation
mirroring engine guardrails), close + mark-now controls via new
`api.js` futures helpers, kill-switch-aware entry pause, and the
funding-costed evidence card (expectancy-first). Wired into sidebar
nav, ⌘K commands, mobile More sheet, and `?view=futures` deep links;
Expert's locked placeholder now navigates to the panels and Settings
copy/toggle now reads truthfully (panels live; governed futures
execution still locked — `SUPPORTED_TYPES` unchanged). Daemon:
`_tick_futures_paper` rides `run_daemon_tick` (even under kill
switch — manage-only, never opens): fetches snapshots only for
instruments with OPEN positions, throttled to 300s between attempts,
state-first `mark_positions` then journal per liquidation event
(per-event journal failures isolated), fully fail-soft so venue/state
errors can never fail the health-gated majors tick; summary rides the
tick return as `futures_paper`. Manual `/api/futures/paper/mark`
remains the explicit driver. `test_futures_d2.py` (6: liquidation,
funding accrual, no-open no-fetch, unavailable snapshot untouched,
fetch-failure fail-soft, throttle). Suite 666 OK. Live futures locked.

### D2 hardening: daemon clock/snapshot hygiene (2026-12-31)

Reproduce-first audit of the D2 diff (script-confirmed, all clear
after): (1) a NaN `now_ts` into `_tick_futures_paper` stamped the
throttle with NaN — comparisons then never throttled again — and
crashed inside the mark math; invalid/non-finite/bool clocks now
reject before any stamp or fetch; (2) a non-dict venue snapshot
surfaced in `mark_positions` as a misleading `AttributeError` with
`snapshot_failures=0` — now coerced to a counted failed snapshot.
Regression tests also pin the already-isolated paths: per-event
journal failure (liquidation state stays applied, failure counted),
state-load failure, and mark failure all remain fail-soft with no
raise into the tick. Futures page load now guards setState after
unmount. +5 tests. Suite 671 OK.

### Phase E built: feed gap-fillers E1–E3 (2026-12-31)

One branch, three slice commits (roadmap order E1→E2→E3), all
probe-gated: evidence/display only, nothing new wires into
`compute_signals` or risk law. **E1 news** (`collectors.py`):
RSS title+description+pubDate comprehension with boundary-aware
topic/asset regexes (the old substring match flagged "second" as
SEC regulation and never read descriptions), 72h freshness window
with stale/future-dated exclusion, cross-feed dedupe by link/title
with corroboration counts, per-feed trust priors explicitly labelled
editorial (not measured accuracy) — corroboration is the measured
part. All-feeds-down is now `value=None`/low ("unavailable") instead
of medium-confidence "quiet flow". `news.headlines` evidence carries
the scored top-8; `news.summary` keeps its count shape. **E2
derivatives depth**: Bitget v3 open-interest (base coin) and
liquidations shapes live-verified by probe on 2026-12-31 (real
payloads fetched); OKX liquidation-orders defensive and labelled
unverified-live (OKX blocks the sandbox probe — the Render feed
probe arbitrates). `aggregate_liquidations` sums notionals per side
over a window anchored at the newest sampled event. New evidence:
`derivative.open_interest_{btc,eth}` (per-venue USD, never summed)
and `derivative.liquidations_{btc,eth}` (side semantics labelled:
Bitget buy = long-liquidated per docs vs OKX sell = long-liquidated
forced order). Four new `probe_feeds.py` rows fail closed until
live shapes parse. Bitget venue OI now prefers the verified v3 path.
**E3 whales**: the radar invented direction from size alone
(>2,000 BTC "bullish cold storage", else "bearish exchange deposit")
with no entity labels in the free feed — removed. Alerts are now
`LARGE_TRANSFER_UNKNOWN_DIRECTION`/NEUTRAL with unlabeled addresses
(impact stays size-based); malformed/NaN payloads yield no alerts.
A labelled free whale source still has to pass the probe before any
majors signal may consume whale direction. Tests: news 7, derivatives
8, whale +3. Live trading remains locked.

### Phase E hardening: hostile-payload hygiene (2026-12-31)

Reproduce-first audit of the Phase E diff (script-confirmed, all
clear after): (1) `venues._f` crashed with `OverflowError` on
huge-int payload numbers (`10**400`) — a malformed venue field took
down parsers instead of degrading to None; (2) OKX liquidations
returned `shape_ok=True` for a non-empty payload with no `details`
anywhere, masking a shape change as real zero liquidations — now
fails closed (genuinely empty list stays a valid quiet sample);
(3) amount×price could overflow to an `inf` notional row — skipped;
liquidation `limit` params sanitized/clamped; (4) news `now_ts=NaN`
leaked NaN age/score into evidence values (strict-JSON illegal) —
invalid clocks now fall back to wall time (D2 lesson), and feeds
with DTD `<!ENTITY` definitions fail closed instead of expanding;
symbol-only titles ("!!!") no longer merge into one phantom story;
negative OKX open interest is unavailable, not data; (5) whale
radar crashed on huge-int `value` (uncaught `OverflowError` killed
`/api/whales`), accepted `inf` spot prices into `value_usd`, and a
negative threshold alerted on zero-value transfers — all sanitized
(finite checks, constructor threshold reset to the 1,000 BTC
default, finite value products). +11 tests. Suite 699 OK.

### Phase F1 built + F2 design doc (2026-12-31)

F1 (three slice commits): **API authentication** — remote
(non-loopback) `/api/*` GET/POST/DELETE now require the
`S3NTINEL_API_TOKEN` shared secret (`X-API-Token` or Bearer,
constant-time compare); loopback (dev/Vite proxy/tests) exempt;
unset token fails closed remotely rather than serving the journal
and controls to anyone who finds the URL. CORS allow-headers cover
the token headers; origin pinnable via `S3NTINEL_CORS_ORIGIN`.
Dashboard sends `VITE_S3NTINEL_API_TOKEN` when configured
(documented as owner-only shared secret, embedded in the bundle —
real accounts are F2). Dead `/api/report` deleted (404; had no
callers). **Manipulation defences**: confirmed candles previously
passed when both venues were stale together or carried the same
outlier tick — confirmation now also requires absolute bar
freshness (≤2 intervals) and no >25% single-bar outlier/non-finite
close, with `halt_reason` (single_source | disagreement |
stale_skew | stale_bar | outlier_bar) surfaced on snapshots and in
the daemon withheld-signal log; empty source frames degrade to
single-source instead of crashing. **Wash sanity**: token audits
gain `wash_suspect` (24h volume ≥100× liquidity + balanced 1h
flow), evidence-only and unscored pending shadow validation.
**Secrets re-audit**: `secret_scan` clean; only `.example` env
files tracked. **F2** is `docs/ACCOUNTS_AND_SHARING_DESIGN.md`
(accounts/auth evolution, per-user isolation architecture, Ghana
VASP checkpoint questions, spend plan, trigger-based build order) —
no code until the Day-90 alpha trigger + owner approval. Live
trading remains locked. ⚠️ Rollout: set `S3NTINEL_API_TOKEN` on
Render and `VITE_S3NTINEL_API_TOKEN` on Vercel, then redeploy both.

### Phase F hardening: auth/header + parameter hygiene (2026-12-31)

Reproduce-first audit of the F1 diff (script-confirmed, all clear
after): (1) a non-ASCII `X-API-Token` crashed `_is_authorized` with
`TypeError` (`compare_digest` rejects non-ASCII str) — an
attacker-controlled header must never crash the auth check; now
bytes-compared. IPv6-mapped loopback (`::ffff:127.0.0.1`) is
recognised as loopback again. (2) `fetch_confirmed_candles`
accepted garbage defence parameters: `now_ms="junk"` raised
`ValueError`, and `outlier_move_pct=NaN` silently disabled the
outlier halt (a +40% bar confirmed) — invalid thresholds now fall
back to module defaults, invalid `now_ms` to wall time. (3) The
audit's own huge-int-close test exposed a deeper layering bug:
`compute_indicators` ran unguarded before the guarded close
parsing, so one malformed frame crashed the whole confirmed fetch
— a source whose indicators cannot compute now drops out (other
source serves unconfirmed; both bad ⇒ `MarketDataUnavailable`),
and the cross-venue deviation block is exception-guarded fail-closed.
Wash-ratio overflow and string-input unknowns were already safe.
+7 tests. Suite 724 OK.

### Evidence review built: shadow accumulations vs promotion gates (2026-12-31)

Post-roadmap slice (owner-selected from the audit of what remained
buildable after Phase F): `execution/evidence_review.py` +
`GET /api/evidence-review` (fail-soft, read-only) + a card on the
Research page. One deterministic roll-up over journal rows per
system — meme gate (reusing `build_meme_gate_report`: 50 trades +
14 days + positive expectancy), research shadow sleeves (reusing
`sleeve_stats` + the existing kill/graduate rules incl.
checkpointed priors when the journal window scrolled), Phase-5
time-stop shadow (paired first-eventual-exit per token: mean
hypothetical-minus-eventual lifetime net), dev-sell advisory
(observation count + correlational paired governed exits),
futures paper (funding-costed `futures_evidence`), and wash
sanity (honestly `journaled: false` — scan flags aren't durable
rows yet, so no incidence is claimed). Verdicts are owner
recommendations only (`INSUFFICIENT_EVIDENCE` / `HOLD` /
`KILL_CANDIDATE` / `DECISION_READY`); nothing promotes or enforces
automatically (§2.10). Review thresholds for sections without an
owning constant use a labelled 20-sample judgement. Also folds in
the F1 API-token generation/rotation guidance into
`docs/RENDER_RUNTIME.md`'s owner checklist. +14 tests. Suite 738 OK.

### Evidence-review hardening (2026-12-31)

Reproduce-first audit of the evidence-review diff (all clear
after): (1) a corrupt gate-report shape (counters/expectancy as
list/str) crashed the whole report with `AttributeError` — now
dict-or-empty coercion, verdict stays honest-insufficient;
(2) an owner-killed sleeve with graduate-grade stats was presented
as `DECISION_READY` — killed status now takes precedence as
`KILL_CANDIDATE`; (3) tuple entry sequences were silently treated
as an empty journal — lists/tuples both accepted; (4) duplicate
time-stop shadow rows (legacy journal-retry shape) double-paired
against a single eventual exit, inflating samples — exact
duplicate shadows (token+timestamp+prices) now dedupe first, with
`duplicate_shadow_rows_skipped` in metrics. +4 tests. Suite 742 OK.

### Agentic definition + considered additions documented (2026-12-31)

Owner asked how "agentic" is understood and requested that the
chat and proposed solutions be documented: §12 now records the
working definition (perceive → remember → hypothesise → check →
challenge → risk-gated paper action → counterfactual reflection,
smarter = calibrated-by-outcomes) and a 10-item considered backlog
(probe-gated wider perception incl. meme-lane source audit,
cited case memory, typed tool registry, experiment loop,
counterfactual engine + agent scorecards, calibration/drift,
sidecar task queue, owner-in-the-loop UX, evaluation harness,
safety boundary) to weigh into S0–S5. Documentation only.


### Agentic S0 built + fake-trade journal pollution fixed (2026-12-31)

S0 shipped per §12 (inventory module + endpoint + role contracts +
citation validator; +12 tests). Owner-reported anomaly — every
trade reporting +$13.65 profit — traced to test pollution: the
moonbag lifecycle tests drive the real executor, whose
module-level journal appended deterministic fake Bonk trades
($10 stake, fixed 2.1x/3.5x/2.8x multiple path, hence identical
+$13.65 exits) into the tracked `engine/outputs/journal.jsonl`,
where the dashboard presented them as bot trades. Reproduced by
hashing the journal across one lifecycle test (5->6 exits), then
fixed: the six executor-driving test files now rebind
`executor.journal` to a temp file (existing isolation pattern),
the 15 committed fake rows were scrubbed, and the full suite no
longer appends any fake trades (hash-stable across those files).
Live worker pricing was audited clean (fresh scan per cycle,
finite-only). Suite 754 OK.

### S0 hardening (2026-12-31)

Reproduce-first audit of the S0 diff (all clear after): (1) NaN
claim values passed `validate_citations` — NaN comparisons are
always False, so the tolerance check never fired; (2) NaN
evidence records likewise passed; both now require finite values
on both sides (corrupt journal floats are the realistic source);
(3) `build_inventory` returned references to the module-level
contract structures, so a caller mutating the payload corrupted
the frozen contracts — now deep-copied. Worker-import side
effects audited clean (constants only at import). +2 tests.
Suite 756 OK.


### Agentic S1 built: shadow Reviewer (2026-12-31)

Per §12 step 3: fresh-context Reviewer in shadow on daemon +
paper-engine fused-APPROVE signals, verdicts journaled as
REVIEWER_SHADOW with citation/confidence validation; Mock
abstains; failures record UNAVAILABLE and never affect the tick;
zero behaviour change (integration-proven). +10 tests. Suite 766 OK.

### S1 hardening (2026-12-31)

Reproduce-first audit of the shadow-Reviewer diff (all clear
after): (1) garbage signal types ("BUY"/None/list) raised
ValueError/TypeError from the bundle's int coercion, breaking
the helper's never-raise contract — signals now coerce safely
to 0/FLAT; (2) signal 0 was mislabeled SELL_SHORT — now FLAT;
(3) malformed `cited_evidence_ids` shapes (bare string,
non-string entries, missing field) silently passed validation
with citations dropped — now `validator_ok=false`; (4) the
contradiction list was uncapped (10k records into one prompt) —
now capped at 50 records, non-list inputs treated as empty.
+3 tests. Suite 769 OK.


### S1 outcome evaluation built (2026-12-31)

Shadow verdicts now joinable to eventual trade PnL
(`evaluate_shadow_reviews`: FIFO symbol/strategy pairing,
validator-ok cohorts only, stamped closes excluded) with a
deterministic vetoes_help/no_signal/insufficient signal at a
labelled 10-per-cohort floor, surfaced as the evidence-review
`reviewer_shadow` section. Accumulating real rows on Render
(from merged S1) is now the long pole before S2 can be judged.
Decision-ready still only ever means owner-may-decide. +8 tests.
Suite 777 OK.

### S1-evaluation hardening (2026-12-31)

Reproduce-first audit of the evaluation diff (all clear after):
(1) numeric-string PnL on closes ("2.50") was coerced and paired —
now strict numeric-only, matching journal-stats discipline;
(2) lowercase reviewer decisions ("veto") counted as unavailable —
case-normalised in evaluator and summarizer; (3) the evidence
section reported samples as total joined, reading 20/20 while
INSUFFICIENT on a 19/1 cohort split — samples now report the
smaller cohort against the per-cohort floor, with total joined
kept in metrics. +2 tests. Suite 778 OK.

### Post-merge hardening sweep: journal tail-read + card guards (2027-01-01)

Coverage check first: every merged engine slice since Phase F
(#64 evidence review, #65 S0 + journal-pollution fix, #66 S1
shadow, #67 S1 evaluation) already carried a hardening pass.
The genuinely unhardened surface was (a) `read_journal_entries`,
which read and decoded the *entire* append-only journal on every
call just to keep the last N lines (43MB synthetic journal:
0.15–0.43s + full heap churn per endpoint hit, growing forever),
and (b) the Research-page Evidence Review card (PR #64, lint/
build-only verification). Fixes: journal reads now tail-read
from EOF in 64KB blocks with byte-identical last-N/corrupt-count
semantics, and `max_lines<=0` returns nothing instead of the
`[-0:]` slice trap returning the whole file; the card treats a
missing `review` payload as an honest error (was a silent empty
"ready"), guards sample counts, and spins during manual refresh.
+5 tests. Suite 783 OK; dashboard lint + build clean.

### Bugfix: /api/tokens/tracked 500 on Neon Decimal rows (2027-01-01)

Owner-reported live 500 (`GET /api/tokens/tracked`). Root cause:
the tracking tables' price/liquidity columns are NUMERIC, so
psycopg returns Decimal; `_row_to_record` passed them raw into
records, and `list_by_state`'s local backfill then crashed
`json.dumps` (Object of type Decimal is not JSON serializable) —
worst on fresh deploys where every starred record is Neon-only.
Existing tests missed it because the fake Neon stored floats.
Fix: `MemeTokenRecord.from_dict` (the single choke point for
Neon + local paths) now normalizes float/int/time fields and
list/dict shapes; backfill upserts in `get`/`list_by_state` are
guarded so a failed local save can never crash a read (the
registry's own docstring contract). Reproduced with a
Decimal-emulating fake Neon before fixing. +3 tests. Suite 786 OK.

### Decimal sweep: remaining Neon read paths hardened (2027-01-01)

Follow-up trace after the /api/tokens/tracked 500 (PR #69): every
Neon read path audited. tracking.py's three fetch sites all funnel
through `_row_to_record`→`from_dict` (fixed in #69); `get_table_
counts` returns COUNT ints; `get_engine_setting` is TEXT;
`/api/telemetry` never touches Neon rows; writers only adapt
values on the way in. One latent trap remained: `get_recent_ticks`
returned raw RealDictCursor rows (Decimal numerics + datetime
timestamps) with no production callers today — wired to any
endpoint it would 500 on json.dumps. It now coerces via a shared
`_json_safe` helper at the client boundary (Decimal→float,
datetime→ISO), and counts are int()-wrapped. Reproduced with a
Decimal/datetime fake cursor before fixing. +1 test. Suite 787 OK.

### Build batch: journal durability, S4 narration, backfill batching,
### #69/#70 audit (2027-01-01)

Four owner-approved items, built in dependency order:

1. **Journal durability wiring.** `sync_journal_file`/
   `record_journal_entry` existed with tests but zero production
   callers — every Render redeploy (ephemeral disk) silently
   wiped `journal.jsonl`, resetting trade history, the meme-gate
   evidence clock and S1 shadow cohorts. Sync now dedupes by
   sha256 content hash (`client_id` + partial unique index +
   `ON CONFLICT DO NOTHING`) instead of the old `COUNT(*)`
   offset, which refused to sync a restarted local file until
   it outgrew Neon's row count; the full row is stored in
   `details` so a new `restore_journal_file` rebuilds the local
   file exactly (union by hash, local rows always survive,
   atomic tmp+replace). Wiring: the worker's existing sync
   cycle pushes new rows every `MEME_TRACK_SYNC_SECONDS`;
   `render_entry` restores+pushes before any writer thread
   starts. Both best-effort/fail-quiet.
2. **S4 Reflector narration** — see the S4 subsection in §12.
3. **Tracking backfill batching.** `list_by_state` backfilled
   Neon records one by one, each doing a full local load +
   whole-file save — O(n²) on a populated Neon. New
   `_local_upsert_many` (one load, one save) mirrors
   `pull_from_neon`; merge semantics unchanged, backfill
   failure still never breaks listing.
4. **#69/#70 diff audit (reproduce-first).** Confirmed by probe:
   `Decimal('Infinity')` in an INT field crashed `from_dict`
   with uncaught `OverflowError` (`int()` OverflowError was not
   in the except tuple); float inf/NaN leaked through both
   normalizers into JSON as bare `Infinity`/`NaN` tokens that
   strict parsers (browsers) reject; tuple `milestones` from
   drivers were silently dropped to `[]`; `_dt(huge)` raised
   `OverflowError` in the Neon-write path. Fixes: `_as_float`
   finite-or-None, `_as_int` catches `OverflowError`, `_dt`
   guarded, tuple milestones preserved as lists, and neon
   `_json_safe` maps non-finite Decimal/float to `None`
   (recursing containers). +3 tests asserting strict-JSON
   cleanliness (`allow_nan=False`).

Suite 805+ OK (see commits). Live trading remains locked.

### Live verification + F1 auth-bypass fix + visible Agentic panel (2027-01-01)

Owner challenged visibility ("in the UI or just decorations?") —
answered by verifying the production deploy directly instead of
asserting from code:

- **Tracked endpoint:** `GET /api/tokens/tracked` returns 200
  with normalized data live — the #69 fix proven in production.
- **LLM:** `llm_api_key: true` in live env presence — the brain
  is a real provider (default DeepSeek), not the mock. S1/S4 are
  armed; both were simply starved (0 shadow reviews after 1 tick
  cycle; narration abstaining `no_closed_trades` because the
  journal was wiped at that deploy — first-run bootstrap of
  durability: archive empty, accumulation + 10-min syncs start
  immediately, restore proof arrives at the next deploy).
- **🔴 F1 bypass (serious):** all unauthenticated external reads
  succeeded despite a configured token. Root cause: the old
  `_is_authorized` checked loopback first, and behind Render's
  local proxy every client arrives as `127.0.0.1` — the exemption
  authorized the whole internet, POSTs included (execute keeps
  its separate approval-token check). Fix: a configured token is
  now required on **every** request, loopback included; loopback
  access remains only for the no-token local-dev case. Tests
  updated at logic + HTTP level (headerless loopback → 401);
  runbook gained a curl smoke check. **Owner action:** ensure
  `VITE_S3NTINEL_API_TOKEN` on Vercel matches `S3NTINEL_API_TOKEN`
  on Render (same value), else the dashboard 401s after deploy.
- **Agentic panel:** S0 inventory was API-only with zero
  dashboard usage — decoration from the owner's seat. The
  Research page now carries an "Agentic layer — S0–S4" card:
  live-wiring tiles (LLM key configured?, S1 reviews/vetoes/
  joined outcomes + verdict, S4 narration state) from
  system-health / evidence-review / reflection, the fused-brain
  failure mode + call sites + known gaps, and all 9 role
  contracts with failure modes. Every source fails soft
  independently; absence renders as unknown, never a guess.

Suite 806 OK; dashboard build + lint clean. Live trading locked.

### Hardening sweep of the auth fix + panel (same day)

Reproduce-first audit of the two diffs above found:

- **Set-but-blank token reopened the bypass.** `S3NTINEL_API_TOKEN`
  set to `""`/`"   "` stripped to empty and fell through to the
  loopback dev path — public behind Render's proxy. Now
  `_api_token_env_present()` distinguishes unset (local dev) from
  blank (misconfiguration → fail closed from every client).
  +2 tests; runbook documents unset-vs-blank.
- **Panel load could stall ~30s.** The card awaited
  `Promise.allSettled` over four sources, one of which (reflection)
  can block on a cold-cache LLM narration — freezing the whole
  panel including the fast inventory. The card now loads
  progressively: each source lands independently, tiles show
  their own reading state, and the refresh spinner derives from
  per-source pending flags. Agreement rate now renders at 1dp
  instead of raw float.

Accepted without change: the panel and EvidenceReviewCard each
fetch evidence-review (pattern-consistent; server journal reads
are EOF tail-reads); CORS `*` remains safe because the token gate
is now actually enforced; `/health` stays public by design (no
secrets in payload) as Render's health check requires it.

### Build-all batch: the full §12 remainder, UI-live (2027-01-01)

Owner directive after the #72 smoke test: "build and harden all."
Every item below shipped with tests AND a dashboard surface (the
anti-half-baked rule from the PR #72 grievance) — nothing in this
batch is API-only decoration. Live trading remains locked;
nothing here enlarges LLM authority (numbers code-written,
narration advisory, Mock abstains, enforcement owner-gated).

- **Wash-suspect journaling (#1 evidence):** the worker journals
  `WASH_SUSPECT` once per token per process; the evidence-review
  wash section aggregates distinct flagged tokens. Still
  `INSUFFICIENT_EVIDENCE` verdict — journaling is incidence, not
  enforcement.
- **Calibration scorecard (#6):** `brain/calibration.py` pairs
  symbol-carrying APPROVE BRAIN_REVIEW rows FIFO with later
  closes; buckets + gap; scored only at ≥30 paired outcomes.
  UI tile in the Agentic panel.
- **Cited case memory (#2):** `execution/case_memory.py` —
  similar setups with outcomes, cited by `symbol@closed_at`;
  reflection postmortems carry a "Similar past" line; queryable
  at `/api/agentic/cases`.
- **Safety boundary (#10):** `brain/safety.py` — untrusted-text
  sanitisation (delimiter-forgery + role-marker stripping;
  payload survives as delimited DATA by design) wired into the
  Reviewer bundle, plus `S3NTINEL_DISABLE_ROLES` per-role kill
  switches (reviewer/reflector/reporter/strategist abstain).
- **Typed tool registry (#3):** `brain/tools.py` — host-run
  tools (journal_stats, reflection_summary, case_memory,
  calibration, shadow_evaluation) with validated envelopes;
  catalog in the S0 inventory + panel.
- **Strategist miner (#4):** `brain/strategist.py` — LLM
  proposes ≤3 hypotheses/run over typed facts; numbers pinned
  via the S4 validators; detector coerced to the known registry;
  deduped; stored `proposed`. Owner adopt → ledger hypothesis
  (actor-stamped), reject → dropped. Nothing self-applies.
  Panel card with Adopt/Reject.
- **Sidecar task queue (#7):** `brain/tasks.py` — durable jobs
  (strategist_mine, daily_digest) executed by the worker sync
  cycle, never inline in handlers/ticks; idempotent enqueue;
  crash-stuck `running` resets with attempts cap; every
  transition persisted. Daily strategist mining auto-queued.
  Queue tile + `/api/agentic/tasks` GET/POST.
- **Reporter daily digest:** `brain/digest.py` — deterministic
  A2 numbers + pinned S4 narration, one `DAILY_DIGEST` journal
  row per UTC day (dedupe by journal scan), worker-triggered.
  Digest tile in the Agentic panel.
- **S2 advisory display:** `/api/status` joins the latest
  validator-sound shadow verdict onto the pending Co-Pilot
  signal, shown on Copilot cards labelled display-only/not
  enforced. `S3NTINEL_S2_ADVISORY=0` opts out. Enforcement
  remains S3 evidence/owner-gated; no gate reads the field.
- **Wider meme perception (#1):** presence fields from the same
  DexScreener payload (social-link count, website, image,
  boost, labels) + activity acceleration — evidence only,
  proven never scored (risk_score identical with/without).
  Link URLs counted, never fetched. Mention-velocity and
  creator-history need new sources: probe-gated, not wired.
- **Eval harness/S5 (#9):** `brain/evalharness.py` — per-role
  scorecard (existing evaluators unified) with evidence-floor
  gates + named blockers, and a labelled replay set
  (BRAIN_REVIEW→close cases). "Promotable" = floor met,
  advisory only. Scorecard block in the Agentic panel.
  Stated limit: bundles aren't journaled, so prompts can't be
  re-run offline yet.

### Listing watcher crying-wolf fix (2027-01-02, PR #75)

Owner screenshot: Journal flooded at the 00:18 deploy minute with
"New listing announcement detected" for OKX help articles ("How to
use Spot DCA bots on OKX", "How Deposit Bonuses work…"). Three
compounding defects, each reproduced before fixing: (1) the
classifier matched article-body prose ("now available", "listing")
— all 11 screenshot titles probed as `list` with a help-body
excerpt, `other` by title; kind is now decided on the title plus
short venue metadata, with a tutorial-title guard. (2) Every unseen
announcement was journaled as a listing detection regardless of
kind — journal/notifications now fire only for `list`/`delist`;
`other` stays in the candidate log, historical flood rows are
suppressed honestly by the notification builder and relabelled in
the Journal UI. (3) The seen-set lived only in the ephemeral
candidate log, so every deploy re-detected the whole feed page —
the watcher now seeds seen ids from the journal (Neon-restored).
Recorded as backlog #11: listing paper positions are still
ephemeral across deploys and need journal-replay recovery.
