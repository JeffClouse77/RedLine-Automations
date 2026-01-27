"""Conversation memory - tracks context across messages."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class Turn:
    """A single conversation turn."""

    role: str  # "user" or "assistant"
    text: str
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    intent_skill: str | None = None
    intent_action: str | None = None
    path_context: str | None = None


class ConversationMemory:
    """Tracks conversation history and extracts context for follow-up handling."""

    def __init__(self, max_turns: int = 50):
        self._turns: deque[Turn] = deque(maxlen=max_turns)

    def add_user(self, text: str, skill: str | None = None, action: str | None = None,
                 path: str | None = None) -> None:
        self._turns.append(Turn(
            role="user", text=text,
            intent_skill=skill, intent_action=action,
            path_context=path,
        ))

    def add_assistant(self, text: str) -> None:
        self._turns.append(Turn(role="assistant", text=text))

    @property
    def last_user_turn(self) -> Turn | None:
        for t in reversed(self._turns):
            if t.role == "user":
                return t
        return None

    @property
    def last_path(self) -> str | None:
        """Get the most recent path mentioned in conversation."""
        for t in reversed(self._turns):
            if t.path_context:
                return t.path_context
        return None

    @property
    def last_skill(self) -> str | None:
        """Get the most recent skill used."""
        for t in reversed(self._turns):
            if t.intent_skill and not t.intent_skill.startswith("__"):
                return t.intent_skill
        return None

    @property
    def turns(self) -> list[Turn]:
        return list(self._turns)

    def is_follow_up(self, text: str) -> bool:
        """Detect if the input is a follow-up to the previous turn."""
        lower = text.lower().strip()
        follow_up_starters = [
            "now", "then", "also", "and", "next", "after that",
            "do the same", "same thing", "again", "one more",
            "what about", "how about", "can you also",
            "that one", "this one", "those", "them",
            "it", "there", "here", "that folder", "that file",
            "yes", "yeah", "yep", "sure", "ok", "okay", "go ahead",
            "do it", "proceed", "continue",
        ]
        return any(lower.startswith(s) or lower == s for s in follow_up_starters)

    def resolve_follow_up(self, text: str) -> str:
        """Enrich a follow-up message with context from previous turns."""
        lower = text.lower().strip()

        # Affirmative responses - repeat last action
        affirmatives = ["yes", "yeah", "yep", "sure", "ok", "okay", "go ahead", "do it", "proceed"]
        if lower in affirmatives:
            last = self.last_user_turn
            if last:
                return last.text
            return text

        # "same thing in/for <path>" - reuse last skill with new target
        if "same" in lower or "again" in lower:
            last = self.last_user_turn
            if last:
                return last.text

        # "now <action>" or "also <action>" - inherit path context
        last_path = self.last_path
        if last_path and not _has_path(text):
            # Inject the last path context if the new request doesn't have one
            return f"{text} in {last_path}"

        return text

    def clear(self) -> None:
        self._turns.clear()


def _has_path(text: str) -> bool:
    """Quick check if text already contains a path-like string."""
    import re
    return bool(re.search(r'[/\\~.][\w/\\.-]+', text))
