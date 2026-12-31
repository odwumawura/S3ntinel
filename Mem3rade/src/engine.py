"""The engine — orchestrates the full pipeline every cycle:

    discover → market gates → SAFETY CHECKS → strategy match → LLM narrative
    → alpha scoring → risk gates → recommend / (paper) execute → manage exits

Exit management runs the TP ladder, moon-bag trailing stop, hard stop,
break-even raise and time stop for every open position.
"""
from __future__ import annotations

import hashlib
import json
import time
from typing import Dict, List, Optional, Tuple

from .config import Config, load_config, normalize_entry_mode
from .db import (get_conn, get_open_positions, add_blacklist, is_blacklisted,
                 save_position, save_report, save_trade, set_risk, get_risk,
                 active_mode)
from .execution.guard import LiveGuard
from .execution.paper import PaperBroker, estimate_slippage_pct
from .log import logger
from .llm.engine import NarrativeEngine
from .models import Chain, TokenCandidate, TokenReport
from .notify.telegram import Notifier
from .risk.manager import RiskManager
from .safety.checker import SafetyChecker
from .scoring.scorer import Scorer
from .sources.discovery import Discovery


class Engine:
    def __init__(self, config: Config, cli_live_flag: bool = False):
        self.config = config
        self.conn = get_conn()
        self.discovery = Discovery(config)
        self.checker = SafetyChecker(config)
        self.scorer = Scorer(config)
        self.strategies = None  # built lazily below (avoid circular import cost)
        from .strategies.strategies import build_strategies
        self.strategies = build_strategies(config)
        self.llm = NarrativeEngine(config, self.conn)
        self.guard = LiveGuard(config, cli_live_flag)
        self.broker = PaperBroker(config, self.conn)
        self.risk = RiskManager(config, self.conn)
        self.notifier = Notifier(config)
        from .safety.helius import HeliusClient
        self.helius = HeliusClient(config.secrets.get("HELIUS_API_KEY", ""))
        self._watch_last_check: Dict[str, float] = {}   # trade_id -> ts (throttle)
        self._guard_last_check: Dict[str, float] = {}   # held-guard throttle
        self._guard_last_lp: Dict[str, float] = {}      # trade_id -> last LP locked %
        self.exit_cfg = config.get("exits", default={}) or {}
        self.mode = ("live" if (self.guard.enabled and
                                config.get("risk", "mode") == "live")
                     else active_mode())   # paper, or "trial" ledger
        self.last_reports: List[Dict] = []
        self._seen: Dict[str, float] = {}   # token key -> last scan ts
        self._digest_day: Optional[str] = None   # UTC day of last auto-digest
        self._cli_live_flag = cli_live_flag
        self._env_sig = self._env_signature()

    # ------------------------------------------------------------------ #
    # ENV HOT-RELOAD (keys saved via dashboard /setup take effect live)
    # ------------------------------------------------------------------ #
    def _env_signature(self):
        import os
        path = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
        try:
            st = os.stat(path)
            return (st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def _maybe_reload_env(self) -> None:
        sig = self._env_signature()
        if sig == self._env_sig:
            return
        self._env_sig = sig
        cfg = load_config()
        self.config = cfg
        self.llm = NarrativeEngine(cfg, self.conn)
        from .safety.helius import HeliusClient
        self.helius = HeliusClient(cfg.secrets.get("HELIUS_API_KEY", ""))
        self.notifier = Notifier(cfg)
        self.guard = LiveGuard(cfg, self._cli_live_flag)
        self.mode = ("live" if (self.guard.enabled and
                                cfg.get("risk", "mode") == "live")
                     else active_mode())   # paper, or "trial" ledger
        logger.info("env changed → hot-reloaded config, LLM, notifier, guard "
                    "(mode=%s)", self.mode)
        self.notifier.summary(["keys updated — hot reload done",
                               f"mode: {self.mode}"])

    # ------------------------------------------------------------------ #
    # SCANNING
    # ------------------------------------------------------------------ #
    def scan_once(self) -> List[TokenReport]:
        t0 = time.time()
        candidates = self.discovery.discover()
        logger.info("scan: %d candidates after market gates (%.1fs)",
                    len(candidates), time.time() - t0)
        reports: List[TokenReport] = []
        open_addrs = {p["address"].lower() for p in get_open_positions(self.conn, self.mode)}
        reentry_h = float(self.config.get("risk", "token_reentry_cooldown_hours", default=24))

        for c in candidates:
            # already holding? never re-enter
            if c.address.lower() in open_addrs:
                continue
            # blacklisted (failed safety / recently exited)?
            bl = is_blacklisted(self.conn, c.chain, c.address)
            if bl:
                continue
            # recent full-exit cooldown
            last_exit = self.conn.execute(
                "SELECT MAX(closed_at) FROM positions WHERE address=?",
                (c.address,)).fetchone()[0]
            if last_exit and time.time() - last_exit < reentry_h * 3600:
                continue

            report = self._evaluate(c)
            reports.append(report)
            save_report(self.conn, report)

            if report.decision == "BUY":
                self._enter(c, report)

        self.last_reports = [r.to_dict() for r in reports]
        buys = sum(1 for r in reports if r.decision == "BUY")
        logger.info("scan done: %d evaluated, %d BUY in %.1fs",
                    len(reports), buys, time.time() - t0)
        return reports

    # ------------------------------------------------------------------ #
    def _evaluate(self, c: TokenCandidate) -> TokenReport:
        report = TokenReport(candidate=c)
        safety = self.checker.run(c)
        report.checks = safety.get("results", [])
        report.safety_score = safety.get("safety_score", 0.0)

        if safety.get("rejected"):
            report.decision = "REJECT"
            report.reasons = safety.get("fail_reasons", [])
            add_blacklist(self.conn, c.chain, c.address,
                          "; ".join(report.reasons)[:200],
                          hours=int(float(self.config.get(
                              "risk", "token_reentry_cooldown_hours",
                              default=24))))
            logger.info("REJECT %s (%s): %s", c.symbol or c.address[:10],
                        c.chain.value, report.reasons[0] if report.reasons else "?")
            return report

        # score everything that passed safety (dashboard shows alpha always)
        score = self.scorer.score(c, None)
        report.alpha_score = score["alpha_score"]
        report.reasons += score.get("reasons", [])

        # strategy match (best eligible; fallback info for WATCH).
        # Runs BEFORE the LLM: narrative costs API calls, so it is only
        # requested for strategy-eligible candidates where it can matter.
        best_name, best_fit, best_reasons = "", 0.0, []
        eligible_any = False
        for s in self.strategies:
            if not s.enabled:
                continue
            ok, reasons, fit = s.evaluate(c)
            if ok:
                eligible_any = True
                if fit >= best_fit:
                    best_name, best_fit, best_reasons = s.name, fit, reasons
            elif fit > best_fit and not best_name:
                best_reasons = reasons
        report.strategy = best_name
        if not eligible_any:
            report.decision = "WATCH"
            report.reasons.append(f"no strategy match: {best_reasons}")
            return report

        # LLM narrative (secondary signal; folds into social component).
        # NarrativeEngine caches per token (memory + recent reports) and
        # enforces budget/breaker — no key, no quota burn, no error spam.
        narrative = self.llm.narrative(c)
        narrative_score = None
        if narrative:
            narrative_score = narrative["narrative_score"]
            report.narrative_score = narrative_score
            if narrative.get("hype_vs_organic") == "discordant":
                narrative_score = min(narrative_score, 0.3)
                report.reasons.append("LLM: story discordant with on-chain data")
            c.extra["narrative"] = narrative
        if narrative_score is not None:
            score = self.scorer.score(c, narrative_score)   # re-blend social
            report.alpha_score = score["alpha_score"]

        # never BUY what we could not verify (missing RugCheck/GoPlus data)
        if not c.extra.get("safety_data_ok", False):
            report.decision = "WATCH"
            report.reasons.append("safety data incomplete — no verification, no buy")
            return report

        if not score.get("passes_threshold"):
            report.decision = "WATCH"
            report.reasons.append(
                f"alpha {report.alpha_score:.0f} < threshold "
                f"{self.scorer.entry_threshold:.0f}")
            return report

        report.decision = "BUY"
        return report

    # ------------------------------------------------------------------ #
    def _enter(self, c: TokenCandidate, report: TokenReport) -> None:
        stop_pct = float(self.exit_cfg.get("stop_loss_pct", -30))
        starting = float(self.config.get("risk", "starting_bankroll_usd", default=1000))
        open_n = len(get_open_positions(self.conn, self.mode))

        # risk gate: never hold two CONCURRENT positions on the same token
        # (seen live in run-2: same token entered twice within seconds)
        for p in get_open_positions(self.conn, self.mode):
            if p["chain"] == c.chain.value and p["address"] == c.address:
                logger.info("risk gate blocked duplicate entry on %s "
                            "(position already open)", c.symbol)
                report.reasons.append("risk gate: duplicate position already open")
                report.decision = "WATCH"
                return

        # Telegram /pause gate: entries blocked, EXITS continue (so a pause
        # is NOT the kill switch — positions keep being managed)
        if get_risk(self.conn, "paused", 0.0) > 0.5:
            logger.info("paused via Telegram /pause — no new entries (%s)",
                        c.symbol)
            report.reasons.append("paused (resume with /resume on Telegram)")
            report.decision = "WATCH"
            return

        gate = self.risk.can_enter(starting, open_n, c.key)
        if not gate.allowed:
            logger.info("risk gate blocked entry on %s: %s", c.symbol, gate.reason)
            report.reasons.append(f"risk gate: {gate.reason}")
            report.decision = "WATCH"
            return

        size = self.risk.position_size(starting, stop_pct)
        min_order = float(self.config.get("risk", "min_order_usd", default=10))
        if size < min_order:
            report.reasons.append(
                f"position size ${size:.2f} below ${min_order:.0f} minimum "
                "(fees would eat it — S3ntinel law)")
            report.decision = "WATCH"
            return

        # round-trip cost guard (slippage+fees+taxes must leave room to exit)
        est = self._roundtrip_cost(c, size)
        if not self.risk.roundtrip_ok(est):
            report.reasons.append(f"round-trip cost ~{est:.0f}% too high")
            report.decision = "WATCH"
            return

        # ASK-FIRST gate (docs/S3NTINEL_LESSONS.md A-1): human approves the
        # ENTRY with a 1-tap Telegram card; exits stay machine-enforced.
        # Fail-closed: any card/poll failure ⇒ no entry.
        if self._entry_mode() == "ask":
            wait_s = self._copilot_wait()
            card_id = hashlib.sha1(
                f"{c.chain.value}{c.address}{time.time()}".encode()
            ).hexdigest()[:10]
            sent = self.notifier.send_opportunity_card({
                "symbol": c.symbol, "chain": c.chain.value,
                "strategy": report.strategy,
                "alpha": report.alpha_score, "safety": report.safety_score,
                "mcap_usd": c.market_cap, "liq_usd": c.liquidity_usd,
                "chg_1h_pct": c.price_change_1h_pct,
                "size_usd": size, "stop_loss_pct": stop_pct,
                "tps": self.exit_cfg.get("take_profits", []),
                "trail_pct": self.exit_cfg.get("trailing_stop_pct", 25),
                "wait_s": wait_s,
            }, card_id)
            if not sent:
                logger.info("copilot: card send failed on %s — entry skipped "
                            "(fail-closed)", c.symbol)
                report.reasons.append("copilot: card failed (fail-closed)")
                report.decision = "WATCH"
                return
            verdict = self.notifier.wait_for_approval(card_id, wait_s)
            if verdict != "approved":
                logger.info("copilot: %s dismissed/timeout (%s) — no entry",
                            c.symbol, verdict)
                report.reasons.append(f"copilot: {verdict}")
                report.decision = "WATCH"
                return
            logger.info("copilot: %s APPROVED via Telegram tap", c.symbol)

        if self.mode == "live":
            from .execution.live import LiveExecutor
            executor = LiveExecutor(self.config, self.guard)
            try:
                if c.chain.family == "solana":
                    executor.buy_solana(c, size)
                else:
                    executor.buy_evm(c.chain, c, size)
            except NotImplementedError as e:
                logger.error("live execution not implemented: %s — staying paper", e)
                report.reasons.append("live executor not implemented; no trade")
                report.decision = "WATCH"
                return

        trade = self.broker.buy(c, size, strategy=report.strategy)
        # stamp entry metadata on the position row
        self.conn.execute(
            "UPDATE positions SET stop_loss_price=?, liq_at_entry=?, tp_hit=? "
            "WHERE trade_id=?",
            (c.price_usd * (1 + stop_pct / 100), c.liquidity_usd,
             json.dumps([False] * len(self.exit_cfg.get("take_profits", []))),
             trade.id))
        self.conn.commit()

        # LLM rationale — fires ONCE per actual entry (never in scan loops);
        # internally guarded by breaker + budget so it can't burn quota.
        rationale = self.llm.rationale({
            "symbol": c.symbol, "chain": c.chain.value,
            "strategy": report.strategy,
            "alpha": round(report.alpha_score, 1),
            "safety": round(report.safety_score, 1),
            "mcap_usd": c.market_cap, "liq_usd": c.liquidity_usd,
            "vol_24h_usd": c.volume_24h, "chg_1h_pct": c.price_change_1h_pct,
            "warnings": (c.extra.get("safety") or {}).get("warnings", []),
            "exit_plan": {"stop_loss_pct": stop_pct,
                          "tps": self.exit_cfg.get("take_profits", []),
                          "trailing_stop_pct":
                              self.exit_cfg.get("trailing_stop_pct", 25)},
        })

        self.notifier.trade(c.symbol, "buy", size, c.price_usd, self.mode,
                            reason=report.strategy, rationale=rationale)
        self._assign_watch_wallet(c, trade.id)
        report.reasons.append(f"entered {self.mode} at ${size:.2f}")
        logger.info("ENTER %s %s %.2f USD strategy=%s", c.symbol, self.mode,
                    size, report.strategy)

    def _assign_watch_wallet(self, c: TokenCandidate, trade_id: str) -> None:
        """Pick the wallet to watch for dev/whale-sell exits (Solana only).
        Priority: token creator (while it still holds supply) > flagged
        insider > largest holder. ONE extra RugCheck call per ENTRY —
        never per cycle."""
        if c.chain.family != "solana" or not self.helius.enabled:
            return
        try:
            report = self.checker.rugcheck.full_report(c.address)
        except Exception:
            report = None
        if not report:
            return
        watch, why = "", ""
        if (report.get("creator") or "") and (report.get("creatorBalance") or 0) > 0:
            watch, why = report["creator"], "creator"
        else:
            th = report.get("topHolders") or []
            insider = next((h for h in th
                            if h.get("insider") and h.get("owner")), None)
            if insider:
                watch, why = insider["owner"], "insider"
            elif th and th[0].get("owner"):
                watch, why = th[0]["owner"], "largest holder"
        if watch:
            self.conn.execute(
                "UPDATE positions SET watch_wallet=?, watch_wallet_since=? "
                "WHERE trade_id=?", (watch, time.time(), trade_id))
            self.conn.commit()
            logger.info("watch wallet assigned (%s %s…) for %s — Helius "
                        "dev/whale-sell monitoring active", why, watch[:8],
                        c.symbol)

    def _roundtrip_cost(self, c: TokenCandidate, size_usd: float) -> float:
        """Estimated one full buy+sell cycle cost, percent of the position:
        2x liquidity-aware slippage + 2x dex fee + worst tax (GoPlus when
        present, else a 3% allowance for Solana tokens with unknown tax)."""
        slip = estimate_slippage_pct(
            size_usd, c.liquidity_usd, self.broker.slippage_overhead_pct,
            self.broker.slippage_impact_multiplier, self.broker.slippage_pct)
        fee = self.broker.dex_fee_pct
        taxes = 0.0
        gp = c.extra.get("goplus") or {}
        if gp:
            taxes = max(gp.get("buy_tax", 0), gp.get("sell_tax", 0))
        else:
            taxes = 3.0  # Solana unknown tax allowance
        return 2 * slip + 2 * fee + taxes

    # ------------------------------------------------------------------ #
    # EXIT MANAGEMENT
    # ------------------------------------------------------------------ #
    def manage_open_positions(self) -> None:
        positions = get_open_positions(self.conn, self.mode)
        if not positions:
            return
        pairs = self.discovery.ds.get_pairs([p["address"] for p in positions])
        starting = float(self.config.get("risk", "starting_bankroll_usd", default=1000))

        for pos in positions:
            pair = pairs.get(pos["address"].lower())
            if not pair:
                continue
            price = float(pair.get("priceUsd") or 0)
            liq = float((pair.get("liquidity") or {}).get("usd") or 0)
            if price <= 0:
                continue
            self._manage_one(pos, price, liq, starting, pair)

    def _manage_one(self, pos: Dict, price: float, liq: float,
                    starting: float, pair: Optional[Dict] = None) -> None:
        entry = pos["entry_price"]
        multiple = price / entry if entry > 0 else 0
        sold = pos.get("sold_fraction") or 0
        tp_hit = json.loads(pos.get("tp_hit") or "[]")
        peak = max(pos.get("trailing_peak") or 0, price)
        stop = pos.get("stop_loss_price") or 0
        stop = self._raise_stop(pos, stop, multiple)
        reasons: List[Tuple[float, str]] = []   # (fraction_of_remaining, reason)

        # 1. emergency: liquidity collapse
        liq_entry = pos.get("liq_at_entry") or 0
        drop_pct = float(self.exit_cfg.get("emergency_exit_on", {})
                         .get("liquidity_drop_pct", 60))
        if liq_entry > 0 and liq < liq_entry * (1 - drop_pct / 100):
            reasons.append((1.0, f"liquidity collapsed {drop_pct}%"))

        # 1b. emergency: watch wallet (dev/whale) sold — Helius feed,
        #     throttled to one check per position per 60 s.
        emergency = self.exit_cfg.get("emergency_exit_on", {}) or {}
        if emergency.get("dev_sells") and pos.get("watch_wallet"):
            trade_id = pos["trade_id"]
            now = time.time()
            if now - self._watch_last_check.get(trade_id, 0) >= 60:
                self._watch_last_check[trade_id] = now
                res = self.helius.wallet_sold_token(
                    pos["watch_wallet"], pos["address"],
                    pos.get("watch_wallet_since") or pos.get("opened_at") or 0)
                if res.get("sold"):
                    logger.warning("watch wallet %s… SOLD %s (%s)",
                                   pos["watch_wallet"][:8], pos["symbol"],
                                   res.get("detail"))
                    reasons.append((1.0, "watch wallet sold (dev/whale exit)"))

        # 1c. emergency: only-buys stall — sells have gone to zero while buys
        #     continue; classic pre-sell-block / manipulated flow signal.
        stall_min = float(emergency.get("only_buys_no_sells_minutes", 0) or 0)
        if stall_min > 0 and pair:
            age_s = time.time() - (pos.get("opened_at") or 0)
            txns = pair.get("txns") or {}
            sells_now = int((txns.get("m5") or {}).get("sells") or 0) + \
                int((txns.get("h1") or {}).get("sells") or 0)
            buys_now = int((txns.get("m5") or {}).get("buys") or 0) + \
                int((txns.get("h1") or {}).get("buys") or 0)
            if age_s > stall_min * 60 and sells_now == 0 and buys_now > 0:
                reasons.append((1.0, f"no sell-side activity {age_s/60:.0f}m "
                                     f"(possible sell-block)"))

        # 1d. emergency: HELD-TOKEN GUARD (docs/IMPROVEMENTS.md P1-1) —
        #     periodic RugCheck RE-check of tokens we HOLD: LP unlock drop,
        #     "rugged" flag, newly-active mint/freeze authority, Token-2022
        #     danger extensions. A rug without a dev sale from our watched
        #     wallet slips through 1b — this closes that gap. Solana only
        #     (RugCheck coverage); missing data is NOT evidence of a rug
        #     (never exit on None).
        if emergency.get("held_guard", True) and pos.get("chain") == "solana" \
                and pos.get("address"):
            trade_id = pos["trade_id"]
            recheck_s = float(emergency.get("held_guard_recheck_seconds", 300))
            now = time.time()
            if now - self._guard_last_check.get(trade_id, 0) >= recheck_s:
                self._guard_last_check[trade_id] = now
                try:
                    parsed = self.checker.rugcheck.parse(
                        self.checker.rugcheck.summary(pos["address"]))
                except Exception as e:
                    logger.warning("held-guard recheck failed on %s: %s",
                                   pos["symbol"], type(e).__name__)
                    parsed = {}
                lp = float(parsed.get("lp_locked_pct") or 0)
                if parsed.get("ok"):
                    last_lp = self._guard_last_lp.get(trade_id)
                    drop_cfg = float(emergency.get("held_guard_lp_drop_pts", 20))
                    if last_lp is not None and lp < last_lp - drop_cfg:
                        logger.warning("held-guard: %s LP locked %.0f%% "
                                       "(was %.0f%%) — unlock in progress",
                                       pos["symbol"], lp, last_lp)
                        reasons.append((1.0, f"guard: LP unlocked "
                                             f"{last_lp - lp:.0f}pts "
                                             f"({lp:.0f}% now)"))
                    self._guard_last_lp[trade_id] = lp
                if parsed.get("has_rugged_flag"):
                    reasons.append((1.0, "guard: token flagged RUGGED"))
                if parsed.get("mint_authority") or parsed.get("freeze_authority"):
                    reasons.append((1.0, "guard: mint/freeze authority "
                                         "now active"))
                if parsed.get("token_2022_danger"):
                    reasons.append((1.0, "guard: Token-2022 danger "
                                         "extension present"))
                for frac, rsn in [(f, r) for f, r in reasons if r.startswith("guard:")]:
                    self.notifier.risk_event(f"{pos['symbol']}: {rsn}")

        # 2. hard stop / break-even / trailing moon bag
        if stop > 0 and price <= stop:
            if sold > 0 and multiple >= 1.0 and stop >= entry * 0.999:
                reasons.append((1.0, "trailing/moon-bag stop"))
            else:
                reasons.append((1.0, "stop loss"))

        # 3. time stop
        ts_min = float(self.exit_cfg.get("time_stop_minutes", 180))
        opened = pos.get("opened_at") or 0
        if opened and time.time() - opened > ts_min * 60 and multiple < 1.10 \
                and not reasons:
            reasons.append((1.0, "time stop (no momentum)"))

        # 4. TP ladder (only if nothing above triggered a full exit)
        if not reasons:
            tps = self.exit_cfg.get("take_profits") or []
            # cumulative sold target = sum of tranche sizes up to this level
            for i, tp in enumerate(tps):
                if i < len(tp_hit) and tp_hit[i]:
                    continue
                if multiple >= float(tp.get("at_multiple", 2.0)):
                    target_cum = sum(float(t.get("pct_of_position", 0))
                                     for t in tps[:i + 1])
                    frac_remaining = (target_cum - sold) / max(1 - sold, 1e-9)
                    if frac_remaining <= 0:   # already sold past this level
                        tp_hit[i] = True
                        continue
                    reasons.append((min(1.0, frac_remaining),
                                    f"TP{i+1} at {tp.get('at_multiple')}x"))
                    tp_hit[i] = True

        if not reasons:
            # persist peak/stop updates only
            self.conn.execute(
                "UPDATE positions SET current_price=?, trailing_peak=?, "
                "stop_loss_price=?, tp_hit=? WHERE trade_id=?",
                (price, peak, stop, json.dumps(tp_hit), pos["trade_id"]))
            self.conn.commit()
            return

        close_reason = None
        for frac, reason in reasons:
            t = self.broker.sell(pos["trade_id"], price, frac, reason,
                                 liquidity_usd=liq)
            if not t:
                continue
            if close_reason is None:
                close_reason = reason   # first trigger that actually filled
            self.conn.execute(
                "UPDATE positions SET realized_pnl = realized_pnl + ?, "
                "current_price=?, trailing_peak=?, stop_loss_price=?, tp_hit=? "
                "WHERE trade_id=?",
                (t.pnl_usd, price, peak, stop, json.dumps(tp_hit),
                 pos["trade_id"]))
            self.conn.commit()
            self.notifier.trade(pos["symbol"], "sell", t.size_usd, t.price_usd,
                                pos.get("mode", "paper"), reason)

        # fully closed?
        row = self.conn.execute(
            "SELECT sold_fraction, realized_pnl FROM positions WHERE trade_id=?",
            (pos["trade_id"],)).fetchone()
        if row and (row[0] or 0) >= 0.999:
            close_reason = close_reason or reasons[-1][1]
            self.conn.execute(
                "UPDATE positions SET closed=1, closed_at=?, exit_reason=? "
                "WHERE trade_id=?",
                (time.time(), close_reason, pos["trade_id"]))
            self.conn.commit()
            res = self.risk.record_close(starting, row[1] or 0)
            for ev in res.get("events", []):
                self.notifier.risk_event(ev)
            logger.info("CLOSE %s pnl=%.2f (%s)", pos["symbol"], row[1] or 0,
                        close_reason)
        else:
            # arm break-even / trail immediately with the NEW tp_hit state
            pos2 = dict(pos, tp_hit=json.dumps(tp_hit), trailing_peak=peak,
                        sold_fraction=row[0] if row else sold)
            new_stop = self._raise_stop(pos2, stop, multiple)
            self.conn.execute(
                "UPDATE positions SET current_price=?, trailing_peak=?, "
                "stop_loss_price=?, tp_hit=? WHERE trade_id=?",
                (price, peak, new_stop, json.dumps(tp_hit), pos["trade_id"]))
            self.conn.commit()


    def _raise_stop(self, pos: Dict, stop: float, multiple: float) -> float:
        """Break-even after first TP; trailing stop on the moon bag."""
        entry = pos["entry_price"]
        tp_hit = json.loads(pos.get("tp_hit") or "[]")
        if self.exit_cfg.get("break_even_after_first_tp") and any(tp_hit):
            stop = max(stop, entry)
        trail = float(self.exit_cfg.get("trailing_stop_pct", 25))
        peak = pos.get("trailing_peak") or 0
        if any(tp_hit) and peak > 0:
            stop = max(stop, peak * (1 - trail / 100))
        return stop

    # ------------------------------------------------------------------ #
    # DAILY DIGEST (DB-guarded so it works locally AND on stateless serverless)
    # ------------------------------------------------------------------ #
    def _daily_digest_if_new_day(self) -> None:
        day = time.strftime("%Y%m%d", time.gmtime())
        key = f"digest_sent_{day}"
        if get_risk(self.conn, key, 0.0):
            return
        self._prune_old_reports()
        try:
            from .stats import compute
            starting = float(self.config.get(
                "risk", "starting_bankroll_usd", default=1000))
            s = compute(self.conn, starting, days=1, mode=self.mode)
            if s["closed_trades"]:
                pf = "inf" if s["profit_factor"] == float("inf") \
                    else f"{s['profit_factor']:.2f}"
                text = (f"📋 <b>Daily digest</b> (UTC)\n"
                        f"trades {s['closed_trades']} · wins {s['wins']} · "
                        f"win rate {s['win_rate']*100:.0f}%\n"
                        f"pnl ${s['realized_pnl']:,.2f} · expectancy "
                        f"${s['expectancy_usd']:,.2f}/trade · PF {pf}\n"
                        f"open positions {s['open_positions']}")
            else:
                text = (f"📋 <b>Daily digest</b> (UTC)\nno closed trades in "
                        f"the last 24h · open positions {s['open_positions']}")
            if self.notifier.send(text):
                set_risk(self.conn, key, 1.0)   # sent — once per UTC day
                logger.info("daily digest sent (trades=%d)", s["closed_trades"])
        except Exception:
            logger.exception("daily digest failed — continuing")

    # ------------------------------------------------------------------ #
    # ENTRY MODE (dashboard-configurable via BOT_ENTRY_MODE env):
    #   "auto" = Hands-Free, "ask" = Ask First — normalized by the ONE
    #   canonical resolver in src/config.py (fail-closed; see its docstring).
    # ------------------------------------------------------------------ #
    def _entry_mode(self) -> str:
        raw = (self.config.secrets.get("BOT_ENTRY_MODE") or "").strip()
        if not raw:
            raw = str(self.config.get("bot", "entry_mode", default="auto"))
        return normalize_entry_mode(raw)

    def _copilot_wait(self) -> int:
        raw = (self.config.secrets.get("BOT_COPILOT_WAIT_SECONDS") or "").strip()
        try:
            w = int(raw) if raw else int(self.config.get(
                "bot", "copilot_wait_seconds", default=45))
        except (TypeError, ValueError):
            w = 45
        return max(5, min(240, w))

    # ------------------------------------------------------------------ #
    # TELEGRAM COMMANDS (docs/IMPROVEMENTS.md P1-4): /status /pause /resume
    # /positions /help — owner-only, paper-safe actions. /pause blocks
    # ENTRIES while exits keep running (it is NOT the kill switch).
    # ------------------------------------------------------------------ #
    def _handle_telegram_command(self, cmd: str, _raw: str) -> None:
        try:
            if cmd == "/pause":
                set_risk(self.conn, "paused", 1.0)
                self.notifier.summary(["⏸ PAUSED — new entries blocked "
                                       "(exits continue)", "resume: /resume"])
            elif cmd == "/resume":
                set_risk(self.conn, "paused", 0.0)
                self.notifier.summary(["▶ RESUMED — entries enabled"])
            elif cmd == "/status":
                from .stats import compute
                starting = float(self.config.get(
                    "risk", "starting_bankroll_usd", default=1000))
                s = compute(self.conn, starting, days=1, mode=self.mode)
                paused = get_risk(self.conn, "paused", 0.0) > 0.5
                ks = get_risk(self.conn, "kill_switch_tripped", 0.0) > 0.5
                last = get_risk(self.conn, "last_scan_ts", 0.0)
                self.notifier.summary([
                    f"mode: {self.mode} · entries: {self._entry_mode()}",
                    f"paused: {'YES' if paused else 'no'} · "
                    f"kill switch: {'TRIPPED' if ks else 'clear'}",
                    f"open positions: {len(get_open_positions(self.conn, self.mode))}",
                    f"last scan: {int(time.time() - last)}s ago"
                    if last else "last scan: never",
                    f"24h: {s['closed_trades']} trades · "
                    f"${s['realized_pnl']:,.2f} realized",
                ])
            elif cmd == "/positions":
                pos = get_open_positions(self.conn, self.mode)
                if not pos:
                    self.notifier.summary(["no open positions"])
                    return
                lines = [f"{p['symbol']}: ${p['size_usd']:.2f} @ "
                         f"{p['entry_price']:.10f} · {p['strategy']} "
                         f"({(p.get('sold_fraction') or 0) * 100:.0f}% sold)"
                         for p in pos[:10]]
                self.notifier.summary([f"{len(pos)} open:"] + lines)
            elif cmd in ("/help", "/start"):
                self.notifier.summary([
                    "commands:", "/status — bankroll + state",
                    "/positions — open positions", "/pause — block entries "
                    "(exits continue)", "/resume — re-enable entries"])
            else:
                self.notifier.summary([f"unknown command {cmd} — /help"])
        except Exception:
            logger.exception("telegram command %s failed", cmd)

    # ------------------------------------------------------------------ #
    # ONE FULL CYCLE (shared by the local loop, bot.py --once and the
    # Vercel serverless endpoint)
    # ------------------------------------------------------------------ #
    def _prune_old_reports(self) -> None:
        """UTC-day-roll retention (docs/IMPROVEMENTS.md P2-1): DELETE reports
        older than `bot.report_retention_days` (default 14). The reports
        table grows ~3-5k rows/day in the cloud — this protects the Turso
        free tier (5 GB / row-read quotas). trades/positions/risk_state are
        NEVER pruned (they ARE the experiment of record)."""
        days = int(self.config.get("bot", "report_retention_days", default=14))
        if days <= 0:
            return
        cutoff = time.time() - days * 86400
        cur = self.conn.execute("DELETE FROM reports WHERE created_at < ?",
                                (cutoff,))
        self.conn.commit()
        n = cur.rowcount if hasattr(cur, "rowcount") else 0
        if n:
            logger.info("retention: pruned %d reports older than %d days",
                        n, days)

    def run_cycle(self) -> Dict:
        self._maybe_reload_env()
        self._daily_digest_if_new_day()
        self.manage_open_positions()
        reports = self.scan_once()
        set_risk(self.conn, "last_scan_ts", time.time())
        # drain Telegram commands (works in the cloud too: each cron invocation
        # polls briefly — command latency ≤ ~1 min there, instant locally)
        try:
            self.notifier.poll_commands(self._handle_telegram_command, 2)
        except Exception:
            logger.warning("telegram command poll failed — continuing")
        return {
            "evaluated": len(reports),
            "buys": sum(1 for r in reports if r.decision == "BUY"),
            "open_positions": len(get_open_positions(self.conn, self.mode)),
            "mode": self.mode,
        }

    # ------------------------------------------------------------------ #
    # MAIN LOOP
    # ------------------------------------------------------------------ #
    def run_forever(self) -> None:
        interval = int(self.config.get("bot", "scan_interval_seconds", default=30))
        logger.info("engine starting: mode=%s chains=%s interval=%ds",
                    self.mode, [ch.value for ch in self.config.chains], interval)
        self.notifier.summary([
            f"mode: {self.mode}",
            f"chains: {', '.join(ch.value for ch in self.config.chains)}",
            f"scan interval: {interval}s",
        ])
        while True:
            try:
                self.run_cycle()
                # dashboard "scan now" button
                if get_risk(self.conn, "scan_requested", 0) == 1:
                    set_risk(self.conn, "scan_requested", 0)
            except Exception:
                logger.exception("cycle error — continuing")
            self._sleep_and_poll(interval)

    def _sleep_and_poll(self, interval: int) -> None:
        """Sleep the scan interval in ~5s chunks, draining Telegram commands
        continuously (instant response locally instead of up-to-30s)."""
        deadline = time.time() + interval
        while time.time() < deadline:
            chunk = min(5.0, max(0.5, deadline - time.time()))
            try:
                self.notifier.poll_commands(self._handle_telegram_command,
                                            int(chunk))
            except Exception:
                pass
            time.sleep(max(0.0, min(chunk, deadline - time.time())))
