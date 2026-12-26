"""Standardised evidence schema. Every fact the agent reports carries its provenance."""
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
import hashlib, json

@dataclass
class Evidence:
    key: str                 # machine name, e.g. "onchain.hashrate"
    label: str               # human label
    value: object            # raw value
    display: str             # formatted for humans
    source: str              # URL or named provider
    as_of: str               # ISO timestamp of the observation
    family: str              # onchain | market | derivative | sentiment | news | macro
    confidence: str = "high" # high | medium | low  (data reliability, NOT predictive power)
    note: str = ""           # plain-English interpretation
    stale: bool = False

    def to_dict(self): return asdict(self)

@dataclass
class Alert:
    severity: str      # info | watch | act
    title: str
    detail: str
    evidence_keys: list = field(default_factory=list)

@dataclass
class Snapshot:
    taken_at: str
    evidence: list
    signals: dict
    regime: dict
    alerts: list
    changes: list
    contradictions: list
    brief: str

    def to_dict(self):
        return {"taken_at":self.taken_at,
                "evidence":[e.to_dict() if hasattr(e,'to_dict') else e for e in self.evidence],
                "signals":self.signals,"regime":self.regime,
                "alerts":[a.__dict__ for a in self.alerts],
                "changes":self.changes,"contradictions":self.contradictions,"brief":self.brief}

def now_iso(): return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
