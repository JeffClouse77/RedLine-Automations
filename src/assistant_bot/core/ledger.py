"""Append-only action ledger (JSONL) for auditing all bot activity."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from assistant_bot.core.policy import Action


class Ledger:
    """Append-only JSONL log of every action attempted."""

    def __init__(self, path: Path):
        self.path = Path(os.path.expanduser(str(path)))
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def log(self, action: Action, status: str, detail: str = "") -> None:
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action_id": action.id,
            "skill": action.skill,
            "description": action.description,
            "command_or_params": (
                action.command_or_params if isinstance(action.command_or_params, str)
                else str(action.command_or_params)
            ),
            "capabilities": [c.value for c in action.required_capabilities],
            "risk_level": action.risk_level.value,
            "approved": action.approved,
            "status": status,
            "detail": detail,
        }
        with open(self.path, "a") as f:
            f.write(json.dumps(entry) + "\n")

    def read_all(self) -> list[dict]:
        if not self.path.exists():
            return []
        entries = []
        with open(self.path, "r") as f:
            for line in f:
                line = line.strip()
                if line:
                    entries.append(json.loads(line))
        return entries

    def tail(self, n: int = 20) -> list[dict]:
        all_entries = self.read_all()
        return all_entries[-n:]
