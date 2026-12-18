from __future__ import annotations
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class Evidence:
    key: str
    label: str
    value: Any
    display: str
    source: str
    as_of: str
    family: str  # onchain | market | derivative | sentiment | macro | news
    note: str = ""
    confidence: str = "high"  # high | medium | low

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Alert:
    severity: str  # act | watch | info
    title: str
    detail: str
    sources: list[str]
    fired_at: str = ""

    def __post_init__(self):
        if not self.fired_at:
            self.fired_at = now_iso()

    def to_dict(self) -> dict:
        return asdict(self)
