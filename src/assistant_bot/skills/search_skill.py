"""SearchSkill - fast local file content search using ripgrep or fallback."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from assistant_bot.core.planner import make_action
from assistant_bot.core.policy import Action, Capability, RiskLevel
from assistant_bot.skills.base import BaseSkill

_KEYWORDS = ["search", "find", "grep", "todo", "fixme", "look for", "locate"]


class SearchSkill(BaseSkill):
    name = "search"
    description = "Search file contents using ripgrep (rg) or built-in fallback"
    required_capabilities = [Capability.FILE_READ]

    def matches(self, user_input: str) -> bool:
        lower = user_input.lower()
        return any(kw in lower for kw in _KEYWORDS)

    def plan(self, user_input: str) -> list[Action]:
        query, path = self._parse(user_input)
        if not query:
            return []
        return [make_action(
            skill=self.name,
            description=f"Search for '{query}' in {path}",
            command_or_params={"query": query, "path": path},
            capabilities=[Capability.FILE_READ],
            risk=RiskLevel.LOW,
        )]

    def execute(self, action: Action) -> str:
        params = action.command_or_params
        if not isinstance(params, dict):
            return "Invalid search params"
        query = params.get("query", "")
        path = params.get("path", ".")

        if shutil.which("rg"):
            return self._search_rg(query, path)
        return self._search_fallback(query, path)

    def _search_rg(self, query: str, path: str) -> str:
        try:
            result = subprocess.run(
                ["rg", "--color=never", "-n", "--max-count=100", query, path],
                capture_output=True, text=True, timeout=30,
            )
            if result.stdout.strip():
                lines = result.stdout.strip().split("\n")
                output = f"Found {len(lines)} match(es):\n"
                for line in lines[:100]:
                    output += f"  {line}\n"
                if len(lines) > 100:
                    output += f"  ... and {len(lines) - 100} more\n"
                return output
            return f"No matches found for '{query}' in {path}"
        except subprocess.TimeoutExpired:
            return "Search timed out"
        except Exception as e:
            return f"Search error: {e}"

    def _search_fallback(self, query: str, path: str) -> str:
        """Pure Python fallback search."""
        results = []
        p = Path(path).expanduser().resolve()
        if not p.exists():
            return f"Path does not exist: {p}"

        files = p.rglob("*") if p.is_dir() else [p]
        for f in files:
            if not f.is_file():
                continue
            if f.stat().st_size > 1_000_000:
                continue
            try:
                text = f.read_text(errors="replace")
                for i, line in enumerate(text.split("\n"), 1):
                    if query.lower() in line.lower():
                        results.append(f"{f}:{i}: {line.strip()}")
                        if len(results) >= 100:
                            break
            except Exception:
                continue
            if len(results) >= 100:
                break

        if results:
            return f"Found {len(results)} match(es):\n" + "\n".join(f"  {r}" for r in results)
        return f"No matches found for '{query}' in {path}"

    def _parse(self, user_input: str) -> tuple[str, str]:
        """Extract search query and path from user input."""
        import re
        lower = user_input.lower()

        # "find all TODOs in <path>"
        m = re.search(r'(?:search|find|grep|look for|locate)\s+(?:all\s+)?["\']?(\S+)["\']?\s+in\s+(\S+)', lower)
        if m:
            return m.group(1), m.group(2)

        # "search for <query>"
        m = re.search(r'(?:search|find|grep|look for|locate)\s+(?:for\s+)?["\']?(.+?)["\']?(?:\s+in\s+(\S+))?$', lower)
        if m:
            return m.group(1).strip(), m.group(2) or "."

        # fallback: just use input as query
        return user_input.strip(), "."
