from __future__ import annotations
import json
import math
import urllib.request
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any
from s3ntinel.core.evidence import now_iso


@dataclass
class WhaleMovementAlert:
    alert_id: str
    asset: str
    amount_btc: float
    value_usd: float | None
    movement_type: str  # E3: LARGE_TRANSFER_UNKNOWN_DIRECTION (no entity labels on free mempool data)
    from_entity: str
    to_entity: str
    impact_level: str  # HIGH | MEDIUM | LOW
    sentiment: str  # BULLISH | BEARISH | NEUTRAL
    timestamp: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class WhaleNetflowRadar:
    """
    On-Chain Whale & Institutional Exchange Flow Radar.
    Detects large wallet accumulation and exchange dump preparations.
    """

    def __init__(self, large_transfer_threshold_btc: float = 1000.0):
        # Sanitize: a bool/NaN/negative threshold would alert on
        # zero-value transfers or silently disable the radar.
        t = large_transfer_threshold_btc
        if isinstance(t, bool) or not isinstance(t, (int, float)) \
                or not math.isfinite(t) or t <= 0:
            t = 1000.0
        self.threshold_btc = float(t)

    def scan_whale_activity(self, spot_price: float | None = None) -> list[WhaleMovementAlert]:
        """
        Large recent BTC transfers from mempool.space (E3, probe-gated).

        Real-data law (M1/UI rebuild): when mempool.space is unreachable
        or no large transactions qualify, this returns [] -- never a
        fabricated "baseline" alert. spot_price=None yields value_usd
        None rather than a made-up price.

        Honesty fix (E3): the free mempool feed carries no entity
        labels, so direction is UNKNOWN. The pre-E3 code invented
        direction from size alone (>2,000 BTC = "accumulation/bullish",
        else "exchange inflow/bearish") and labelled counterparties
        ("Cold Storage Vault", "Exchange Deposit") it could not know.
        That invented signal is removed: every alert is
        LARGE_TRANSFER_UNKNOWN_DIRECTION / NEUTRAL with unlabeled
        addresses. Impact stays size-based (size IS known). No majors
        signal consumes this until a labelled free source passes the
        feed probe -- display only.
        """
        alerts: list[WhaleMovementAlert] = []
        ua = {"User-Agent": "s3ntinel-whale-radar/1.0"}

        try:
            url = "https://mempool.space/api/mempool/recent"
            req = urllib.request.Request(url, headers=ua)
            with urllib.request.urlopen(req, timeout=6) as resp:
                recent_txs = json.loads(resp.read().decode("utf-8"))
        except Exception:
            return alerts

        if not isinstance(recent_txs, list):
            return alerts
        price_ok = (isinstance(spot_price, (int, float))
                    and not isinstance(spot_price, bool)
                    and math.isfinite(spot_price) and spot_price > 0)
        for idx, tx in enumerate(recent_txs[:15]):
            if not isinstance(tx, dict):
                continue
            val_sat = tx.get("value")
            if isinstance(val_sat, bool):
                continue
            try:
                val_btc = float(val_sat) / 1e8
            except (TypeError, ValueError, OverflowError):
                continue  # huge ints (10**400) overflow float() -- skip
            if not math.isfinite(val_btc):
                continue  # NaN/inf is not a transfer
            if val_btc >= self.threshold_btc:
                val_usd = None
                if price_ok:
                    product = val_btc * spot_price
                    if math.isfinite(product):
                        val_usd = round(product, 2)
                txid = tx.get("txid") if isinstance(tx.get("txid"), str) else ""
                alerts.append(WhaleMovementAlert(
                    alert_id=f"WHALE-TX-{txid[:8] if txid else f'idx{idx}'}",
                    asset="BTC",
                    amount_btc=round(val_btc, 2),
                    value_usd=val_usd,
                    movement_type="LARGE_TRANSFER_UNKNOWN_DIRECTION",
                    from_entity="unlabeled address",
                    to_entity="unlabeled address",
                    impact_level="HIGH" if val_btc >= 2500 else "MEDIUM",
                    sentiment="NEUTRAL",
                    timestamp=now_iso(),
                ))
        return alerts
