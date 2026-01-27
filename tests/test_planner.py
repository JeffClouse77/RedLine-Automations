"""Unit tests for the planner."""

import pytest

from assistant_bot.core.planner import Planner, Plan, make_action
from assistant_bot.core.policy import Capability, RiskLevel
from assistant_bot.skills.file_skill import FileSkill
from assistant_bot.skills.shell_skill import ShellSkill
from assistant_bot.skills.search_skill import SearchSkill


@pytest.fixture
def planner():
    p = Planner()
    p.register_skill(FileSkill())
    p.register_skill(ShellSkill(
        allowed_commands=["ls", "git", "python", "grep"],
        denied_patterns=["rm -rf /"],
    ))
    p.register_skill(SearchSkill())
    return p


class TestPlanGeneration:
    def test_file_list_generates_plan(self, planner):
        plan = planner.create_plan("list files in /tmp")
        assert len(plan.actions) >= 1
        assert plan.actions[0].skill == "file"

    def test_organize_generates_multi_step(self, planner):
        plan = planner.create_plan("organize my Downloads folder by file type")
        assert len(plan.actions) >= 2

    def test_search_generates_plan(self, planner):
        plan = planner.create_plan("find all TODOs in .")
        assert len(plan.actions) >= 1
        assert any(a.skill == "search" for a in plan.actions)

    def test_shell_generates_plan(self, planner):
        plan = planner.create_plan("run git status")
        assert len(plan.actions) >= 1
        assert any(a.skill == "shell" for a in plan.actions)

    def test_dry_run_flag(self, planner):
        plan = planner.create_plan("list files in /tmp", dry_run=True)
        assert plan.dry_run is True

    def test_plan_summary_format(self, planner):
        plan = planner.create_plan("list files in /tmp")
        summary = plan.summary()
        assert "Intent:" in summary
        assert "Steps" in summary


class TestMakeAction:
    def test_creates_unique_ids(self):
        a1 = make_action("test", "test1", "cmd1", [Capability.SHELL_RUN])
        a2 = make_action("test", "test2", "cmd2", [Capability.SHELL_RUN])
        assert a1.id != a2.id

    def test_default_risk_is_med(self):
        a = make_action("test", "test", "cmd", [Capability.SHELL_RUN])
        assert a.risk_level == RiskLevel.MED

    def test_custom_risk(self):
        a = make_action("test", "test", "cmd", [Capability.FILE_DELETE], risk=RiskLevel.HIGH)
        assert a.risk_level == RiskLevel.HIGH

    def test_undo_hint(self):
        a = make_action("test", "test", "cmd", [Capability.FILE_WRITE], undo_hint="undo it")
        assert a.undo_hint == "undo it"
