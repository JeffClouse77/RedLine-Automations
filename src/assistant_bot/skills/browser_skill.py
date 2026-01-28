"""BrowserSkill - automate a visible browser session using Playwright."""

from __future__ import annotations

import re

from assistant_bot.core.planner import make_action
from assistant_bot.core.policy import Action, Capability, RiskLevel
from assistant_bot.skills.base import BaseSkill

_KEYWORDS = [
    "browser", "open url", "open http", "web", "scrape",
    "headings", "page", "navigate", "fill form", "click",
]


class BrowserSkill(BaseSkill):
    name = "browser"
    description = "Automate a visible browser session (Playwright)"
    required_capabilities = [Capability.BROWSER_AUTOMATE]

    def __init__(self, headless: bool = False, timeout_ms: int = 30000):
        self._headless = headless
        self._timeout = timeout_ms

    def matches(self, user_input: str) -> bool:
        lower = user_input.lower()
        if any(kw in lower for kw in _KEYWORDS):
            return True
        # URL detection
        if re.search(r'https?://', user_input):
            return True
        return False

    def plan(self, user_input: str) -> list[Action]:
        actions: list[Action] = []
        lower = user_input.lower()

        url = self._extract_url(user_input)
        if url:
            actions.append(make_action(
                skill=self.name,
                description=f"Open browser to {url}",
                command_or_params={"op": "open", "url": url},
                capabilities=[Capability.BROWSER_AUTOMATE],
                risk=RiskLevel.MED,
            ))

        if "heading" in lower or "scrape" in lower or "extract" in lower:
            actions.append(make_action(
                skill=self.name,
                description="Extract headings/text from the page",
                command_or_params={"op": "extract_headings"},
                capabilities=[Capability.BROWSER_AUTOMATE],
                risk=RiskLevel.LOW,
            ))

        if "save" in lower:
            # Extract destination file
            m = re.search(r'save\s+(?:to|as)\s+(\S+)', lower)
            filename = m.group(1) if m else "browser_output.txt"
            actions.append(make_action(
                skill=self.name,
                description=f"Save extracted content to {filename}",
                command_or_params={"op": "save", "path": filename},
                capabilities=[Capability.BROWSER_AUTOMATE, Capability.FILE_WRITE],
                risk=RiskLevel.MED,
            ))

        return actions

    def execute(self, action: Action) -> str:
        params = action.command_or_params
        if not isinstance(params, dict):
            return "Invalid params"

        op = params.get("op", "")

        if op == "open":
            return self._open(params["url"])
        elif op == "extract_headings":
            return self._extract_headings()
        elif op == "save":
            return self._save(params.get("path", "browser_output.txt"))
        else:
            return f"Unknown browser op: {op}"

    # --- internal state ---
    _browser = None
    _page = None
    _last_content: str = ""

    def _ensure_browser(self):
        """Lazily start Playwright browser."""
        if self._page is not None:
            return
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise RuntimeError(
                "Playwright is not installed. Run: pip install playwright && python -m playwright install chromium"
            )
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=self._headless)
        self._page = self._browser.new_page()
        self._page.set_default_timeout(self._timeout)

    def _open(self, url: str) -> str:
        self._ensure_browser()
        self._page.goto(url)
        title = self._page.title()
        return f"Opened: {url}\nTitle: {title}"

    def _extract_headings(self) -> str:
        if self._page is None:
            return "No page open. Open a URL first."
        headings = self._page.query_selector_all("h1, h2, h3, h4, h5, h6")
        lines = []
        for h in headings:
            tag = h.evaluate("el => el.tagName")
            text = h.inner_text().strip()
            lines.append(f"[{tag}] {text}")
        self._last_content = "\n".join(lines)
        if not lines:
            # Fallback: get page text
            body = self._page.query_selector("body")
            if body:
                text = body.inner_text()[:5000]
                self._last_content = text
                return f"No headings found. Page text (first 5000 chars):\n{text}"
        return f"Headings ({len(lines)}):\n" + "\n".join(lines)

    def _save(self, path: str) -> str:
        from pathlib import Path as P
        p = P(path).expanduser().resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(self._last_content or "(no content extracted)")
        return f"Saved to {p} ({len(self._last_content)} chars)"

    def close(self) -> None:
        if self._browser:
            self._browser.close()
            self._browser = None
        if hasattr(self, "_pw") and self._pw:
            self._pw.stop()
            self._pw = None
        self._page = None

    def _extract_url(self, text: str) -> str | None:
        m = re.search(r'(https?://\S+)', text)
        return m.group(1).rstrip(".,;)") if m else None
