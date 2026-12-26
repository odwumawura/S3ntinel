import os, re
def svg(p, cls="chart"):
    s=open(p).read(); s=s[s.find("<svg"):]
    s=re.sub(r'<svg([^>]*?)width="[\d.]+pt" height="[\d.]+pt"', r'<svg\1', s, count=1)
    return s.replace("<svg ", f'<svg class="{cls}" preserveAspectRatio="xMidYMid meet" ', 1)
C={k:svg(f"charts/{v}") for k,v in {"w":"bot1_winrate_vs_profit.svg","o":"bot2_overfitting.svg","k":"bot3_position_sizing.svg"}.items()}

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
.kicker{color:var(--green);font-weight:700;letter-spacing:2.2px;font-size:11.5px;text-transform:uppercase}
.sub{color:var(--mut);font-size:15px;margin:0 0 24px}
p{margin:13px 0} li{margin:8px 0} b{color:#fff}
code{background:#1d2740;padding:2px 6px;border-radius:5px;font-size:13px;color:#cfe0ff;
font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
pre{background:#111827;border:1px solid var(--line);border-radius:10px;padding:14px 16px;overflow-x:auto;
font-size:12.6px;line-height:1.55;color:#cfe0ff;font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
.answer{background:linear-gradient(180deg,#16203180,#141b2900);border:1px solid var(--line);
border-left:3px solid var(--green);border-radius:12px;padding:20px 22px;margin:24px 0}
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
.neg{color:var(--red)} .pos{color:var(--green)}
.scroll{overflow-x:auto}
.pill{display:inline-block;padding:2px 9px;border-radius:99px;font-size:11px;font-weight:700;white-space:nowrap}
.p-red{background:#ff4d5e22;color:var(--red);border:1px solid #ff4d5e44}
.p-or{background:#ff9f4322;color:var(--orange);border:1px solid #ff9f4344}
.p-gr{background:#25c68522;color:var(--green);border:1px solid #25c68544}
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
background:var(--panel2);border:1px solid var(--line);border-radius:9px;color:var(--green);
font-weight:800;display:flex;align-items:center;justify-content:center;font-size:13.5px}
"""

HTML = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Can a crypto trading bot actually be profitable? — tested on 15 years of BTC</title>
<style>{CSS}</style></head><body><div class="wrap">

<div class="kicker">Feasibility study · tested on real data · 24 Sep 2026</div>
<h1>Can a crypto trading bot be profitable more often than it loses?</h1>
<p class="sub">Short answer: you're asking the wrong question, and I can prove it with your own numbers.
There is no law against a profitable bot — but "profitable more often than it loses" and
"profitable" are close to unrelated. Below: 809 parameter sets, 2,000 noise strategies, 12 years of
walk-forward simulation and 20,000 simulated accounts, all run on the same Bitcoin data from the
earlier reports.</p>

<div class="answer">
<h3>Three answers up front</h3>
<p><b>1. Is it achievable?</b> Yes — but not by chasing win rate. I built strategies below with win rates
of <b>38.7%</b> that were profitable, and strategies with win rates of <b>65%</b> that lost money. Buy &amp; hold
has a 100% win rate and gets beaten by three of the bots I tested.</p>
<p><b>2. What actually decides profitability?</b> Not win rate. It's <b>expectancy</b> (average win × win rate
− average loss × loss rate) and <b>position size</b>. A 55% edge bet at 5× the optimal size is wiped out in
100% of simulations. An edge is necessary and nothing like sufficient.</p>
<p><b>3. How do you check it works?</b> Almost certainly not the way most people do it. A great backtest
is <i>not</i> evidence — I show below that random walks with zero edge score nearly as well as real Bitcoin
when you search hard enough. The tests that count are out-of-sample, walk-forward, and live paper-trading
with a pre-registered rule. I've built all three and they're in <code>scripts/</code>.</p>
</div>

<h2>1 · Why "more wins than losses" is a trap</h2>
<p>Win rate is the most seductive and least useful number in trading. Here's the arithmetic that
settles it. Your expectancy per trade is:</p>
<pre>Expectancy = (Win rate × Avg win) − (Loss rate × Avg loss)

Break-even win rate = Avg loss / (Avg win + Avg loss)</pre>
<p>So the win rate you need depends entirely on your reward-to-risk ratio — and costs push it higher:</p>
<div class="scroll"><table>
<tr><th>Reward : Risk</th><th class="num">Break-even win rate</th><th class="num">With 0.2% round-trip cost</th><th>What needs to be true</th></tr>
<tr><td>0.25 : 1</td><td class="num">80.0%</td><td class="num" style="color:var(--red)">88.0%</td><td>Scalping. You need to be right 9 times in 10 just to break even.</td></tr>
<tr><td>0.50 : 1</td><td class="num">66.7%</td><td class="num" style="color:var(--red)">73.3%</td><td>Typical retail mean-reversion bot.</td></tr>
<tr><td>1 : 1</td><td class="num">50.0%</td><td class="num" style="color:var(--orange)">55.0%</td><td>Coin flip. Costs alone turn a 52% winner into a loser.</td></tr>
<tr><td>1.5 : 1</td><td class="num">40.0%</td><td class="num">44.0%</td><td>Tight stops, real trend capture.</td></tr>
<tr><td>3 : 1</td><td class="num">25.0%</td><td class="num" style="color:var(--green)">27.5%</td><td>Trend following. Losing 3 of 4 trades is fine.</td></tr>
<tr><td>5 : 1</td><td class="num">16.7%</td><td class="num" style="color:var(--green)">18.3%</td><td>Convexity. Most trades lose and the account grows.</td></tr>
</table></div>

<div class="card">{C['w']}
<p class="cap">Left: 40 simulated accounts per strategy, 300 trades each. Right: the same seven strategies run
on real Bitcoin daily closes since 2011, with realistic costs.</p></div>

<div class="note bad"><b>The pattern in that right-hand chart is the whole answer.</b>
The two strategies with the <b>highest win rates</b> (RSI(2) at 64.6% and Bollinger at 65.3%) are the two
<b>worst performers</b> — 2.8% and −2.4% CAGR. The <b>lowest</b> win rate (TSMOM at 38.7%) returned 86.6% CAGR.
Buy &amp; hold wins 100% of its trades and is beaten by three bots. Across the set, win rate has essentially
<b>zero correlation</b> with profitability.</div>

<p>There's a deeper reason this matters. High-win-rate strategies are usually <b>negatively skewed</b>:
many small wins, occasional large losses. That shape is psychologically perfect — it feels great, it's easy
to sell, and it bleeds to zero. The 75%-win-rate curve on the left above is the honest picture of that:
positive expectancy on paper, down in 99% of simulations once a 3% clip of trades slip through your stop in a
crash.</p>

<h2>2 · The part almost every bot builder skips</h2>
<p>This is where I'd push back hardest on the usual approach. Suppose you write a bot, sweep some
parameters, and find one that backtests beautifully. Here's what I did with the same idea — 809
moving-average parameter combinations on Bitcoin:</p>

<div class="card">{C['o']}
<p class="cap">Left: every parameter set scored in-sample (2011–2020) and then out-of-sample (2020–2026).
Right: the control experiment — optimising the same 809 parameters on random walks where no edge exists.</p></div>

<div class="scroll"><table>
<tr><th>Test</th><th class="num">Result</th><th>What it means</th></tr>
<tr><td>Best in-sample Sharpe found</td><td class="num">1.99</td><td>Looks like a fantastic bot.</td></tr>
<tr><td>Its out-of-sample Sharpe</td><td class="num" style="color:var(--orange)">1.28</td><td>A 36% haircut. Typical.</td></tr>
<tr><td>Sharpe spread among <i>nearby</i> parameters</td><td class="num" style="color:var(--red)">0.13</td><td>A robust edge is a plateau. This is a spike in noise.</td></tr>
<tr><td>Best Sharpe from <b>random walks with zero edge</b></td><td class="num" style="color:var(--red)">1.93</td><td>Pure noise scores nearly as well as real Bitcoin.</td></tr>
<tr><td>Random-walk median best Sharpe</td><td class="num" style="color:var(--red)">1.23</td><td>Even the median fake market produced a "good" bot.</td></tr>
<tr><td>Correlation: in-sample vs out-of-sample</td><td class="num" style="color:var(--green)">+0.55</td><td>The MA <i>family</i> has real signal — but the specific peak does not.</td></tr>
<tr><td>Probability of backtest overfitting (PBO)</td><td class="num" style="color:var(--orange)">15%</td><td>1 in 7 "winners" lands below the median out-of-sample.</td></tr>
</table></div>

<div class="note warn"><b>Read the control test again, slowly.</b> On 60 synthetic random-walk price series
with <i>provably zero edge</i>, optimising the same 809 parameter sets produced a best Sharpe averaging
<b>1.23</b> and peaking at <b>1.93</b>. Real Bitcoin only managed <b>1.99</b>.
<br><br>That means a strong backtest score is <b>not evidence that you found anything</b>. It is the
expected output of searching hard enough. This is the single biggest reason bot builders fail: they
optimise, see a good number, and mistake the number for an edge.</div>

<h3>The 2,000-strategy p-value test</h3>
<p>Related trap, one line of arithmetic. If you test a strategy and get p&lt;0.05, that sounds like
proof. I ran <b>2,000 strategies on pure random noise</b> with zero true edge: <b>95 of them (4.8%)
came back "statistically significant" at p&lt;0.05</b>, and ~2% at p&lt;0.01. The false-positive rate
was exactly what the test advertises. A p-value from one backtest tells you nothing unless you know
how many you ran.</p>

<p>There is a correction for this — the <b>Deflated Sharpe Ratio</b> (Bailey &amp; López de Prado), which
penalises a result by the number of trials behind it. Applied to my own best pick:</p>
<pre>Observed Sharpe:              1.58
Trials run:                   809
Expected max Sharpe from
809 random trials alone:      0.31   <-- the haircut threshold
Deflated Sharpe Ratio:        1.000  (passes, but only because real BTC
                                      has a genuine trend premium)</pre>
<p>The point isn't that the number passed. It's that the same raw Sharpe of 1.58 would have been
unconvincing had I run 50,000 variants instead of 809. <b>Report the number of trials or the Sharpe is
meaningless.</b></p>

<h2>3 · Position sizing decides whether you survive</h2>
<p>This is the finding I'd tattoo on every bot builder's monitor. Below: a strategy with a genuine,
real edge — 55% win rate on even-money bets. Kelly tells us the growth-optimal bet is 10% of capital.
I ran 20,000 simulated accounts at each bet size, 500 trades each. <b>Nothing about the signals changes
across these rows.</b></p>

<div class="card">{C['k']}
<p class="cap">Expected log-growth per trade against the fraction of capital risked. Kelly is the peak;
past 2× Kelly the growth rate is negative even though the edge is still real.</p></div>

<div class="scroll"><table>
<tr><th class="num">Capital risked</th><th class="num">Multiple of Kelly</th><th class="num">Median after 500 trades</th><th class="num">Accounts ruined</th></tr>
<tr><td class="num">2%</td><td class="num">0.2×</td><td class="num pos">2.46×</td><td class="num">0.0%</td></tr>
<tr><td class="num">5%</td><td class="num">0.5×</td><td class="num pos">6.53×</td><td class="num">0.0%</td></tr>
<tr><td class="num"><b>10%</b></td><td class="num"><b>1.0×</b></td><td class="num pos"><b>12.23×</b></td><td class="num">1.7%</td></tr>
<tr><td class="num">15%</td><td class="num">1.5×</td><td class="num pos">6.47×</td><td class="num" style="color:var(--orange)">11.2%</td></tr>
<tr><td class="num">20%</td><td class="num">2.0×</td><td class="num" style="color:var(--orange)">0.93×</td><td class="num" style="color:var(--red)">31.0%</td></tr>
<tr><td class="num">30%</td><td class="num">3.0×</td><td class="num neg">0.00×</td><td class="num" style="color:var(--red)">80.9%</td></tr>
<tr><td class="num">50%</td><td class="num">5.0×</td><td class="num neg">0.00×</td><td class="num" style="color:var(--red)">100.0%</td></tr>
</table></div>

<div class="note warn"><b>The same signals, the same 55% edge, the same 500 trades.</b> At 1× Kelly you
compound to 12× your money. At 2× Kelly the median account goes <i>nowhere</i> after 500 trades and a third are
ruined. At 5× Kelly, <b>100% of accounts are wiped out</b>. This is why "I have a winning strategy" and
"I have a profitable account" are completely different claims — and why leverage kills bots that were
working fine.</div>

<h2>4 · So what does actually work? The honest list</h2>
<p>I'm not going to tell you there's no edge. There is — I found it in the tests above, and it's the
same thing serious quant funds have traded for decades. Here's the full ranking of what the data supports:</p>

<div class="scroll"><table>
<tr><th>What</th><th>Verdict</th><th>Evidence from these tests</th></tr>
<tr><td><b>Risk management and position sizing</b></td><td><span class="pill p-gr">Real</span></td><td>Decides survival independently of the signal. Kelly at 10% → 12×; 5× Kelly → 100% ruin. Largest effect size in the whole study.</td></tr>
<tr><td><b>Trend following</b> (time-series momentum, Donchian breakouts)</td><td><span class="pill p-gr">Real</span></td><td>TSMOM 86.6% CAGR at 38.7% win rate; Donchian 81.9% with the lowest max drawdown of any strategy. Works precisely <i>because</i> the win rate is low — it's positively skewed.</td></tr>
<tr><td><b>Volatility targeting</b></td><td><span class="pill p-gr">Real</span></td><td>Sizing inversely to realised vol cut max drawdown from −83% to −46.8% versus buy &amp; hold, with a comparable return. The best risk-adjusted result in the set.</td></tr>
<tr><td><b>Honest out-of-sample testing</b></td><td><span class="pill p-gr">Real</span></td><td>Not a strategy — the only way to know if you have one.</td></tr>
<tr><td><b>Mean reversion on daily crypto</b></td><td><span class="pill p-red">Fails after costs</span></td><td>RSI(2): +2.8% CAGR. Bollinger: −2.4%. Both have high win rates. At 0.8% round-trip cost, RSI(2) goes to −3.5%.</td></tr>
<tr><td><b>Chasing high win rate</b></td><td><span class="pill p-red">Counterproductive</span></td><td>Highest win rates were the worst strategies in every test.</td></tr>
<tr><td><b>Parameter optimisation</b></td><td><span class="pill p-or">Neutral to harmful</span></td><td>The walk-forward optimiser returned 36.5% CAGR; a fixed, never-tuned 20/100 pair did better. The optimiser also picked a completely different "best" pair almost every year.</td></tr>
<tr><td><b>Beating buy &amp; hold on return</b></td><td><span class="pill p-red">Largely a myth</span></td><td>In the earlier calibration study, no rule beat buy &amp; hold on return. What rules can do is trade some return for a much smaller drawdown — the 200-day filter cut max DD from −83% to −67%.</td></tr>
</table></div>

<div class="note good"><b>Here's the reframe I'd actually give you.</b> Stop asking "can my bot win more
often than it loses." Ask: <b>"what's my expectancy per trade, what's my reward-to-risk, how many trades
do I need to prove it, and what size keeps me alive?"</b> Those four questions have answers. "Win rate"
does not. The bots that make money are usually the boring ones that lose most of their trades and survive
long enough for the winners to pay for everything.</div>

<h2>5 · How to check whether a bot actually works</h2>
<p>This is the deliverable you should take away. Run these in order — each one can kill the bot, and
that's the point.</p>

<ol class="steps">
<li><b>Pre-register the rule before you look at results.</b> Write down the entry, exit, size and
universe in advance, in a file, with a date. Every degree of freedom you add after seeing results is
one more way to overfit. This single discipline would prevent most of what follows.</li>

<li><b>Split the data <i>once</i> and never touch the out-of-sample portion again.</b> Train on 60–70%,
test on the rest. If you ever peek and re-tune, the out-of-sample is burned and you're back to
in-sample. My test above: 1.99 in-sample → 1.28 out-of-sample.</li>

<li><b>Run the random-walk control.</b> This is the test almost nobody does and it's the one that
matters most. Generate a few dozen synthetic price series with zero edge, run your <i>entire</i>
optimisation on them, and check whether the resulting scores look like your real result. If noise scores
1.93 and you scored 1.99, you have found nothing.</li>

<li><b>Walk it forward.</b> Re-optimise on a rolling 3-year window, trade the next year, roll. Deploy the
result, not the backtest. My run: 8 positive years out of 13, 36.5% CAGR, and the chosen parameters
changed almost every single year — which tells you the optimum isn't stable enough to be real.</li>

<li><b>Report the number of trials.</b> If you tested 500 parameter sets, your best result is
contaminated by all 500. Use the Deflated Sharpe Ratio, or at minimum report the in-sample spread.
A Sharpe without a trial count is not a statistic.</li>

<li><b>Charge yourself real costs on every single test.</b> Fees, spread, slippage, funding. I used
0.08% per side plus 0.02% slippage. At 0.8% round-trip, RSI(2) flipped from +2.8% to −3.5% CAGR. Then
add the crash scenario: 3% of trades filling 15% worse than intended took the 75%-win-rate bot's median
from 0.28× to 0.22×. <b>Stops are not guarantees</b> — in a real crash they gap through.</li>

<li><b>Paper trade the frozen rule for months, not days.</b> With no re-tuning allowed. Compare the live
distribution of returns to the backtest. Divergence here is the most reliable failure signal there is.</li>

<li><b>Then size it, and size it small.</b> Start at a fraction of Kelly — a quarter is standard — and
scale only on live evidence. My simulation says 0.5× Kelly turns 500 trades into 6.5× with zero ruin;
1.5× Kelly already ruins 11% of accounts.</li>

<li><b>Wait long enough before judging.</b> This is the one that breaks people. Below is how much live
data you need before a result is distinguishable from luck:</li>
</ol>

<div class="scroll"><table>
<tr><th>True Sharpe</th><th class="num">Live track record needed for 95% confidence</th><th>Reality</th></tr>
<tr><td>0.5</td><td class="num" style="color:var(--red)">15.4 years</td><td>A modest edge is essentially unverifiable in a human timescale.</td></tr>
<tr><td>1.0</td><td class="num" style="color:var(--orange)">3.8 years</td><td>A genuinely good bot still needs ~4 years to prove itself.</td></tr>
<tr><td>1.5</td><td class="num">1.7 years</td><td>Very rare. Most live strategies claiming this decay.</td></tr>
<tr><td>2.0</td><td class="num" style="color:var(--green)">1.0 year</td><td>Usually means you haven't found enough ways it can be wrong yet.</td></tr>
</table></div>

<div class="note bad"><b>And win rate needs even more data than Sharpe.</b> After 50 trades, a 70% win rate
has a 95% confidence interval of <b>±12.7 percentage points</b> — statistically indistinguishable from
58%. You need roughly <b>1,000 trades</b> before the estimate is worth acting on. Most bots are judged on
a few dozen trades and then scaled up or abandoned on pure noise. That's not a strategy failure; it's a
statistics failure.</div>

<h2>6 · What I'd build, concretely</h2>
<p>If the goal is a bot that makes money rather than one that wins often, this is the shape the evidence
points to:</p>
<ul>
<li><b>Trade a positively-skewed family: trend following or breakout.</b> Accept a 35–45% win rate.
Every test on this page says that's where the return lives, and the low win rate is the price of admission,
not a defect.</li>
<li><b>Size by volatility, not by conviction.</b> Target constant risk (I used 40% annualised) with a hard
cap. This was the single biggest drawdown improvement I found: −83% → −46.8%.</li>
<li><b>Keep the rule simple and unoptimised.</b> A fixed 20/100 or 50/200 crossover did as well as a
perpetually re-optimised one. Simplicity is not laziness here; it's robustness against the overfitting
demonstrated in section 2.</li>
<li><b>Trade rarely and cheaply.</b> Costs are the most reliable killer of otherwise-fine strategies.
RSI(2) made 158 trades and paid for them with its entire return.</li>
<li><b>Cap leverage structurally</b> — not with a stop-loss order, but by never letting notional exposure
exceed a level that a gap-through can survive. October 2025 showed a 30%+ intraday gap is possible.</li>
<li><b>Expect it to underperform buy &amp; hold on raw return, and win on drawdown.</b> That's the honest
trade. Anyone promising both has overfit.</li>
</ul>

<div class="answer" style="border-left-color:var(--blue)">
<h3>The bottom line</h3>
<p><b>Achievable?</b> Yes — a bot can be profitable, and the strategies above demonstrate it on real data
including costs. But the property you asked for, <i>profitable more times than it loses</i>, is
achievable most easily by the strategies that make the <b>least</b> money, and is nearly uncorrelated with
what you actually want.</p>
<p><b>Why most fail?</b> Not because good strategies don't exist. Because of three things entirely
avoidable: overfitting to noise and calling it an edge (section 2), sizing so large that ruin arrives
before the edge does (section 3), and judging on samples too small to mean anything (section 5).</p>
<p><b>The realistic expectation.</b> A competently built, honestly validated crypto bot might deliver a
Sharpe around 1 after costs, with a 40–50% win rate, and it will still spend years underwater at a time —
Bitcoin's own buy-and-hold had an −83% drawdown. If you're expecting a 70%-win-rate money printer, the
tests above show that shape is typically the <i>symptom</i> of a losing strategy, not a winning one.</p>
<p><b>What I'd actually do first:</b> build the validation harness before the strategy. The
<code>scripts/</code> folder in this project already has the engine, the walk-forward, the random-walk
control and the deflated-Sharpe calculation. If your idea can't survive those four, no amount of
parameter tuning will save it — and if it can, you'll know it for reasons better than a nice-looking equity curve.</p>
</div>

<p class="foot"><b>Method &amp; caveats.</b> All tests run on Bitstamp BTC/USD daily closes, 18 Aug 2011 to
23 Sep 2026, using a custom vectorised backtester with signals shifted one bar (no look-ahead) and costs of
0.08% per side plus 0.02% slippage unless stated. Long-or-cash only; no shorting, no leverage, no funding
costs — so real results would be slightly worse. Random-walk controls use GBM fitted to BTC's own drift and
volatility. Simulation studies (20,000 accounts, 300–500 trades each) are illustrative of the arithmetic
rather than forecasts. Deflated Sharpe Ratio follows Bailey &amp; López de Prado. RSI(2) uses a
&lt;10 / &gt;90 entry-exit pair; Bollinger uses a 20-day, 2σ band with a mid-band exit.
<br><br><b>Not investment advice.</b> I've deliberately shown strategies that most people would call
"winning" producing losses. The results here are backtests on a single asset over a period when Bitcoin
rose 7,800× — a rising tide that flatters every long-only strategy tested. Do not interpret any of this
as a recommendation to trade, and do not deploy capital against a backtest, including mine.</p>
</div></body></html>"""
open("trading_bot_feasibility.html","w").write(HTML)
print("HTML: %.0f KB"%(os.path.getsize("trading_bot_feasibility.html")/1024))
