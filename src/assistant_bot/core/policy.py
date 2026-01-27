"""Capability-based policy engine with risk scoring and allow/deny rules."""

from __future__ import annotations

import fnmatch
import os
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from assistant_bot.core.config import Config


class Capability(str, Enum):
    FILE_READ = "FILE_READ"
    FILE_WRITE = "FILE_WRITE"
    FILE_DELETE = "FILE_DELETE"
    SHELL_RUN = "SHELL_RUN"
    BROWSER_AUTOMATE = "BROWSER_AUTOMATE"
    APP_LAUNCH = "APP_LAUNCH"
    WORKFLOW_RUN = "WORKFLOW_RUN"
    SCHEDULER_RUN = "SCHEDULER_RUN"


class RiskLevel(str, Enum):
    LOW = "LOW"
    MED = "MED"
    HIGH = "HIGH"


@dataclass
class Action:
    """A single planned action the bot wants to execute."""

    id: str
    skill: str
    description: str
    command_or_params: dict | str
    required_capabilities: list[Capability]
    risk_level: RiskLevel = RiskLevel.MED
    undo_hint: str | None = None
    approved: bool = False
    result: str | None = None
    error: str | None = None


@dataclass
class PolicyVerdict:
    """Result of checking an action against the policy engine."""

    allowed: bool
    reason: str
    risk_level: RiskLevel


@dataclass
class PolicyEngine:
    """Evaluates actions against configured allow/deny rules and risk model."""

    config: Config
    session_grants: dict[str, bool] = field(default_factory=dict)

    # --- capability registry ---

    @staticmethod
    def list_capabilities() -> list[dict[str, str]]:
        return [
            {"name": c.value, "description": _CAPABILITY_DESCRIPTIONS.get(c, "")}
            for c in Capability
        ]

    # --- risk scoring ---

    def score_risk(self, action: Action) -> RiskLevel:
        """Compute risk level for an action based on heuristics."""
        if Capability.FILE_DELETE in action.required_capabilities:
            return RiskLevel.HIGH
        if Capability.SCHEDULER_RUN in action.required_capabilities:
            return RiskLevel.HIGH

        if Capability.SHELL_RUN in action.required_capabilities:
            cmd = str(action.command_or_params)
            if self._matches_denied_pattern(cmd):
                return RiskLevel.HIGH
            if not self._command_is_allowed(cmd):
                return RiskLevel.HIGH
            return RiskLevel.MED

        if Capability.FILE_WRITE in action.required_capabilities:
            return RiskLevel.MED

        if Capability.BROWSER_AUTOMATE in action.required_capabilities:
            return RiskLevel.MED

        if Capability.FILE_READ in action.required_capabilities:
            return RiskLevel.LOW

        return RiskLevel.MED

    # --- policy checks ---

    def check(self, action: Action) -> PolicyVerdict:
        """Check whether an action is allowed under current policy."""
        # Hard-deny dangerous shell patterns
        if Capability.SHELL_RUN in action.required_capabilities:
            cmd = str(action.command_or_params)
            if self._matches_denied_pattern(cmd):
                return PolicyVerdict(
                    allowed=False,
                    reason=f"Command matches a denied pattern: {cmd!r}",
                    risk_level=RiskLevel.HIGH,
                )

        # Check file paths against allowed/denied directories
        for cap in action.required_capabilities:
            if cap in (Capability.FILE_READ, Capability.FILE_WRITE, Capability.FILE_DELETE):
                path = self._extract_path(action.command_or_params)
                if path:
                    verdict = self._check_path(path, cap)
                    if not verdict.allowed:
                        return verdict

        risk = self.score_risk(action)
        return PolicyVerdict(allowed=True, reason="Policy check passed", risk_level=risk)

    # --- session grants ---

    def grant_session(self, capability: Capability) -> None:
        self.session_grants[capability.value] = True

    def has_session_grant(self, capability: Capability) -> bool:
        return self.session_grants.get(capability.value, False)

    def requires_confirmation(self, action: Action) -> bool:
        """Return True if this action needs explicit user confirmation."""
        risk = self.score_risk(action)
        if risk == RiskLevel.HIGH:
            return True
        if risk == RiskLevel.MED:
            # Check if all required capabilities have session grants
            for cap in action.required_capabilities:
                if not self.has_session_grant(cap):
                    return True
            return False
        # LOW risk
        cap_defaults = self.config.capability_defaults
        for cap in action.required_capabilities:
            default = cap_defaults.get(cap.value, "ask")
            if default == "always_ask":
                return True
        return False

    # --- internal helpers ---

    def _matches_denied_pattern(self, cmd: str) -> bool:
        for pattern in self.config.denied_shell_patterns:
            # Convert glob-like patterns to regex
            regex = fnmatch.translate(pattern)
            if re.search(regex, cmd):
                return True
            if pattern in cmd:
                return True
        return False

    def _command_is_allowed(self, cmd: str) -> bool:
        """Check if the base command is in the allowed list."""
        base = cmd.strip().split()[0] if cmd.strip() else ""
        # Strip path prefix
        base = os.path.basename(base)
        return base in self.config.allowed_shell_commands

    def _extract_path(self, params: dict | str) -> str | None:
        if isinstance(params, dict):
            return params.get("path") or params.get("target") or params.get("source")
        if isinstance(params, str):
            return params
        return None

    def _check_path(self, path: str, capability: Capability) -> PolicyVerdict:
        expanded = os.path.abspath(os.path.expanduser(path))
        # Deny list check
        for denied in self.config.denied_directories:
            denied_abs = os.path.abspath(os.path.expanduser(denied))
            if expanded.startswith(denied_abs):
                return PolicyVerdict(
                    allowed=False,
                    reason=f"Path {expanded!r} is in denied directory {denied!r}",
                    risk_level=RiskLevel.HIGH,
                )
        # Allow list check (only enforce for write/delete)
        if capability in (Capability.FILE_WRITE, Capability.FILE_DELETE):
            in_allowed = False
            for allowed in self.config.allowed_directories:
                allowed_abs = os.path.abspath(os.path.expanduser(allowed))
                if expanded.startswith(allowed_abs):
                    in_allowed = True
                    break
            if not in_allowed:
                return PolicyVerdict(
                    allowed=False,
                    reason=f"Path {expanded!r} is outside allowed directories for {capability.value}",
                    risk_level=RiskLevel.HIGH,
                )
        return PolicyVerdict(allowed=True, reason="Path OK", risk_level=RiskLevel.LOW)


_CAPABILITY_DESCRIPTIONS: dict[Capability, str] = {
    Capability.FILE_READ: "Read files and list directories",
    Capability.FILE_WRITE: "Create or modify files and directories",
    Capability.FILE_DELETE: "Delete or move files to trash",
    Capability.SHELL_RUN: "Execute shell commands",
    Capability.BROWSER_AUTOMATE: "Automate browser actions (Playwright)",
    Capability.APP_LAUNCH: "Launch applications and manage windows",
    Capability.WORKFLOW_RUN: "Execute saved multi-step workflows",
    Capability.SCHEDULER_RUN: "Schedule tasks for future execution",
}
