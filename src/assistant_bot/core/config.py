"""Configuration management - load/save YAML config with safe defaults."""

from __future__ import annotations

import os
import copy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


_DEFAULT_CONFIG: dict[str, Any] = {
    "allowed_directories": [
        str(Path.home()),
    ],
    "denied_directories": [
        "/etc",
        "/boot",
        "/sys",
        "/proc",
        "C:\\Windows",
        "C:\\Program Files",
    ],
    "allowed_shell_commands": [
        "ls", "dir", "cat", "type", "head", "tail",
        "grep", "rg", "find", "fd",
        "git", "python", "pip", "node", "npm",
        "echo", "pwd", "whoami", "date",
        "wc", "sort", "uniq", "diff",
        "curl", "wget",
    ],
    "denied_shell_patterns": [
        "rm -rf /",
        "rm -rf /*",
        "mkfs",
        "dd if=",
        ":(){",
        "format c:",
        "> /dev/sd",
        "chmod -R 777 /",
        "curl * | sh",
        "wget * | sh",
        "curl * | bash",
        "wget * | bash",
    ],
    "capability_defaults": {
        "FILE_READ": "session",
        "FILE_WRITE": "ask",
        "FILE_DELETE": "always_ask",
        "SHELL_RUN": "ask",
        "BROWSER_AUTOMATE": "ask",
        "APP_LAUNCH": "ask",
        "WORKFLOW_RUN": "ask",
        "SCHEDULER_RUN": "always_ask",
    },
    "risk_thresholds": {
        "LOW": "pre_approve",
        "MED": "session_approve",
        "HIGH": "always_confirm",
    },
    "browser": {
        "headless": False,
        "default_timeout_ms": 30000,
    },
    "ledger_path": "~/.assistant_bot/ledger.jsonl",
    "workflow_dir": "~/.assistant_bot/workflows",
    "schedule_dir": "~/.assistant_bot/schedules",
}


@dataclass
class Config:
    """Runtime configuration loaded from YAML + defaults."""

    data: dict[str, Any] = field(default_factory=dict)
    config_path: Path | None = None

    def get(self, key: str, default: Any = None) -> Any:
        keys = key.split(".")
        val: Any = self.data
        for k in keys:
            if isinstance(val, dict):
                val = val.get(k)
            else:
                return default
            if val is None:
                return default
        return val

    @property
    def allowed_directories(self) -> list[str]:
        return [os.path.expanduser(d) for d in self.get("allowed_directories", [])]

    @property
    def denied_directories(self) -> list[str]:
        return [os.path.expanduser(d) for d in self.get("denied_directories", [])]

    @property
    def allowed_shell_commands(self) -> list[str]:
        return self.get("allowed_shell_commands", [])

    @property
    def denied_shell_patterns(self) -> list[str]:
        return self.get("denied_shell_patterns", [])

    @property
    def capability_defaults(self) -> dict[str, str]:
        return self.get("capability_defaults", {})

    @property
    def ledger_path(self) -> Path:
        return Path(os.path.expanduser(self.get("ledger_path", "~/.assistant_bot/ledger.jsonl")))

    @property
    def workflow_dir(self) -> Path:
        return Path(os.path.expanduser(self.get("workflow_dir", "~/.assistant_bot/workflows")))

    @property
    def schedule_dir(self) -> Path:
        return Path(os.path.expanduser(self.get("schedule_dir", "~/.assistant_bot/schedules")))


def load_config(path: str | Path | None = None) -> Config:
    """Load config from file, merging with defaults."""
    data = copy.deepcopy(_DEFAULT_CONFIG)
    config_path: Path | None = None

    if path:
        config_path = Path(path)
        if config_path.exists():
            with open(config_path, "r") as f:
                user_data = yaml.safe_load(f) or {}
            _deep_merge(data, user_data)
    else:
        # Try standard locations
        for candidate in [
            Path("config/default_config.yaml"),
            Path.home() / ".assistant_bot" / "config.yaml",
        ]:
            if candidate.exists():
                config_path = candidate
                with open(candidate, "r") as f:
                    user_data = yaml.safe_load(f) or {}
                _deep_merge(data, user_data)
                break

    return Config(data=data, config_path=config_path)


def _deep_merge(base: dict, override: dict) -> None:
    """Recursively merge override into base (in-place)."""
    for k, v in override.items():
        if k in base and isinstance(base[k], dict) and isinstance(v, dict):
            _deep_merge(base[k], v)
        else:
            base[k] = v
