"""Plan generation - converts user requests into structured action plans."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from assistant_bot.core.policy import Action, Capability, RiskLevel

if TYPE_CHECKING:
    from assistant_bot.skills.base import BaseSkill


@dataclass
class Plan:
    """A plan is an ordered list of actions to fulfil a user request."""

    intent: str
    actions: list[Action] = field(default_factory=list)
    dry_run: bool = False

    def summary(self) -> str:
        lines = [f"Intent: {self.intent}", f"Steps ({len(self.actions)}):"]
        for i, a in enumerate(self.actions, 1):
            risk_tag = f"[{a.risk_level.value}]"
            caps = ", ".join(c.value for c in a.required_capabilities)
            lines.append(f"  {i}. {risk_tag} {a.description}")
            lines.append(f"     Capabilities: {caps}")
            if a.undo_hint:
                lines.append(f"     Undo: {a.undo_hint}")
        return "\n".join(lines)


def make_action(
    skill: str,
    description: str,
    command_or_params: dict | str,
    capabilities: list[Capability],
    risk: RiskLevel = RiskLevel.MED,
    undo_hint: str | None = None,
) -> Action:
    """Helper to create an Action with a unique id."""
    return Action(
        id=uuid.uuid4().hex[:12],
        skill=skill,
        description=description,
        command_or_params=command_or_params,
        required_capabilities=capabilities,
        risk_level=risk,
        undo_hint=undo_hint,
    )


class Planner:
    """Simple keyword-based planner that delegates to registered skills."""

    def __init__(self, skills: dict[str, BaseSkill] | None = None):
        self.skills: dict[str, BaseSkill] = skills or {}

    def register_skill(self, skill: BaseSkill) -> None:
        self.skills[skill.name] = skill

    def create_plan(self, user_input: str, dry_run: bool = False) -> Plan:
        """Parse user input and ask matching skills to produce actions."""
        tokens = user_input.lower().split()
        plan = Plan(intent=user_input, dry_run=dry_run)

        matched = False
        for skill in self.skills.values():
            if skill.matches(user_input):
                actions = skill.plan(user_input)
                plan.actions.extend(actions)
                matched = True

        if not matched:
            # Fallback: try shell skill if present
            if "shell" in self.skills:
                actions = self.skills["shell"].plan(user_input)
                plan.actions.extend(actions)

        return plan
