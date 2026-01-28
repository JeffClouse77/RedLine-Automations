"""Tests for conversation memory."""

from assistant_bot.core.memory import ConversationMemory


class TestConversationMemory:
    def test_empty_memory(self):
        mem = ConversationMemory()
        assert mem.last_user_turn is None
        assert mem.last_path is None
        assert mem.last_skill is None

    def test_add_user_turn(self):
        mem = ConversationMemory()
        mem.add_user("list files in ~/Downloads", skill="file", path="~/Downloads")
        assert mem.last_user_turn is not None
        assert mem.last_user_turn.text == "list files in ~/Downloads"
        assert mem.last_path == "~/Downloads"
        assert mem.last_skill == "file"

    def test_last_path_persists(self):
        mem = ConversationMemory()
        mem.add_user("list files in ~/Downloads", path="~/Downloads")
        mem.add_assistant("Found 5 files")
        mem.add_user("now organize them", skill="file")
        assert mem.last_path == "~/Downloads"

    def test_follow_up_detection(self):
        mem = ConversationMemory()
        assert mem.is_follow_up("yes")
        assert mem.is_follow_up("ok")
        assert mem.is_follow_up("do it")
        assert mem.is_follow_up("now search for errors")
        assert mem.is_follow_up("also check for warnings")
        assert not mem.is_follow_up("list files in ~/Downloads")
        assert not mem.is_follow_up("run git status")

    def test_resolve_affirmative(self):
        mem = ConversationMemory()
        mem.add_user("list files in ~/Downloads", skill="file", path="~/Downloads")
        resolved = mem.resolve_follow_up("yes")
        assert resolved == "list files in ~/Downloads"

    def test_resolve_adds_path_context(self):
        mem = ConversationMemory()
        mem.add_user("list files in ~/Downloads", skill="file", path="~/Downloads")
        mem.add_assistant("Found files")
        resolved = mem.resolve_follow_up("now organize them")
        assert "~/Downloads" in resolved

    def test_clear(self):
        mem = ConversationMemory()
        mem.add_user("test", skill="file")
        mem.clear()
        assert mem.last_user_turn is None

    def test_max_turns(self):
        mem = ConversationMemory(max_turns=5)
        for i in range(10):
            mem.add_user(f"message {i}")
        assert len(mem.turns) == 5

    def test_meta_skill_skipped_for_last_skill(self):
        mem = ConversationMemory()
        mem.add_user("hello", skill="__greeting__")
        assert mem.last_skill is None
        mem.add_user("list files", skill="file")
        assert mem.last_skill == "file"
