"""Natural language intent parser.

Uses fuzzy matching, synonym expansion, and pattern templates
to understand conversational requests and map them to skills.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher


@dataclass
class ParsedIntent:
    """Result of parsing a user's natural language input."""

    skill: str | None = None
    action: str | None = None
    subject: str = ""
    path: str | None = None
    query: str | None = None
    url: str | None = None
    command: str | None = None
    workflow_name: str | None = None
    confidence: float = 0.0
    original: str = ""
    conversational_response: str = ""

    @property
    def is_greeting(self) -> bool:
        return self.skill == "__greeting__"

    @property
    def is_question(self) -> bool:
        return self.skill == "__question__"

    @property
    def is_gratitude(self) -> bool:
        return self.skill == "__gratitude__"

    @property
    def is_meta(self) -> bool:
        return self.skill is not None and self.skill.startswith("__")


# --- Synonym and pattern tables ---

_GREETINGS = [
    "hello", "hi", "hey", "howdy", "good morning", "good afternoon",
    "good evening", "what's up", "whats up", "sup", "yo", "greetings",
]

_GRATITUDE = [
    "thanks", "thank you", "thx", "ty", "appreciate it", "cheers",
    "nice one", "awesome", "great job", "well done", "perfect",
]

_QUESTIONS = [
    "what can you do", "what are you", "who are you",
    "how do you work", "what skills", "what are your capabilities",
    "help me", "can you help",
]

_FILE_SYNONYMS = {
    "show": "list", "display": "list", "view": "list", "what's in": "list",
    "what is in": "list", "contents of": "list", "files in": "list",
    "see": "list", "look at": "read", "open": "read", "read": "read",
    "make": "create", "new": "create", "create": "create",
    "organize": "organize_by_type", "sort": "organize_by_type",
    "tidy": "organize_by_type", "clean up": "organize_by_type",
    "arrange": "organize_by_type", "group": "organize_by_type",
    "delete": "delete", "remove": "delete", "trash": "delete",
    "get rid of": "delete", "move": "move", "rename": "rename",
    "write": "write", "save": "write", "put": "write",
    "copy": "copy",
}

_SEARCH_SYNONYMS = [
    "find", "search", "look for", "locate", "where is",
    "grep", "scan", "check for", "any", "all",
]

_SHELL_SYNONYMS = [
    "run", "execute", "exec", "do", "launch command",
    "terminal", "command line", "cmd", "shell",
]

_BROWSER_SYNONYMS = [
    "browse", "open url", "go to", "visit", "navigate",
    "web", "website", "webpage", "scrape", "extract from",
    "headings from", "fetch page",
]

_APP_SYNONYMS = [
    "launch", "start", "open app", "focus", "switch to",
    "activate", "bring up", "window", "application",
]

_WORKFLOW_SYNONYMS = [
    "workflow", "macro", "routine", "sequence",
    "automation", "recipe", "playbook",
]

_SCHEDULE_SYNONYMS = [
    "schedule", "later", "timer", "remind", "at ",
    "in 5 minutes", "every", "recurring", "cron",
]

# Common path patterns
_PATH_PATTERN = re.compile(
    r'(?:'
    r'[A-Z]:\\[\w\\. -]+'  # Windows paths
    r'|~/[\w/. -]+'  # Unix home paths
    r'|/[\w/. -]+'  # Absolute Unix paths
    r'|\.[\w/. -]+'  # Relative paths
    r')'
)

_URL_PATTERN = re.compile(r'https?://\S+')


def _fuzzy_match(text: str, candidates: list[str], threshold: float = 0.6) -> tuple[str | None, float]:
    """Find the best fuzzy match from candidates."""
    best_match = None
    best_score = 0.0
    text_lower = text.lower()
    for candidate in candidates:
        # Exact substring match
        if candidate in text_lower:
            score = 0.95
        else:
            score = SequenceMatcher(None, text_lower, candidate).ratio()
        if score > best_score and score >= threshold:
            best_score = score
            best_match = candidate
    return best_match, best_score


def _extract_path(text: str) -> str | None:
    """Extract a file path from the text."""
    m = _PATH_PATTERN.search(text)
    if m:
        return m.group(0).strip()
    # Try common folder names
    folders = ["downloads", "documents", "desktop", "pictures", "music", "videos", "projects"]
    lower = text.lower()
    for folder in folders:
        if folder in lower:
            return f"~/{folder.title()}"
    return None


def _extract_url(text: str) -> str | None:
    m = _URL_PATTERN.search(text)
    return m.group(0) if m else None


def _extract_quoted(text: str) -> str | None:
    """Extract quoted text."""
    m = re.search(r'["\'](.+?)["\']', text)
    return m.group(1) if m else None


def parse_intent(user_input: str) -> ParsedIntent:
    """Parse natural language input into a structured intent."""
    text = user_input.strip()
    lower = text.lower()
    result = ParsedIntent(original=text)

    # --- Greetings ---
    for g in _GREETINGS:
        if lower.startswith(g) or lower == g:
            result.skill = "__greeting__"
            result.conversational_response = (
                "Hello! I'm your workstation assistant. I can help you manage files, "
                "run commands, search your codebase, automate browser tasks, and more. "
                "Just tell me what you need in plain language. For example:\n"
                "  - \"Show me what's in my Downloads folder\"\n"
                "  - \"Find all TODO comments in this project\"\n"
                "  - \"Run the tests for this repo\"\n\n"
                "What can I help you with?"
            )
            result.confidence = 1.0
            return result

    # --- Gratitude (word-boundary match to avoid false positives) ---
    for g in _GRATITUDE:
        pattern = r'(?:^|\b)' + re.escape(g) + r'(?:\b|$)'
        if re.search(pattern, lower):
            # Don't match gratitude if the input also contains action keywords
            has_action = any(kw in lower for kw in (
                "organize", "list", "find", "search", "run", "open", "create",
                "delete", "move", "read", "write", "show",
            ))
            if not has_action:
                result.skill = "__gratitude__"
                result.conversational_response = (
                    "You're welcome! Let me know if there's anything else I can help with."
                )
                result.confidence = 1.0
                return result

    # --- Meta questions ---
    for q in _QUESTIONS:
        if q in lower:
            result.skill = "__question__"
            result.conversational_response = (
                "I'm a local workstation assistant. Here's what I can do:\n\n"
                "  FILE      - List, read, write, organize, move, and delete files\n"
                "  SHELL     - Run shell commands (git, python, etc.)\n"
                "  SEARCH    - Find text patterns across your files\n"
                "  BROWSER   - Open web pages and extract content\n"
                "  APP       - Launch applications and manage windows\n"
                "  WORKFLOW  - Save and replay multi-step automations\n"
                "  SCHEDULE  - Schedule tasks for later\n\n"
                "I always show you a plan and ask for approval before doing anything. "
                "Just describe what you need!"
            )
            result.confidence = 1.0
            return result

    # --- Extract structured data ---
    result.path = _extract_path(text)
    result.url = _extract_url(text)
    result.query = _extract_quoted(text)

    # --- Skill matching with scoring ---
    scores: dict[str, float] = {}

    # File operations
    for synonym, action in _FILE_SYNONYMS.items():
        if synonym in lower:
            scores["file"] = max(scores.get("file", 0), 0.8)
            result.action = action
            break

    # Search
    for s in _SEARCH_SYNONYMS:
        if s in lower:
            scores["search"] = max(scores.get("search", 0), 0.85)
            # Extract the search query (text after the keyword)
            idx = lower.index(s)
            after = text[idx + len(s):].strip()
            # Clean up connectors
            after = re.sub(r'^(for|of|in|all|any|the)\s+', '', after, flags=re.IGNORECASE)
            if not result.query and after:
                result.query = after.split(" in ")[0].strip().strip('"\'')
                # If there's "in <path>", grab the path
                if " in " in after and not result.path:
                    result.path = after.split(" in ", 1)[1].strip()

    # Shell commands
    for s in _SHELL_SYNONYMS:
        if s in lower:
            scores["shell"] = max(scores.get("shell", 0), 0.8)
            idx = lower.index(s)
            after = text[idx + len(s):].strip()
            if after:
                result.command = after
            break

    # Explicit command detection (starts with a known command)
    known_commands = ["git", "python", "pip", "npm", "node", "ls", "dir", "cat", "echo", "pytest"]
    first_word = lower.split()[0] if lower.split() else ""
    if first_word in known_commands:
        scores["shell"] = max(scores.get("shell", 0), 0.9)
        result.command = text

    # Browser
    if result.url:
        scores["browser"] = max(scores.get("browser", 0), 0.9)
    for s in _BROWSER_SYNONYMS:
        if s in lower:
            scores["browser"] = max(scores.get("browser", 0), 0.8)

    # App/window
    for s in _APP_SYNONYMS:
        if s in lower:
            # Don't match "open" as app if there's a URL or file path
            if s in ("launch", "start", "focus", "activate", "bring up"):
                scores["app_window"] = max(scores.get("app_window", 0), 0.8)
            elif not result.url and not result.path:
                scores["app_window"] = max(scores.get("app_window", 0), 0.6)

    # Workflow
    for s in _WORKFLOW_SYNONYMS:
        if s in lower:
            scores["workflow"] = max(scores.get("workflow", 0), 0.85)
            # Extract workflow name
            m = re.search(r'(?:workflow|macro|routine)\s+(?:called\s+|named\s+)?["\']?(\w+)', lower)
            if m:
                result.workflow_name = m.group(1)

    # Schedule
    for s in _SCHEDULE_SYNONYMS:
        if s in lower:
            scores["scheduler"] = max(scores.get("scheduler", 0), 0.8)

    # --- Pick the highest scoring skill ---
    if scores:
        best_skill = max(scores, key=scores.get)
        result.skill = best_skill
        result.confidence = scores[best_skill]
    else:
        # Fallback: try to treat it as a conversational file or shell request
        result.skill = None
        result.confidence = 0.0

    # --- Build conversational subject ---
    result.subject = _build_subject(result)

    return result


def _build_subject(intent: ParsedIntent) -> str:
    """Build a human-readable description of what was understood."""
    parts = []
    if intent.skill:
        parts.append(f"skill={intent.skill}")
    if intent.action:
        parts.append(f"action={intent.action}")
    if intent.path:
        parts.append(f"path={intent.path}")
    if intent.query:
        parts.append(f"query={intent.query!r}")
    if intent.url:
        parts.append(f"url={intent.url}")
    if intent.command:
        parts.append(f"cmd={intent.command!r}")
    return ", ".join(parts) if parts else "unknown request"


def rewrite_for_planner(intent: ParsedIntent) -> str:
    """Convert a parsed intent back to a string the keyword planner understands."""
    if intent.is_meta:
        return ""

    skill = intent.skill

    if skill == "file":
        action = intent.action or "list"
        path = intent.path or "."
        if action == "organize_by_type":
            return f"organize {path} by file type"
        return f"{action} files in {path}"

    if skill == "search":
        query = intent.query or intent.original
        path = intent.path or "."
        return f"search for {query} in {path}"

    if skill == "shell":
        return f"run {intent.command or intent.original}"

    if skill == "browser":
        url = intent.url or ""
        return f"open {url} and extract headings"

    if skill == "app_window":
        return intent.original

    if skill == "workflow":
        name = intent.workflow_name or ""
        if "save" in intent.original.lower():
            return f"save workflow {name}"
        if "run" in intent.original.lower() or "replay" in intent.original.lower():
            return f"run workflow {name}"
        return f"list workflows"

    if skill == "scheduler":
        return intent.original

    # Fallback: return the original
    return intent.original
