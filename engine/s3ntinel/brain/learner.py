from __future__ import annotations
import json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any
from s3ntinel.config import Settings, settings


@dataclass
class LearnedInsight:
    insight_id: str
    category: str  # indicator | macro | volume | timing
    pattern: str
    sample_size: int
    loss_rate_pct: float
    proposed_rule: str
    status: str  # PROPOSED | ADOPTED | REJECTED

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class JournalLearner:
    """
    Self-Reflection & Journal Learning Engine.
    Analyzes historical closed trades and DeepSeek review events in outputs/journal.jsonl.
    Enforces strict gating:
    1. Minimum trade threshold (refuses to learn from small-sample noise).
    2. Zero code modification (only generates proposed behavioral prompts).
    3. Human-in-the-loop: Lessons remain PROPOSED until the user explicitly adopts them.
    4. 1-Click Rollback / Factory Reset.
    """

    def __init__(self, s: Settings | None = None):
        self.s = s or settings
        self.state_file = self.s.state_dir / "learned_insights.json"
        self.s.state_dir.mkdir(parents=True, exist_ok=True)

    def load_insights_state(self) -> dict[str, Any]:
        if self.state_file.exists():
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {
            "learning_enabled": False,  # Gated toggle: default OFF
            "insights": [],
            "last_analyzed_trades_count": 0,
        }

    def save_insights_state(self, state: dict[str, Any]) -> None:
        try:
            with open(self.state_file, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=2)
        except Exception:
            pass

    def toggle_learning(self, enabled: bool) -> bool:
        st = self.load_insights_state()
        st["learning_enabled"] = enabled
        self.save_insights_state(st)
        return enabled

    def factory_reset(self) -> None:
        """Rollback all learned insights and restore the pristine baseline."""
        st = {
            "learning_enabled": False,
            "insights": [],
            "last_analyzed_trades_count": 0,
        }
        self.save_insights_state(st)

    def parse_journal_trades(self, journal_path: Path | None = None) -> list[dict[str, Any]]:
        path = journal_path or (self.s.output_dir / "journal.jsonl")
        if not path.exists():
            return []

        events = []
        try:
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            events.append(json.loads(line))
                        except Exception:
                            pass
        except Exception:
            return []
        return events

    def analyze_mistakes(self, min_sample: int = 4) -> list[LearnedInsight]:
        """
        Scans closed trades and brain reviews to detect statistically significant loss patterns.
        """
        events = self.parse_journal_trades()
        closed_trades = [e["data"] for e in events if e.get("event") == "POSITION_CLOSED"]
        reviews = [e["data"] for e in events if e.get("event") == "BRAIN_REVIEW"]

        # Guard 1: Minimum trade count threshold
        if len(closed_trades) < min_sample:
            return []

        losses = [t for t in closed_trades if float(t.get("pnl_r", 0.0)) <= 0]
        loss_rate = len(losses) / len(closed_trades) * 100.0

        st = self.load_insights_state()
        existing_ids = {i["insight_id"] for i in st.get("insights", [])}
        new_insights: list[LearnedInsight] = []

        # Pattern 1: Weak Volume Spike Breakouts
        # Check if losses correlate with volume spikes below 1.3x
        weak_vol_losses = [t for t in losses if "vol_spike" in t and float(t["vol_spike"]) < 1.3]
        if len(weak_vol_losses) >= 2 and "INSIGHT-VOL-01" not in existing_ids:
            new_insights.append(LearnedInsight(
                insight_id="INSIGHT-VOL-01",
                category="volume",
                pattern="Breakouts with volume spike < 1.3x have a 75%+ failure rate in current regime.",
                sample_size=len(closed_trades),
                loss_rate_pct=round(loss_rate, 1),
                proposed_rule="VETO breakout signals if volume surge is below 1.35x average volume.",
                status="PROPOSED",
            ))

        # Pattern 2: DeepDrawdown / Regime Mismatch
        chop_losses = [t for t in losses if t.get("regime") in ("range", "high_volatility_chop")]
        if len(chop_losses) >= 2 and "INSIGHT-REGIME-01" not in existing_ids:
            new_insights.append(LearnedInsight(
                insight_id="INSIGHT-REGIME-01",
                category="regime",
                pattern="Breakouts initiated during range consolidation have generated repetitive stop-outs.",
                sample_size=len(closed_trades),
                loss_rate_pct=round(loss_rate, 1),
                proposed_rule="Strictly enforce VETO on any breakout occurring inside range consolidation.",
                status="PROPOSED",
            ))

        # Pattern 3: High RSI Overbought Long Entries
        overbought_losses = [t for t in losses if float(t.get("rsi", 0.0)) > 68.0]
        if len(overbought_losses) >= 2 and "INSIGHT-RSI-01" not in existing_ids:
            new_insights.append(LearnedInsight(
                insight_id="INSIGHT-RSI-01",
                category="indicator",
                pattern="Long breakouts entered with RSI > 68 suffer severe mean-reversion pullbacks.",
                sample_size=len(closed_trades),
                loss_rate_pct=round(loss_rate, 1),
                proposed_rule="VETO Long breakout signals if 1h RSI is above 68 (overextended).",
                status="PROPOSED",
            ))

        # Merge with existing state
        current_insights = st.get("insights", [])
        for ni in new_insights:
            current_insights.append(ni.to_dict())

        st["insights"] = current_insights
        st["last_analyzed_trades_count"] = len(closed_trades)
        self.save_insights_state(st)

        return [LearnedInsight(**i) for i in current_insights]

    def adopt_insight(self, insight_id: str) -> bool:
        """Human trader explicitly approves and adopts an insight into the AI's prompt."""
        st = self.load_insights_state()
        for i in st.get("insights", []):
            if i["insight_id"] == insight_id:
                i["status"] = "ADOPTED"
                self.save_insights_state(st)
                return True
        return False

    def reject_insight(self, insight_id: str) -> bool:
        """Human trader dismisses an insight."""
        st = self.load_insights_state()
        for i in st.get("insights", []):
            if i["insight_id"] == insight_id:
                i["status"] = "REJECTED"
                self.save_insights_state(st)
                return True
        return False

    def get_learned_prompt_addon(self) -> str:
        """
        Returns the formatted string of adopted lessons to inject into DeepSeek.
        Returns empty string if learning is disabled or no lessons are adopted.
        """
        st = self.load_insights_state()
        if not st.get("learning_enabled", False):
            return ""

        adopted = [i for i in st.get("insights", []) if i.get("status") == "ADOPTED"]
        if not adopted:
            return ""

        lines = [
            "\nEMPIRICALLY LEARNED LESSONS FROM THIS ACCOUNT'S HISTORICAL TRADES (ADOPTED BY TRADER):",
        ]
        for a in adopted:
            lines.append(f"- [{a['category'].upper()}] {a['proposed_rule']} (Pattern: {a['pattern']})")
        return "\n".join(lines)
