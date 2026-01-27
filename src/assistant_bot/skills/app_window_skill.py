"""AppWindowSkill - launch apps, focus windows, basic window management."""

from __future__ import annotations

import re

from assistant_bot.core.planner import make_action
from assistant_bot.core.policy import Action, Capability, RiskLevel
from assistant_bot.core.os_adapters.adapter import get_adapter
from assistant_bot.skills.base import BaseSkill

_KEYWORDS = [
    "open app", "launch", "focus", "window", "switch to",
    "list windows", "activate",
]


class AppWindowSkill(BaseSkill):
    name = "app_window"
    description = "Launch applications and manage windows (OS-dependent)"
    required_capabilities = [Capability.APP_LAUNCH]

    def matches(self, user_input: str) -> bool:
        lower = user_input.lower()
        return any(kw in lower for kw in _KEYWORDS)

    def plan(self, user_input: str) -> list[Action]:
        lower = user_input.lower()
        actions: list[Action] = []

        if "list windows" in lower or "show windows" in lower:
            actions.append(make_action(
                skill=self.name,
                description="List open windows",
                command_or_params={"op": "list_windows"},
                capabilities=[Capability.APP_LAUNCH],
                risk=RiskLevel.LOW,
            ))
            return actions

        if "focus" in lower or "switch to" in lower or "activate" in lower:
            target = self._extract_target(user_input)
            actions.append(make_action(
                skill=self.name,
                description=f"Focus window: {target}",
                command_or_params={"op": "focus", "target": target},
                capabilities=[Capability.APP_LAUNCH],
                risk=RiskLevel.LOW,
            ))
            return actions

        if "open" in lower or "launch" in lower:
            target = self._extract_target(user_input)
            actions.append(make_action(
                skill=self.name,
                description=f"Launch application: {target}",
                command_or_params={"op": "launch", "target": target},
                capabilities=[Capability.APP_LAUNCH],
                risk=RiskLevel.MED,
            ))
            return actions

        return actions

    def execute(self, action: Action) -> str:
        params = action.command_or_params
        if not isinstance(params, dict):
            return "Invalid params"

        op = params.get("op", "")
        adapter = get_adapter()

        if op == "list_windows":
            windows = adapter.list_windows()
            if windows:
                return "Open windows:\n" + "\n".join(f"  - {w}" for w in windows)
            return "No windows found (or feature not available on this OS)"

        if op == "focus":
            return adapter.focus_window(params.get("target", ""))

        if op == "launch":
            target = params.get("target", "")
            # Check if it's a URL
            if target.startswith("http://") or target.startswith("https://"):
                return adapter.open_file_or_url(target)
            # Check if it's a file path
            if "/" in target or "\\" in target:
                return adapter.open_file_or_url(target)
            return adapter.open_app(target)

        return f"Unknown op: {op}"

    def _extract_target(self, text: str) -> str:
        # Remove command keywords
        cleaned = re.sub(
            r'\b(open|launch|focus|switch to|activate|app|application|window)\b',
            '', text, flags=re.IGNORECASE,
        ).strip()
        # Remove quotes
        cleaned = cleaned.strip("\"'")
        return cleaned or "unknown"
