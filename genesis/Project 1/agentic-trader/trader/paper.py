from __future__ import annotations
import json
import pandas as pd
from .config import Settings
from .risk import RiskManager
from .brain.agent import AnalystAgent
from .data import market_regime
from .strategies import ALL_STRATEGIES


def run_paper(df: pd.DataFrame, agent: AnalystAgent, s: Settings, journal_path: str,
              allowed_strategies: set | None = None) -> dict:
    """Walk forward bar-by-bar. Strategies propose; AI brain reviews; RiskManager disposes.
    Only the first approved signal gets the single position slot — strategies compete.
    allowed_strategies = strategy gating: only backtest survivors (expectancy > 0) may propose."""
    risk = RiskManager(s)
    equity, pos = s.starting_equity, None  # pos: dict(strategy, dir, entry, qty)
    journal, stats = [], {"proposed": 0, "approved": 0, "vetoed": 0, "risk_blocked": 0, "trades_closed": 0}

    sig_maps = {st.name: st.signals(df).fillna(0).astype(int) for st in ALL_STRATEGIES}

    with open(journal_path, "w") as jf:
        for i in range(1, len(df)):
            row, prev = df.iloc[i - 1], df.iloc[i - 2] if i >= 2 else df.iloc[i - 1]
            px = float(df["open"].iloc[i])
            # --- stop-loss execution (the 2xATR stop the sizing math assumes) ---
            if pos:
                bar = df.iloc[i]
                stopped = (pos["dir"] == 1 and float(bar["low"]) <= pos["stop"]) or \
                          (pos["dir"] == -1 and float(bar["high"]) >= pos["stop"])
                if stopped:
                    exit_px = pos["stop"]
                    pnl = pos["dir"] * (exit_px - pos["entry"]) / pos["entry"] * pos["qty"]
                    pnl -= pos["qty"] * s.fee_pct / 100 * 2
                    equity += pnl
                    stats["trades_closed"] += 1
                    ev = {"bar": i, "event": "STOP_LOSS", **pos, "exit": exit_px,
                          "pnl": round(pnl, 2), "equity": round(equity, 2)}
                    journal.append(ev); jf.write(json.dumps(ev) + "\n")
                    pos = None
            # --- close open position if its strategy flips ---
            if pos and int(sig_maps[pos["strategy"]].iloc[i - 1]) != pos["dir"]:
                pnl = pos["dir"] * (px - pos["entry"]) / pos["entry"] * pos["qty"]
                pnl -= pos["qty"] * s.fee_pct / 100 * 2
                equity += pnl
                stats["trades_closed"] += 1
                ev = {"bar": i, "event": "CLOSE", **pos, "exit": px, "pnl": round(pnl, 2),
                      "equity": round(equity, 2)}
                journal.append(ev); jf.write(json.dumps(ev) + "\n")
                pos = None
            if pos:
                continue
            # --- look for a fresh signal edge from any strategy ---
            for st in ALL_STRATEGIES:
                if allowed_strategies is not None and st.name not in allowed_strategies:
                    continue  # strategy gating: dead in backtest = silent in paper
                cur, before = int(sig_maps[st.name].iloc[i - 1]), int(sig_maps[st.name].iloc[i - 2])
                if cur == 0 or cur == before:
                    continue
                stats["proposed"] += 1
                regime = market_regime(prev)
                decision = agent.review(st.name, cur, regime, prev.to_dict())
                ev = {"bar": i, "event": "REVIEW", **decision.to_dict()}
                journal.append(ev); jf.write(json.dumps(ev) + "\n")
                if decision.decision != "APPROVE":
                    stats["vetoed"] += 1
                    continue
                stats["approved"] += 1
                rd = risk.check(equity, 1 if pos else 0, px, float(prev["atr"]),
                                day=str(df["time"].iloc[i])[:10])
                if not rd.approved:
                    stats["risk_blocked"] += 1
                    jf.write(json.dumps({"bar": i, "event": "RISK_BLOCK", "reason": rd.reason}) + "\n")
                    continue
                stop_dist = max(2.0 * float(prev["atr"]), px * 0.002)
                pos = {"strategy": st.name, "dir": cur, "entry": px, "qty": round(rd.qty_usd, 2),
                       "stop": round(px - cur * stop_dist, 2)}
                jf.write(json.dumps({"bar": i, "event": "OPEN", **pos, "risk_note": rd.reason}) + "\n")
                break
    return {"final_equity": round(equity, 2),
            "return_pct": round((equity / s.starting_equity - 1) * 100, 2), **stats,
            "open_position": pos}
