"""Unit tests for the action ledger."""

import tempfile
from pathlib import Path

import pytest

from assistant_bot.core.ledger import Ledger
from assistant_bot.core.planner import make_action
from assistant_bot.core.policy import Capability, RiskLevel


@pytest.fixture
def ledger(tmp_path):
    return Ledger(tmp_path / "test_ledger.jsonl")


class TestLedger:
    def test_log_creates_file(self, ledger):
        action = make_action("test", "test action", "cmd", [Capability.SHELL_RUN])
        ledger.log(action, "SUCCESS", "done")
        assert ledger.path.exists()

    def test_log_appends(self, ledger):
        a1 = make_action("test", "action1", "cmd1", [Capability.SHELL_RUN])
        a2 = make_action("test", "action2", "cmd2", [Capability.SHELL_RUN])
        ledger.log(a1, "SUCCESS")
        ledger.log(a2, "ERROR", "failed")
        entries = ledger.read_all()
        assert len(entries) == 2

    def test_tail(self, ledger):
        for i in range(30):
            a = make_action("test", f"action{i}", f"cmd{i}", [Capability.SHELL_RUN])
            ledger.log(a, "SUCCESS")
        assert len(ledger.tail(10)) == 10
        assert len(ledger.tail(50)) == 30

    def test_entry_has_timestamp(self, ledger):
        action = make_action("test", "test", "cmd", [Capability.SHELL_RUN])
        ledger.log(action, "SUCCESS")
        entries = ledger.read_all()
        assert "timestamp" in entries[0]
        assert "action_id" in entries[0]

    def test_empty_ledger(self, ledger):
        assert ledger.read_all() == []
        assert ledger.tail() == []
