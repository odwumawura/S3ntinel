# S3ntinel — factual brief for brand / logo work

Context gathered 2026-12-30 at the owner's request, for a designer or
agent exploring a rebrand. This document records facts about the
product, its name, its current visuals, and the formats the app
consumes. It intentionally contains no design direction — direction
decisions rest with the owner.

## 1. The product in fact

- **Name:** S3ntinel. Repository `odwumawura/S3ntinel`; live app at
  `https://s3ntinel.vercel.app`.
- **What it is:** a phone-first web terminal ("paper-trading cockpit")
  for a personal crypto-trading system. Today it runs entirely on
  simulated money (paper trading); live trading is locked in the code.
- **What a user does in it:** watches BTC/ETH/SOL charts with the
  engine's approve/dismiss suggestions; answers a "Needs your OK"
  queue; scans Solana meme tokens for safety before any buy; watches
  a rehearsal ledger for new exchange listings; reads a plain-English
  journal of everything the engine did and why; adjusts risk settings
  and operating modes; hits Panic / Stop-all controls.
- **Operating modes (product vocabulary):** Autonomous (engine acts
  inside risk rules), Co-Pilot (human approves each trade — the
  designed default), Expert (full cockpit: radar, manual paper entry,
  calculators, learning lab). Meme trades require human approval in
  every mode.
- **Who uses it:** the owner-operator today (based in Ghana, mostly
  on his phone). The documented trajectory is closed alpha
  (5–20 users) → ~1,000 users → enterprise. It is non-custodial by
  design: the system never holds user funds or exchange keys.
- **Companion channel:** Telegram — the engine sends alerts there,
  and a shared "tracked tokens" star registry is readable both in
  Telegram and in the web app.

## 2. Name and voice in use

- **Wordmark in the app header:** "S3NTINEL" in bold, letterspaced
  capitals. **In sentences:** "S3ntinel" ("Ask S3ntinel anything",
  "Watching the market for you").
- **Page title / manifest description:** "S3ntinel — Paper Trading
  Cockpit"; "Paper-trading sentinel — majors copilot, meme scanner,
  listing rehearsal."
- **Voice:** plain English throughout the interface; short calm
  sentences; empty states say so literally ("Empty means empty",
  "Nothing waiting"). Technical terms appear with an in-app glossary
  ("?" explanations for expectancy, slippage, funding, moonbag,
  shakedown). The interface does not use hype language.

## 3. Standing principles that touch brand work (from the charter)

Recorded in `PROJECT_CHARTER.md` and `docs/USER_INTENT.md`:

- **Real data only.** The UI never invents numbers; missing data
  renders as "unknown", never as a plausible figure. This is a core
  product law, visible in copy such as "Nothing is guessed."
- **Model anonymization.** The interface and Telegram messages never
  name the underlying AI model or provider (a charter UX law). The
  engine's reasoning is presented under the product's own voice.
- **Defensive posture.** The system is framed as protection-first:
  cross-checking 18 sources, parking in USDT when sources conflict,
  asymmetry over win rate. Safety controls (kill switch, panic exit,
  approval gates) are prominent, large, and plainly labelled.
- **Markets in view:** BTC/ETH/SOL spot majors, Solana meme coins,
  official exchange announcements. The audience is crypto-native,
  while the product's existing tone is closer to a calm instrument
  panel than to trading-casino aesthetics.
- **Regulatory care:** public materials treat live trading as gated
  and approval-locked; the app is positioned as rehearsal/paper until
  evidence gates pass.

## 4. Current visual state (pre-rebrand, 2026-12-30)

- **Overall:** dark "cockpit" theme. Background `#070a12` (ink),
  header bar `#090d16`, panels `#0b101c`–`#0e1626`, tracks `#0f172a`,
  hairline borders in slate tones. Primary text `#f1f5f9`.
- **Accents in use:** interactive/focus cyan `#22d3ee`; sky
  `#38bdf8`; violet→cyan gradient on the chat avatar circle.
- **Data colour semantics already learned by users:** green
  `#34d399` = up / profit / safe; rose `#fb7185` = down / loss /
  danger; amber = caution / paper-only; sky = entry line, rose =
  stop line on charts. These meanings appear consistently across
  charts, badges, and status text.
- **Current mark:** a shield outline in sky blue with a solid
  emerald dot centred, on a slate-900 (`#0f172a`) rounded square
  (`dashboard/public/icon.svg`). In December 2026 the same mark was
  rendered programmatically into the PNG icon set the app now ships
  (192 / 512 / maskable 512 / Apple 180 / favicon 32). It is
  placeholder-grade.
- **Avatar:** the chat panel shows a violet→cyan gradient circle
  carrying a generic bot glyph (Lucide `Bot`), not the shield mark.
- **Leftover artifact:** `dashboard/public/favicon.svg` is an
  unrelated purple template shape from the project scaffold; the
  served pages reference `icon.svg` instead.
- **Typography:** system sans stack, weights 400–900; section titles
  14px extrabold; micro-labels down to 10px uppercase with wide
  tracking.
- **Motion:** short opacity/colour transitions; numeric tickers
  update quietly; the only pulsing elements are armed destructive
  confirmations. `prefers-reduced-motion` disables animation.
- **Small-size reality:** the mark is displayed at 16–48px (browser
  tab, home screen) and the wordmark at ~17px height in the header.

## 5. Where brand values live in the code

So concepts can land without hunting:

- `dashboard/src/index.css` — `@theme` tokens (`--color-ink`,
  `--color-paper`, `--color-bar`, `--color-panel`, `--color-deep`,
  `--color-track`, `--color-axis`, `--color-focus`) plus scrollbar
  colours derived from the same palette.
- `dashboard/src/utils/tokens.js` — `CHART` palette for SVG charts
  (up/down/entry/stop/grid/cursor/focus/panel).
- `dashboard/src/components/ui.jsx` — shared `card`, `title`, `chip`,
  `btnPrimary`, `btnGhost` classes used across all pages.
- `dashboard/public/` — `icon.svg`, `icon-192.png`, `icon-512.png`,
  `icon-maskable-512.png`, `apple-touch-icon.png`, `favicon-32.png`,
  and `manifest.webmanifest` (`theme_color` / `background_color`
  currently `#070a12`).
- `dashboard/index.html` — page `<title>` and `theme-color` meta.

## 6. Formats the platforms consume (facts, not preferences)

- **Installed PWA (Android):** PNG icons at 192×192 and 512×512
  (`purpose: any`), plus a 512×512 `maskable` icon whose glyph sits
  within the central ~62% safe zone on a full-bleed background.
- **iOS home screen:** `apple-touch-icon` PNG at 180×180; iOS applies
  its own corner mask, and transparent regions render black, so
  icons for this slot are full-bleed.
- **Browser tab:** SVG favicon plus PNG 32×32 fallback.
- **Telegram:** the bot's profile photo is a square image; in
  practice the app icon is reused there.
- **In-app:** header wordmark (text-based today), 40px circular chat
  avatar, 68px progress rings with numerals.

## 7. Usage-environment facts

- Primary device class: phones (owner's screenshots are iPhone
  Safari; Android Chrome is the install target). Outdoor/sunlight
  readability matters to the owner; current body text is `#f1f5f9`
  on `#070a12`.
- Smallest rendered text is 10px; interactive elements respect
  44px minimum touch targets; focus rings use the cyan token.
- The app must remain legible fully offline-installed (PWA shell),
  with an animated eye/shield never required for comprehension.

## 8. References inside the repo

- `PROJECT_CHARTER.md` — product principles and UX laws.
- `docs/USER_INTENT.md` — what the owner has actually approved.
- `docs/UI_REDESIGN_SPEC.md` — design-system history and tokens.
- `README.md` — one-line positioning: "an asymmetric quantitative
  crypto trading engine, multi-dimensional intelligence desk, and
  non-custodial trading terminal."
- Live app for viewing current state: `https://s3ntinel.vercel.app`
  (owner can supply phone screenshots of any screen on request).

*End of facts. Direction is the owner's.*
