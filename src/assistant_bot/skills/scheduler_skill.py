"""SchedulerSkill - schedule workflows for future local execution."""

from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from assistant_bot.core.planner import make_action
from assistant_bot.core.policy import Action, Capability, RiskLevel
from assistant_bot.skills.base import BaseSkill

_KEYWORDS = ["schedule", "later", "every", "cron", "timer", "at ", "in "]


class SchedulerSkill(BaseSkill):
    name = "scheduler"
    description = "Schedule workflows for later or recurring execution"
    required_capabilities = [Capability.SCHEDULER_RUN]

    def __init__(self, schedule_dir: Path | None = None):
        self._dir = schedule_dir or Path.home() / ".assistant_bot" / "schedules"
        self._dir.mkdir(parents=True, exist_ok=True)
        self._timers: dict[str, threading.Timer] = {}

    def matches(self, user_input: str) -> bool:
        lower = user_input.lower()
        return any(kw in lower for kw in _KEYWORDS)

    def plan(self, user_input: str) -> list[Action]:
        lower = user_input.lower()

        if "list" in lower and "schedule" in lower:
            return [make_action(
                skill=self.name,
                description="List scheduled tasks",
                command_or_params={"op": "list"},
                capabilities=[Capability.SCHEDULER_RUN],
                risk=RiskLevel.LOW,
            )]

        if "cancel" in lower:
            name = self._extract_name(user_input) or ""
            return [make_action(
                skill=self.name,
                description=f"Cancel scheduled task: {name}",
                command_or_params={"op": "cancel", "name": name},
                capabilities=[Capability.SCHEDULER_RUN],
                risk=RiskLevel.MED,
            )]

        # Schedule a workflow
        delay = self._parse_delay(user_input)
        name = self._extract_name(user_input) or "task"
        return [make_action(
            skill=self.name,
            description=f"Schedule '{name}' to run in {delay} seconds",
            command_or_params={"op": "schedule", "name": name, "delay_seconds": delay},
            capabilities=[Capability.SCHEDULER_RUN],
            risk=RiskLevel.HIGH,
        )]

    def execute(self, action: Action) -> str:
        params = action.command_or_params
        if not isinstance(params, dict):
            return "Invalid params"

        op = params.get("op", "")

        if op == "list":
            return self._list_schedules()
        elif op == "cancel":
            return self._cancel(params.get("name", ""))
        elif op == "schedule":
            return self._schedule(
                params.get("name", "task"),
                params.get("delay_seconds", 60),
                params.get("workflow_name", ""),
            )
        return f"Unknown scheduler op: {op}"

    def _list_schedules(self) -> str:
        files = sorted(self._dir.glob("*.json"))
        if not files:
            return "No scheduled tasks."
        lines = ["Scheduled tasks:"]
        for f in files:
            data = json.loads(f.read_text())
            lines.append(
                f"  - {data.get('name', f.stem)}: "
                f"runs at {data.get('run_at', '?')}, "
                f"workflow={data.get('workflow', '?')}"
            )
        return "\n".join(lines)

    def _schedule(self, name: str, delay: int, workflow_name: str = "") -> str:
        run_at = datetime.now() + timedelta(seconds=delay)
        entry = {
            "name": name,
            "workflow": workflow_name,
            "delay_seconds": delay,
            "run_at": run_at.isoformat(),
            "created": datetime.now().isoformat(),
        }
        path = self._dir / f"{name}.json"
        path.write_text(json.dumps(entry, indent=2))
        return (
            f"Scheduled '{name}' to run at {run_at.strftime('%H:%M:%S')} "
            f"({delay}s from now).\n"
            f"Note: The schedule is saved but requires the bot to be running to execute.\n"
            f"Saved to {path}"
        )

    def _cancel(self, name: str) -> str:
        path = self._dir / f"{name}.json"
        if path.exists():
            path.unlink()
            if name in self._timers:
                self._timers[name].cancel()
                del self._timers[name]
            return f"Cancelled scheduled task: {name}"
        return f"No scheduled task found: {name}"

    def _parse_delay(self, text: str) -> int:
        """Parse delay from text like 'in 5 minutes' or 'in 1 hour'."""
        m = re.search(r'in\s+(\d+)\s*(second|minute|hour|min|sec|hr)', text, re.IGNORECASE)
        if m:
            val = int(m.group(1))
            unit = m.group(2).lower()
            if unit.startswith("min"):
                return val * 60
            elif unit.startswith("hour") or unit.startswith("hr"):
                return val * 3600
            return val
        return 60  # default 1 minute

    def _extract_name(self, text: str) -> str | None:
        m = re.search(r"(?:schedule|cancel)\s+['\"]?(\S+)['\"]?", text, re.IGNORECASE)
        if m:
            name = m.group(1).strip("'\"")
            if name.lower() not in ("task", "in", "at", "every"):
                return name
        return None

    def stop_all(self) -> None:
        """Cancel all pending timers (kill switch support)."""
        for t in self._timers.values():
            t.cancel()
        self._timers.clear()
