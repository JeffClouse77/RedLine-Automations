"""FileSkill - list, search, read, write, create, rename, move, and delete files."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

from assistant_bot.core.planner import make_action
from assistant_bot.core.policy import Action, Capability, RiskLevel
from assistant_bot.core.os_adapters.adapter import get_adapter
from assistant_bot.skills.base import BaseSkill

_KEYWORDS = [
    "file", "folder", "directory", "organize", "create", "mkdir",
    "rename", "move", "copy", "delete", "remove", "trash",
    "read", "write", "save", "list", "ls", "find",
]


class FileSkill(BaseSkill):
    name = "file"
    description = "File operations: list, read, write, create, rename, move, delete"
    required_capabilities = [Capability.FILE_READ, Capability.FILE_WRITE, Capability.FILE_DELETE]

    def matches(self, user_input: str) -> bool:
        lower = user_input.lower()
        return any(kw in lower for kw in _KEYWORDS)

    def plan(self, user_input: str) -> list[Action]:
        lower = user_input.lower()
        actions: list[Action] = []

        # --- Organize by file type ---
        if "organize" in lower and ("type" in lower or "extension" in lower or "folder" in lower):
            # Extract directory from input
            path = _extract_path(user_input) or "."
            actions.append(make_action(
                skill=self.name,
                description=f"List files in {path}",
                command_or_params={"op": "list", "path": path},
                capabilities=[Capability.FILE_READ],
                risk=RiskLevel.LOW,
            ))
            actions.append(make_action(
                skill=self.name,
                description=f"Organize files in {path} by extension into sub-folders",
                command_or_params={"op": "organize_by_type", "path": path},
                capabilities=[Capability.FILE_READ, Capability.FILE_WRITE],
                risk=RiskLevel.MED,
                undo_hint="Manually move files back to original location",
            ))
            return actions

        # --- List ---
        if any(kw in lower for kw in ["list", "ls", "show files"]):
            path = _extract_path(user_input) or "."
            actions.append(make_action(
                skill=self.name,
                description=f"List files in {path}",
                command_or_params={"op": "list", "path": path},
                capabilities=[Capability.FILE_READ],
                risk=RiskLevel.LOW,
            ))

        # --- Read ---
        if "read" in lower or "cat" in lower or "show content" in lower:
            path = _extract_path(user_input) or ""
            if path:
                actions.append(make_action(
                    skill=self.name,
                    description=f"Read file {path}",
                    command_or_params={"op": "read", "path": path},
                    capabilities=[Capability.FILE_READ],
                    risk=RiskLevel.LOW,
                ))

        # --- Create folder ---
        if "mkdir" in lower or "create folder" in lower or "create directory" in lower:
            path = _extract_path(user_input) or ""
            if path:
                actions.append(make_action(
                    skill=self.name,
                    description=f"Create directory {path}",
                    command_or_params={"op": "mkdir", "path": path},
                    capabilities=[Capability.FILE_WRITE],
                    risk=RiskLevel.LOW,
                    undo_hint=f"Remove directory {path}",
                ))

        # --- Write ---
        if "write" in lower or "save" in lower or "create file" in lower:
            path = _extract_path(user_input) or ""
            if path:
                actions.append(make_action(
                    skill=self.name,
                    description=f"Write to file {path}",
                    command_or_params={"op": "write", "path": path, "content": ""},
                    capabilities=[Capability.FILE_WRITE],
                    risk=RiskLevel.MED,
                    undo_hint=f"Delete file {path}",
                ))

        # --- Delete ---
        if any(kw in lower for kw in ["delete", "remove", "trash"]):
            path = _extract_path(user_input) or ""
            if path:
                actions.append(make_action(
                    skill=self.name,
                    description=f"Move {path} to trash",
                    command_or_params={"op": "trash", "path": path},
                    capabilities=[Capability.FILE_DELETE],
                    risk=RiskLevel.HIGH,
                    undo_hint="Restore from trash",
                ))

        # --- Rename / Move ---
        if "rename" in lower or "move" in lower:
            path = _extract_path(user_input) or ""
            actions.append(make_action(
                skill=self.name,
                description=f"Rename/move {path}",
                command_or_params={"op": "move", "source": path, "target": ""},
                capabilities=[Capability.FILE_WRITE],
                risk=RiskLevel.MED,
                undo_hint="Rename back",
            ))

        return actions

    def execute(self, action: Action) -> str:
        params = action.command_or_params
        if not isinstance(params, dict):
            return f"Invalid params: {params}"

        op = params.get("op", "")
        path = params.get("path", ".")

        if op == "list":
            return self._list(path)
        elif op == "read":
            return self._read(path)
        elif op == "mkdir":
            return self._mkdir(path)
        elif op == "write":
            return self._write(path, params.get("content", ""))
        elif op == "trash":
            return self._trash(path)
        elif op == "move":
            return self._move(params.get("source", ""), params.get("target", ""))
        elif op == "organize_by_type":
            return self._organize_by_type(path)
        else:
            return f"Unknown file operation: {op}"

    # --- implementations ---

    def _list(self, path: str) -> str:
        p = Path(path).expanduser().resolve()
        if not p.exists():
            return f"Path does not exist: {p}"
        if p.is_file():
            return f"{p} (file, {p.stat().st_size} bytes)"
        entries = sorted(p.iterdir(), key=lambda x: (x.is_file(), x.name.lower()))
        lines = []
        for e in entries[:200]:  # cap output
            kind = "DIR " if e.is_dir() else "FILE"
            size = e.stat().st_size if e.is_file() else 0
            lines.append(f"  {kind}  {e.name:40s}  {size:>10,} bytes")
        return f"Contents of {p} ({len(entries)} items):\n" + "\n".join(lines)

    def _read(self, path: str) -> str:
        p = Path(path).expanduser().resolve()
        if not p.is_file():
            return f"Not a file: {p}"
        try:
            text = p.read_text(errors="replace")
            if len(text) > 50_000:
                text = text[:50_000] + "\n... [truncated]"
            return text
        except Exception as e:
            return f"Error reading {p}: {e}"

    def _mkdir(self, path: str) -> str:
        p = Path(path).expanduser().resolve()
        p.mkdir(parents=True, exist_ok=True)
        return f"Created directory: {p}"

    def _write(self, path: str, content: str) -> str:
        p = Path(path).expanduser().resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        return f"Wrote {len(content)} bytes to {p}"

    def _trash(self, path: str) -> str:
        p = Path(path).expanduser().resolve()
        if not p.exists():
            return f"Path does not exist: {p}"
        adapter = get_adapter()
        if adapter.move_to_trash(str(p)):
            return f"Moved to trash: {p}"
        return f"Trash not available, NOT deleting {p}. Use permanent delete with caution."

    def _move(self, source: str, target: str) -> str:
        src = Path(source).expanduser().resolve()
        tgt = Path(target).expanduser().resolve()
        if not src.exists():
            return f"Source does not exist: {src}"
        shutil.move(str(src), str(tgt))
        return f"Moved {src} -> {tgt}"

    def _organize_by_type(self, path: str) -> str:
        p = Path(path).expanduser().resolve()
        if not p.is_dir():
            return f"Not a directory: {p}"
        moved = 0
        for f in p.iterdir():
            if f.is_file() and not f.name.startswith("."):
                ext = f.suffix.lstrip(".").lower() or "no_extension"
                dest = p / ext
                dest.mkdir(exist_ok=True)
                shutil.move(str(f), str(dest / f.name))
                moved += 1
        return f"Organized {moved} files into sub-folders by extension in {p}"


def _extract_path(text: str) -> str | None:
    """Best-effort path extraction from user input."""
    # Look for quoted paths
    m = re.search(r'["\']([^"\']+)["\']', text)
    if m:
        return m.group(1)
    # Look for path-like tokens
    for token in text.split():
        if "/" in token or "\\" in token or token.startswith("~"):
            return token
    # Common folder names
    lower = text.lower()
    for folder in ["downloads", "desktop", "documents", "pictures", "music", "videos"]:
        if folder in lower:
            return str(Path.home() / folder.capitalize())
    return None
