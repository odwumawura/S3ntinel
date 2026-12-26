import numpy as np
np.random.seed(11)
N=20000; TRADES=300

def sim(p, win, loss, n=N, t=TRADES, slip_p=0.0, slip_loss=None, slip_to=None):
    """simulate n accounts of t trades. Returns final multiples."""
    outs=np.random.random((n,t))<p
    r=np.where(outs, win, loss)
    if slip_p>0:
        slip=np.random.random((n,t))<slip_p
        r=np.where(slip & ~outs, slip_to, r)
    return np.prod(1+r,axis=1)

print("="*104)
print("THE ACTUAL ANSWER TO 'PROFITABLE MORE TIMES THAN IT LOSES'")
print("="*104)
print(f"20,000 simulated accounts per strategy, 300 trades each. No leverage.\n")

cases=[
 ("A. 75% win rate", 0.75, +0.015, -0.060, 0.0, None, None),
 ("B. 75% win rate + crash slippage", 0.75, +0.015, -0.060, 0.03, -0.060, -0.150),
 ("C. 60% win rate", 0.60, +0.015, -0.060, 0.0, None, None),
 ("D. 40% win rate", 0.40, +0.060, -0.025, 0.0, None, None),
]
print(f"{'Strategy':<36}{'Win rate':>10}{'Avg win':>9}{'Avg loss':>9}{'Expectancy':>12}{'Median 300 trades':>19}{'% accounts down':>17}")
for label,p,w,l,sp,sl,st in cases:
    exp=p*w+(1-p)*l
    f=sim(p,w,l,slip_p=sp,slip_loss=sl,slip_to=st)
    print(f"{label:<36}{p*100:>9.0f}%{w*100:>8.1f}%{l*100:>8.1f}%{exp*100:>11.2f}%{np.median(f):>18.2f}x{(f<1).mean()*100:>16.0f}%")
print()
print("Read rows A and D together. That is the whole lesson:")
print("  - Strategy A wins 75% of its trades and the median account still LOSES MONEY, because the")
print("    25% of losses are 4x the size of the wins. High win rate, negative skew, bleed to zero.")
print("  - Strategy D wins only 40% of its trades and the median account grows, because its winners")
print("    are 2.4x its losers. Low win rate, positive skew, profitable.")
print("  - Every trade in A feels like a win. That is exactly why people keep running unprofitable bots.")
print()
print(f"  Note A vs B: adding realistic crash slippage (3% of trades fill 15% worse than intended)")
print(f"  takes strategy A's median from {np.median(sim(0.75,0.015,-0.06)):.2f}x to "
      f"{np.median(sim(0.75,0.015,-0.06,slip_p=0.03,slip_to=-0.15)):.2f}x. Stops are not guarantees.")

print("\n"+"="*104)
print("POSITION SIZING: same edge, same signals, different bet size")
print("="*104)
p=0.55   # even-money edge, 55% win rate
print(f"An even-money bot with a genuine edge: 55% win rate, +100% and -100% of the BET.")
print(f"Kelly optimum = 2p - 1 = {(2*p-1)*100:.0f}% of capital per trade. Beyond 2x Kelly the growth rate goes negative.\n")
print(f"{'Fraction of capital risked':>28}{'Multiple of Kelly':>20}{'Median 500 trades':>20}{'% ruined (<10% left)':>23}")
for f in [0.02,0.05,0.10,0.15,0.20,0.30,0.50,1.00]:
    tr=np.where(np.random.random((N,500))<p, f, -f)
    fin=np.prod(1+tr,axis=1)
    print(f"{f*100:>27.0f}%{f/(2*p-1):>19.1f}x{np.median(fin):>19.3f}x{(fin<0.10).mean()*100:>22.1f}%")
print()
print("Nothing about the SIGNALS changed across those rows. Only the size. At Kelly (10%) the median")
print("account compounds at the optimal rate; at 4x Kelly it bleeds to nothing; at 10x Kelly it is wiped out.")
print("This is why 'I have a winning strategy' and 'I have a profitable account' are different claims.")

print("\n"+"="*104)
print("HOW MANY TRADES BEFORE YOU CAN TRUST A WIN RATE?")
print("="*104)
print("Observing a win rate does not tell you the true win rate. 95% confidence interval width:\n")
print(f"{'Observed win rate':>19}{'after 50 trades':>20}{'after 250':>14}{'after 1,000':>15}{'after 5,000':>15}")
from scipy import stats as st
for p_obs in [0.40,0.55,0.70,0.85]:
    row=f"{p_obs*100:>18.0f}%"
    for n in [50,250,1000,5000]:
        se=np.sqrt(p_obs*(1-p_obs)/n)
        row+=f"{'±'+format(1.96*se*100,'.1f')+'pt':>20}" if n==50 else f"{'±'+format(1.96*se*100,'.1f')+'pt':>14}" if n==250 else f"{'±'+format(1.96*se*100,'.1f')+'pt':>15}" if n==1000 else f"{'±'+format(1.96*se*100,'.1f')+'pt':>15}"
    print(row)
print()
print("  After 50 trades a 70% win rate is statistically indistinguishable from a 58% one.")
print("  You need roughly 1,000 trades before the estimate is worth acting on. Most bots are")
print("  judged on a few dozen trades and then either scaled up or abandoned on pure noise.")
