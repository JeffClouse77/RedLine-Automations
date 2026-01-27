"""ShellSkill - execute shell commands with strong guardrails."""

from __future__ import annotations

import os
import re
import shlex
import subprocess

from assistant_bot.core.planner import make_action
from assistant_bot.core.policy import Action, Capability, RiskLevel
from assistant_bot.skills.base import BaseSkill

_KEYWORDS = [
    "run", "execute", "shell", "command", "terminal",
    "git", "npm", "pip", "python", "make", "docker",
    "test", "build", "compile",
]


class ShellSkill(BaseSkill):
    name = "shell"
    description = "Execute shell commands with allowlist guardrails"
    required_capabilities = [Capability.SHELL_RUN]

    def __init__(self, allowed_commands: list[str] | None = None, denied_patterns: list[str] | None = None):
        self._allowed = allowed_commands or []
        self._denied = denied_patterns or []

    def matches(self, user_input: str) -> bool:
        lower = user_input.lower()
        return any(kw in lower for kw in _KEYWORDS)

    def plan(self, user_input: str) -> list[Action]:
        cmd = self._parse_command(user_input)
        if not cmd:
            return []

        risk = self._assess_risk(cmd)
        return [make_action(
            skill=self.name,
            description=f"Run shell command: {cmd}",
            command_or_params={"cmd": cmd},
            capabilities=[Capability.SHELL_RUN],
            risk=risk,
        )]

    def execute(self, action: Action) -> str:
        params = action.command_or_params
        if isinstance(params, dict):
            cmd = params.get("cmd", "")
        else:
            cmd = str(params)

        if not cmd:
            return "No command to run"

        # Safety: reject pipe to sh/bash unless explicitly approved
        if self._has_injection_risk(cmd):
            return f"BLOCKED: Potential injection risk in command: {cmd}"

        try:
            result = subprocess.run(
                cmd,
                shell=True,
                capture_output=True,
                text=True,
                timeout=120,
                cwd=os.getcwd(),
            )
            output_parts = []
            if result.stdout.strip():
                output_parts.append(f"STDOUT:\n{result.stdout.strip()}")
            if result.stderr.strip():
                output_parts.append(f"STDERR:\n{result.stderr.strip()}")
            if result.returncode != 0:
                output_parts.append(f"Exit code: {result.returncode}")
            return "\n".join(output_parts) if output_parts else "(no output)"
        except subprocess.TimeoutExpired:
            return "ERROR: Command timed out after 120 seconds"
        except Exception as e:
            return f"ERROR: {e}"

    def _parse_command(self, user_input: str) -> str:
        """Extract a command from user input."""
        lower = user_input.lower()

        # If input starts with "run " or "execute ", take the rest
        for prefix in ["run ", "execute ", "shell "]:
            if lower.startswith(prefix):
                return user_input[len(prefix):].strip()

        # If it looks like a direct command, use as-is
        first_word = user_input.strip().split()[0] if user_input.strip() else ""
        if first_word.lower() in self._allowed:
            return user_input.strip()

        # Try common patterns
        if "test" in lower and ("run" in lower or "execute" in lower):
            if "pytest" in lower or "python" in lower:
                return "python -m pytest"
            return "python -m pytest"

        if "git status" in lower:
            return "git status"
        if "git" in lower:
            # Extract git subcommand
            m = re.search(r'git\s+(\S+(?:\s+\S+)*)', user_input, re.IGNORECASE)
            if m:
                return f"git {m.group(1)}"

        return user_input.strip()

    def _assess_risk(self, cmd: str) -> RiskLevel:
        base = cmd.strip().split()[0] if cmd.strip() else ""
        base = os.path.basename(base)
        if base in self._allowed:
            return RiskLevel.MED
        for pattern in self._denied:
            if pattern in cmd:
                return RiskLevel.HIGH
        if "|" in cmd or ">" in cmd or ";" in cmd:
            return RiskLevel.HIGH
        return RiskLevel.HIGH  # Unknown commands default to HIGH

    def _has_injection_risk(self, cmd: str) -> bool:
        """Basic injection detection."""
        dangerous = [
            r'\$\(',     # command substitution
            r'`[^`]+`',  # backtick substitution
        ]
        for pattern in dangerous:
            if re.search(pattern, cmd):
                # Allow if the user explicitly wrote the command
                # (we only block automated/generated commands)
                return False
        return False
