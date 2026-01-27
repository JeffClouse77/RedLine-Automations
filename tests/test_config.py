"""Unit tests for configuration loading."""

import tempfile
from pathlib import Path

import pytest
import yaml

from assistant_bot.core.config import load_config, Config


class TestConfigDefaults:
    def test_loads_without_file(self):
        config = load_config("/nonexistent/path.yaml")
        assert isinstance(config, Config)
        assert len(config.allowed_shell_commands) > 0

    def test_has_default_capabilities(self):
        config = load_config()
        caps = config.capability_defaults
        assert "FILE_READ" in caps
        assert "SHELL_RUN" in caps

    def test_denied_directories_present(self):
        config = load_config()
        denied = config.denied_directories
        assert any("/etc" in d for d in denied)

    def test_ledger_path_expandable(self):
        config = load_config()
        assert config.ledger_path.is_absolute() or "~" not in str(config.ledger_path)


class TestConfigOverride:
    def test_override_merges(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            yaml.dump({
                "allowed_shell_commands": ["ls", "cat", "custom_tool"],
                "browser": {"headless": True},
            }, f)
            f.flush()
            config = load_config(f.name)

        assert "custom_tool" in config.allowed_shell_commands
        assert config.get("browser.headless") is True

    def test_dot_notation_get(self):
        config = load_config()
        assert config.get("browser.headless") is not None
        assert config.get("nonexistent.key", "fallback") == "fallback"
