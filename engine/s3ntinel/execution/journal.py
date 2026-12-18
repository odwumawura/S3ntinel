from __future__ import annotations
import json
from pathlib import Path
from typing import Any
from s3ntinel.config import settings
from s3ntinel.core.evidence import now_iso


class ExecutionJournal:
    def __init__(self, log_path: Path | None = None):
        self.path = log_path or (settings.output_dir / "journal.jsonl")
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def log(self, event_type: str, data: dict[str, Any]) -> None:
        entry = {
            "timestamp": now_iso(),
            "event": event_type,
            "data": data,
        }
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
