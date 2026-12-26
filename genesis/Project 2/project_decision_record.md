# Bitcoin research & Trader’s Companion
## Conversation recap, decision history, and handoff

This is a reconstruction of the substantive discussion and decisions, not a verbatim transcript. It distinguishes what we discussed, what you chose, what was built, and what remains unverified. Market figures below are historical project outputs, not current readings or recommendations.

### At a glance

We started by asking what Bitcoin crashes have in common, then tested whether those patterns could predict bottoms or support a profitable bot. The evidence favored monitoring and risk context over precise forecasts or automatic execution. You chose to build a read-only trader companion, then chose Telegram, all severities enabled, and GitHub Actions for alert delivery. The research and local agent were delivered; the alert rules were tested locally, but GitHub and Telegram delivery have not been verified end to end.

## 1. What can Bitcoin’s crash history tell us?

**Question.** Study past crashes, drawdowns, and recoveries to understand what can recur and how to recognize deteriorating conditions.

**What we produced.** [Crash report](bitcoin_crashes_report.html) and [research workbook](data/bitcoin_crash_data.xlsx), with supporting CSVs under `data/`.

**Decision.** Use historical episodes as base rates, not as a timetable. Similar drawdowns do not imply similar causes, depths, or recovery dates.

**Later correction.** The original report’s $50–55k framing for the 200-week moving average was stale. The project’s historical series put the average at about $62,470 on June 30, 2026, when BTC hit $58,526 (about 6.3% below it). A later saved briefing computed about $65,608. This supersedes the earlier suggestion that the average had not been tested. The original report was delivered before this correction; do not rely on it for that figure.

## 2. Can we predict the bottom, top, or next drawdown?

**Question.** Test how much predictive power the crash patterns actually have.

**Evidence.** In the calibration backtest, buy-and-hold returned 68.0% CAGR with an 83.4% maximum drawdown; the 200-day moving-average filter returned 65.1% CAGR with a 67.2% drawdown and improved Sharpe (1.21 vs. 1.12). Tested extensions above the 200-day average identified a top within three months only about 14–19% of the time. A five-cycle regression estimated about 51% for the next cycle’s drawdown, but its 95% prediction interval ran from roughly 21% to 81%. In one 27-episode sample, median further drawdown was 19.8%; eight episodes fell another 40% or more.

**Decision.** Use indicators for conditional risk context, not point forecasts. Treat tiny samples, broad intervals, and the difference between historical association and a causal signal as material limitations.

**Evidence files.** [Calibration report](forecast_limits_calibration.html); `scripts/predictive_power.py`, `scripts/walkforward.py`.

## 3. Could an automated trading bot be profitable, and how would we know?

**Question.** Separate profitability from win rate and test whether apparent performance survives fees, out-of-sample evaluation, and sizing risk.

**Evidence.** In one historical strategy comparison at 0.20% round-trip cost, the fixed 20/100 moving-average strategy showed 89.9% CAGR, Sharpe 1.34, and a 70.3% drawdown versus 81.0%, 1.14, and 84.9% for buy-and-hold. In a separate walk-forward comparison, the optimizer underperformed the fixed rule (36.5% vs. 58.8% CAGR). High-win-rate RSI and Bollinger examples had weak or negative returns. A random-walk control matched the best in-sample Sharpe in one parameter sweep. In the sizing simulation, winning 75% of trades still produced a median ending balance of 0.28× when losses were much larger than wins.

**Decision.** A promising backtest does not establish a deployable edge. Before risking capital, demand out-of-sample evidence, realistic fees and slippage, a simple benchmark, and survivable sizing. The project moved to decision support rather than order execution; that was a scope choice, not a finding that all bots fail.

**Evidence files.** [Bot feasibility report](trading_bot_feasibility.html); `scripts/strategy_tests.py`, `scripts/overfitting_demo.py`, `scripts/walkforward_bot.py`, `scripts/winrate_vs_edge.py`.

## 4. Build an agent that helps the trader make informed decisions

**Your question.** “Can we create an Agent that can have access to on-chain activities, news etc. and help the trader make informed decisions?”

**Design we adopted.** Read public market, on-chain, derivatives, sentiment, macro, and news data; show provenance, source health, changes, and contradictions. Default to **NO ACTION**. No orders, exchange credentials, holdings access, price predictions, or buy/sell instructions. The human decides; the decision journal records what they chose and why.

**What was built.** [Agent report](trader_companion_agent.html) and the runnable `agent/` package. `collectors.py` fetches inputs; `analysis.py` computes indicators and flags conflicts; `agent.py` writes the briefing; `journal.py` records decisions. The project recorded 18/18 inputs live on one run, not an uptime guarantee. OKX replaced blocked Binance/Bybit funding endpoints; Coinpaprika was wired as the fallback for rate-limited CoinGecko global data. The providers can disagree because their coverage and methodologies differ.

**Why contradictions matter.** The saved briefing flagged greed alongside a deep drawdown, weaker active addresses while price was above its 200-day average, and a U.S. 10-year yield above the earlier 5.01% calibration threshold. These are reasons to examine the evidence, not trade signals. The 5.01% calibration reference is distinct from the 5.50% alert setting. The same work caught the stale 200-week average in the crash report.

**Timestamp caution.** The archived briefing is labeled September 28, 2026, later than this session’s stated local date of September 23, 2026. Its values and source-health counts describe the saved artifact; they are not verified as current on September 23. Verify timestamps before using them in a time-sensitive decision.

## 5. Move from pulling briefings to receiving alerts

**Your choices.** Telegram for delivery; all severities enabled (`MIN_SEVERITY = "info"`); GitHub Actions so your machine does not have to stay on. “Immediately” means no severity-based waiting once a scheduled run detects an event, not real-time streaming. A crossing that reverses between polls can be missed.

**How the design evolved.** Alert on a crossing, not on a level that remains breached. Require a retreat beyond the re-arm band and apply a cooldown to limit repeats. Preserve previous readings and rule state between scheduled runs. The local engine reproduced one alert across five crossings around a threshold. The 2–3 week review period was a suggestion, not a user decision: start at full volume, review the journal, then decide whether to change routing.

| Severity | Rules as implemented |
|---|---|
| `act` (3) | Below June cycle low ($58,526); below 200-week average; drawdown deepens past −40% |
| `watch` (7) | Above $87,500; below 200-day average; above 200-week average; crowded-long funding around +0.05% per 8h; Fear & Greed at the high and low extremes (80 and 20); U.S. 10-year yield headwind at 5.50% |
| `info` (3) | Above 200-day average; funding flips negative; 10-year yield relief at 4.75% |

Custom price levels in the project configuration: $80k/$85k downside, $95k/$100k upside. The `act` label is a priority, not an instruction to trade. For comparator semantics, hysteresis, and cooldowns, `agent/alerts.py` is authoritative over abbreviated chat summaries.

**What was built and tested.** `agent/alerts.py`, `agent/config.py`, `agent/run_alerts.py`, the [setup guide](agent/SETUP.md), and `.github/workflows/alerts.yml`. Six local scenarios passed: normal conditions stay silent, breakout, threshold oscillation, cycle-low break plus fear, crowded funding plus greed, and yield headwind. A dry run sent nothing. Hardcoded sandbox paths and a duplicated cycle-low label were fixed. A daily digest guard was added; the earlier demonstration did not exercise a successful send during the digest window.

### Deployment status — corrections to the earlier handoff

- **Not live.** The workspace is not a Git repository. No remote push, secrets setup, GitHub manual run, or Telegram receipt was verified. The earlier wording “running on GitHub Actions” referred to the workflow being written, not to a deployed service.
- **Telegram formatting remains open.** The notifier still uses legacy Markdown. Digest and alert content have not been validated against Telegram’s parser. Prefer plain text or properly escaped markup and verify both a test message and a digest. Keep the token out of chat, source files, browser history, and logs.
- **Delivery and state are not yet robust.** The digest date is recorded before confirmed delivery, so a failed send can suppress retries. The workflow commits state and journal files back, but can mask a failed push; do not assume cooldown and re-arm survive across runners until two successive hosted runs prove it. Review what gets persisted so research logs or decision notes aren’t published unintentionally. Dry runs should be treated as non-sending, not necessarily non-mutating.
- **Cadence and costs.** The workflow requests 15-minute polling. The earlier hourly suggestion was a cost trade-off, not a change you selected. Minutes depend on plan, repository visibility, runner, and duration; check actual usage before leaving it on. GitHub scheduling can be late or skipped. The first manual workflow run should not be assumed to send a digest outside the configured window.
- **Before relying on it.** Fix formatting and failure handling; limit persisted files to required operational state; create the bot and store credentials directly in GitHub secrets; confirm a Telegram test; then verify state continuity and suppression of repeat alerts across hosted runs. Do not make a private project public just to save runner minutes.

## 6. AI capability and responsibility audit

**Your concern.** You asked which AI built what so you could assess capabilities and decide which parts of your project to delegate. You also said you do not like some AI handling certain aspects of your project.

| Component | Responsibility | Boundary |
|---|---|---|
| You | Set scope, select alert channel/severity/hosting, decide how to handle credentials and trading decisions | Final authority over deployment, secrets, and capital |
| Arena.ai agent | Authored research scripts, reports, application logic, and tests; interpreted results and proposed decisions | Authorship is not independent validation; summaries and code can contain errors |
| Sandbox | Executed scripts and tests and saved outputs | A run here does not prove hosted reliability; no background work continued between turns |
| Public data providers | Supplied market, on-chain, macro, derivatives, or news inputs | Coverage, timestamps, rate limits, and methodology vary |
| Python libraries | Calculated results from the authored logic and inputs, generated charts/workbooks | Correct arithmetic does not validate the model assumptions, data, or test design |
| GitHub Actions and Telegram | Intended scheduler and delivery channel | Configured in code, not proven live |

Examples worth retaining for capability assessment: the stale 200-week average and title duplication were real content bugs; the TVL key mismatch and sandbox-only paths were implementation bugs; chart overflow required rendering to catch; the deployment review revealed a difference between local logic tests and delivery guarantees. A useful delegation boundary is to have AI draft, test, and explain read-only tooling while you retain credentials, production approval, interpretation, and capital decisions.

## 7. Open decisions

1. **Deployment:** select repository visibility and polling cadence after reviewing privacy, persistence, and cost. No hosted launch was verified.
2. **Alert tuning:** keep full volume as chosen unless you change it; evaluate usefulness from the alert journal after a real trial.
3. **ETF flows:** proposed as a possible next data input, not approved or built in the work documented here.
4. **Published research:** carry the corrected 200-week average into any revision or redistribution of the original crash report.

The reports preserve the research detail; this document preserves why the project changed direction and where confidence stops.
