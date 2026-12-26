#!/usr/bin/env python3
"""Decision journal. The single highest-value habit this project can encourage:
write down WHY before you act, then score yourself later against the snapshot you saw."""
import json, os, sys
from datetime import datetime, timezone

BASE=os.path.dirname(os.path.abspath(__file__))
J=os.path.join(BASE,"journal","decisions.jsonl")

def add(decision, reasoning, snapshot_path="/home/user/agent/state/latest.json", confidence=None, invalidation=None):
    rec={"ts":datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
         "decision":decision,"reasoning":reasoning,
         "confidence_1_10":confidence,"invalidation_condition":invalidation}
    if os.path.exists(snapshot_path):
        s=json.load(open(snapshot_path))
        rec["context"]={"price":s["signals"].get("price"),"drawdown":s["signals"].get("drawdown_pct"),
                        "regime":s["regime"].get("name"),"alerts":[a["title"] for a in s["alerts"]]}
    os.makedirs(os.path.dirname(J),exist_ok=True)
    with open(J,"a") as f: f.write(json.dumps(rec)+"\n")
    return rec

def review():
    if not os.path.exists(J): return []
    return [json.loads(l) for l in open(J) if l.strip()]

if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="add":
        d=sys.argv[2]; r=sys.argv[3] if len(sys.argv)>3 else ""
        print(json.dumps(add(d,r),indent=1))
    else:
        for r in review(): print(f"{r['ts']}  {r['decision']}")
