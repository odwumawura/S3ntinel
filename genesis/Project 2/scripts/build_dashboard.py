import os, re, html

def svg(p, cls="chart"):
    s = open(p).read()
    s = s[s.find("<svg"):]
    s = re.sub(r'<svg([^>]*?)width="[\d.]+pt" height="[\d.]+pt"', r'<svg\1', s, count=1)
    # make it responsive
    s = s.replace("<svg ", f'<svg class="{cls}" preserveAspectRatio="xMidYMid meet" ', 1)
    return s

charts = {k: svg(f"charts/{v}") for k,v in {
 "c1":"chart1_log_price.svg","c2":"chart2_underwater.svg","c3":"chart3_depth_recovery.svg",
 "c4":"chart4_current_cycle.svg","c5":"chart5_next_crash_outlook.svg","c6":"chart6_market_maturity.svg"}.items()}

HTML = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Bitcoin Crashes: History, Anatomy &amp; What Comes Next — 23 Sep 2026</title>
<style>
:root{{--bg:#0b0f18;--panel:#141b29;--panel2:#1a2334;--line:#243149;--fg:#e8edf7;--mut:#94a1b8;
--red:#ff4d5e;--orange:#ff9f43;--green:#25c685;--blue:#4d9fff;--pur:#b07cff;--yel:#ffd93d}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--fg);
font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
line-height:1.65;-webkit-font-smoothing:antialiased}}
.wrap{{max-width:1180px;margin:0 auto;padding:34px 22px 90px}}
h1{{font-size:clamp(26px,4.2vw,42px);line-height:1.15;margin:0 0 10px;letter-spacing:-.6px}}
h2{{font-size:clamp(20px,2.6vw,27px);margin:64px 0 6px;letter-spacing:-.3px;line-height:1.25}}
h3{{font-size:17px;margin:30px 0 8px;color:var(--fg)}}
.kicker{{color:var(--blue);font-weight:700;letter-spacing:2.2px;font-size:11.5px;text-transform:uppercase}}
.sub{{color:var(--mut);font-size:15px;margin:0 0 26px}}
.dek{{color:var(--mut);font-size:15.5px;margin:0 0 4px;max-width:78ch}}
p{{margin:14px 0}} li{{margin:9px 0}}
a{{color:var(--blue)}}
hr{{border:0;border-top:1px solid var(--line);margin:56px 0}}
.tiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(168px,1fr));gap:12px;margin:24px 0 8px}}
.tile{{background:var(--panel);border:1px solid var(--line);border-radius:13px;padding:15px 16px}}
.tile .l{{color:var(--mut);font-size:11px;text-transform:uppercase;letter-spacing:1.1px;font-weight:600}}
.tile .v{{font-size:25px;font-weight:800;margin-top:5px;letter-spacing:-.6px}}
.tile .d{{font-size:12px;color:var(--mut);margin-top:3px}}
.answer{{background:linear-gradient(180deg,#16203180,#141b2900);border:1px solid var(--line);
border-left:3px solid var(--blue);border-radius:12px;padding:20px 22px;margin:26px 0}}
.answer h3{{margin:0 0 6px;font-size:16.5px}}
.answer p{{margin:8px 0;color:#dfe6f3;font-size:15px}}
.card{{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px;margin:22px 0;overflow:hidden}}
.chart{{width:100%;height:auto;display:block}}
.cap{{color:var(--mut);font-size:12.8px;margin:10px 2px 0}}
table{{width:100%;border-collapse:collapse;margin:16px 0;font-size:13.6px}}
th{{text-align:left;background:var(--panel2);color:#cdd7e8;font-weight:700;padding:11px 12px;
border-bottom:1px solid var(--line);font-size:11.6px;text-transform:uppercase;letter-spacing:.7px;white-space:nowrap}}
td{{padding:11px 12px;border-bottom:1px solid #1d2740;vertical-align:top}}
tr:hover td{{background:#16203180}}
.num{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;font-weight:700}}
.neg{{color:var(--red)}} .pos{{color:var(--green)}}
.pill{{display:inline-block;padding:2px 9px;border-radius:99px;font-size:11px;font-weight:700;white-space:nowrap}}
.p-red{{background:#ff4d5e22;color:var(--red);border:1px solid #ff4d5e44}}
.p-or{{background:#ff9f4322;color:var(--orange);border:1px solid #ff9f4344}}
.p-gr{{background:#25c68522;color:var(--green);border:1px solid #25c68544}}
.p-bl{{background:#4d9fff22;color:var(--blue);border:1px solid #4d9fff44}}
.p-ye{{background:#ffd93d22;color:var(--yel);border:1px solid #ffd93d44}}
.scroll{{overflow-x:auto;-webkit-overflow-scrolling:touch}}
.steps{{list-style:none;padding:0;counter-reset:s}}
.steps li{{counter-increment:s;position:relative;padding-left:52px;margin:18px 0;color:#dfe6f3}}
.steps li::before{{content:counter(s);position:absolute;left:0;top:-1px;width:33px;height:33px;
background:var(--panel2);border:1px solid var(--line);border-radius:9px;color:var(--blue);
font-weight:800;display:flex;align-items:center;justify-content:center;font-size:14px}}
.steps b{{color:#fff}}
.two{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}
@media(max-width:760px){{.two{{grid-template-columns:1fr}}}}
.note{{background:#1a233480;border:1px solid var(--line);border-radius:12px;padding:15px 17px;
font-size:13.6px;color:var(--mut);margin:22px 0}}
.warn{{border-left:3px solid var(--orange)}}
.tag{{font-size:11.5px;color:var(--mut);font-weight:600}}
.src{{font-size:13px;color:var(--mut)}} .src li{{margin:7px 0}}
.foot{{margin-top:70px;padding-top:22px;border-top:1px solid var(--line);color:var(--mut);font-size:12.4px}}
</style></head><body><div class="wrap">

<div class="kicker">Crypto market research · 23 September 2026</div>
<h1>Bitcoin's crashes: how many, how they happened,<br>and what the data says about the next one</h1>
<p class="dek">Nine major busts since 2011, 55 corrections of 20% or more, and one of them is still running
right now. Everything below is rebuilt from daily price history (Bitstamp BTC/USD, 2011→today)
plus live prediction-market odds.</p>

<div class="tiles">
  <div class="tile"><div class="l">BTC now</div><div class="v">$85,745</div><div class="d">23 Sep 2026</div></div>
  <div class="tile"><div class="l">Below Oct '25 peak</div><div class="v neg">−31.3%</div><div class="d">peak $124,728</div></div>
  <div class="tile"><div class="l">Off the June low</div><div class="v pos">+46.5%</div><div class="d">low $58,526</div></div>
  <div class="tile"><div class="l">Biggest crash</div><div class="v neg">−93.6%</div><div class="d">2011 · Mt. Gox</div></div>
  <div class="tile"><div class="l">Corrections ≥20%</div><div class="v">55</div><div class="d">since Aug 2011</div></div>
  <div class="tile"><div class="l">Next bottom (consensus)</div><div class="v">Q4 2026</div><div class="d">$50k–$55k zone</div></div>
</div>

<div class="answer">
<h3>The three answers, up front</h3>
<p><b>1. How many?</b> Nine famous, market-wide busts — 2011, April 2013, 2013–15, 2017–18, March 2020,
May 2021, 2021–22, August 2024 (a shallow one at −26%) and the one running now — of which eight exceeded
−50%. Count by threshold rather than by headline and it's <b>55 separate drawdowns of 20%+, 33 of 30%+ and
14 of 50%+</b>. Crypto doesn't have rare crashes so much as a permanent drawdown habit.</p>
<p><b>2. How did they come about?</b> The same five-stage machine every time: <b>leverage builds up →
a macro/geopolitical trigger → forced liquidations into thin order books → a hidden counterparty fails →
capitulation.</b> What changes is only who fails. Mt. Gox in 2014, ICO mania in 2018, Celsius/3AC then
FTX in 2022, and in October 2025 a record <b>$19 billion</b> liquidation set off by Trump's China tariff
threat hitting a Binance collateral loophole with market makers already pulling liquidity.</p>
<p><b>3. When's the next one?</b> The crash that started in October 2025 is <i>not finished</i> by most
cycle models. The consensus bottom window is <b>October–December 2026</b> around <b>$50,000–$55,000</b>
(CryptoQuant, Glassnode, Benjamin Cowen, PlanB all converge there), with bearish outliers at $40k,
$28.5k, and $20–25k by end-2027. But real-money markets disagree with the bears: Polymarket prices only
<b>6%</b> on a dip below $50k this year and <b>42%</b> on reaching $100k. The deeper structural point:
each cycle's crash has been shallower than the last (94% → 85% → 83% → 76% → 53%), so the next one
probably hurts less in percentage terms than the last one did.</p>
</div>

<h2>1 · How many crypto crashes have there been?</h2>
<p>Depends on the bar you set, and it's worth being precise, because "crypto crash" gets used for
everything from a 20% wobble to a 94% wipeout. I ran a drawdown detector over the full daily series:</p>

<div class="scroll">
<table>
<tr><th>Bar</th><th class="num">Count</th><th>What they were</th></tr>
<tr><td><b>≥50% (true bear markets)</b></td><td class="num">14</td><td>2011, 2013 ×3, 2014, 2015, 2018 ×4, 2020, 2021, 2022, 2025–26</td></tr>
<tr><td><b>≥30% (serious crash)</b></td><td class="num">33</td><td>Roughly one every five months for fifteen years</td></tr>
<tr><td><b>≥20% (technical bear market)</b></td><td class="num">55</td><td>Roughly one every 3–4 months</td></tr>
<tr><td><b>Famous, market-wide busts</b></td><td class="num">9</td><td>The ones with names and narratives — listed in detail below (8 of the 9 exceeded 50%)</td></tr>
</table>
</div>
<p class="cap">Source: own calculation on Bitstamp BTC/USD daily closes, 18 Aug 2011 → 23 Sep 2026.
Also, Bitcoin has spent <b>43% of its entire life more than 50% below its all-time high</b>, and
<b>74% of it more than 20% below</b>. Deep drawdown is the normal state, not the exception.</p>

<h3>The nine busts in detail</h3>
<div class="scroll">
<table>
<tr><th>Crash</th><th class="num">Peak</th><th class="num">Trough</th><th class="num">Drop</th><th class="num">Months to recover</th><th>What actually happened</th></tr>
<tr><td><b>2011</b> Mt. Gox hack<br><span class="tag">Jun–Nov 2011</span></td><td class="num">$31.50</td><td class="num">$2.01</td><td class="num neg">−93.6%</td><td class="num">20</td><td>Hackers breached Mt. Gox, which handled ~90% of all Bitcoin volume, and dumped stolen coins. Price briefly printed a penny.</td></tr>
<tr><td><b>April 2013</b> Mt. Gox meltdown<br><span class="tag">9–16 Apr 2013</span></td><td class="num">$229</td><td class="num">$68</td><td class="num neg">−70.3%</td><td class="num">7</td><td>Mt. Gox's order book collapsed under the load of the first real retail mania at $260, amplified by a DDoS. −79% in a day.</td></tr>
<tr><td><b>2013–15</b> China ban + Mt. Gox bankruptcy<br><span class="tag">Nov 2013–Jan 2015</span></td><td class="num">$1,120</td><td class="num">$171</td><td class="num neg">−84.7%</td><td class="num">39</td><td>PBoC barred banks from touching Bitcoin weeks after the first $1,000 print, then Mt. Gox filed bankruptcy admitting ~850,000 BTC lost.</td></tr>
<tr><td><b>2017–18</b> ICO bubble bust<br><span class="tag">Dec 2017–Dec 2018</span></td><td class="num">$18,953</td><td class="num">$3,180</td><td class="num neg">−83.2%</td><td class="num">36</td><td>ICO mania funded by pure speculation; CME/CBOE futures launched almost exactly at the top; Korean and Japanese crackdowns plus exchange hacks drained confidence.</td></tr>
<tr><td><b>March 2020</b> COVID crash<br><span class="tag">Feb–Mar 2020</span></td><td class="num">$10,364</td><td class="num">$4,842</td><td class="num neg">−53.3%</td><td class="num">5.5</td><td>Global dash for cash. Bitcoin lost half its value in a week — "Black Thursday" — proving it trades as a risk asset, not a haven.</td></tr>
<tr><td><b>May 2021</b> Tesla + China<br><span class="tag">Apr–Jul 2021</span></td><td class="num">$62,986</td><td class="num">$29,787</td><td class="num neg">−52.7%</td><td class="num">6</td><td>Tesla reversed its Bitcoin payments; China banned mining (then ~65% of global hashrate); record leverage unwound violently.</td></tr>
<tr><td><b>2021–22</b> Fed + Terra + FTX<br><span class="tag">Nov 2021–Nov 2022</span></td><td class="num">$64,921</td><td class="num">$15,766</td><td class="num neg">−75.7%</td><td class="num">28</td><td>The widest crash: fastest Fed tightening since the 1980s, then Terra/LUNA, Three Arrows and Celsius failed, and FTX's fraud was exposed in Nov 2022.</td></tr>
<tr><td><b>August 2024</b> yen carry unwind<br><span class="tag">Mar–Aug 2024</span></td><td class="num">$73,121</td><td class="num">$54,014</td><td class="num neg">−26.1%</td><td class="num">8</td><td>A Bank of Japan hike unwound the yen carry trade and everything levered got sold. Shallow and fast — a preview of the new regime.</td></tr>
<tr><td><b>Oct 2025 → today</b><br><span class="tag">still running</span></td><td class="num">$124,728</td><td class="num">$58,526</td><td class="num neg">−53.1%</td><td class="num"><span class="pill p-ye">ongoing</span></td><td>10 Oct 2025: a record <b>$19B liquidation</b> in under 24 hours — Trump's 100% China tariff threat hit a Binance collateral-pricing loophole while market makers had already pulled liquidity. Then a Fed hiking cycle and ETF outflows ground Bitcoin down into June 2026.</td></tr>
</table>
</div>
<p class="cap">Peak/trough prices from Bitstamp daily closes except 2011 (intraday, pre-daily-data era).
"Months to recover" = time to reclaim the prior peak.</p>

<div class="card">{charts['c1']}
<p class="cap">Every crash on one log-scale chart. Note the shape: vertical panic down, then a slow multi-year climb back. The shaded bands are crash windows.</p></div>

<div class="card">{charts['c2']}
<p class="cap">The "underwater" curve — how far below the all-time high Bitcoin sat on every day since 2011. The red area is where holders were losing money.</p></div>

<h2>2 · How do these crashes actually come about?</h2>
<p>Strip away the narratives and every crash since 2011 runs the same five-stage sequence. This is the
single most useful thing in this whole page, because it's how you recognise the next one while it's forming.</p>

<ol class="steps">
<li><b>Leverage builds up where nobody's looking.</b> Funding rates spike, open interest hits records, and
traders move from holding coins to betting on coins via perpetual futures — often cross-margined across
several assets at once, so one losing position can force the sale of everything else.</li>
<li><b>A trigger arrives from outside crypto.</b> China's bank ban (2013), the pandemic (2020), a Fed
tightening cycle (2022), a tariff announcement (Oct 2025). Crypto has never crashed purely for crypto
reasons at a cycle peak — it needs a macro shove, because that's what turns conviction into exits.</li>
<li><b>Forced selling hits a book that isn't deep enough.</b> Margin calls and exchanges' automated
deleveraging engines fire at once. October 2025 was the extreme version: roughly $9.9 billion was wiped
out in 40 minutes, and a $90 million stablecoin mispricing on one exchange cascaded into a $19 billion
global event affecting 1.6 million traders.</li>
<li><b>A hidden counterparty fails.</b> This is what converts a fall into a bear market. Mt. Gox in 2014.
Celsius, Three Arrows and FTX in 2022. In 2025–26 it was market makers — delta-neutral desks that
provide liquidity were forced into selling themselves, and the order books still haven't refilled.</li>
<li><b>Capitulation, then boredom, then rebuilding.</b> A volume spike, funding rates flipping negative,
"crypto is dead" headlines — then 6 to 18 months of accumulation before retail interest returns. The
crash is a day; the recovery is years.</li>
</ol>

<div class="note warn"><b>The pattern that matters:</b> crashes are triggered by macro, but made catastrophic
by leverage and by one fragile institution. If you want to see the next one coming, watch funding rates and
open interest for stage 1, and watch for any single firm whose balance sheet depends on the market not falling.</div>

<h2>3 · The trend: each crash is shallower than the last</h2>
<p>This is the most important chart on the page for anyone trying to model the future. Peak-to-trough
declines have compressed for fifteen years.</p>

<div class="card">{charts['c3']}
<p class="cap">Left: crash depth, in order. Right: how long it took to get back to the old high. Depth is falling; recovery time is not.</p></div>

<h3>Why the declines keep shrinking</h3>
<ul>
<li><b>Market cap and depth.</b> Moving a $2 trillion asset by 80% requires vastly more capital outflow than moving a $10 billion one by 90%.</li>
<li><b>Who holds it changed.</b> Spot ETFs put Bitcoin in pension, RIA and corporate-treasury accounts that don't panic-sell on a bad weekend. BlackRock, ARK and Fidelity drove a $999 million single-day ETF inflow on 21 September 2026 — the largest since October 2025.</li>
<li><b>Leverage is smaller relative to the market.</b> The October 2025 flush was brutal precisely because it was the last of the excess being removed.</li>
<li><b>But downside tail risk didn't disappear</b> — it just moved from an 84% wipeout to a 53% one, which is still enough to halve your money.</li>
</ul>

<div class="card">{charts['c6']}
<p class="cap">Volatility has fallen structurally (187% annualised in 2011 → ~47% in 2026), but the number of days spent more than 20% underwater has not improved.</p></div>

<h2>4 · The crash happening right now</h2>
<div class="card">{charts['c4']}
<p class="cap">Cycle peak $124,728 (6 Oct 2025) → cycle low $58,526 (30 Jun 2026) = −53.1% over 267 days, then a +46.5% rebound to $85,745.</p></div>

<p>Two things make this cycle different from every previous one:</p>
<div class="two">
<div class="note"><b>It broke the halving cycle's shape.</b> The all-time high arrived <i>before</i> the April 2024
halving for the first time — something that had never happened in four cycles — which is why analysts
are now openly arguing about whether the four-year pattern still exists at all.</p></div>
<div class="note"><b>It's a slow grind, not a single panic.</b> Instead of one cathartic −80% flush, this was
five separate leg-downs spread over nine months, with ETF outflows doing the damage rather than a single
exchange blowing up. Cumulative net ETF inflows are still around $53 billion, down from a $63 billion peak —
the institutions trimmed, they didn't flee.</div>
</div>

<p>The recovery has been real: Bitcoin closed above its 50-week moving average for the first time in
nearly a year, and it did it while absorbing two negative catalysts in 48 hours — the Senate killing the
CLARITY Act on 15 September and the Fed raising rates 25bp on 16 September, its first hike since 2023.
It was the first bear-market resistance that this cycle actually cleared.</p>

<h2>5 · What's the prediction for the next one?</h2>
<p>Here's the honest framing: <b>nobody can time a crash</b>, and the two credible camps disagree
sharply right now. But they disagree within a narrow enough range to be useful.</p>

<div class="card">{charts['c5']}
<p class="cap">Left: published analyst bottom targets vs. today's price. Right: live Polymarket odds, 23 September 2026.</p></div>

<h3>The bear case (the crash isn't over)</h3>
<div class="scroll">
<table>
<tr><th>Source</th><th>Method</th><th>Target &amp; timing</th><th class="num">Depth from ATH</th></tr>
<tr><td><b>Cycle-model consensus</b><br><span class="tag">CryptoQuant · Glassnode · PlanB · Mudrex</span></td><td>Halving-cycle timing + 200-week moving average</td><td><b>$50,000–$55,000</b>, bottom window <b>Oct–Dec 2026</b>. Historically every cycle bottomed 24–28 months post-halving, which lands right there.</td><td class="num neg">−56% to −60%</td></tr>
<tr><td><b>Benjamin Cowen</b><br><span class="tag">Into The Cryptoverse</span></td><td>Four-year cycle + on-chain (realised price, balance price)</td><td>Bottom late Q3 / early Q4 2026. Notes $40,000 would be −68% and <i>still the mildest bear market in Bitcoin's history</i>.</td><td class="num neg">−68%</td></tr>
<tr><td><b>CryptoCon</b><br><span class="tag">called the previous cycle top</span></td><td>"Bear Bands" support model</td><td>$44,500 Aug–Oct 2026, then a final low near <b>$28,500 between Nov 2026 and Jan 2027</b>.</td><td class="num neg">−77%</td></tr>
<tr><td><b>Rastani / Proctor</b></td><td>Elliott Wave (five-wave cycle completed at $126k)</td><td>A bounce first, then <b>$20,000–$25,000 by end-2027</b> (Proctor's own target is $3,500).</td><td class="num neg">−80% to −84%</td></tr>
</table>
</div>

<h3>The bull case (the cycle has changed)</h3>
<ul>
<li><b>Tom Lee (Fundstrat):</b> the four-year cycle has been shattered by ETF flows and institutional
ownership. If he's right, the low is already in at $58,526.</li>
<li><b>Grayscale:</b> one 25bp hike is not a 2022-style tightening cycle. In 2022 the Fed hiked relentlessly
for over a year; this time the Fed has signalled only one or two more moves, which is too little to pull
capital out of crypto.</li>
<li><b>The market itself agrees with the bulls.</b> Polymarket's live odds have reached $100,000 by year-end
at <b>42%</b>, $110k at 22% and $120k at 13.5%, versus just <b>6%</b> for a dip below $50,000 and
<b>3.5%</b> below $40,000. Betting below $50,000 has been a losing trade all year.</li>
</ul>

<h3>Real-money odds, right now</h3>
<div class="scroll">
<table>
<tr><th>Market</th><th class="num">Implied probability</th><th>Read</th></tr>
<tr><td>BTC dips below $55,000 by 31 Dec 2026</td><td class="num neg">8.5%</td><td rowspan="3">Deep-crash insurance is cheap. The market assigns ~6% to sub-$50k and ~2% to the doomsday sub-$15k scenario.</td></tr>
<tr><td>BTC dips below $50,000 by 31 Dec 2026</td><td class="num neg">6.0%</td></tr>
<tr><td>BTC dips below $40,000 by 31 Dec 2026</td><td class="num neg">3.5%</td></tr>
<tr><td>BTC reaches $100,000 by 31 Dec 2026</td><td class="num pos">42.0%</td><td rowspan="3">The upside is not being priced as a longshot either — sub-50% for six figures is genuinely a coin-flip-ish market.</td></tr>
<tr><td>BTC reaches $110,000 by 31 Dec 2026</td><td class="num pos">22.0%</td></tr>
<tr><td>BTC reaches $120,000 by 31 Dec 2026</td><td class="num pos">13.5%</td></tr>
<tr><td>New all-time high by 31 Dec 2026</td><td class="num pos">10.0%</td><td>A new record this year is priced as unlikely — ~1-in-10.</td></tr>
</table>
</div>

<div class="answer" style="border-left-color:var(--orange)">
<h3>The synthesis: my read of the data</h3>
<p><b>The base case is a re-test, not a second collapse.</b> Cycle models and the 200-week moving average
cluster around <b>$50k–$55k in Q4 2026</b>, and that zone has not been tested this cycle — the June low
stopped at $58,526. A move there would make the total drawdown about −57%, which is the mildest bear
market in Bitcoin's history and exactly in line with the fifteen-year shallowing trend.</p>
<p><b>The "next" crash, though, is a 2028–29 problem, not a 2026 one.</b> Every prior cycle peaked
12–18 months <i>after</i> the halving. The next halving is expected around 2028. If the four-year rhythm
survives its current stress test, the next genuine crash window is roughly <b>late 2029 into 2030</b> —
and on trend it would be another shallower one, in the −40% to −55% range.</p>
<p><b>What would break this view:</b> a spike in funding rates and open interest back to late-2025 levels
(stage 1), the 200-week moving average giving way at ~$50k–55k on heavy volume (stage 3 turning into
stage 4), or ETF flows flipping persistently negative. Equally, a clean monthly close above $87,500 and
sustained ETF inflows would suggest the bottom is already in.</p>
</div>

<h2>6 · What to watch from here</h2>
<div class="scroll">
<table>
<tr><th>Signal</th><th>Where it stands (23 Sep 2026)</th><th>Why it matters</th></tr>
<tr><td><b>200-week moving average</b></td><td>~$50,000–$55,000</td><td>The line that has marked every cycle bottom. Untested this cycle.</td></tr>
<tr><td><b>June 2026 low</b></td><td>$58,526</td><td>Holding it builds a higher-low structure; losing it opens the door to $50k.</td></tr>
<tr><td><b>200-day / 50-day EMA</b></td><td>$73,352 / $74,494 — golden cross in place</td><td>A sustained break below $73k invalidates the recovery.</td></tr>
<tr><td><b>ETF flows</b></td><td>+$999M in one day on 21 Sep; cumulative ~$53B</td><td>The structural difference this cycle. Watch for a return to the persistent outflows of H1 2026.</td></tr>
<tr><td><b>Funding rates &amp; open interest</b></td><td>Reset by the Oct 2025 flush</td><td>Stage 1 of every crash. A return to extremes is the earliest warning.</td></tr>
<tr><td><b>Fed policy</b></td><td>3.75–4.00%, first hike since 2023 delivered 16 Sep</td><td>Grayscale's argument only holds if the hiking stops here.</td></tr>
<tr><td><b>Regulation</b></td><td>CLARITY Act failed in the Senate 15 Sep; CFTC rulemaking advancing; FCA regime from Oct 2027</td><td>Rules attract institutional capital or deter it. Currently messy but net-positive.</td></tr>
<tr><td><b>Next halving</b></td><td>Expected ~2028</td><td>Anchors where the next cycle peak — and the crash after it — likely falls.</td></tr>
</table>
</div>

<div class="note"><b>Method &amp; sources.</b> Price history: Bitstamp BTC/USD and ETH/USD daily OHLC via public
API, 18 Aug 2011 → 23 Sep 2026 (5,516 daily bars), cross-checked against Yahoo Finance and CoinGecko.
Drawdown counts and episode detection are my own calculation over that series, with a 20% rally required
to separate distinct episodes. Live odds: Polymarket Gamma API and Kalshi. Analyst targets from published
interviews and research notes (CryptoCon, Benjamin Cowen/Coinpedia, Mudrex, Ricoshet/Yahoo Finance
covering Rastani &amp; Proctor, Tom Lee, Grayscale, CryptoQuant, Glassnode). Crash narratives from
contemporaneous reporting in Reuters, Forbes, Cointelegraph and Investopedia.
Pre-2011-August figures are intraday, as no reliable daily series exists.</div>

<p class="foot"><b>Not investment advice.</b> Everything above is a description of historical data and
published opinions, not a recommendation. Bitcoin can lose more than half its value in a matter of months —
it has done so nine times — and past drawdown patterns offer no guarantee that the next one is shallower.
Analyst price targets have an extremely poor track record. Position accordingly.</p>

</div></body></html>"""
open("bitcoin_crashes_report.html","w").write(HTML)
print("HTML: %.0f KB"%(os.path.getsize("bitcoin_crashes_report.html")/1024))
