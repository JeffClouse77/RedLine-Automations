"""Tests for the NLP intent parser."""

import pytest

from assistant_bot.core.nlp import parse_intent, rewrite_for_planner


class TestGreetings:
    def test_hello(self):
        intent = parse_intent("hello")
        assert intent.is_greeting
        assert intent.confidence == 1.0
        assert "assistant" in intent.conversational_response.lower()

    def test_hey_there(self):
        intent = parse_intent("hey there")
        assert intent.is_greeting

    def test_good_morning(self):
        intent = parse_intent("good morning")
        assert intent.is_greeting


class TestGratitude:
    def test_thanks(self):
        intent = parse_intent("thanks!")
        assert intent.is_gratitude

    def test_thank_you(self):
        intent = parse_intent("thank you so much")
        assert intent.is_gratitude


class TestQuestions:
    def test_what_can_you_do(self):
        intent = parse_intent("what can you do?")
        assert intent.is_question
        assert "FILE" in intent.conversational_response

    def test_help_me(self):
        intent = parse_intent("help me")
        assert intent.is_question


class TestFileIntent:
    def test_show_downloads(self):
        intent = parse_intent("Show me what's in my Downloads folder")
        assert intent.skill == "file"
        assert intent.path is not None
        assert "download" in intent.path.lower()

    def test_organize_by_type(self):
        intent = parse_intent("Organize my files by type")
        assert intent.skill == "file"
        assert intent.action == "organize_by_type"

    def test_read_file(self):
        intent = parse_intent("Read the file at /home/user/notes.txt")
        assert intent.skill == "file"
        assert intent.path is not None

    def test_delete_files(self):
        intent = parse_intent("Delete the old logs in /tmp/logs")
        assert intent.skill == "file"
        assert intent.action == "delete"


class TestSearchIntent:
    def test_find_todos(self):
        intent = parse_intent("Find all TODO comments in this project")
        assert intent.skill == "search"
        assert intent.query is not None
        assert "todo" in intent.query.lower()

    def test_search_for_errors(self):
        intent = parse_intent('Search for "error" in ./src')
        assert intent.skill == "search"

    def test_grep(self):
        intent = parse_intent("grep for password in config files")
        assert intent.skill == "search"


class TestShellIntent:
    def test_run_git_status(self):
        intent = parse_intent("Run git status")
        assert intent.skill == "shell"
        assert "git status" in intent.command

    def test_execute_pytest(self):
        intent = parse_intent("Execute python -m pytest")
        assert intent.skill == "shell"

    def test_bare_command(self):
        intent = parse_intent("git log --oneline -5")
        assert intent.skill == "shell"
        assert intent.command is not None


class TestBrowserIntent:
    def test_open_url(self):
        intent = parse_intent("Open https://example.com and extract headings")
        assert intent.skill == "browser"
        assert intent.url == "https://example.com"

    def test_visit_website(self):
        intent = parse_intent("Visit https://news.ycombinator.com")
        assert intent.skill == "browser"


class TestRewrite:
    def test_greeting_returns_empty(self):
        intent = parse_intent("hello")
        assert rewrite_for_planner(intent) == ""

    def test_file_rewrite(self):
        intent = parse_intent("Show me my Downloads folder")
        rewritten = rewrite_for_planner(intent)
        assert "files" in rewritten.lower() or "list" in rewritten.lower()

    def test_search_rewrite(self):
        intent = parse_intent("Find all TODOs in this project")
        rewritten = rewrite_for_planner(intent)
        assert "search" in rewritten.lower() or "find" in rewritten.lower()

    def test_shell_rewrite(self):
        intent = parse_intent("Run git status")
        rewritten = rewrite_for_planner(intent)
        assert "git status" in rewritten

    def test_browser_rewrite(self):
        intent = parse_intent("Open https://example.com")
        rewritten = rewrite_for_planner(intent)
        assert "https://example.com" in rewritten
