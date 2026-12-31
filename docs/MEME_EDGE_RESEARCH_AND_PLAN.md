# Meme Edge — Research Findings & Build Plan

**Status:** Owner-commissioned research, 2026-12-31. Originating
question (owner, verbatim): *"I need us to make the meme fully
functional and complete... we need to research ways people make
profit from meme... Because they really do and if a lot of people
can do it then its not luck alone right???"*

**Short answer:** Correct — repeatable profit exists, but it is
not from sniping speed or picking "the next 100x." It concentrates
in a small set of documented mechanics: ruthless selectivity,
structural early position, tiny sizing, and laddered exits. Most
wallets lose; the profitable minority is disciplined, not lucky.
This document records the findings, audits S3ntinel's meme lane
against them, and lays out the phased plan we agreed (Phase 1
shipped as PR #54; Phases 2–4 below are the remaining build).

**Standing constraints (unchanged by this plan):** paper-only
until evidence gates + written owner approval; expectancy over
win rate; governed meme entries keep the human approval token
(USER_INTENT §2.11); Autonomous meme caps unchanged until owner
raises them on evidence; Mem3rade untouched; one PR per slice.

---

## 1. Findings

### 1.1 Base rates — most wallets lose, and viral recipes fail honest tests

- Studies of on-chain data consistently find **85–90% of meme
  wallets end with negative PnL** [1]. Dune data cited by
  CoinGecko puts wallets that ever realized >$10k profit at ~0.04%
  of 13.8M cumulative Pump.fun wallets [2].
- CoinGecko/Dune monthly tracking (realized PnL only): the
  majority of active traders lost money every month from Apr 2024
  through Dec 2025, bottoming at **30.1% profitable in Jun 2025**
  (3.65M of 5.22M wallets lost) [2][3]. The share then reversed —
  50.1% Jan 2026 → **73.3% Apr 2026** (2.30M of 3.14M wallets) —
  but gains were overwhelmingly small: 65.1% of wallets made
  $1–$500; only 5.4% cleared $1,000 [3]. Caveat: realized PnL
  excludes bagholders who never sold, so true profitability
  including unrealized losses is lower [3].
- A viral sniper-bot recipe (claimed 83% win rate, $38→$6,432)
  was re-tested on four weeks of data with fixed rules and costs
  counted: **all 56 variants lost money** (−8.6%/trade for the
  original rule; measured win rate 23.8%). Buying *every* coin at
  launch lost −4.0%/trade; buying at random moments −4.4% [4].
  A separate field test of 3,505 real-money AI memecoin vaults
  over three weeks: median outcome 0.49× starting money, only 16%
  in profit [4].
- The 2026 turnaround is attributed to survivors winning through
  *"selectivity and discipline rather than volume: fewer trades,
  pre-set exits, and ruthless screening rather than faster
  clicking"* [2].

### 1.2 Where the money concentrates — structure beats luck

- **Devs and their bundles dominate.** Bitquery's accounting of
  Pump.fun launches through Jun 2026 (profit after fees, on the
  portion sold): devs+bundles **+$579M**, devs without bundles
  +$84.3M, **snipers only +$31.5M**, unlinked early buyers +$22.7M.
  25,882 sniper wallets spent $440M for that $31.5M; the top-10
  sniper wallets took $6.7M of it. Dev wallets were in block 0 of
  21% of launches; dev+bundle wallets came out ahead together on
  71% of bundled launches [5]. Pump.fun's 1.25% fee per side
  (2.5% round trip) plus network fees/tips is a real tax on speed
  strategies [5].
- **Winners are structurally positioned, not random.** In a
  6,000-coin on-chain study, "winner" traders were creators in
  19.2% of cases and snipers in 16.0%, vs 4.4%/3.3% for normal
  traders and 0.8%/1.0% for losers. Winners **avoid crowded,
  manipulated, high-profile coins** and select smaller,
  earlier-stage projects. ~84% of projects have sniper bots;
  ~24% of creators use "rat" (concealed pre-accumulation) bots.
  Creators averaged +$104/project absent rat bots (+$161 with);
  wash trading (~4% of projects) added ~$432 to creator profit
  [6].
- Slot-0 (same-block) sniping anecdote, single-source: blind
  sniping ≈10% win rate; with dev-buy and bonding-curve filters
  ≈45% [7]. Treat as directional: filters transform outcomes;
  speed alone does not.

### 1.3 The documented profitable playbook

1. **Selectivity first.** Profitable wallets enter only ~5–10%
   of evaluated tokens, in the first hours of a token's life,
   before the social push. Screening criteria: initial liquidity
   depth, developer wallet behavior, token distribution (holder
   concentration), early social/volume signals [1].
2. **Sizing for expectancy.** 0.25–1% of stack per trade (or
   1–5% of a deliberately small meme budget), max-open-positions
   caps, daily loss limits (e.g., stop after −3R) [8][9].
   Realistic win rate 35–45%; average winners run +80–300% while
   average losers lose −30–60% — positive expectancy comes from
   payoff asymmetry, not hit rate [1][2]. Worked example from
   practitioner literature: 60% losers at −20%, 35% mild winners
   at +30%, 5% at 6× → strongly positive over 100 trades at 1%
   risk [8].
3. **Laddered exits — "the exit is where the edge lives"** [2].
   Write the invalidation condition and profit-taking ladder
   *before* committing capital: e.g., recover principal at 2×
   (sell ~50%), scale out at 3×/5×/10×, let a remainder moonbag
   ride a trailing stop [2][9][10]. Selling everything at the
   first 2× caps the rare winner that pays for all losers;
   diamond-handing to a mythical 100× usually round-trips —
   ladders balance both [9]. Winners sell into strength (green
   candles, high volume), not all-at-once [1][8].
4. **Fast loser cuts + time stops.** Auto-cut at −20–30% or on
   red flags (dev minting, insider dumps); exit stagnant coins
   whose volume decays with no catalyst [8].
5. **Verify the exit before the entry.** Liquidity deep enough
   to leave in minutes without catastrophic slippage; watch for
   concentrated insiders/snipers who will hit the same exit door
   [8][9]. Attention/narrative decay is measured in hours — buy
   the inflection, not the confirmation, with predetermined
   exits [2][8].

### 1.4 What does *not* work

- Buying every launch / copying viral bot recipes (all variants
  lost under honest costs) [4].
- Volume without filters, or speed without screening [2][4].
- Holding everything for 100× (forfeits banked gains; most
  tokens never reach the rung) [9].
- Ignoring costs: fees, slippage, failed/dead positions, and
  unsold bags as losses flip many "profitable" ledgers negative
  [4][5].

---

## 2. Audit — S3ntinel meme lane vs the playbook

| Playbook element | Documented practice | S3ntinel today | Status |
|---|---|---|---|
| Contract safety audit | Sell-sim/honeypot, authorities, dangerous extensions | Jupiter sell-sim (unknown/unverified penalized +70), mint & freeze authority, Token-2022 danger, exit price-impact — scored 0–100 → SAFE ≤25 / CAUTION ≤50 / RISKY ≤75 / CRITICAL_RUG | **Have** |
| Selectivity | Enter ~5–10% of evaluated | Hunter gates (honeypot out, risk ≤35, liq ≥$8k) + SAFE-only display/auto (risk ≤25, liq ≥$10k); prepare blocks high rug risk | **Have** (+ $2M MC ceiling, Phase 2) |
| Candidate sourcing | Creation/early-stage screening | DexScreener boosted + latest profiles, plus Phase 3 pump.fun creation feed (minutes-early polling, not slot-0) | **Have** (Phase 3); shadow evidence accumulating |
| Holder/bundle screening | Distribution checks; avoid insider-concentrated launches | top10-holder % and creator holdings probed into risk score; Phase 2 adds >30% hard gate (auto) + governed warning; no bundle-clustering probe yet | **Have** (auto gate, Phase 2); bundle proxy deferred → Phase 3 |
| Entry timing | First hours, narrative inflection | Bonding-curve/migration detectors exist (fail-closed, shadow sleeves; MC floor $50k, liq floor $20k, 5m buy/vol floors, −15% 1h falling-knife guard); governed entries still post-boost | **Partial** → Phase 3 |
| Momentum confirmation | Volume/buy-pressure surge | `compute_momentum` (1h/6h/24h trend, volume pace, buy pressure) ranks the profit hunt; detectors gate 5m flow in shadow; Phase 2 requires ≥0 for auto-entry | **Have** (auto confirmation, Phase 2) |
| Sizing & daily limits | 0.25–1% per shot, daily loss stop | Autonomous hard caps (≤$10/trade, ≤3/day, $30 day exposure, $20 realized-loss cap, one open); governed stakes human-chosen | **Have** (autonomous), partial (governed) |
| Laddered exits | 2× principal → scale 3–10× → trail | Ladder v2 (Phase 1): 50% @2×, 10% @5×, 10% @10×, final 30% trails 20% band; −25% hard stop pre-arm | **Have** (Phase 1) |
| Time stop | Exit stagnant/decaying coins | Phase 5 shadow trigger (≥4h, underwater, never past 1.5×) journals hypothetical proceeds; governed exits unchanged | **Have** (shadow evidence accumulating) |
| Dev-dump defense | Watch creator/insider sells | C4 watch-wallet advisory (Telegram + journal, never auto-exit) | **Have** (advisory) |
| Smart-money signals | Follow persistent winners | Phase 4 tracker: scored owner watchlist (dead-bag-adjusted expectancy), candidate buys mirrored into copy_trade shadow sleeve | **Have** (shadow evidence accumulating); auto-harvest deferred |
| Evidence loop | Measure expectancy after costs | Meme gate report (expectancy-first), research-plane shadow sleeves, journaled law stamps | **Have** |

Also fixed in Phase 1 audit: at exactly 2×, haircut proceeds can
land cents under stake, so the old law's trailing stop never
armed and a doubled winner could ride back to the −25% stop.
Trailing now arms when the 2× rung fires.

---

## 3. The plan (phased, as discussed)

### Phase 1 — Exit ladder v2 ✅ Done (PR #54)

- 2× rung unchanged (sell 50% of original — principal extraction
  doctrine kept); **5×/10× rungs added** (10% of original each);
  final 30% trails the 20% band.
- `recovered_usd` cumulative across rungs; `capital_recovered`
  flips when cumulative banked ≥ stake.
- Trailing arms at the 2× rung (flaw fix above); −25% hard stop
  until armed.
- Per-rung journal (`MOONBAG_CAPITAL_RECOVERED`, new
  `MOONBAG_TRANCHE_SOLD`) + notification; entry rows stamp
  `exit_law: moonbag-ladder-v2`; legacy open positions migrate.

### Phase 2 — Entry eligibility v2 ✅ Built (bounds + governed warnings)

**Goal:** governed + autonomous entries only take coins in the
documented sweet spot — smaller, earlier, less manipulated.
Owner decisions recorded (§4): order 2→3→4→5, $2M ceiling,
>30% holder gate, governed warns / autonomous blocks, PR #39
approval split unchanged.

Built:
- **Market-cap ceiling $2M** on the autonomous lane (hard
  refuse → human card); governed lane shows the reason as a
  warning at the approval gate.
- **Holder-concentration hard gate**: top-10 >30% refuses
  autonomous entries (governed warns). Unknown MC / holder /
  momentum also refuse autonomous (fail-closed, detector ethos).
- **Momentum confirmation**: autonomous entries require
  `momentum_score ≥ 0` — never auto-enter a dumping token.
- Refusals journal `MEME_AUTO_REFUSED_ELIGIBILITY` (reasons +
  measured checks) so thresholds tune on recorded evidence;
  entry rows stamp `eligibility_eligible`.
- Implementation: pure `assess_eligibility` shared by the worker
  (auto lane) and `prepare_snipe` (governed warnings); dashboard
  approval card renders the warnings.

Deferred within Phase 2: **bundle-proxy scoring** — true bundle
detection needs holder-graph/cluster data the scanner does not
probe today. Phase 3's creation feed does not carry it either
(no holder graph in creation payloads), so it remains deferred
until a holder-graph probe exists — no invented proxy.
Threshold tuning follows the shadow-evidence loop:
refusal/entry outcomes are journaled for exactly this.

### Phase 3 — Early detection widening ✅ Built (feed + shadow wiring)

**Goal:** see coins at creation/graduation inflection, not after
paid promotion (DexScreener boosted/latest sources are
already-late by construction).

Built:
- **Creation feed**: newest pump.fun creations (still on the
  bonding curve) join the profit-hunt audit pool — top-6 boosted
  + up to 6 creations, deduped — behind the same safety gates,
  with a lower creation liquidity floor ($2,500: bonding curves
  start near zero; micro-size exits stay feasible).
- **Research wiring**: `hunt_early_candidates` audits up to 6
  more creations (excluding addresses already audited as governed
  gems this cycle) and feeds them — with the governed gems —
  into the bonding-curve/migration shadow detectors every
  research pass. Honeypots excluded; governed lane never
  consumes the early list directly.
- **Latency honesty (recorded, not marketed)**: this is polling
  plus DexScreener indexing lag — minutes-early, *not* slot-0
  sniping. The audit still decides; most brand-new coins fail it.
  The claimed edge remains filters + exits, not speed.
- Dashboard hunt rows chip pairs younger than 1h as `new · Nm`.

Evidence gate (in progress by design): shadow sleeves now
accumulate bonding/migration expectancy on early-sourced
candidates vs the boosted-sourced control lane (after the C2
fill-cost model); promotion decisions follow that data.

Still deferred: **bundle-proxy scoring** — the creation payload
carries no holder graph, and the scanner's RugCheck probes are
unchanged, so no honest bundle signal exists yet. Revisit when
a holder-graph source is probed (Phase 4 wallet work may
provide it).

### Phase 4 — Smart-money shadow evidence ✅ Built (tracker + shadow copy)

**Goal:** learn from wallets with *persistent realized* profit
before copying anything.

Built (`modes/sniper/smartmoney.py`):
- **Wallet tracker + scoring**: owner-watchlisted Solana wallets
  (Research page panel, engine-side store) scored from Helius
  history reusing the devwatch feed — FIFO-matched realized PnL
  in SOL after a 3.5% copy-cost haircut, ≥20 closed round trips
  before any tier verdict, **dead bags deducted in full** in the
  adjusted expectancy the tier gate runs on (Bitquery "unsold =
  worthless" convention [5]). Tiers: candidate /
  unproven_dead_bags / negative / insufficient_evidence. Unknown
  legs (no legible swap SOL leg, failed txs, ambiguous multi-mint
  swaps) are skipped, never guessed; no Helius key ⇒ inert.
- **Shadow-copy**: recent buys (30m window) by candidate-tier
  wallets flag matching candidates in the worker research pass;
  the `copy_trade` detector (now registered; hypothesis
  startable from the Research page) admits them behind the usual
  research hard floors. Copy entries journal the wallet + its
  expectancy as evidence. Sleeve results answer "do their
  entries precede our wins?" with the standard kill/graduate
  rules.
- Promotion to any governed use only through the §12 gates —
  nothing here touches governed lanes.

Deferred honestly: **auto-harvest** of candidate wallets from
successful tokens' holder sets (v1 sourcing is the owner's
watchlist — copying insiders/top holders uncritically would be
adverse selection, so harvest waits until scoring proves out on
seeded wallets). Bundle-proxy still deferred (no holder graph);
a harvest slice would need that probe first. Helius payload
shapes are parsed defensively from the same fields devwatch
already relies on; live-key verification happens on Render.

### Phase 5 — Time-stop shadow evaluation ✅ Built (shadow only)

**Goal:** identify stagnant moonbags without changing governed
exits until evidence supports enforcement.

Built (`MoonbagSniperExecutor.update_moonbag`): after ladder /
trailing evaluation, an open position journals a one-shot
`MOONBAG_TIME_STOP_SHADOW` row when it is at least 4h old,
currently underwater, still has remaining tokens, has not
recovered capital, and never progressed to 1.5× entry. The row
records age, current/highest multiples, hypothetical proceeds
and net PnL after the modelled exit haircut, plus fresh-scan
momentum/volume when available. Momentum/volume are evidence
only in this slice and never gate the trigger; unknown age,
entry, or price never fires.

The position remains open and the ladder/stop law still governs
the real exit. Persisted `time_stop_shadow_fired` /
`time_stop_shadow_at` make the evidence one-shot per position,
including legacy positions defaulting to not-fired. Enforcement
is a later evidence-gated decision: compare hypothetical shadow
exits with eventual real exits before promoting the time stop.
Owner confirmed the 2→3→4→5 order on 2026-12-31.

Hardening (post-build audit): the trigger fails closed on corrupt
state — non-finite/below-entry highest price, invalid initial /
recovered / token amounts, remaining > total, any fired rung or
banked proceeds, and date-only entry timestamps never fire. The
hypothetical math uses a sanitized numeric snapshot and suppresses
non-finite totals; negative volume evidence sanitizes to unknown.
The worker ignores non-finite scan prices and journals the shadow
row only after the state save (one-shot flags flip only after a
successful journal write on the direct path), so a failed save
retries cleanly instead of duplicating evidence.

---

## 4. Owner decisions (recorded 2026-12-31, in chat)

1. **Phase order: 2 → 3 → 4 → 5** (eligibility → detection →
   smart-money → time-stop).
2. **Autonomous MC ceiling: $2M** (hard refuse above; governed
   lane unaffected except warnings).
3. **Governed lane: warn, human decides** (recommended option).
   Autonomous approval split unchanged (PR #39 caps): the auto
   lane already enters paper memes with no wait inside caps, and
   Phase 2 adds refusals-not-waits to it. Widening auto scope
   (higher caps/broader shapes) is revisited only with Phase 2
   shadow evidence — owner chose "keep split, revisit with
   evidence" over widen-now and over tighten-everything.
4. **Holder gate: top-10 >30% refuses autonomous entries**
   (governed warns). Unknown concentration/momentum/MC also
   refuses autonomous (fail-closed); governed warns.
5. Time-stop stays Phase 5 per the order in (1).

## 5. Parked threads — do not lose (owner directive 2026-12-31)

- **Phase D2 — futures UI panels + unattended daemon-tick mark
  wiring**: parked after D1 (PR #44) "after current slices";
  resumes when owner directs. Futures paper engine + APIs are
  live; the dashboard panels and hands-free mark loop are not.
- **C5 / Mem3rade**: parked by owner ("we will come to it
  later") — do not retire, alter, or depend on it.
- **PR #50 chat height**: merged; owner full-screen visual
  confirmation on device still pending (JS-measured card height;
  check when next on phone).

---

## Sources

1. WalletFinder — "Meme Coin Trading: How Smart Wallets Make
   Consistent Profits" — https://walletfinder.ai/blog/meme-coin-trading-strategy-smart-wallets
2. Repyl (Substack) — "Memecoin Trading Strategy: Market
   Structure, Platforms, and How Top Traders Actually Profit" —
   https://repyl.substack.com/p/memecoin-trading-strategy-market
3. Bitget News (CoinGecko/Dune data) — "Pump.fun Traders Are
   Finally Making Money" — https://www.bitget.com/news/detail/12560605404343
4. Turkawka — "Why memecoin sniper bots don't work" (zenko.report)
   — https://turkawka.substack.com/p/why-memecoin-sniper-bots-dont-work
5. Bitquery — "Pump.fun Devs' Bundles Made $579M+, Snipers Just
   $31.5M" — https://bitquery.io/investigations/pump-fun-snipers-bundles
6. Academic study (6,000 Pump.fun coins) — "Decompose Market
   Manipulation Strategies" —
   https://www.scribd.com/document/979144869/Decompose-Market-Manipulation-Strategies-Evidence-from-On-chain-Meme-Coin-Market
7. zostaff (X, anecdotal) — "How I Reverse-Engineered pump.fun's
   V3 API and Built 7 Trading Bots" —
   https://x.com/zostaff/status/2118753789935051124
8. XBankAng — "How One Trader Turns $100 Into Memecoin Millions"
   (practitioner playbook) —
   https://blogs.xbankang.com/how-one-trader-turns-100-into-memecoin-millions/
9. PnlPro Encyclopedia — "Meme Coin Risk Management and Exits" —
   https://pnlpro.fit/encyclopedia/meme-coins/meme-coin-risk-and-exits/
10. Banana Gun — "Can You Make Money Trading Meme Coins? What the
    Numbers Say" — https://bananagun.io/blog/can-you-make-money-trading-meme-coins
