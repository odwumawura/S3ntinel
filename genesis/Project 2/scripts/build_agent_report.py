import os, re, html
def svg(p, cls="chart"):
    s=open(p).read(); s=s[s.find("<svg"):]
    s=re.sub(r'<svg([^>]*?)width="[\d.]+pt" height="[\d.]+pt"', r'<svg\1', s, count=1)
    return s.replace("<svg ", f'<svg class="{cls}" preserveAspectRatio="xMidYMid meet" ', 1)
C={k:svg(f"charts/{v}") for k,v in {"lv":"agent1_levels.svg","ar":"agent2_architecture.svg"}.items()}
BRIEF=html.escape(open("agent/journal/first_live_briefing.txt").read().strip())

CSS = """
:root{--bg:#0b0f18;--panel:#141b29;--panel2:#1a2334;--line:#243149;--fg:#e8edf7;--mut:#94a1b8;
--red:#ff4d5e;--orange:#ff9f43;--green:#25c685;--blue:#4d9fff;--pur:#b07cff;--yel:#ffd93d}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);
font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;line-height:1.65}
.wrap{max-width:1120px;margin:0 auto;padding:34px 22px 90px}
h1{font-size:clamp(25px,4vw,38px);line-height:1.16;margin:0 0 10px;letter-spacing:-.6px}
h2{font-size:clamp(19px,2.5vw,26px);margin:58px 0 6px;letter-spacing:-.3px;line-height:1.25}
h3{font-size:16.5px;margin:28px 0 8px}
.kicker{color:var(--pur);font-weight:700;letter-spacing:2.2px;font-size:11.5px;text-transform:uppercase}
.sub{color:var(--mut);font-size:15px;margin:0 0 24px}
p{margin:13px 0} li{margin:8px 0} b{color:#fff}
code{background:#1d2740;padding:2px 6px;border-radius:5px;font-size:13px;color:#cfe0ff;
font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
pre{background:#0d1420;border:1px solid var(--line);border-radius:10px;padding:15px 17px;overflow-x:auto;
font-size:12.2px;line-height:1.5;color:#cfe0ff;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;
white-space:pre-wrap;word-break:break-word}
.answer{background:linear-gradient(180deg,#16203180,#141b2900);border:1px solid var(--line);
border-left:3px solid var(--pur);border-radius:12px;padding:20px 22px;margin:24px 0}
.answer h3{margin:0 0 6px}
.answer p{color:#dfe6f3;font-size:15px;margin:9px 0}
.card{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px;margin:22px 0;overflow:hidden}
.chart{width:100%;height:auto;display:block}
.cap{color:var(--mut);font-size:12.8px;margin:10px 2px 0}
table{width:100%;border-collapse:collapse;margin:16px 0;font-size:13.6px}
th{text-align:left;background:var(--panel2);color:#cdd7e8;font-weight:700;padding:11px 12px;
border-bottom:1px solid var(--line);font-size:11.5px;text-transform:uppercase;letter-spacing:.7px}
td{padding:11px 12px;border-bottom:1px solid #1d2740;vertical-align:top}
tr:hover td{background:#16203180}
.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;font-weight:700}
.scroll{overflow-x:auto}
.pill{display:inline-block;padding:2px 9px;border-radius:99px;font-size:11px;font-weight:700;white-space:nowrap}
.p-red{background:#ff4d5e22;color:var(--red);border:1px solid #ff4d5e44}
.p-or{background:#ff9f4322;color:var(--orange);border:1px solid #ff9f4344}
.p-gr{background:#25c68522;color:var(--green);border:1px solid #25c68544}
.p-bl{background:#4d9fff22;color:var(--blue);border:1px solid #4d9fff44}
.note{background:#1a233480;border:1px solid var(--line);border-radius:12px;padding:15px 17px;
font-size:13.6px;color:var(--mut);margin:20px 0}
.warn{border-left:3px solid var(--orange)} .bad{border-left:3px solid var(--red)} .good{border-left:3px solid var(--green)}
.tag{font-size:11.5px;color:var(--mut);font-weight:600}
.two{display:grid;grid-template-columns:1fr 1fr;gap:16px}
@media(max-width:760px){.two{grid-template-columns:1fr}}
.foot{margin-top:64px;padding-top:22px;border-top:1px solid var(--line);color:var(--mut);font-size:12.4px}
.steps{list-style:none;padding:0;counter-reset:s}
.steps li{counter-increment:s;position:relative;padding-left:46px;margin:18px 0;color:#dfe6f3}
.steps li::before{content:counter(s);position:absolute;left:0;top:-1px;width:31px;height:31px;
background:var(--panel2);border:1px solid var(--line);border-radius:9px;color:var(--pur);
font-weight:800;display:flex;align-items:center;justify-content:center;font-size:13.5px}
.live{background:#0d1420;border:1px solid #25c68544;border-left:3px solid var(--green);border-radius:10px;
padding:16px 18px;overflow-x:auto}
.live pre{background:none;border:0;padding:0;font-size:11.6px;line-height:1.62;color:#bfe8d4}
"""

HTML = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>A trader's companion agent — design, working build, and honest limits</title>
<style>{CSS}</style></head><body><div class="wrap">

<div class="kicker">System design + working build · 28 Sep 2026</div>
<h1>A trader's companion agent<br><span style="color:var(--mut);font-weight:400;font-size:.72em">that does the heavy lifting instead of making the decision</span></h1>
<p class="sub">You're right that autonomy isn't the valuable part. I built the version that is:
<code>agent/</code> in this workspace, collecting <b>18 live sources</b> on every run, and it produced the
briefing at the bottom of this page. It also caught a real error in my own earlier analysis on its
<b>first run</b> — which turned out to be the best possible argument for building it.</p>

<div class="answer">
<h3>The design decision that matters most</h3>
<p><b>This agent is read-only, by choice.</b> It collects, normalises, synthesises, and hands you a briefing.
It never places an order, never holds keys, never issues a buy/sell signal, and never predicts price.
The default output is literally the sentence <i>"DEFAULT RECOMMENDATION: NO ACTION."</i></p>
<p>That's not timidity — it's the correct boundary. Everything from the earlier studies says the
prediction layer is where this fails: signals are weak, backtests overfit, and position sizing decides
survival. But the <b>awareness</b> layer is where it succeeds. A human trader's real edge is attention,
and no human can watch 18 sources across on-chain, derivatives, macro, news and prediction markets
simultaneously. That's the gap worth closing.</p>
<p><b>Where I'd stop on the autonomy ladder:</b> L1 (briefing) and L2 (alerting). Going further is only
justified after a long paper-trading record, and the last rung — live execution — is where the earlier
tests show the money actually gets lost.</p>
</div>

<h2>1 · The autonomy ladder</h2>
<p>"Build an agent" is underspecified. Here's the ladder, with an honest verdict on each rung. The key
insight: <b>the first three rungs add capability without adding new ways to lose money.</b></p>

<div class="scroll"><table>
<tr><th>Rung</th><th>What it does</th><th>Risk</th><th>What it buys you</th><th>Verdict</th></tr>
<tr><td><b>L0 · Observer</b></td><td>Collects and displays data; you interpret</td><td>None — read-only</td><td>Saves 30–60 min/day of tab-checking</td><td><span class="pill p-gr">Build it</span></td></tr>
<tr><td><b>L1 · Briefer</b></td><td>Adds synthesis: signals, regime, base rates, conflicts</td><td>None — read-only</td><td>Turns data into situational awareness</td><td><span class="pill p-gr">Build it — this page</span></td></tr>
<tr><td><b>L2 · Alerter</b></td><td>Pushes notifications only on threshold crossings</td><td>Low — could cause over-trading if noisy</td><td>Removes the need to watch at all</td><td><span class="pill p-bl">Best value-per-hour</span></td></tr>
<tr><td><b>L3 · Paper trader</b></td><td>Logs signals and simulates fills, zero real money</td><td>None financially</td><td><b>The only honest way to test an idea</b></td><td><span class="pill p-or">Essential before L4</span></td></tr>
<tr><td><b>L4 · Live execution</b></td><td>Places real orders at real size</td><td>Severe — ruin is permanent</td><td>Execution speed you don't need on daily bars</td><td><span class="pill p-red">Where it breaks</span></td></tr>
</table></div>

<div class="note warn"><b>Why L4 is where it breaks.</b> From the bot feasibility study: a strategy with a
genuine 55% edge, bet at 5× the optimal size, was wiped out in <b>100% of 20,000 simulations</b>. The signal
was fine. The sizing killed it. An autonomous agent has no better information about position sizing than
you do — and it has no fear, which is exactly the wrong trait when leverage is involved. L4 doesn't fail
because agents can't trade. It fails because <b>execution is not the bottleneck</b> for anyone trading
on daily bars.</div>

<h2>2 · How it's actually wired</h2>
<div class="card">{C['ar']}
<p class="cap">The five layers, the human boundary, and the autonomy ladder. Red boxes are things the
agent is explicitly forbidden to do.</p></div>

<h3>The five layers</h3>
<ol class="steps">
<li><b>Collect.</b> 18 sources, all free and public — no paid feed required. On-chain (blockchain.info
charts, mempool.space fees and difficulty), market structure (Bitstamp, CoinGecko, Coinpaprika, DefiLlama
TVL), derivatives (OKX perpetual funding), sentiment (Fear &amp; Greed, Polymarket implied odds), macro
(DXY, 10-year yield, SPY, gold), and news (5 RSS feeds, ~122 headlines per run, auto-classified into
7 themes).</li>
<li><b>Normalise into Evidence objects.</b> Every fact carries: a machine key, a human label, the raw value,
a formatted display, <b>the source URL</b>, a timestamp, a family, a confidence level, and a plain-English
note. <b>No fact enters the system without provenance.</b> This is the layer that makes the whole thing
auditable — you can always ask "where did that number come from?" and get an answer.</li>
<li><b>Synthesise.</b> Signals recomputed live (drawdown, distance to 200-day and 200-week MAs, realised
vol, cycle position). A regime classifier. Base rates recomputed against 5,516 days. The two pieces I'd
call the actual product: the <b>contradiction engine</b> and <b>change detection</b>.</li>
<li><b>Brief.</b> One page, fixed structure, always ending in a source-health check.</li>
<li><b>Human.</b> You decide. The journal records why.</li>
</ol>

<h2>3 · The two features that justify the whole thing</h2>

<h3>The contradiction engine</h3>
<p>An agent that only aggregates data gives you <i>more</i> to read. An agent that tells you which
signals <b>disagree with each other</b> gives you less. This is the part I'd defend hardest.</p>
<p>On the very first live run it flagged three genuine conflicts:</p>
<div class="live">
<pre>! sentiment.fng vs market.drawdown
    Fear &amp; Greed reads 74 (greed) while BTC sits -33.2% below its all-time high.
    Why it matters: Greed in a deep drawdown usually means leverage is rebuilding — that is
    the precondition for the next liquidation cascade, not a bullish confirmation.
    Resolution: Weight positioning data over the sentiment survey. Watch funding and open interest.

! onchain.active_addresses vs price
    Active addresses are down -19.7% over 30 days while price is above its 200-day average.
    Why it matters: Rallies without network usage have historically been driven by financial
    flows (ETF, leverage) rather than organic demand — more fragile to a flow reversal.
    Resolution: Check ETF flows; if the rally is flow-driven, monitor flow data as the primary risk gauge.

! macro.ust10y vs risk assets
    US 10-year yield at 5.215% is above the ~5.01% level flagged in earlier analysis as a BTC
    headwind threshold.
    Why it matters: Bitcoin pays no yield, so rising risk-free rates compete directly for capital.
    Resolution: Treat a sustained move above ~5.0-5.2% as an active headwind until it reverses.</pre>
</div>
<p>Those three contradictions are more useful than any single metric in the evidence table. Notice what
they have in common: <b>each one describes a rally that isn't supported by what's underneath it.</b> Price
is up 42% off the June low, but network usage is falling, sentiment is already greedy, and the risk-free
rate is at a level that historically pulled capital out. Any one of those alone is noise. Together, they
are a coherent picture — and that picture is <i>not</i> the one the price chart is telling.</p>

<h3>Change detection</h3>
<p>The agent stores every snapshot and diffs against the previous run. On the second run it reported
<code>Price: $83,362 -> $83,345</code>. Boring — and that's correct. The value isn't in reporting movement,
it's in <b>not</b> reporting it: sub-0.5% price moves are suppressed, so when the feed says
<i>"nothing material changed,"</i> that's a real finding worth acting on. And when something crosses a
threshold, it says exactly what crossed and by how much.</p>

<h2>4 · It found a real error in my earlier analysis</h2>
<p>This is the part I didn't expect, and it's the honest case for the whole project.</p>
<p>In the first report I wrote that the next bottom would be <b>"$50,000–$55,000, the 200-week moving
average, a zone that has not been tested this cycle."</b> When the agent computed the 200-week MA live
it returned <b>$65,608</b> — nowhere near $50–55k. So I went back to the raw data:</p>

<div class="scroll"><table>
<tr><th>Date</th><th class="num">BTC price</th><th class="num">200-week MA</th><th class="num">Price vs the line</th></tr>
<tr><td>6 Oct 2025 <span class="tag">cycle peak</span></td><td class="num">$124,728</td><td class="num">$53,450</td><td class="num pos">+133.4%</td></tr>
<tr><td>31 Dec 2025</td><td class="num">$87,496</td><td class="num">$56,829</td><td class="num pos">+54.0%</td></tr>
<tr><td>31 Mar 2026</td><td class="num">$68,215</td><td class="num">$59,293</td><td class="num pos">+15.0%</td></tr>
<tr><td><b>30 Jun 2026 <span class="tag">cycle low</span></b></td><td class="num">$58,526</td><td class="num">$62,470</td><td class="num neg"><b>−6.3%</b></td></tr>
<tr><td>31 Aug 2026</td><td class="num">$78,571</td><td class="num">$64,549</td><td class="num pos">+21.7%</td></tr>
<tr><td><b>today</b></td><td class="num">$83,358</td><td class="num">$65,608</td><td class="num pos">+27.1%</td></tr>
</table></div>

<div class="note bad"><b>Two corrections to my earlier work.</b>
<br><br><b>1. The line is rising, and analysts were quoting stale levels.</b> The 200-week MA sits at
$65.6k today. It passed through $50–55k in <i>early 2025</i>. The analysts I quoted in the first report —
"bottom $50,000–$55,000, aligns with the 200-week moving average" — were repeating a level that had
already moved up by $10–15k. <b>I passed that through without checking it against the data.</b> That's a
citation failure, and it's exactly the kind of thing a live-computing agent catches and a static report
cannot.
<br><br><b>2. The zone was not untested — and my thesis was weaker than I presented it.</b> Price <b>broke
below</b> the 200-week MA on 24 June 2026 and stayed below it for weeks. I said it "has not been tested."
It was tested, it broke, and then price <b>reclaimed</b> it in mid-August. That changes the read
materially: a failed breakdown that recovers is a classic bear-market-ending signal, and it makes the
bull case stronger than I described, not weaker.</div>

<div class="card">{C['lv']}
<p class="cap">The correction, visualised. Shaded red: the June 2026 period when price was below the
200-week MA — the break and reclaim my first report missed.</p></div>

<p>I'd rather show you this than quietly fix it. The error is instructive in three ways:
<b>(a)</b> a static report decays — the numbers move even when the analysis doesn't;
<b>(b)</b> citing an analyst's claimed level without verifying it against raw data is how errors propagate;
<b>(c)</b> the fix is not "try harder next time," it's "compute it live every time." Which is the argument
for the agent, made by the agent.</p>

<h2>5 · The live briefing it produced</h2>
<p>This is unedited output from the working build, run today. Not a mockup.</p>
<div class="live"><pre>{BRIEF}</pre></div>

<h3>What's in that briefing and why</h3>
<div class="scroll"><table>
<tr><th>Section</th><th>Why it exists</th></tr>
<tr><td>Headline state + regime</td><td>Answer "where are we?" in one line, before any detail.</td></tr>
<tr><td>What changed since last run</td><td>The single most important section. Situational awareness is mostly about <i>deltas</i>, not levels.</td></tr>
<tr><td>Alerts by severity</td><td>act / watch / info. Anything that isn't actionable is explicitly labelled as not actionable.</td></tr>
<tr><td>Key levels, computed live</td><td>The 200-week MA, 200-day MA, cycle low and breakout level — all recomputed, never hardcoded. This is the section that caught my error.</td></tr>
<tr><td>Contradictions</td><td>Where the evidence disagrees with itself, with a proposed resolution.</td></tr>
<tr><td>Base rates for this state</td><td>29 comparable historical episodes. Frequency statistics, labelled as such, with the small-sample caveat attached.</td></tr>
<tr><td>Evidence table with sources</td><td>Every number traceable. Includes data caveats — e.g. blockchain.info's USD volume estimate is flagged as noisy.</td></tr>
<tr><td>Source health</td><td>Reports <code>18/18 live</code>. An agent that silently degrades is worse than no agent.</td></tr>
<tr><td>Default: NO ACTION</td><td>Explicit anti-signal. Prevents the briefing from becoming a reason to trade.</td></tr>
</table></div>

<h2>6 · Engineering reality: the parts that actually took work</h2>
<p>None of the difficulty was in the AI part. It was all plumbing, and anyone building this will hit
the same four walls:</p>
<div class="two">
<div class="note warn"><b>Rate limits are the norm, not the exception.</b> CoinGecko's <code>/global</code>
endpoint 429'd immediately. The fix wasn't retrying harder — it was a TTL cache per source, plus a
<b>fallback provider</b> (Coinpaprika) so the metric survives when the primary fails. The agent now reports
which provider answered and downgrades its confidence when using the fallback.</div>
<div class="note warn"><b>Sources lie in different units.</b> blockchain.info returns hash rate in
TH/s, not H/s or EH/s. My first run reported <i>"1 EH/s"</i> for a network running at 964 EH/s — a
factor-of-1000 error that would have been invisible in a chart. Every collector now has an explicit
unit assertion.</div>
</div>
<div class="two">
<div class="note warn"><b>Some metrics are structurally noisy.</b> On-chain USD transfer volume swung
-76% in 30 days — real, but the daily estimate from that provider is itself unreliable. Rather than
suppress the metric, the agent flags <b>confidence: medium</b> and attaches the caveat inline. Hiding
uncertainty is worse than showing it.</div>
<div class="note warn"><b>Public APIs break for boring reasons.</b> Binance returns HTTP 451 (geo-blocked),
Bybit 403. Two of the six derivatives sources I wanted are simply unavailable from this environment.
The agent reports 18/18 live but the honest number is 18 of the 24 I originally targeted — and it says so.</div>
</div>

<div class="note good"><b>What took zero effort:</b> the analysis, the regime classification, the base
rates. That logic already existed from the earlier studies and plugged straight in. If you take one
engineering lesson: <b>build the data layer as if the analysis layer is free</b>, because it is.</div>

<h2>7 · How to extend it (and where I'd stop)</h2>
<div class="scroll"><table>
<tr><th>Add this</th><th>Value</th><th>Effort</th><th>Notes</th></tr>
<tr><td><b>L2 alerting</b> — push on threshold crossings</td><td><span class="pill p-gr">High</span></td><td>Low — the logic exists, it needs a delivery channel (Telegram, email, cron)</td><td>The natural next step. Alert on <i>crossings</i>, never on levels, or it becomes noise you ignore.</td></tr>
<tr><td><b>Decision journal scoring</b></td><td><span class="pill p-gr">High</span></td><td>Low — the schema exists in <code>agent/journal.py</code></td><td>Record reasoning and confidence before acting, then review at 30/90 days. This is the only feedback loop that improves <i>you</i>.</td></tr>
<tr><td><b>ETF flow data</b></td><td><span class="pill p-gr">High</span></td><td>Medium — needs a paid or scraped source</td><td>The contradiction engine explicitly asks for this. It's the biggest gap in the current build.</td></tr>
<tr><td><b>Options skew / implied vol</b></td><td><span class="pill p-bl">Medium</span></td><td>Medium</td><td>Would sharpen the derivatidves read, which is currently one funding-rate datapoint.</td></tr>
<tr><td><b>Exchange netflows / whale wallets</b></td><td><span class="pill p-bl">Medium</span></td><td>High — good sources are paid</td><td>The genuine upgrade to the on-chain layer. Glassnode and CryptoQuant charge for it.</td></tr>
<tr><td><b>LLM layer for news</b></td><td><span class="pill p-or">Careful</span></td><td>Low to add, hard to trust</td><td>Currently news is classified by keyword rules — honest and transparent. An LLM would summarise better but introduces hallucination risk into a system whose whole premise is provenance. <b>Keep the keyword layer as ground truth.</b></td></tr>
<tr><td><b>Automatic order execution</b></td><td><span class="pill p-red">Don't</span></td><td>—</td><td>Everything in the feasibility study argues against it. Execution isn't the bottleneck on daily bars, and it's where ruin lives.</td></tr>
</table></div>

<h2>8 · Honest limits of what I built</h2>
<ul>
<li><b>It is not a prediction system, and it isn't trying to be.</b> It tells you where you are and what
changed. The base-rate section gives you a distribution from 29 episodes — which the earlier calibration
work showed is worth far less than it looks.</li>
<li><b>The regime classifier is rules-based, not learned.</b> Four states from moving-average relationships
and drawdown depth. It's transparent and I can explain every call, which I'd take over a black box here.</li>
<li><b>News classification is keyword-based and will mislabel things.</b> "Chainlink updates its bridge
after a $292 million hack" tags as both protocol and hack. Deliberate tradeoff: crude but auditable.</li>
<li><b>Sentiment data is a survey, not positioning.</b> Fear &amp; Greed is a composite of volatility,
momentum and social stats. It said "greed" while the market was 33% below its high — that's a genuine
limitation of the index, and the contradiction engine exists partly to catch exactly that.</li>
<li><b>It can't see the thing that actually causes crashes.</b> Every crash in the first report started
with leverage the data couldn't see, then a hidden counterparty failing. This agent monitors funding rates
and can flag crowding — but FTX's balance sheet, or a Binance collateral loophole, is invisible
until it breaks. <b>No data agent solves that problem.</b></li>
<li><b>It runs on request, not continuously.</b> Right now you invoke it. A real deployment needs a
scheduler; the cache TTLs are already set up for it.</li>
</ul>

<div class="answer" style="border-left-color:var(--green)">
<h3>What I'd tell you to do with this</h3>
<p><b>Run it.</b> <code>python3 agent/agent.py</code> — it works now, costs nothing, needs no API keys,
and takes about 8 seconds. Run it daily. Read the <i>change</i> section first and the contradiction
section second.</p>
<p><b>Add alerting next (L2),</b> not execution. Crossing-based notifications on the levels it already
computes — the 200-day MA, the 200-week MA, $87.5k, and funding-rate extremes. That's ~50 lines and it's
where most of the practical value sits.</p>
<p><b>Keep the journal honestly.</b> The only durable output of a system like this isn't better forecasts,
it's a written record of your own reasoning that you can score later. Everything else in this project
is analysis. That's the part that compounds.</p>
<p><b>And keep it read-only.</b> The moment an agent can trade, it inherits every problem from the
feasibility study — overfitting, sizing, fat tails — plus a machine's complete absence of fear. The
companion role is the valuable one. The trader stays the trader.</p>
</div>

<p class="foot"><b>Build &amp; method.</b> The agent lives in <code>agent/</code>: <code>collectors.py</code>
(data acquisition with TTL cache, retry and fallback providers), <code>evidence.py</code> (the provenance
schema), <code>analysis.py</code> (signals, regime, base rates, contradiction engine, change detection,
alerts), <code>agent.py</code> (orchestration and briefing), <code>journal.py</code> (decision log).
<code>probe_sources.py</code> validates every source before it's trusted. All sources are free and public;
no API keys are required. Base rates are recomputed on each run against the 5,516-day Bitstamp series in
<code>data/</code>. The 200-week MA correction in section 4 is computed from that same series and
supersedes the figures quoted from secondary sources in the first report.
<br><br><b>Not investment advice.</b> The agent is a research and awareness tool that takes no positions
and issues no recommendations. Its base-rate and regime outputs are descriptive statistics over a small
number of independent historical episodes, and the calibration study showed clearly that such statistics
have limited predictive value. Data can be wrong, delayed, or misreported by providers and downstream
services. Do not treat any output as a reason to trade.</p>
</div></body></html>"""
open("trader_companion_agent.html","w").write(HTML)
print("HTML: %.0f KB"%(os.path.getsize("trader_companion_agent.html")/1024))
