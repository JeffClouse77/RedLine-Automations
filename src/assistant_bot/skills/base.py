"""Base interface for all skills."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from assistant_bot.core.policy import Action, Capability


class BaseSkill(ABC):
    """Every skill must implement this interface."""

    @property
    @abstractmethod
    def name(self) -> str:
        ...

    @property
    @abstractmethod
    def description(self) -> str:
        ...

    @property
    @abstractmethod
    def required_capabilities(self) -> list[Capability]:
        ...

    @abstractmethod
    def matches(self, user_input: str) -> bool:
        """Return True if this skill can handle the user request."""
        ...

    @abstractmethod
    def plan(self, user_input: str) -> list[Action]:
        """Generate a list of planned actions for the request."""
        ...

    @abstractmethod
    def execute(self, action: Action) -> str:
        """Execute a single action and return a result string."""
        ...
