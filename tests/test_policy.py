"""Unit tests for the policy engine."""

import pytest

from assistant_bot.core.config import load_config
from assistant_bot.core.policy import (
    Action,
    Capability,
    PolicyEngine,
    RiskLevel,
)
from assistant_bot.core.planner import make_action


@pytest.fixture
def policy():
    config = load_config()
    return PolicyEngine(config=config)


class TestRiskScoring:
    def test_file_read_is_low(self, policy):
        action = make_action(
            skill="file", description="read a file",
            command_or_params={"path": "/tmp/test.txt"},
            capabilities=[Capability.FILE_READ],
        )
        assert policy.score_risk(action) == RiskLevel.LOW

    def test_file_delete_is_high(self, policy):
        action = make_action(
            skill="file", description="delete file",
            command_or_params={"path": "/tmp/test.txt"},
            capabilities=[Capability.FILE_DELETE],
        )
        assert policy.score_risk(action) == RiskLevel.HIGH

    def test_file_write_is_med(self, policy):
        action = make_action(
            skill="file", description="write file",
            command_or_params={"path": "/tmp/test.txt"},
            capabilities=[Capability.FILE_WRITE],
        )
        assert policy.score_risk(action) == RiskLevel.MED

    def test_shell_allowed_command_is_med(self, policy):
        action = make_action(
            skill="shell", description="run ls",
            command_or_params="ls -la",
            capabilities=[Capability.SHELL_RUN],
        )
        assert policy.score_risk(action) == RiskLevel.MED

    def test_shell_denied_pattern_is_high(self, policy):
        action = make_action(
            skill="shell", description="dangerous",
            command_or_params="rm -rf /",
            capabilities=[Capability.SHELL_RUN],
        )
        assert policy.score_risk(action) == RiskLevel.HIGH

    def test_scheduler_is_high(self, policy):
        action = make_action(
            skill="scheduler", description="schedule task",
            command_or_params={"op": "schedule"},
            capabilities=[Capability.SCHEDULER_RUN],
        )
        assert policy.score_risk(action) == RiskLevel.HIGH


class TestPolicyCheck:
    def test_denied_shell_pattern_blocked(self, policy):
        action = make_action(
            skill="shell", description="rm -rf /",
            command_or_params="rm -rf /",
            capabilities=[Capability.SHELL_RUN],
        )
        verdict = policy.check(action)
        assert not verdict.allowed
        assert "denied pattern" in verdict.reason.lower()

    def test_denied_directory_blocked(self, policy):
        action = make_action(
            skill="file", description="write to /etc",
            command_or_params={"path": "/etc/passwd"},
            capabilities=[Capability.FILE_WRITE],
        )
        verdict = policy.check(action)
        assert not verdict.allowed

    def test_safe_read_allowed(self, policy):
        action = make_action(
            skill="file", description="read home",
            command_or_params={"path": "~/test.txt"},
            capabilities=[Capability.FILE_READ],
        )
        verdict = policy.check(action)
        assert verdict.allowed

    def test_mkfs_blocked(self, policy):
        action = make_action(
            skill="shell", description="format disk",
            command_or_params="mkfs.ext4 /dev/sda1",
            capabilities=[Capability.SHELL_RUN],
        )
        verdict = policy.check(action)
        assert not verdict.allowed


class TestSessionGrants:
    def test_no_grant_by_default(self, policy):
        assert not policy.has_session_grant(Capability.FILE_WRITE)

    def test_grant_persists(self, policy):
        policy.grant_session(Capability.FILE_WRITE)
        assert policy.has_session_grant(Capability.FILE_WRITE)

    def test_grant_does_not_affect_others(self, policy):
        policy.grant_session(Capability.FILE_READ)
        assert not policy.has_session_grant(Capability.SHELL_RUN)


class TestCapabilityRegistry:
    def test_lists_all_capabilities(self):
        caps = PolicyEngine.list_capabilities()
        names = {c["name"] for c in caps}
        assert "FILE_READ" in names
        assert "SHELL_RUN" in names
        assert "BROWSER_AUTOMATE" in names
        assert len(caps) == len(Capability)
