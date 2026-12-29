# UI/UX Redesign Spec — Truth Map First

> **Status:** DRAFT for owner approval (2026-12-29). No UI *redesign* code
> until approved; the D2 hunt-fallback gate shipped ahead of UI-1. Sequence decision (owner, 2026-12-29): **truth map + spec first,
> then shell redesign, then features into the new shell, cosmetic polish last.**
>
> Intent refs: `USER_INTENT.md` #13 (enterprise-grade UI, Binance
> Lite/Expert-style mode UX as inspiration), #21 (keep existing UI levels,
> mapped to Autonomous/Co-Pilot/Expert), #23 (built sniper/dashboard kept
> under owner rules); M1 real-data law (`MILESTONE_PLAN.md`); prior UX audit
> `UX_AND_HOSTING_GUIDE.md` §3; behavioral spec
> `TRADER_PSYCHOLOGY_AND_UX_RESEARCH.md`.

## 1. Truth map (audited 2026-12-29, commit `c648380`)

Classification legend:

| Tag | Meaning |
|---|---|
| **LIVE** | Real engine API data, correctly reflects engine truth |
| **PAPER-LIVE** | Real simulated-trading data (paper engine) |
| **SEEDED** | Hardcoded demo values in `App.jsx` initial state |
| **BROWSER-DIRECT** | Dashboard fetches public APIs itself, bypassing the engine |
| **SIMULATED** | Educational/interactive mock with no engine data |
| **STUB** | Control exists but has no engine effect yet |
| **BACKEND-ONLY** | Engine endpoint/feature exists, dashboard never calls it |
| **NOT BUILT** | No engine implementation |

### 1.1 Screen inventory (`dashboard/src/App.jsx`, 3,063 lines, ~30 `useState`)

| Surface | Data source | Class |
|---|---|---|
| Header: BTC price pill | Browser-direct Bitget v2 tickers → CoinGecko fallback | **BROWSER-DIRECT** |
| Header: Neon pill + inspector modal | Static instructions text (+ console.neon.tech link) | Static |
| Header: Cloud Runner pill + status modal | Static 24/7-runner copy (predates Render tick + failover) | Static/stale |
| Header: execution-mode badge/button | `/api/status`, `/api/execution-mode` | LIVE (engine-owned, correctly guarded) |
| Market selector (Spot/Futures/Memes) | Local state; Futures = `activeMarket` only | Spot LIVE-ish; **Futures STUB** |
| Autonomy selector (Lite/Copilot/Expert) | `/api/operating-mode` + localStorage mirror | LIVE |
| Type toggles (spot/futures/meme) | `/api/operating-mode`; futures tooltip admits "preference stored, not yet executable" | Spot/meme LIVE; **futures STUB** |
| Pace selector | Local state (`tradingPace`) | **STUB** (no engine call found) |
| Signal Proximity Radar + volume gate | `/api/status` fields | LIVE |
| Kill-switch banner + panic/rearm | `/api/panic-exit`, `/api/rearm` | LIVE |
| **Lite mode**: strategy presets, risk sliders | Preset buttons local; sliders `/api/risk/config` | Sliders LIVE; presets partial |
| **Co-Pilot mode**: pending signal card, active position card | `/api/copilot/approve|dismiss`, `/api/status` | PAPER-LIVE |
| **Expert mode**: 18-source radar matrix (5 quadrants) | `/api/status` + seeded `telemetry` defaults | SEEDED until engine answers |
| Expert: equity curve chart | Seeded/local derivation | SEEDED-partial |
| Expert: contradiction matrix, strategy report | Local state | Partial |
| Expert: strategy sandbox/backtest | `/api/backtest/custom` | LIVE (paper backtest) |
| Expert: whale radar | `/api/whales` over **seeded** 1,850 BTC alert | SEEDED initial |
| Expert: funding-carry harvester | Seeded `carryStats` ($20 capital, 0.018% funding); `/api/funding-carry/simulate` never called | **SEEDED + BACKEND-ONLY endpoint** |
| Expert: learning lab | Seeded `learningState`; POST toggle/adopt/reset called, GET/analyze/reject never | SEEDED initial; M8 governance **NOT BUILT** |
| Expert: activity journal | `/api/journal` over 1 seeded entry | SEEDED initial |
| **Sniper mode**: 2× Moonbag walkthrough wizard | Price-multiplier slider, client-side math | SIMULATED (teaching aid) |
| Sniper: address scan + audit card | `/api/sniper/scan`; DexScreener browser fallback | LIVE + BROWSER-DIRECT fallback |
| Sniper: hunted tokens radar | `/api/sniper/hunt` over **3 seeded tokens** | SEEDED initial |
| Sniper: approve/execute, moonbag card | `/api/sniper/approve|execute` | PAPER-LIVE |
| Sniper FAQ modal, Handbook page | Static text (`Handbook.jsx`, 216 lines) | Static |
| Fear & Greed widget | Browser-direct alternative.me over seeded `{value:12}` | BROWSER-DIRECT + SEEDED |

Polling: one 6 s `setInterval(fetchLiveState)` re-fetches status, watchlist,
risk config, whales, journal — plus browser-direct price/FNG calls each cycle.

### 1.2 Engine endpoints the dashboard never calls (BACKEND-ONLY)

`/api/listing-watch/status`, `/api/listing-watch/report` (whole M6 surface),
`/api/meme/gate` (M5 criteria), `/api/journal/summary`, `/api/report`,
`/api/telemetry`, `/api/expert/manual-entry`, `/api/funding-carry/simulate`,
`/api/brain/learning`, `/api/brain/learning/analyze`,
`/api/brain/learning/reject`. (30 distinct engine paths; dashboard uses 19.)

Also unreachable from web UI: the Telegram tracked-tokens registry
(`modes/sniper/tracking.py`) — **no read API exists at all**, so the
"Tracked Tokens" view recommended in `UX_AND_HOSTING_GUIDE.md` §3.1 was
never built on either side.

### 1.3 Not built (no engine implementation)

- **M7 futures paper loop** — UI futures selectors/toggles are preference
  storage only. Blocked on owner §4.2 (venue, leverage caps).
- **M8 governed learning** — proposal queue with owner approve/reject does
  not exist; today's lab toggles the pre-M8 learner directly.
- **M9 API authentication** — every write endpoint is unauthenticated
  (acceptable single-operator paper today; blocks sharing, per plan).
- **M10 accounts/per-user settings** — design-only by plan.
- **System-health view** — feed-health rows (`docs/FEED_HEALTH.md`), majors
  tick ages, and failover decision exist as data/logs but have no UI
  anywhere. (Owner felt this blind spot directly on 2026-12-29.)

### 1.4 Code-health findings

- **F1 Monolith:** one 3,063-line component; the §3.4 split recommended in
  the UX guide was never done. Every feature lands in one file.
- **F2 Seeded data everywhere:** hunted tokens, whale alert, carry stats,
  telemetry, FNG=12, journal entry, sniper audit (BONK preset). M1's
  "honest loading/empty/offline states" is only partially honored — seeds
  render before/without engine answers.
- **F3 Browser-direct market data:** BTC price + FNG come from public APIs
  in the browser, so the header can disagree with the engine's own truth
  and cache. Engine must be the single source.
- **F4 Invisible subsystems:** listing epoch, meme gate, tick/failover,
  feed health — all backend-only (§1.2/§1.3).
- **F5 Dead weight:** `App.css` is unmodified Vite-template CSS
  (`.counter/.hero`, react.svg); Vercel `api/hunt.js` was an orphaned
  duplicate surface (dashboard only called the Render engine) — now
  gated (D2).
- **F6 Styling drift:** design tokens exist in `index.css` (`--bg-dark`
  etc.) but components hardcode hex (`bg-[#090d16]`) throughout.
- **F7 Stale labels:** watcher status still reports `phase: SHADOW_M6_1`
  after M6.2 shipped; Cloud Runner modal predates the Render-resident tick.
- **F8 No dashboard tests:** only `api/hunt.test.js` exists; the React app
  has lint (`oxlint`) + build checks only.

## 2. Redesign proposal

### 2.1 Principles (non-negotiable, from intent + M1)

1. **Real-data law:** no seeded market/portfolio values, ever. Missing data
   renders as explicit *unknown* with source + age, never a plausible fake.
2. **Engine is the only truth:** the browser calls our engine API only
   (no exchange/public-API fetches client-side). Prices, FNG, DexScreener
   enrichment come through engine endpoints or not at all.
3. **Every view answers three questions instantly:** What mode am I in
   (engine-owned, paper ceiling visible)? Is the engine live and how fresh?
   What needs my decision right now?
4. **Mobile/Telegram-deep-link first:** `?tab=` links from Telegram must
   keep working (backward-compatible routing), ≥44 px touch targets,
   sticky actions on sniper/listing flows.
5. **Server enforces, UI explains:** hiding a control is never the security
   mechanism (USER_INTENT §6 gate 7); stub controls render disabled *with
   the reason* ("Futures paper arrives in M7"), not faked.
6. **Mode as lens, not pages:** operating mode switches emphasis inside one
   IA (Autonomous = status + risk; Co-Pilot = decision queue; Expert =
   full cockpit density) per the psychology spec's mode language.

### 2.2 Information architecture

Persistent chrome (every view): brand · **engine ONLINE/OFFLINE + last-tick
age (incl. majors_tick + failover state)** · execution ceiling chip
(PAPER, engine-owned) · operating-mode switcher · kill switch · capital
shield. Replaces today's per-mode duplication.

| View | Contents (all engine-fed) | Endpoints |
|---|---|---|
| **Overview** | Decision queue (pending Co-Pilot), positions, wallet/shield, signal proximity, tick/failover ribbon, listing-epoch mini-status, meme-gate progress | `/api/status` (incl. `majors_tick`), listing-watch/status, meme/gate |
| **Majors** | Co-Pilot/active cards; Expert cockpit (radar matrix, equity, contradictions, sandbox, whales, carry) — density by mode lens | status, copilot/*, backtest/custom, whales, funding-carry/simulate |
| **Memes** | Scan/audit/approve/execute, moonbag, **hunt results (no seeds)**, **tracked tokens**, meme-gate criteria card | sniper/*, meme/gate, *new tracked read API* |
| **Listing Watch** | Enabled/venues/last poll, candidate counts, paper positions, judge report (`NOT_STARTED→PASS\|KILLED`, `pilot_blocked` badge always visible) | listing-watch/status+report |
| **Journal & Reports** | Filterable timeline, summary stats, `/api/report` download/view, gate criteria progress | journal, journal/summary, report |
| **Learning** (inside Majors, D1) | Learner state + insights; **M8 proposal-queue slot** (empty-state until M8), promoted to own view at M8 | brain/learning* |
| **System** | Feed-health rows (`docs/FEED_HEALTH.md` data via new read endpoint), worker ages, failover decision/reason, env-presence checklist (names only, never values) | *new system endpoint* |
| **Settings** | Operating mode, enabled types (futures disabled-with-reason until M7), risk sliders/presets, execution-mode request, pace (wire or remove — see D3) | operating-mode, risk/config, execution-mode |

Handbook → contextual `?` help per view + keep the long-form page linked
from help affordances (UX guide §3.9). The Moonbag walkthrough stays but is
labeled **Simulator — teaching aid, no orders** and visually quarantined
from live controls (today it sits inside the sniper flow).

### 2.3 Front-end architecture (Phase 1 deliverable)

```
dashboard/src/
  main.jsx            # mount, router-lite (?tab= compat)
  App.jsx             # shell only: chrome + view switch (<~300 lines)
  api/client.js       # single fetch wrapper: base URL, timeouts, error taxonomy
  api/useEngine.js    # polling hooks: status (6s), per-view queries, freshness ages
  views/Overview.jsx  Majors.jsx  Memes.jsx  ListingWatch.jsx
        Journal.jsx   Learning.jsx  System.jsx  Settings.jsx
  components/         # StateView (skeleton/empty/offline/error/stale), cards,
                      # ModeChip, FreshnessBadge, KillSwitch, badges, sliders
  Handbook.jsx        # retained, linked from help
```
State rules: queries keyed by endpoint; every component renders one of
loading / empty / offline / error / stale(age) via `StateView`; numbers
use tabular figures; no component invents defaults for engine-owned fields.

### 2.4 Small engine additions required (read-only, paper-safe)

1. `GET /api/system/health` — aggregate: majors_tick status, worker ages,
   last feed-health rows (from probe module state/file), failover-relevant
   ages, env **presence** booleans (DATABASE_URL, LLM, Telegram).
2. `GET /api/tokens/tracked` — read-only mirror of the Telegram registry
   (`tracking.py`): address, symbol, multiple, milestones, star/skip state.
3. Fix stale `phase` label in listing-watch status (cosmetic truth).
Out of scope for UI phases: auth (M9), any write beyond existing endpoints,
the `hunt.js` fallback gate (D2, implemented).

### 2.5 Migration sequence (each = one PR, CI green, preview-verified)

| PR | Scope | Acceptance |
|---|---|---|
| UI-1 | Shell split + `api/client` + polling hooks + chrome (mode/tick/failover/freshness) + delete template CSS; **zero visual redesign** | Builds/lints; `?tab=` links intact; engine-offline shows explicit OFFLINE, no seeds anywhere |
| UI-2 | Overview + System views (tick/failover/feed-health/env-presence) incl. engine read endpoints §2.4.1 | Owner can answer "is Render ticking? did failover fire?" from browser alone |
| UI-3 | Listing Watch + Memes completion: judge report, gate card, tracked tokens (§2.4.2), unseeded hunt; Moonbag sim quarantined/labeled | M6 epoch fully observable; no SEEDED content remains |
| UI-4 | Majors/Expert + Journal/Reports + Learning views on shared components; futures selectors honestly disabled-with-reason | Expert sections engine-fed only; journal filters + summary live |
| UI-5 | Settings + design-token sweep (replace hex sprawl), a11y pass (focus, aria, ≥44px), handbook-help linking | Token audit grep clean; keyboard-only smoke pass |
| (later) | M7 futures view, M8 proposal queue — features land in the new shell | Per milestone specs |

Tests: keep `oxlint` + build; add `node --test` unit tests for the API
client/state hooks with mocked fetch (pattern follows `api/hunt.test.js`),
plus a grep-guard test/script asserting no seeded market values
(no `price_usd:` literals, no default FNG) in `dashboard/src`.

### 2.6 Non-goals

No new engine features in UI-1…UI-5 except §2.4 read endpoints; no auth
(M9/M10); no rebrand beyond token cleanup; no live-trading enablement UI
beyond the existing guarded execution-mode request; Telegram bot UX
unchanged.

## 3. Decisions

Agent recommendations recorded 2026-12-29 (owner asked for recommendations;
lock in by merging this PR, object to any line):

- **D1 IA — Fold Learning into Majors (7 views).** Overview, Majors
  (incl. learning panel), Memes, Listing Watch, Journal & Reports,
  System, Settings. Journal stays separate (audit evidence ≠ status).
  Learning becomes its own view only when M8's proposal queue lands;
  build it as a separable component from day one.
- **D2 — `hunt.js` becomes a gated fallback (owner-amended
  2026-12-29; implemented ahead of UI-1).** Engine `/api/sniper/hunt`
  is primary. `api/hunt.js` probes Render `/health` first
  (`RENDER_HEALTH_URL` env on Vercel, default the public service URL,
  4 s timeout): reachable (200/503) → `503 ENGINE_ONLINE`, zero hunt
  upstream calls; unreachable (incl. free-tier sleep) → hunts, payload
  marked `fallback:true`. Dashboard calls it **only** when the engine
  hunt fetch fails/non-OK; a healthy-but-empty engine result is
  respected. Execution always requires the engine (discovery only).
  Duplicates caused audit bugs B6/B8 — one canonical copy stays, gated.
- **D3 — Remove the pace selector.** No intent/milestone defines pace
  semantics; inventing engine behavior to justify a toggle is fake
  feature work. Mode + types + risk sliders are the control surface.
- **D4 — Keep the Moonbag simulator, labeled + quarantined**
  ("SIMULATOR — teaching aid, no orders", visually separated from
  Execute). UI-3 must verify its math against the executor's actual
  2× moonbag rules; drift ⇒ fix or cut.
- **D5 — Engine-only truth.** Browser-direct BTC price/FNG removed;
  header values come from the engine or render explicit *unknown*
  (real-data law, F3).

## Appendix — endpoint coverage (30 distinct engine paths, dashboard use)

Used (19): status, watchlist, sniper/hunt, sniper/scan, sniper/approve,
sniper/execute, risk/config (GET+POST), whales, journal, copilot/approve,
copilot/dismiss, panic-exit, rearm, execution-mode, operating-mode,
brain/learning/toggle|adopt|reset, backtest/custom.
Unused (11): listing-watch/status, listing-watch/report, meme/gate,
journal/summary, report, telemetry, expert/manual-entry,
funding-carry/simulate, brain/learning, brain/learning/analyze,
brain/learning/reject.
