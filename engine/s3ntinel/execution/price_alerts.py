"""User price alerts (UI-2): engine-side store + daemon-tick checker.

Local JSON primary, same pattern as the meme tracking registry's local
store (durable on Render's filesystem, Neon mirroring is a hardening
phase concern). Record shape:
    {id, symbol, condition: "above"|"below", threshold,
     status: "active"|"fired", created_at, fired_at, fired_price}
check() runs inside the daemon tick with live prices; a breached alert
fires exactly once (status -> fired) and is returned so the tick can
journal PRICE_ALERT_FIRED (which the notifications inbox then shows).
"""
from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from s3ntinel.config import settings

SYMBOLS = {"BTCUSDT", "ETHUSDT", "SOLUSDT"}
CONDITIONS = {"above", "below"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class PriceAlertStore:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path is not None else settings.state_dir / "price_alerts.json"

    def _load(self) -> list[dict]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _save(self, alerts: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(alerts, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def list_alerts(self) -> list[dict]:
        return self._load()

    def create(self, symbol: str, condition: str, threshold) -> dict:
        symbol = str(symbol or "").strip().upper()
        condition = str(condition or "").strip().lower()
        if symbol not in SYMBOLS:
            raise ValueError(f"symbol must be one of {sorted(SYMBOLS)}")
        if condition not in CONDITIONS:
            raise ValueError("condition must be 'above' or 'below'")
        try:
            threshold = float(threshold)
        except (TypeError, ValueError):
            raise ValueError("threshold must be a number") from None
        if threshold <= 0:
            raise ValueError("threshold must be positive")
        alert = {
            "id": f"PA-{int(time.time())}-{uuid.uuid4().hex[:6]}",
            "symbol": symbol,
            "condition": condition,
            "threshold": threshold,
            "status": "active",
            "created_at": _now_iso(),
            "fired_at": None,
            "fired_price": None,
        }
        alerts = self._load()
        alerts.append(alert)
        self._save(alerts)
        return alert

    def delete(self, alert_id: str) -> bool:
        alerts = self._load()
        kept = [a for a in alerts if a.get("id") != alert_id]
        if len(kept) == len(alerts):
            return False
        self._save(kept)
        return True

    def check(self, prices: dict) -> list[dict]:
        """Fire breached active alerts once. prices: symbol -> float|None.
        Returns the alerts fired by this call (copies)."""
        fired: list[dict] = []
        alerts = self._load()
        changed = False
        for alert in alerts:
            if alert.get("status") != "active":
                continue
            price = prices.get(alert.get("symbol"))
            if price is None:
                continue
            try:
                price = float(price)
                threshold = float(alert["threshold"])
            except (TypeError, ValueError):
                continue
            hit = (alert["condition"] == "above" and price >= threshold) or (
                alert["condition"] == "below" and price <= threshold)
            if hit:
                alert["status"] = "fired"
                alert["fired_at"] = _now_iso()
                alert["fired_price"] = price
                fired.append(dict(alert))
                changed = True
        if changed:
            self._save(alerts)
        return fired
