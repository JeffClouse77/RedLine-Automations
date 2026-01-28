"""CLI entry point for the Workstation Automation Assistant."""

from __future__ import annotations

import argparse
import sys
import signal
import traceback
from pathlib import Path

from assistant_bot.core.config import load_config
from assistant_bot.core.policy import PolicyEngine, RiskLevel
from assistant_bot.core.planner import Planner, Plan
from assistant_bot.core.approvals import request_approval, ApprovalResult
from assistant_bot.core.ledger import Ledger
from assistant_bot.core.nlp import parse_intent, rewrite_for_planner
from assistant_bot.skills.file_skill import FileSkill
from assistant_bot.skills.shell_skill import ShellSkill
from assistant_bot.skills.search_skill import SearchSkill
from assistant_bot.skills.browser_skill import BrowserSkill
from assistant_bot.skills.app_window_skill import AppWindowSkill
from assistant_bot.skills.workflow_skill import WorkflowSkill
from assistant_bot.skills.scheduler_skill import SchedulerSkill


BANNER = r"""
  ╔══════════════════════════════════════════════════╗
  ║       Workstation Automation Assistant           ║
  ║       Local-first · Permissioned · Safe          ║
  ╚══════════════════════════════════════════════════╝

  Talk to me in plain language! Examples:
    "What's in my Downloads folder?"
    "Find all TODO comments in this project"
    "Run git status"
    "Organize my files by type"

  Commands: help, skills, caps, ledger, workflows, panic, dry-run, quit
"""

HELP_TEXT = """
Commands:
  help                  Show this help text
  skills                List all registered skills
  caps                  Show capability registry
  ledger [N]            Show last N ledger entries (default 20)
  workflows             List saved workflows
  save workflow <name>  Save the last executed plan as a workflow
  panic                 Immediately stop all tasks
  dry-run               Toggle dry-run mode (plan only, no execution)
  quit / exit           Exit the assistant

Examples:
  Organize my Downloads folder by file type
  Find all TODOs in this repo
  Run git status
  Open https://example.com and extract headings
  List windows
  Save workflow daily-standup
"""


class Assistant:
    """Main assistant orchestrator."""

    def __init__(self, config_path: str | None = None, dry_run: bool = False, auto_low: bool = False):
        self.config = load_config(config_path)
        self.policy = PolicyEngine(config=self.config)
        self.ledger = Ledger(self.config.ledger_path)
        self.dry_run = dry_run
        self.auto_low = auto_low
        self._last_plan: Plan | None = None
        self._running = True

        # Initialize skills
        self.workflow_skill = WorkflowSkill(self.config.workflow_dir)
        self.scheduler_skill = SchedulerSkill(self.config.schedule_dir)
        self.browser_skill = BrowserSkill(
            headless=self.config.get("browser.headless", False),
            timeout_ms=self.config.get("browser.default_timeout_ms", 30000),
        )

        self.planner = Planner()
        self.planner.register_skill(FileSkill())
        self.planner.register_skill(ShellSkill(
            allowed_commands=self.config.allowed_shell_commands,
            denied_patterns=self.config.denied_shell_patterns,
        ))
        self.planner.register_skill(SearchSkill())
        self.planner.register_skill(self.browser_skill)
        self.planner.register_skill(AppWindowSkill())
        self.planner.register_skill(self.workflow_skill)
        self.planner.register_skill(self.scheduler_skill)

    def handle_input(self, user_input: str) -> None:
        """Process a single user input."""
        stripped = user_input.strip()
        if not stripped:
            return

        cmd = stripped.lower()

        # --- Built-in commands ---
        if cmd in ("help", "?"):
            print(HELP_TEXT)
            return

        if cmd == "skills":
            self._show_skills()
            return

        if cmd == "caps":
            self._show_caps()
            return

        if cmd.startswith("ledger"):
            parts = cmd.split()
            n = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 20
            self._show_ledger(n)
            return

        if cmd in ("workflows", "list workflows"):
            print(self.workflow_skill.execute(
                type("Action", (), {
                    "command_or_params": {"op": "list"},
                    "id": "cmd", "skill": "workflow", "description": "",
                    "required_capabilities": [], "risk_level": RiskLevel.LOW,
                    "approved": True, "result": None, "error": None, "undo_hint": None,
                })()
            ))
            return

        if cmd.startswith("save workflow"):
            name = cmd.replace("save workflow", "").strip() or "unnamed"
            if self._last_plan and self._last_plan.actions:
                result = self.workflow_skill.save_plan_as_workflow(name, self._last_plan.actions)
                print(result)
            else:
                print("No previous plan to save. Run a task first.")
            return

        if cmd in ("panic", "stop", "kill"):
            self._panic()
            return

        if cmd == "dry-run":
            self.dry_run = not self.dry_run
            state = "ON" if self.dry_run else "OFF"
            print(f"Dry-run mode: {state}")
            return

        if cmd in ("quit", "exit", "q"):
            self._shutdown()
            return

        # --- Natural language processing ---
        self._process_request(stripped)

    def _process_request(self, user_input: str) -> None:
        """Parse with NLP, generate plan, get approval, execute."""
        # Step 0: NLP parsing
        intent = parse_intent(user_input)

        # Handle conversational intents
        if intent.is_meta:
            print(f"\n{intent.conversational_response}")
            return

        # Rewrite to planner-friendly input
        planner_input = rewrite_for_planner(intent)
        if not planner_input:
            planner_input = user_input

        # Step 1: Plan
        print("\n--- Planning ---")
        if intent.confidence > 0.5:
            print(f"  Understood: {intent.subject}")

        plan = self.planner.create_plan(planner_input, dry_run=self.dry_run)
        self._last_plan = plan

        # Fallback: try original text if rewrite didn't match
        if not plan.actions and planner_input != user_input:
            plan = self.planner.create_plan(user_input, dry_run=self.dry_run)
            self._last_plan = plan

        if not plan.actions:
            print("I couldn't generate a plan for that request.")
            print("Try being more specific, for example:")
            print('  "List files in ~/Downloads"')
            print('  "Run git status"')
            print('  "Search for TODO in ."')
            return

        # Step 2: Show plan
        print()
        print(plan.summary())
        print()

        if self.dry_run:
            print("[DRY RUN] Plan generated but not executed.")
            return

        # Step 3: Policy check
        for action in plan.actions:
            verdict = self.policy.check(action)
            action.risk_level = verdict.risk_level
            if not verdict.allowed:
                print(f"  BLOCKED: {action.description}")
                print(f"  Reason : {verdict.reason}")
                self.ledger.log(action, "BLOCKED", verdict.reason)
                action.error = verdict.reason

        executable = [a for a in plan.actions if a.error is None]
        if not executable:
            print("\nAll actions were blocked by policy.")
            return

        # Step 4: Approval
        print(f"\n--- Approval ({len(executable)} actions) ---")
        approve_remaining = 0
        approved_actions = []

        for i, action in enumerate(executable):
            if approve_remaining > 0:
                print(f"  [BATCH-APPROVED] {action.description}")
                action.approved = True
                approved_actions.append(action)
                approve_remaining -= 1
                continue

            result = request_approval(
                action, self.policy,
                auto_low=self.auto_low,
                batch_remaining=len(executable) - i - 1,
            )

            if result == ApprovalResult.APPROVED:
                action.approved = True
                approved_actions.append(action)
            elif result == ApprovalResult.APPROVE_ALL:
                action.approved = True
                approved_actions.append(action)
                approve_remaining = len(executable) - i - 1
            elif result == ApprovalResult.SKIP:
                print(f"  Skipped: {action.description}")
                self.ledger.log(action, "SKIPPED")
            elif result == ApprovalResult.DENIED:
                print(f"  Denied: {action.description}")
                self.ledger.log(action, "DENIED")
            elif result == ApprovalResult.ABORT:
                print("\n  Aborted!")
                self.ledger.log(action, "ABORTED")
                return

        if not approved_actions:
            print("\nNo actions approved.")
            return

        # Step 5: Execute
        print(f"\n--- Executing ({len(approved_actions)} actions) ---")
        for action in approved_actions:
            if not self._running:
                print("  Execution stopped (panic).")
                break

            print(f"\n  >> {action.description}")
            skill = self.planner.skills.get(action.skill)
            if not skill:
                msg = f"Skill '{action.skill}' not found"
                print(f"  ERROR: {msg}")
                self.ledger.log(action, "ERROR", msg)
                continue

            try:
                result = skill.execute(action)
                action.result = result
                print(f"  {result}")
                self.ledger.log(action, "SUCCESS", result[:500])
            except Exception as e:
                msg = f"{type(e).__name__}: {e}"
                action.error = msg
                print(f"  ERROR: {msg}")
                self.ledger.log(action, "ERROR", msg)
                traceback.print_exc()

        print("\n--- Done ---")

    def _show_skills(self) -> None:
        print("\nRegistered skills:")
        for name, skill in self.planner.skills.items():
            caps = ", ".join(c.value for c in skill.required_capabilities)
            print(f"  {name:15s}  {skill.description}")
            print(f"  {'':15s}  Capabilities: {caps}")
        print()

    def _show_caps(self) -> None:
        print("\nCapability registry:")
        from assistant_bot.core.policy import PolicyEngine
        for cap in PolicyEngine.list_capabilities():
            default = self.config.capability_defaults.get(cap["name"], "ask")
            granted = "YES" if self.policy.has_session_grant(
                __import__("assistant_bot.core.policy", fromlist=["Capability"]).Capability(cap["name"])
            ) else "no"
            print(f"  {cap['name']:20s}  {cap['description']:45s}  default={default:12s}  session={granted}")
        print()

    def _show_ledger(self, n: int = 20) -> None:
        entries = self.ledger.tail(n)
        if not entries:
            print("Ledger is empty.")
            return
        print(f"\nLast {len(entries)} ledger entries:")
        for e in entries:
            ts = e.get("timestamp", "?")[:19]
            print(f"  [{ts}] {e.get('status', '?'):10s} {e.get('description', '?')}")
        print()

    def _panic(self) -> None:
        print("PANIC: Stopping all tasks!")
        self._running = False
        self.scheduler_skill.stop_all()
        if hasattr(self.browser_skill, 'close'):
            try:
                self.browser_skill.close()
            except Exception:
                pass
        print("All tasks stopped. Type 'quit' to exit or continue with new commands.")
        self._running = True  # Allow new commands

    def _shutdown(self) -> None:
        print("Shutting down...")
        self.scheduler_skill.stop_all()
        if hasattr(self.browser_skill, 'close'):
            try:
                self.browser_skill.close()
            except Exception:
                pass
        sys.exit(0)


def main():
    parser = argparse.ArgumentParser(
        prog="assistant-bot",
        description="Workstation Automation Assistant - local, permissioned, safe.",
    )
    parser.add_argument("--config", "-c", help="Path to config YAML file")
    parser.add_argument("--dry-run", action="store_true", help="Plan only, don't execute")
    parser.add_argument("--yes-low-risk", action="store_true", help="Auto-approve LOW risk actions")
    parser.add_argument("--web", action="store_true", help="Launch the web chat UI instead of CLI")
    parser.add_argument("--port", type=int, default=5000, help="Port for web UI (default: 5000)")
    parser.add_argument("command", nargs="*", help="One-shot command (or enter interactive mode)")
    args = parser.parse_args()

    # Web UI mode
    if args.web:
        from assistant_bot.web.app import run_web
        run_web(config_path=args.config, port=args.port)
        return

    assistant = Assistant(
        config_path=args.config,
        dry_run=args.dry_run,
        auto_low=args.yes_low_risk,
    )

    # Handle Ctrl+C gracefully
    def _sigint(sig, frame):
        print("\nInterrupted. Type 'panic' to stop tasks, 'quit' to exit.")
    signal.signal(signal.SIGINT, _sigint)

    # One-shot mode
    if args.command:
        assistant.handle_input(" ".join(args.command))
        return

    # Interactive mode
    print(BANNER)

    while True:
        try:
            user_input = input("\nassistant> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            assistant._shutdown()
            break

        assistant.handle_input(user_input)


if __name__ == "__main__":
    main()
