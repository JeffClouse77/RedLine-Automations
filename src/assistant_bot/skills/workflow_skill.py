"""WorkflowSkill - save and replay multi-step action sequences."""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

from assistant_bot.core.planner import make_action
from assistant_bot.core.policy import Action, Capability, RiskLevel
from assistant_bot.skills.base import BaseSkill

_KEYWORDS = ["workflow", "macro", "save workflow", "run workflow", "list workflow", "replay"]


class WorkflowSkill(BaseSkill):
    name = "workflow"
    description = "Save and replay multi-step action sequences"
    required_capabilities = [Capability.WORKFLOW_RUN]

    def __init__(self, workflow_dir: Path | None = None):
        self._dir = workflow_dir or Path.home() / ".assistant_bot" / "workflows"
        self._dir.mkdir(parents=True, exist_ok=True)

    def matches(self, user_input: str) -> bool:
        lower = user_input.lower()
        return any(kw in lower for kw in _KEYWORDS)

    def plan(self, user_input: str) -> list[Action]:
        lower = user_input.lower()

        if "list" in lower and "workflow" in lower:
            return [make_action(
                skill=self.name,
                description="List saved workflows",
                command_or_params={"op": "list"},
                capabilities=[Capability.WORKFLOW_RUN],
                risk=RiskLevel.LOW,
            )]

        if "save" in lower or "create" in lower:
            name = self._extract_name(user_input) or "unnamed"
            return [make_action(
                skill=self.name,
                description=f"Save current plan as workflow '{name}'",
                command_or_params={"op": "save", "name": name},
                capabilities=[Capability.WORKFLOW_RUN],
                risk=RiskLevel.LOW,
            )]

        if "run" in lower or "replay" in lower or "execute" in lower:
            name = self._extract_name(user_input) or ""
            return [make_action(
                skill=self.name,
                description=f"Run workflow '{name}'",
                command_or_params={"op": "run", "name": name},
                capabilities=[Capability.WORKFLOW_RUN],
                risk=RiskLevel.MED,
            )]

        return []

    def execute(self, action: Action) -> str:
        params = action.command_or_params
        if not isinstance(params, dict):
            return "Invalid params"

        op = params.get("op", "")

        if op == "list":
            return self._list_workflows()
        elif op == "save":
            return self._save_workflow(params.get("name", "unnamed"), params.get("actions", []))
        elif op == "run":
            return self._describe_workflow(params.get("name", ""))
        return f"Unknown workflow op: {op}"

    def _list_workflows(self) -> str:
        files = sorted(self._dir.glob("*.yaml")) + sorted(self._dir.glob("*.json"))
        if not files:
            return "No saved workflows found."
        lines = ["Saved workflows:"]
        for f in files:
            lines.append(f"  - {f.stem}")
        return "\n".join(lines)

    def save_plan_as_workflow(self, name: str, actions: list[Action]) -> str:
        """Save a list of actions as a named workflow."""
        workflow_data = {
            "name": name,
            "steps": [
                {
                    "skill": a.skill,
                    "description": a.description,
                    "command_or_params": a.command_or_params,
                    "capabilities": [c.value for c in a.required_capabilities],
                    "risk_level": a.risk_level.value,
                }
                for a in actions
            ],
        }
        path = self._dir / f"{name}.yaml"
        with open(path, "w") as f:
            yaml.dump(workflow_data, f, default_flow_style=False)
        return f"Workflow '{name}' saved to {path}"

    def _save_workflow(self, name: str, actions: list) -> str:
        if not actions:
            return (
                "No actions to save. Run a plan first, then use "
                "'save workflow <name>' to save the last plan."
            )
        return self.save_plan_as_workflow(name, actions)

    def _describe_workflow(self, name: str) -> str:
        path = self._dir / f"{name}.yaml"
        if not path.exists():
            path = self._dir / f"{name}.json"
        if not path.exists():
            return f"Workflow '{name}' not found."

        with open(path) as f:
            if path.suffix == ".json":
                data = json.load(f)
            else:
                data = yaml.safe_load(f)

        steps = data.get("steps", [])
        lines = [f"Workflow: {data.get('name', name)} ({len(steps)} steps)"]
        for i, s in enumerate(steps, 1):
            lines.append(f"  {i}. [{s.get('risk_level', '?')}] {s.get('description', '?')}")
        return "\n".join(lines)

    def load_workflow(self, name: str) -> list[dict] | None:
        """Load workflow steps as dicts."""
        path = self._dir / f"{name}.yaml"
        if not path.exists():
            path = self._dir / f"{name}.json"
        if not path.exists():
            return None
        with open(path) as f:
            if path.suffix == ".json":
                data = json.load(f)
            else:
                data = yaml.safe_load(f)
        return data.get("steps", [])

    def _extract_name(self, text: str) -> str | None:
        m = re.search(r"(?:workflow|macro)\s+['\"]?(\S+)['\"]?", text, re.IGNORECASE)
        if m:
            name = m.group(1).strip("'\"")
            # Filter out command words
            if name.lower() not in ("save", "run", "list", "create", "replay", "called", "named"):
                return name
        # Try "called X" or "named X"
        m = re.search(r"(?:called|named)\s+['\"]?(\S+)['\"]?", text, re.IGNORECASE)
        if m:
            return m.group(1).strip("'\"")
        return None
