"""RugCheck.xyz client (Solana). Free tier, no key required (key optional).

Returns a risk report: a list of `risks` (each with name/level/description),
a `score`, and `lpLockedPct`. We treat any "danger"-level risk as a hard reject
and read LP lock %, holder concentration and authority state from it.
"""
from __future__ import annotations

import os
import time
from typing import Dict, List, Optional

import requests

from ..log import logger

BASE = "https://api.rugcheck.xyz/v1/tokens"


class RugCheckClient:
    def __init__(self, api_key: str = "", timeout: int = 15):
        self.api_key = api_key or os.environ.get("RUGCHECK_API_KEY", "")
        self.timeout = timeout
        self.session = requests.Session()

    def summary(self, mint: str) -> Optional[Dict]:
        for mode, headers in self._auth_modes():
            try:
                r = self.session.get(f"{BASE}/{mint}/report/summary",
                                     headers=headers, timeout=self.timeout)
                if r.status_code == 200:
                    return r.json()
                if r.status_code == 429:
                    logger.debug("rugcheck 429, backing off")
                    time.sleep(1.5)
                    continue
            except Exception as e:  # pragma: no cover
                logger.debug("rugcheck error: %s", e)
        return None

    def full_report(self, mint: str) -> Optional[Dict]:
        """Full report (has creator / topHolders with owner wallets and the
        insider flag) — used once per ENTRY to pick the watch wallet."""
        for mode, headers in self._auth_modes():
            try:
                r = self.session.get(f"{BASE}/{mint}/report",
                                     headers=headers, timeout=self.timeout)
                if r.status_code == 200:
                    return r.json()
            except Exception as e:  # pragma: no cover
                logger.debug("rugcheck full error: %s", e)
        return None

    def _auth_modes(self):
        if self.api_key:
            yield "key", {"X-API-KEY": self.api_key}
        yield "none", {}
        yield "query", {}

    @staticmethod
    def parse(report: Optional[Dict]) -> Dict:
        """Normalize a RugCheck report into the fields our checker uses."""
        if not report:
            return {"ok": False}
        risks = report.get("risks") or []
        out = {
            "ok": True,
            "score": report.get("score") or 0,
            "score_normalised": report.get("score_normalised") or 0,
            "lp_locked_pct": report.get("lpLockedPct") or 0,
            "risks": risks,
            "danger": [r for r in risks if (r.get("level") or "").lower() == "danger"],
            "warn": [r for r in risks if (r.get("level") or "").lower() == "warn"],
        }
        names = { (r.get("name") or "").lower() for r in risks }
        out["has_honeypot_risk"] = any("honeypot" in n or "cannot sell" in n or "can sell" in n for n in names)
        # THIS token flagged rugged (NOT the creator's *history* of rugs —
        # that is a separate pre-entry signal handled in checker.py)
        out["has_rugged_flag"] = any("rugged" in n and "history" not in n
                                     for n in names)
        out["mint_authority"] = any("mint authority" in n for n in names)
        out["freeze_authority"] = any("freeze authority" in n for n in names)
        out["insider"] = any("insider" in n for n in names)
        out["bundled"] = any("bundl" in n for n in names)
        # Token-2022 dangerous extensions (research: permanent delegate can
        # move/burn ANY holder's tokens; transfer hook/pausable can block
        # sells; transfer fee is a mutable hidden tax; non-transferable /
        # default-frozen are permanent honeypots). RugCheck surfaces these
        # as named risks for Token-2022 mints.
        _DANGER_EXT = ("transfer fee", "transfer hook", "permanent delegate",
                       "non-transferable", "nontransferable", "pausable",
                       "default account state")
        out["token_2022_danger"] = any(k in n for n in names for k in _DANGER_EXT)
        # Holder/creator evidence (S3ntinel probes law): RugCheck's detailed
        # report carries topHolders — concentration is the classic insider
        # dump setup. Values arrive fraction-shaped sometimes (0.12 = 12%),
        # scale when everything looks like a fraction.
        holders = report.get("topHolders") or []
        pcts = []
        for h in holders:
            try:
                p = float(h.get("pct") or 0)
            except (TypeError, ValueError):
                continue
            pcts.append(p * 100.0 if p <= 1.0 else p)
        if pcts:
            pcts.sort(reverse=True)
            out["holders_verified"] = True
            out["top1_holder_pct"] = round(pcts[0], 2)
            out["top10_holder_pct"] = round(sum(pcts[:10]), 2)
            creator = report.get("creator")
            out["creator_in_top10"] = bool(creator) and any(
                (h.get("owner") == creator) for h in holders[:10])
        else:
            out["holders_verified"] = False
        return out
