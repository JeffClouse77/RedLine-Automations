"""Unit tests for individual skills."""

import tempfile
from pathlib import Path

import pytest

from assistant_bot.core.policy import Capability, RiskLevel
from assistant_bot.skills.file_skill import FileSkill
from assistant_bot.skills.shell_skill import ShellSkill
from assistant_bot.skills.search_skill import SearchSkill
from assistant_bot.skills.workflow_skill import WorkflowSkill
from assistant_bot.core.planner import make_action


class TestFileSkill:
    def test_matches_file_keywords(self):
        skill = FileSkill()
        assert skill.matches("list files in /tmp")
        assert skill.matches("organize my Downloads by type")
        assert skill.matches("create folder /tmp/test")
        assert not skill.matches("run git status")

    def test_plan_list(self):
        skill = FileSkill()
        actions = skill.plan("list files in /tmp")
        assert len(actions) >= 1
        assert actions[0].skill == "file"

    def test_execute_list(self, tmp_path):
        skill = FileSkill()
        # Create test files
        (tmp_path / "a.txt").write_text("hello")
        (tmp_path / "b.py").write_text("world")

        action = make_action(
            skill="file", description="list",
            command_or_params={"op": "list", "path": str(tmp_path)},
            capabilities=[Capability.FILE_READ],
        )
        result = skill.execute(action)
        assert "a.txt" in result
        assert "b.py" in result

    def test_execute_read(self, tmp_path):
        skill = FileSkill()
        f = tmp_path / "test.txt"
        f.write_text("hello world")
        action = make_action(
            skill="file", description="read",
            command_or_params={"op": "read", "path": str(f)},
            capabilities=[Capability.FILE_READ],
        )
        result = skill.execute(action)
        assert "hello world" in result

    def test_execute_mkdir(self, tmp_path):
        skill = FileSkill()
        new_dir = tmp_path / "new_folder"
        action = make_action(
            skill="file", description="mkdir",
            command_or_params={"op": "mkdir", "path": str(new_dir)},
            capabilities=[Capability.FILE_WRITE],
        )
        result = skill.execute(action)
        assert new_dir.exists()

    def test_execute_organize(self, tmp_path):
        skill = FileSkill()
        (tmp_path / "doc.pdf").write_text("")
        (tmp_path / "photo.jpg").write_text("")
        (tmp_path / "code.py").write_text("")

        action = make_action(
            skill="file", description="organize",
            command_or_params={"op": "organize_by_type", "path": str(tmp_path)},
            capabilities=[Capability.FILE_READ, Capability.FILE_WRITE],
        )
        result = skill.execute(action)
        assert "3 files" in result
        assert (tmp_path / "pdf" / "doc.pdf").exists()
        assert (tmp_path / "jpg" / "photo.jpg").exists()


class TestShellSkill:
    def test_matches_shell_keywords(self):
        skill = ShellSkill()
        assert skill.matches("run git status")
        assert skill.matches("execute python script")

    def test_execute_simple_command(self):
        skill = ShellSkill(allowed_commands=["echo"])
        action = make_action(
            skill="shell", description="echo",
            command_or_params={"cmd": "echo hello"},
            capabilities=[Capability.SHELL_RUN],
        )
        result = skill.execute(action)
        assert "hello" in result


class TestSearchSkill:
    def test_matches_search_keywords(self):
        skill = SearchSkill()
        assert skill.matches("search for TODO")
        assert skill.matches("find all errors in src")
        assert skill.matches("grep pattern in files")

    def test_execute_fallback_search(self, tmp_path):
        skill = SearchSkill()
        (tmp_path / "test.txt").write_text("line1\nTODO: fix this\nline3")
        action = make_action(
            skill="search", description="search",
            command_or_params={"query": "TODO", "path": str(tmp_path)},
            capabilities=[Capability.FILE_READ],
        )
        result = skill.execute(action)
        assert "TODO" in result
        assert "fix this" in result


class TestWorkflowSkill:
    def test_list_empty(self, tmp_path):
        skill = WorkflowSkill(workflow_dir=tmp_path)
        action = make_action(
            skill="workflow", description="list",
            command_or_params={"op": "list"},
            capabilities=[Capability.WORKFLOW_RUN],
        )
        result = skill.execute(action)
        assert "No saved" in result

    def test_save_and_list(self, tmp_path):
        skill = WorkflowSkill(workflow_dir=tmp_path)
        actions = [
            make_action("shell", "step1", {"cmd": "echo 1"}, [Capability.SHELL_RUN]),
            make_action("shell", "step2", {"cmd": "echo 2"}, [Capability.SHELL_RUN]),
        ]
        result = skill.save_plan_as_workflow("test_wf", actions)
        assert "saved" in result.lower()
        assert (tmp_path / "test_wf.yaml").exists()

        # List should show it
        list_action = make_action(
            skill="workflow", description="list",
            command_or_params={"op": "list"},
            capabilities=[Capability.WORKFLOW_RUN],
        )
        result = skill.execute(list_action)
        assert "test_wf" in result
