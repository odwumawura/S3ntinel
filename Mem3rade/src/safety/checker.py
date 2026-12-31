"""Safety & verification engine — the heart of the fake-token defense.

Runs every token through layered checks (cheapest first):
  1. Contract/authority checks (RugCheck for Solana, GoPlus for EVM)
  2. Honeypot simulation (Jupiter round-trip on Solana, GoPlus sim on EVM)
  3. Holder concentration & insider/bundle analysis
  4. Tax checks
  5. Soft hygiene checks (holder count, buy/sell diversity)
Each check returns a CheckResult with status PASS / WARN / FAIL and a weight
(0..1) that feeds the safety score. FAIL on any check = token rejected
outright and blacklisted; the alpha score can NEVER override safety.
"""
from __future__ import annotations

import time
from typing import Dict, List

from ..config import Config
from ..log import logger
from ..models import CheckResult, CheckStatus, TokenCandidate
from .goplus import GoPlusClient
from .honeypot import HoneypotChecker
from .rugcheck import RugCheckClient


def _pct(x) -> float:
    """GoPlus returns fractions like '0.05' for 5%; normalize to percent."""
    try:
        v = float(x)
    except Exception:
        return 0.0
    return v * 100 if v <= 1.0 else v


class SafetyChecker:
    def __init__(self, config: Config):
        self.config = config
        self.rugcheck = RugCheckClient(config.secrets.get("RUGCHECK_API_KEY", ""))
        self.goplus = GoPlusClient()
        self.honeypot = HoneypotChecker()
        self.cfg_s = config.get("safety", default={})
        # NOTE: all safety knobs are FLAT under `safety:` in config.yaml.
        # There is no nested hard./soft. structure — do not add one silently.

    def _flag(self, key: str, default=True) -> bool:
        return bool(self.cfg_s.get(key, default))

    def _num(self, key: str, default) -> float:
        return float(self.cfg_s.get(key, default))

    # ------------------------------------------------------------------ #
    def check(self, c: TokenCandidate) -> List[CheckResult]:
        if c.chain.family == "solana":
            results = self._check_solana(c)
        else:
            results = self._check_evm(c)
        return results

    # ------------------------------------------------------------------ #
    def _check_solana(self, c: TokenCandidate) -> List[CheckResult]:
        out: List[CheckResult] = []
        report = self.rugcheck.parse(self.rugcheck.summary(c.address))
        if not report.get("ok"):
            # No data = unverifiable. We do not BUY what we cannot verify.
            out.append(CheckResult("rugcheck", CheckStatus.WARN, 0.3,
                                   "no RugCheck data (token unverifiable)",
                                   source="rugcheck"))
            c.extra["safety_data_ok"] = False
            return out
        c.extra["safety_data_ok"] = True
        c.extra["rugcheck_score"] = report.get("score_normalised")

        # LP lock
        lp = float(report.get("lp_locked_pct") or 0)
        min_lp = self._num("min_lp_locked_pct", 80)
        if lp < min_lp and self._flag("reject_on_unlocked_lp"):
            out.append(CheckResult("lp_locked", CheckStatus.FAIL, 0.0,
                                   f"LP locked {lp:.0f}% < required {min_lp:.0f}%",
                                   {"lp_locked_pct": lp}, "rugcheck"))
        elif lp < min_lp:
            out.append(CheckResult("lp_locked", CheckStatus.WARN, 0.5,
                                   f"LP locked {lp:.0f}%", {"lp_locked_pct": lp}, "rugcheck"))
        else:
            out.append(CheckResult("lp_locked", CheckStatus.PASS, 1.0,
                                   f"LP locked {lp:.0f}%", {"lp_locked_pct": lp}, "rugcheck"))

        # authorities
        if report.get("mint_authority") and self._flag("reject_on_bad_authority"):
            out.append(CheckResult("mint_authority", CheckStatus.FAIL, 0.0,
                                   "mint authority not revoked (infinite supply risk)",
                                   source="rugcheck"))
        else:
            out.append(CheckResult("mint_authority", CheckStatus.PASS, 1.0,
                                   "mint authority revoked", source="rugcheck"))
        if report.get("freeze_authority") and self._flag("reject_on_bad_authority"):
            out.append(CheckResult("freeze_authority", CheckStatus.FAIL, 0.0,
                                   "freeze authority present (can freeze your tokens)",
                                   source="rugcheck"))
        else:
            out.append(CheckResult("freeze_authority", CheckStatus.PASS, 1.0,
                                   "no freeze authority", source="rugcheck"))

        # Token-2022 dangerous extensions (transfer fee/hook, permanent
        # delegate, pausable, non-transferable, default-frozen) — a mint
        # with these can tax, block or REPOSSESS your position
        if report.get("token_2022_danger") and self._flag("reject_token_2022_danger"):
            out.append(CheckResult("token_2022_danger", CheckStatus.FAIL, 0.0,
                                   "Token-2022 dangerous extension present "
                                   "(mutable tax / hook / delegate / freeze)",
                                   source="rugcheck"))
        else:
            out.append(CheckResult("token_2022_danger", CheckStatus.PASS, 1.0,
                                   "no dangerous Token-2022 extension",
                                   source="rugcheck"))

        # risks reported by RugCheck
        for r in report.get("danger") or []:
            sev = CheckStatus.FAIL if self._flag("reject_on_danger_risk") else CheckStatus.WARN
            out.append(CheckResult(f"risk:{r.get('name', 'unknown')}", sev, 0.0,
                                   (r.get("description") or r.get("value") or "")[:140],
                                   source="rugcheck"))
        for r in report.get("warn") or []:
            out.append(CheckResult(f"risk:{r.get('name', 'unknown')}", CheckStatus.WARN, 0.5,
                                   (r.get("description") or r.get("value") or "")[:140],
                                   source="rugcheck"))

        # insider / bundled supply
        if report.get("insider") and self._flag("reject_insider"):
            out.append(CheckResult("insider_supply", CheckStatus.FAIL, 0.0,
                                   f"insider-held supply above "
                                   f"{self._num('max_insider_pct', 20):.0f}%",
                                   source="rugcheck"))
        if report.get("bundled") and self._flag("reject_bundled"):
            out.append(CheckResult("bundled_supply", CheckStatus.FAIL, 0.0,
                                   "bundled launch detected (sniper cluster)",
                                   source="rugcheck"))

        # honeypot simulation (real exit test)
        hp = self.honeypot.evaluate(c)
        c.extra["honeypot_check"] = hp
        # S3ntinel probes law: an UNVERIFIABLE exit must be able to block.
        # checks.require_sell_route: off | warn (default, control) | block
        # (trial profile sets this via TRIAL_STRICT_CHECKS=1)
        route_policy = str(self.cfg_s.get("require_sell_route", "warn")).lower()
        if hp.get("honeypot") and self._flag("reject_on_honeypot"):
            out.append(CheckResult("honeypot_sim", CheckStatus.FAIL, 0.0,
                                   f"cannot exit: {hp.get('reason', 'sell blocked')}",
                                   source="jupiter"))
        elif hp.get("honeypot"):
            out.append(CheckResult("honeypot_sim", CheckStatus.WARN, 0.3,
                                   f"cannot exit: {hp.get('reason', 'sell blocked')}",
                                   source="jupiter"))
        elif hp.get("route_unknown") and route_policy == "block":
            out.append(CheckResult("honeypot_sim", CheckStatus.FAIL, 0.0,
                                   f"exit route unknown ({hp.get('method')}) "
                                   f"— unverified blocks (S3ntinel law)",
                                   source="jupiter"))
        elif hp.get("route_unknown") and route_policy == "warn":
            out.append(CheckResult("honeypot_sim", CheckStatus.WARN, 0.3,
                                   f"exit route unknown ({hp.get('method')})",
                                   source="jupiter"))
        else:
            out.append(CheckResult("honeypot_sim", CheckStatus.PASS, 1.0,
                                   f"exit simulation ok ({hp.get('method')})",
                                   source="jupiter"))

        # holder/creator concentration evidence (S3ntinel probes): top-10
        # holders owning most supply = one-wallet dump waiting to happen
        t10 = report.get("top10_holder_pct")
        if report.get("holders_verified") and t10 is not None:
            block_at = self._num("top10_block_pct", 75)
            warn_at = self._num("top10_warn_pct", 55)
            t1 = report.get("top1_holder_pct") or 0.0
            if t10 >= block_at and self._flag("reject_holder_concentration"):
                out.append(CheckResult("holder_concentration", CheckStatus.FAIL,
                                       0.0, f"top-10 holders own {t10:.0f}% "
                                       f"(>= {block_at:.0f}% cap)",
                                       {"top10": t10, "top1": t1},
                                       "rugcheck"))
            elif t10 >= warn_at or t1 >= 20:
                out.append(CheckResult("holder_concentration", CheckStatus.WARN,
                                       0.5, f"top-10 {t10:.0f}% / top-1 {t1:.0f}%",
                                       {"top10": t10, "top1": t1},
                                       "rugcheck"))
            else:
                out.append(CheckResult("holder_concentration", CheckStatus.PASS,
                                       1.0, f"top-10 {t10:.0f}% distributed",
                                       {"top10": t10, "top1": t1},
                                       "rugcheck"))
        else:
            out.append(CheckResult("holder_concentration", CheckStatus.WARN, 0.3,
                                   "holder evidence unavailable",
                                   source="rugcheck"))
        return out

    # ------------------------------------------------------------------ #
    def _check_evm(self, c: TokenCandidate) -> List[CheckResult]:
        out: List[CheckResult] = []
        raw = self.goplus.security(c.chain, c.address)
        report = GoPlusClient.parse(raw)
        c.extra["goplus"] = report
        if not report.get("ok"):
            # No data = unverifiable. We do not BUY what we cannot verify.
            out.append(CheckResult("goplus", CheckStatus.WARN, 0.3,
                                   "no GoPlus data (token unverifiable)",
                                   source="goplus"))
            c.extra["safety_data_ok"] = False
            return out
        c.extra["safety_data_ok"] = True

        # honeypot (GoPlus runs a real on-chain simulation)
        blocked = report.get("is_honeypot") or report.get("cannot_sell")
        if blocked and self._flag("reject_on_honeypot"):
            out.append(CheckResult("honeypot_sim", CheckStatus.FAIL, 0.0,
                                   "GoPlus reports sell blocked", source="goplus"))
        elif blocked:
            out.append(CheckResult("honeypot_sim", CheckStatus.WARN, 0.3,
                                   "GoPlus reports sell blocked", source="goplus"))
        else:
            out.append(CheckResult("honeypot_sim", CheckStatus.PASS, 1.0,
                                   "GoPlus sell simulation ok", source="goplus"))

        # taxes
        max_buy = self._num("max_buy_tax_pct", 10)
        max_sell = self._num("max_sell_tax_pct", 10)
        buy_tax, sell_tax = report.get("buy_tax", 0), report.get("sell_tax", 0)
        if buy_tax > max_buy or sell_tax > max_sell:
            out.append(CheckResult("taxes", CheckStatus.FAIL, 0.0,
                                   f"buy {buy_tax:.0f}% / sell {sell_tax:.0f}% exceeds "
                                   f"limits {max_buy:.0f}/{max_sell:.0f}%",
                                   {"buy_tax": buy_tax, "sell_tax": sell_tax}, "goplus"))
        else:
            out.append(CheckResult("taxes", CheckStatus.PASS, 1.0,
                                   f"buy {buy_tax:.0f}% / sell {sell_tax:.0f}%",
                                   {"buy_tax": buy_tax, "sell_tax": sell_tax}, "goplus"))

        # holders
        holders = report.get("holders") or []
        if holders:
            top10 = sum(_pct(h.get("percent")) for h in holders[:10])
            top1 = _pct(holders[0].get("percent"))
            c.extra["holders_top10_pct"] = top10
            c.extra["top_holder_pct"] = top1
            if top10 > self._num("max_top10_holder_pct", 35):
                out.append(CheckResult("holder_concentration", CheckStatus.FAIL, 0.0,
                                       f"top-10 holders own {top10:.0f}%", source="goplus"))
            else:
                out.append(CheckResult("holder_concentration", CheckStatus.PASS, 1.0,
                                       f"top-10 holders own {top10:.0f}%", source="goplus"))
            if top1 > self._num("max_single_holder_pct", 20):
                out.append(CheckResult("single_holder", CheckStatus.FAIL, 0.0,
                                       f"single wallet owns {top1:.0f}%", source="goplus"))

        # creator / deployer share
        creator = _pct(report.get("creator_percent"))
        c.extra["creator_pct"] = creator
        if creator > self._num("max_dev_holder_pct", 10):
            out.append(CheckResult("dev_share", CheckStatus.FAIL, 0.0,
                                   f"dev/creator owns {creator:.0f}%", source="goplus"))

        if not report.get("is_open_source"):
            out.append(CheckResult("contract_source", CheckStatus.WARN, 0.5,
                                   "contract not verified/open-source", source="goplus"))
        return out

    # ------------------------------------------------------------------ #
    def activity_checks(self, c: TokenCandidate) -> List[CheckResult]:
        """Cheap hygiene checks from data we already have (no extra API calls)."""
        out: List[CheckResult] = []
        buys, sells = c.buys_1h or c.buys_5m, c.sells_1h or c.sells_5m
        if buys >= 10:
            ratio = sells / buys if buys else 0.0
            if ratio < self._num("min_buy_sell_ratio", 0.2):
                out.append(CheckResult("flow_diversity", CheckStatus.WARN, 0.4,
                                       f"buys {buys} vs sells {sells} — possible wash "
                                       f"trading or sell-block", source="local"))
        return out

    # ------------------------------------------------------------------ #
    def verdict(self, results: List[CheckResult]) -> Dict[str, object]:
        fails = [r for r in results if r.status == CheckStatus.FAIL]
        warns = [r for r in results if r.status == CheckStatus.WARN]
        return {
            "rejected": len(fails) > 0,
            "fail_reasons": [f"{r.name}: {r.reason}" for r in fails],
            "warnings": [f"{r.name}: {r.reason}" for r in warns],
            "n_pass": len(results) - len(fails) - len(warns),
        }

    def safety_score(self, results: List[CheckResult]) -> float:
        """Weighted 0..100. Any FAIL collapses it below the pass threshold."""
        if not results:
            return 0.0
        total = 0.0
        for r in results:
            if r.status == CheckStatus.PASS:
                total += r.weight
            elif r.status == CheckStatus.WARN:
                total += r.weight * 0.5
            # FAIL contributes 0
        max_possible = sum(r.weight for r in results if r.status != CheckStatus.FAIL)
        base = (total / max_possible * 100) if max_possible else 0.0
        if any(r.status == CheckStatus.FAIL for r in results):
            base = min(base, 25.0)   # hard ceiling so alpha can never rescue it
        return base

    def run(self, c: TokenCandidate) -> Dict[str, object]:
        t0 = time.time()
        results = self.check(c) + self.activity_checks(c)
        v = self.verdict(results)
        v["results"] = results   # raw CheckResult objects (for TokenReport)
        v["checks"] = [
            {"name": r.name, "status": r.status.value, "reason": r.reason,
             "source": r.source} for r in results
        ]
        v["safety_score"] = self.safety_score(results)
        v["duration_ms"] = int((time.time() - t0) * 1000)
        c.extra["safety"] = v
        logger.debug("%s safety: rejected=%s score=%.0f in %dms",
                     c.symbol or c.address[:8], v["rejected"], v["safety_score"],
                     v["duration_ms"])
        return v
