#!/usr/bin/env python3
"""
Trader's Companion — a read-only situational-awareness agent.

DESIGN PRINCIPLE: this agent does not predict price and does not place orders.
It reduces time-to-awareness, keeps provenance on every claim, surfaces conflicts
between sources, and refuses to manufacture a signal when there isn't one.
"""
import json, os, sys, argparse, textwrap
from datetime import datetime, timezone
import collectors, analysis
from evidence import Snapshot, now_iso

STATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state")
JOURNAL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "journal")

# ---------------------------------------------------------------- config
# Thresholds the trader cares about. Edit these, not the code.
LEVELS = {
    "cycle_low_2026":   58526,   # June 2026 low — bull/bear line for this cycle
    "breakout_zone":    87500,   # first bear-market resistance cleared
    "reclaim_ath":      124728,  # full recovery
}
WATCH_LEVELS = [80000, 85000, 87500, 90000, 95000]

def build_brief(snapshot):
    s=snapshot.signals; reg=snapshot.regime
    L=[]
    w=L.append
    w(f"TRADER'S COMPANION BRIEFING — {snapshot.taken_at}")
    w("="*78)
    w("")
    # --- headline
    if s.get("price"):
        w(f"BTC ${s['price']:,.0f}   |   {s['drawdown_pct']:+.1f}% from ATH (${s['ath']:,.0f})   "
          f"|   {s['above_cycle_low_pct']:+.1f}% off the {s['cycle_low_date']} low")
        w(f"Regime: {reg['name'].upper()}  ({reg['confidence']} confidence)")
        w(f"Why: {reg['why']}")
        w("")
    # --- what changed
    w("WHAT CHANGED SINCE LAST SNAPSHOT")
    w("-"*78)
    for c in snapshot.changes: w(f"  • {c['detail']}")
    w("")
    # --- alerts by severity
    for sev in ["act","watch","info"]:
        rows=[a for a in snapshot.alerts if a.severity==sev]
        if not rows: continue
        w(f"{sev.upper()}")
        w("-"*78)
        for a in rows: 
            w(f"  [{a.severity}] {a.title}")
            for line in textwrap.wrap(a.detail, 92): w(f"        {line}")
        w("")
    # --- key levels
    if s.get("price"):
        w("KEY LEVELS")
        w("-"*78)
        w(f"  200-week MA (cycle-bottom line)     ${s['ma1400']:>9,.0f}   price is {s['above_200wma_pct']:+.1f}% vs this")
        w(f"  200-day MA  (trend filter)          ${s['ma200']:>9,.0f}   price is {s['above_200dma_pct']:+.1f}% vs this")
        w(f"  June 2026 cycle low                 ${LEVELS['cycle_low_2026']:>9,.0f}   price is {(s['price']/LEVELS['cycle_low_2026']-1)*100:+.1f}% vs this")
        w(f"  Breakout confirmation               ${LEVELS['breakout_zone']:>9,.0f}")
        w(f"  Full recovery (ATH)                 ${LEVELS['reclaim_ath']:>9,.0f}   needs {s['gain_to_ath_pct']:+.1f}%")
        w("")
    # --- contradictions
    if snapshot.contradictions:
        w("WHERE THE EVIDENCE CONFLICTS  (read this before acting on anything above)")
        w("-"*78)
        for c in snapshot.contradictions:
            w(f"  ! {c['pair']}")
            for line in textwrap.wrap(c['conflict'], 90): w(f"      {line}")
            for line in textwrap.wrap("Why it matters: "+c['why_it_matters'], 90): w(f"      {line}")
            for line in textwrap.wrap("Resolution: "+c['resolution'], 90): w(f"      {line}")
            w("")
    # --- base rates
    if s.get("base_n"):
        w("HISTORICAL BASE RATES FOR THIS STATE")
        w("-"*78)
        w(f"  Comparable historical episodes: {s['base_n']}  (drawdown band ~{s['drawdown_pct']:.0f}%)")
        w(f"  Median further drawdown from here:  {s['base_median_further_dd']:+.1f}%")
        w(f"  Fell another 20%+:                  {s['base_pct_fell_20_more']:.0f}% of the time")
        w(f"  Below entry after 12 months:        {s['base_pct_negative_12m']:.0f}% of the time")
        w(f"  Made a new ATH within 12 months:    {s['base_pct_new_ath_12m']:.0f}% of the time")
        w(f"  Median 12-month return:             {s['base_median_12m']:+.1f}%")
        w("")
        w("  NOTE: these are frequency statistics from a small number of independent episodes.")
        w("  They describe the distribution, not the outcome. Bimodal, not bell-shaped.")
        w("")
    # --- evidence with provenance
    w("EVIDENCE TABLE  (every row carries its source)")
    w("-"*78)
    fam={"onchain":"ON-CHAIN","market":"MARKET","derivative":"DERIVATIVES","sentiment":"SENTIMENT",
         "macro":"MACRO","news":"NEWS"}
    for f in ["market","onchain","derivative","sentiment","macro","news"]:
        rows=[e for e in snapshot.evidence if (e.family if hasattr(e,'family') else e['family'])==f]
        if not rows: continue
        w(f"  {fam[f]}")
        for e in rows:
            g=(lambda k: getattr(e,k) if hasattr(e,k) else e[k])
            if g("value") is None:
                w(f"    – {g('label')}: UNAVAILABLE ({g('note')})")
            else:
                w(f"    – {g('label')}: {g('display')}")
                if g("note"): w(f"        {g('note')}")
        w("")
    w("")
    h=s.get("_source_health") or {}
    if h:
        w(f"SOURCE HEALTH: {h.get('sources_ok')}/{h.get('sources_total')} live"
          + (f"  |  failed: {', '.join(h['failed'])}" if h.get('failed') else "  |  all sources responding"))
        w("")
    w("="*78)
    w("DEFAULT RECOMMENDATION: NO ACTION.")
    w("This agent surfaces evidence and conflicts. It does not issue buy/sell signals,")
    w("and it will tell you 'nothing changed' whenever that is the truth.")
    w("="*78)
    return "\n".join(L)

def run(verbose=True, save=True):
    ev=[]
    ev += collectors.collect_onchain()
    ev += collectors.collect_market()
    ev += collectors.collect_sentiment()
    ev += collectors.collect_macro()
    news_ev, news_items = collectors.collect_news()
    ev += news_ev
    sig = analysis.compute_signals(ev)
    reg = analysis.classify_regime(sig)
    contra = analysis.find_contradictions(ev, sig)
    changes = analysis.detect_changes(sig, ev, STATE_DIR)
    alerts = analysis.build_alerts(sig, ev, contra)
    health = analysis.source_health(ev)
    snap = Snapshot(taken_at=now_iso(), evidence=ev, signals=sig, regime=reg,
                    alerts=alerts, changes=changes, contradictions=contra, brief="")
    snap.signals["_source_health"]=health
    snap.brief = build_brief(snap)
    if save:
        os.makedirs(STATE_DIR, exist_ok=True)
        fn=os.path.join(STATE_DIR, f"snapshot_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}.json")
        json.dump(snap.to_dict(), open(fn,"w"), indent=1, default=str)
        latest=os.path.join(STATE_DIR,"latest.json")
        json.dump(snap.to_dict(), open(latest,"w"), indent=1, default=str)
        if verbose: print(f"[saved] {fn}")
    return snap

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--quiet",action="store_true")
    ap.add_argument("--json",action="store_true",help="emit raw snapshot json")
    a=ap.parse_args()
    sn=run(verbose=not a.quiet, save=not a.json)
    if a.json: print(json.dumps(sn.to_dict(), indent=1, default=str))
    else: print(sn.brief)
