import os, re
def svg(p, cls="chart"):
    s=open(p).read(); s=s[s.find("<svg"):]
    s=re.sub(r'<svg([^>]*?)width="[\d.]+pt" height="[\d.]+pt"', r'<svg\1', s, count=1)
    return s.replace("<svg ", f'<svg class="{cls}" preserveAspectRatio="xMidYMid meet" ', 1)
C={k:svg(f"charts/{v}") for k,v in {"a":"chartA_no_rule_beats_hold.svg","b":"chartB_forecast_cone.svg","c":"chartC_n_equals_5.svg"}.items()}

CSS = """
:root{--bg:#0b0f18;--panel:#141b29;--panel2:#1a2334;--line:#243149;--fg:#e8edf7;--mut:#94a1b8;
--red:#ff4d5e;--orange:#ff9f43;--green:#25c685;--blue:#4d9fff;--pur:#b07cff;--yel:#ffd93d}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);
font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;line-height:1.65}
.wrap{max-width:1100px;margin:0 auto;padding:34px 22px 90px}
h1{font-size:clamp(25px,4vw,38px);line-height:1.16;margin:0 0 10px;letter-spacing:-.6px}
h2{font-size:clamp(19px,2.5vw,26px);margin:58px 0 6px;letter-spacing:-.3px;line-height:1.25}
h3{font-size:16.5px;margin:28px 0 8px}
.kicker{color:var(--orange);font-weight:700;letter-spacing:2.2px;font-size:11.5px;text-transform:uppercase}
.sub{color:var(--mut);font-size:15px;margin:0 0 24px}
p{margin:13px 0} li{margin:8px 0} b{color:#fff}
.answer{background:linear-gradient(180deg,#16203180,#141b2900);border:1px solid var(--line);
border-left:3px solid var(--orange);border-radius:12px;padding:20px 22px;margin:24px 0}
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
.note{background:#1a233480;border:1px solid var(--line);border-radius:12px;padding:15px 17px;
font-size:13.6px;color:var(--mut);margin:20px 0}
.warn{border-left:3px solid var(--orange)} .good{border-left:3px solid var(--green)}
.tag{font-size:11.5px;color:var(--mut);font-weight:600}
.two{display:grid;grid-template-columns:1fr 1fr;gap:16px}
@media(max-width:760px){.two{grid-template-columns:1fr}}
.foot{margin-top:64px;padding-top:22px;border-top:1px solid var(--line);color:var(--mut);font-size:12.4px}
.lim{list-style:none;padding:0;counter-reset:l}
.lim li{counter-increment:l;position:relative;padding-left:44px;margin:16px 0;color:#dfe6f3}
.lim li::before{content:counter(l);position:absolute;left:0;top:-2px;width:29px;height:29px;
background:#2a1a20;border:1px solid #5a2a34;border-radius:8px;color:var(--red);
font-weight:800;display:flex;align-items:center;justify-content:center;font-size:13px}
"""

HTML = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>How far can this analysis actually see? — Calibration &amp; limits</title>
<style>{CSS}</style></head><body><div class="wrap">

<div class="kicker">Companion note · calibration &amp; limits · 24 Sep 2026</div>
<h1>How far can this actually see?</h1>
<p class="sub">I ran my own forecast methods against the same dataset and scored them. Short version:
I'm a decent mechanic and a poor fortune-teller, and the difference matters more than the forecast.</p>

<div class="answer">
<h3>The honest ranking of what I can tell you</h3>
<div class="scroll"><table>
<tr><th>Claim</th><th>How well I can actually do this</th></tr>
<tr><td><b>We are in a drawdown, and how deep it is</b></td><td><span class="pill p-gr">Reliable</span> mechanical, measurable today, no forecasting required</td></tr>
<tr><td><b>How a crash transmits — leverage → trigger → forced selling → counterparty failure</b></td><td><span class="pill p-gr">Good</span> consistent across 15 years and genuinely useful</td></tr>
<tr><td><b>What state the market is in right now</b> (positioning, flows, levels)</td><td><span class="pill p-gr">Good</span> observable and current</td></tr>
<tr><td><b>Conditional base rates</b> — "from a state like today, what happened 27 other times"</td><td><span class="pill p-or">Moderate</span> real signal, tiny sample, wide spread</td></tr>
<tr><td><b>The direction of the next 12 months</b></td><td><span class="pill p-or">Weak</span> 63% of cases were higher, but 37% were lower and the spread is enormous</td></tr>
<tr><td><b>Where the bottom will be</b></td><td><span class="pill p-red">Poor</span> I can give you a zone and a window, nothing more</td></tr>
<tr><td><b>When the next crash starts</b></td><td><span class="pill p-red">Near zero</span> the trigger is, by construction, a surprise</td></tr>
<tr><td><b>Magnitude of the next crash</b></td><td><span class="pill p-red">Poor</span> n=5 cycles; the honest range spans 60 percentage points</td></tr>
<tr><td><b>Beating buy-and-hold by timing this</b></td><td><span class="pill p-red">Negative</span> every rule I tested lost to doing nothing</td></tr>
</table></div>
</div>

<h2>1 · The test that humbled me</h2>
<p>I took five plausible "crash-timing" rules — the kind you read in every crypto newsletter — and ran
them walk-forward from 2015 (when the 200-week moving average first exists) to today. No hindsight,
no parameter fitting: hold above the line, cash below it.</p>

<div class="card">{C['a']}
<p class="cap">$1 invested, log scale. Every rule was long-only and exited to cash — so all of them
understate the true cost, because none earned interest while sitting out.</p></div>

<div class="scroll"><table>
<tr><th>Rule</th><th class="num">Total return</th><th class="num">CAGR</th><th class="num">Max drawdown</th><th class="num">Sharpe</th><th class="num">Calmar</th></tr>
<tr><td>Buy &amp; hold — <i>do nothing</i></td><td class="num">+34,508%</td><td class="num">68.0%</td><td class="num" style="color:var(--red)">−83.4%</td><td class="num">1.12</td><td class="num">0.82</td></tr>
<tr><td>200-day MA filter</td><td class="num">+28,284%</td><td class="num">65.1%</td><td class="num">−67.2%</td><td class="num" style="color:var(--green)">1.21</td><td class="num" style="color:var(--green)">0.97</td></tr>
<tr><td>200-week MA filter <span class="tag">(crypto's most-cited rule)</span></td><td class="num">+8,954%</td><td class="num">49.2%</td><td class="num">−83.4%</td><td class="num">0.95</td><td class="num">0.59</td></tr>
<tr><td>Buy only when &gt;40% below ATH</td><td class="num">+439%</td><td class="num">16.1%</td><td class="num">−72.3%</td><td class="num">0.56</td><td class="num">0.22</td></tr>
<tr><td>De-risk when &gt;30% above 200DMA</td><td class="num">+1,108%</td><td class="num">24.7%</td><td class="num">−73.6%</td><td class="num">0.69</td><td class="num">0.34</td></tr>
</table></div>

<div class="note warn"><b>Read this carefully, because it's the single most important result here.</b>
No rule beat buy-and-hold on return. But look at the second row: the 200-day MA filter gave up only a
little return while cutting the maximum drawdown from <b>−83% to −67%</b>, with a better Sharpe
(1.21 vs 1.12) and a better Calmar. That is the real, defensible claim I'm making when I talk about
"managing" a crash: not that I can dodge it and get richer, but that structure can trade a modest
amount of return for a meaningfully smaller hole. Anyone who tells you crash-timing made them rich in
Bitcoin has almost certainly back-tested it with hindsight.
<br><br>And note the 200-week MA — the rule most crypto analysts cite — <b>matched buy-and-hold's −83%
drawdown while surrendering two thirds of the return.</b> It has been actively harmful.</div>

<h2>2 · Could I have called the tops?</h2>
<p>The four cycle tops are obvious in hindsight. Here's what the market actually looked like on the day
of each, and today:</p>

<div class="scroll"><table>
<tr><th>Cycle top</th><th class="num">Price</th><th class="num">% above 200-day MA</th><th class="num">Prior 90-day return</th></tr>
<tr><td>Nov 2013</td><td class="num">$1,120</td><td class="num">+522%</td><td class="num">+757%</td></tr>
<tr><td>Dec 2017</td><td class="num">$18,953</td><td class="num">+261%</td><td class="num">+362%</td></tr>
<tr><td>Nov 2021</td><td class="num">$64,921</td><td class="num">+42%</td><td class="num">+46%</td></tr>
<tr><td>Oct 2025</td><td class="num">$124,728</td><td class="num">+18%</td><td class="num">+15%</td></tr>
<tr><td><b>Today</b></td><td class="num"><b>$85,745</b></td><td class="num"><b>+21%</b></td><td class="num"><b>+44%</b></td></tr>
</table></div>

<p>Notice how the "overbought" signature collapsed: tops went from +522% above the 200-day average to
+18%. Today sits at +21% — <b>numerically closer to a cycle top than to any panic low</b>. But that's the
trap, and here's the test that proves it. If I sell whenever the market is X% above its 200-day MA:</p>

<div class="scroll"><table>
<tr><th class="num">Threshold</th><th class="num">Signals fired</th><th class="num">Within 3 months of a real top</th><th class="num">Precision</th><th class="num">Avg. forward 12m return</th></tr>
<tr><td class="num">+30%</td><td class="num">58</td><td class="num">8</td><td class="num" style="color:var(--red)">14%</td><td class="num">+820%</td></tr>
<tr><td class="num">+50%</td><td class="num">37</td><td class="num">6</td><td class="num" style="color:var(--red)">16%</td><td class="num">+483%</td></tr>
<tr><td class="num">+60%</td><td class="num">35</td><td class="num">5</td><td class="num" style="color:var(--red)">14%</td><td class="num">+437%</td></tr>
<tr><td class="num">+70%</td><td class="num">36</td><td class="num">7</td><td class="num" style="color:var(--red)">19%</td><td class="num">+295%</td></tr>
</table></div>

<p>Every threshold loose enough to catch the real tops also fired 30-50 times when no top followed,
and the average forward 12-month return after those false alarms was <b>+300% to +820%</b>. A signal
that is wrong 85% of the time and costs you a tripling when it's wrong is not a signal. I can describe
the anatomy of a top after the fact. I cannot identify one in real time, and neither can anyone else
who has published a method I can test.</p>

<h2>3 · Where the bottom might be — and why I can't pin it</h2>
<p>This is the chart that should govern how much weight you put on my (or anyone's) cycle forecast.
It's the "crashes keep getting shallower" trend from the main report, drawn with the uncertainty
shown honestly.</p>

<div class="card">{C['c']}
<p class="cap">Five data points. The trend is real (R²=0.86) — and the 95% prediction interval for the
next bear market still spans 21% to 81%.</p></div>

<p>The trendline says the next bear market should be around −51%. The statistically honest answer is
that it could be anything from a −21% correction to an −81% wipeout, and I cannot narrow that with five
observations no matter how elegant the line looks. <b>A trend through five points is a story, not a
forecast.</b> I present it because it's the best structural evidence available, not because it's strong.</p>

<h2>4 · What the base rates actually say from here</h2>
<p>Today's state: −31% from the all-time high, 11 months into the drawdown. I found every historical
episode where Bitcoin was in a comparable state (−24% to −38% below its ATH) and looked at what
followed over the next twelve months.</p>

<div class="card">{C['b']}
<p class="cap">27 independent episodes, each traced forward 366 days. Log scale, because the upside
outcomes are enormous.</p></div>

<div class="scroll"><table>
<tr><th>Outcome over the following 12 months</th><th class="num">Result</th></tr>
<tr><td>Median further drawdown from that point</td><td class="num" style="color:var(--red)">−19.8%</td></tr>
<tr><td>Fell a further 20% or more</td><td class="num">13 of 27</td></tr>
<tr><td>Fell a further 40% or more</td><td class="num">8 of 27</td></tr>
<tr><td>Median 12-month return</td><td class="num" style="color:var(--green)">+100.9%</td></tr>
<tr><td>Below entry at 12 months</td><td class="num" style="color:var(--red)">37%</td></tr>
<tr><td>Made a new all-time high at some point within 12 months</td><td class="num">20 of 27</td></tr>
<tr><td>Worst single case</td><td class="num" style="color:var(--red)">−72.6%</td></tr>
<tr><td>Best single case</td><td class="num" style="color:var(--green)">+1,766%</td></tr>
</table></div>

<div class="note warn"><b>Two things to take from this — including one that cuts against my own bull case.</b>
First, the distributions are bimodal, not bell-shaped. The median path is +101%, but 37% of cases are
below entry a year later and nearly half gave you another 20%+ drawdown first. <b>The middle outcome
is missing.</b> If you take one thing from this page: from a state like today, the honest description
is "coin flip with fat tails," not "the bottom is in" or "the crash isn't over."

Second, the familiar statistic "you'd have made a new all-time high within a year 74% of the time" is
technically true and analytically useless. Plenty of those paths touched a new high and then collapsed
back below entry — 2021 is the textbook case, where Bitcoin hit a record in November and then fell 77%.
Hitting an ATH at some point in a 12-month window tells you almost nothing about where you end up.</div>

<h2>5 · The seven specific ways I can be wrong</h2>
<ol class="lim">
<li><b>Small n, dressed up as big n.</b> My day-level base rate used 498 days in the −24% to −38% band.
Those 498 days collapse into just <b>27 genuinely independent episodes</b> — an 18× illusion of sample
size. Day-counting is the most common way quant crypto research lies to itself, and I nearly did it
in the main report before grouping them.</li>
<li><b>The "trigger" story is written backwards.</b> I told you October 2025 was caused by the Trump
tariff threat plus a Binance collateral loophole. That's the accepted narrative — but I know it because
it's the story that fitted <i>after</i> the move. Nobody identified it in advance. Every crash history
has this problem: the cause is always obvious in hindsight and invisible beforehand.</li>
<li><b>Regime change is real and recent.</b> Spot ETFs (Jan 2024), 24/7 perpetual futures, no circuit
breakers, and a market whose marginal buyer is now an allocator rather than a retail speculator.
Drawdowns since 2024 have been shallower and slower. Whether that's a permanent structural improvement
or just a lucky macro window is genuinely unknown — and if it's the former, my 2011-2022 data is
describing a market that no longer exists.</li>
<li><b>Non-stationarity.</b> Every distribution I computed here was estimated on a market that has
changed underneath it. Bitcoin at $10 billion and Bitcoin at $2 trillion are not the same process, and
no statistical correction fixes that.</li>
<li><b>Fat tails with no usable distribution.</b> Daily crypto returns are wildly non-normal. Standard
confidence intervals understate the probability of the exact events people care about, which is why I
used 95% prediction intervals on the cycle chart and refused to quote a single point target.</li>
<li><b>My data is thin where it matters most.</b> I have daily closes. I do <i>not</i> have order-book
depth, full positioning data, exchange reserves, real-time on-chain flows, or liquidation heatmaps.
The October 2025 event was a market-microstructure story — collateral pricing and auto-deleveraging —
and I can only see it through the price it left behind.</li>
<li><b>Reflexivity.</b> If enough people act on a crash model, it changes the thing it predicts. The
200-week MA "worked" partly because people watched it. It has since failed repeatedly, which is the
normal fate of a widely-followed signal.</li>
</ol>

<h2>6 · Where I'm actually worse than the market, and where I'm better</h2>
<div class="two">
<div class="note warn"><b>Worse than the crowd, short-horizon.</b> Polymarket's live odds — 6% on a dip
below $50k, 42% on $100k — are a real-time aggregate of people with money at risk, updated continuously.
For anything inside three months, those odds contain more information than my analysis does, and I'm
being useful only when I honestly say so. If I told you something confident about next month that
contradicted the market, you should trust the market.</div>
<div class="note good"><b>Better than the crowd, structural.</b> Where I add value: decomposing <i>why</i>
a crash happened and which channel it travelled through; computing conditional base rates from raw data
rather than repeating received wisdom; testing whether a popular rule actually works (the 200-week MA,
answered above, does not); and refusing to let you anchor on a single number when the honest answer is a
distribution. Also — I have no position, no book, no incentive to talk my holdings up.</div>
</div>

<h2>7 · How to calibrate me in practice</h2>
<ul>
<li><b>Treat every number I gave you as a scenario with a probability, not a level.</b> "$50-55k in Q4 2026"
means "this is the single most populated branch of the distribution," not "this will happen."</li>
<li><b>Ask for the invalidation condition.</b> A real analysis names what would prove it wrong. For my
main claim: a sustained monthly close above ~$87.5k with positive ETF flows, or the 200-week average
giving way at $50-55k on heavy volume.</li>
<li><b>Discount anything I say about timing by more than anything I say about mechanics.</b> That's the
pattern in every test on this page.</li>
<li><b>Be most suspicious when my answer is clean.</b> The markets where I'm genuinely useful are messy
and bimodal. A neat single-number forecast is a sign I've smoothed over the uncertainty rather than
characterised it.</li>
<li><b>Prefer the distribution to the central estimate.</b> "37% of comparable cases were lower a year
later, and the spread runs from −73% to +1,766%" is more actionable than any median.</li>
</ul>

<div class="answer" style="border-left-color:var(--blue)">
<h3>So how good is this, really?</h3>
<p>As <b>early-warning and risk-framing</b>: reasonably good, and better than what most people get, because
it's built from the raw data and states its assumptions.</p>
<p>As <b>prediction</b>: weak, and I want to be blunt about the magnitude. I can tell you we're in a
drawdown and roughly how big; I can describe the machine that produces the next one and what to watch;
I can give you the conditional odds from 27 comparable moments. I cannot tell you when it starts, where
it ends, or how far it goes — and the tests above show that anyone claiming otherwise, including with
a chart, is either selling something or fooling themselves.</p>
<p>The best use of me is as a <b>risk manager, not a return forecaster</b>: sizing positions against fat
tails, naming invalidation levels, and keeping you honest when a clean narrative starts to feel like a
forecast. The return forecast has never been the valuable part.</p>
</div>

<p class="foot"><b>Method note.</b> All tests run on Bitstamp BTC/USD daily closes, 2011-2026, with no
look-ahead: signals are shifted one day before being applied, walk-forward window 17 Jun 2015 to
23 Sep 2026 (the 200-week MA requires 1,400 days of history). Rules are long-or-cash and earn nothing
while flat, which understates their transaction and opportunity costs. Episode grouping uses a 25-day
gap threshold to collapse overlapping windows into independent cases. Cycle-depth fit is OLS on five
observations; the prediction interval uses a t-distribution with n−2 = 3 degrees of freedom, which is
why it is so wide. Trigger narratives are drawn from contemporaneous reporting and are subject to the
hindsight bias described in point 2. Nothing here is investment advice.</p>
</div></body></html>"""
open("forecast_limits_calibration.html","w").write(HTML)
print("HTML: %.0f KB"%(os.path.getsize("forecast_limits_calibration.html")/1024))
