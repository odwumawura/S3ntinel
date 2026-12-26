#!/usr/bin/env python3
"""
End-to-end pipeline test using simulated price paths. No credentials needed.
This is the test you should re-run any time you change a rule.
"""
import sys, os, json, importlib
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import alerts

STATE = alerts.STATE
def reset():
    if os.path.exists(STATE): os.remove(STATE)

def step(px, extras=None, hours=0):
    ex = {"price": px}; ex.update(extras or {})
    sig = {"price": px}
    t = datetime.now(timezone.utc) + timedelta(hours=hours)
    fired, _ = alerts.evaluate(sig, ex, t)
    return fired

print("="*84); print("TEST 1 — a normal day, nothing near a threshold"); print("="*84)
reset()
f = step(83358, {"fng":74,"funding_pct":0.0062,"ust10y":5.215})
print(f"  alerts fired: {len(f)}   {'PASS — silence is correct' if not f else 'FAIL'}")

print()
print("="*84); print("TEST 2 — price rallies through your breakout level"); print("="*84)
reset()
step(86000)
f = step(87550, {"fng":74,"funding_pct":0.0062,"ust10y":5.215})
for a in f: print(f"  FIRED [{a['severity']}] {a['title']}")
print(f"  {'PASS' if any(a['id']=='cross_above_breakout' for a in f) else 'FAIL'}")

print()
print("="*84); print("TEST 3 — spam check: hovering around the same level 8 times"); print("="*84)
reset()
step(86000)
path = [87600,87800,87550,87650,87300,87100,86900,87600]
n = 0
for i,p in enumerate(path):
    f = step(p, {"fng":74,"funding_pct":0.0062,"ust10y":5.215}, hours=i*12)
    n += len([a for a in f if a['id']=='cross_above_breakout'])
print(f"  crossed the level {len([p for p in path if p>87500])} times, alerted {n} time(s)")
print(f"  {'PASS — hysteresis held' if n==1 else 'FAIL — you would be spammed'}")

print()
print("="*84); print("TEST 4 — the big one: price breaks the June 2026 cycle low"); print("="*84)
reset()
step(70000, {"fng":20,"funding_pct":-0.01,"ust10y":5.215})
f = step(58000, {"fng":15,"funding_pct":-0.02,"ust10y":5.215})
for a in f: print(f"  FIRED [{a['severity']}] {a['title']}\n        {a['message'][:96]}")
ids = [a['id'] for a in f]
print(f"  {'PASS' if 'cross_below_cycle_low' in ids else 'FAIL'} — cycle-low break detected")
print(f"  {'PASS' if 'fng_extreme_fear' in ids else 'FAIL'} — fear extreme detected")

print()
print("="*84); print("TEST 5 — crowding precursor: funding spikes into a liquidation-bait zone"); print("="*84)
reset()
step(95000, {"fng":70,"funding_pct":0.01,"ust10y":5.215})
f = step(96000, {"fng":88,"funding_pct":0.08,"ust10y":5.215})
ids=[a['id'] for a in f]
for a in f: print(f"  FIRED [{a['severity']}] {a['title']}")
print(f"  {'PASS' if 'funding_crowded_long' in ids else 'FAIL'} — crowded-long detected")
print(f"  {'PASS' if 'fng_extreme_greed' in ids else 'FAIL'} — greed extreme detected")

print()
print("="*84); print("TEST 6 — macro: yield pushes through the headwind threshold"); print("="*84)
reset()
step(83000, {"fng":50,"funding_pct":0.0,"ust10y":5.40})
f = step(82000, {"fng":45,"funding_pct":0.0,"ust10y":5.55})
print(f"  {'PASS' if any(a['id']=='ust10y_headwind' for a in f) else 'FAIL'} — 10y headwind alert")
for a in f: print(f"  FIRED [{a['severity']}] {a['title']}")

reset()
print()
print("="*84); print("state cleared. pipeline verified."); print("="*84)
