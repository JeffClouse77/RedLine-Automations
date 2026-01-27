"""Interactive approval flow for planned actions."""

from __future__ import annotations

from enum import Enum

from assistant_bot.core.policy import Action, PolicyEngine, RiskLevel


class ApprovalResult(str, Enum):
    APPROVED = "approved"
    DENIED = "denied"
    SKIP = "skip"
    APPROVE_ALL = "approve_all"
    ABORT = "abort"


def request_approval(
    action: Action,
    policy: PolicyEngine,
    auto_low: bool = False,
    batch_remaining: int = 0,
) -> ApprovalResult:
    """Prompt the user for approval of a single action.

    Returns the user's decision.
    """
    risk = policy.score_risk(action)

    # AUTO-approve LOW risk when flag is set and capability not always_ask
    if auto_low and risk == RiskLevel.LOW and not policy.requires_confirmation(action):
        print(f"  [AUTO-APPROVED] {action.description}")
        return ApprovalResult.APPROVED

    # Session-approved MED risk
    if risk == RiskLevel.MED and not policy.requires_confirmation(action):
        print(f"  [SESSION-APPROVED] {action.description}")
        return ApprovalResult.APPROVED

    # Interactive prompt
    print()
    print(f"  Action : {action.description}")
    print(f"  Skill  : {action.skill}")
    print(f"  Risk   : {risk.value}")
    print(f"  Detail : {action.command_or_params}")
    if action.undo_hint:
        print(f"  Undo   : {action.undo_hint}")
    print()

    options = "[y]es / [n]o / [s]kip"
    if batch_remaining > 0:
        options += f" / [a]pprove next {batch_remaining}"
    options += " / [q]uit"

    while True:
        try:
            choice = input(f"  Approve? ({options}): ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return ApprovalResult.ABORT

        if choice in ("y", "yes"):
            # For MED, offer to grant session-wide
            if risk == RiskLevel.MED:
                try:
                    sess = input("  Grant this capability for the session? [y/n]: ").strip().lower()
                except (EOFError, KeyboardInterrupt):
                    return ApprovalResult.APPROVED
                if sess in ("y", "yes"):
                    for cap in action.required_capabilities:
                        policy.grant_session(cap)
            return ApprovalResult.APPROVED
        elif choice in ("n", "no"):
            return ApprovalResult.DENIED
        elif choice in ("s", "skip"):
            return ApprovalResult.SKIP
        elif choice in ("a", "all") and batch_remaining > 0:
            return ApprovalResult.APPROVE_ALL
        elif choice in ("q", "quit", "panic"):
            return ApprovalResult.ABORT
        else:
            print("  Invalid choice, try again.")
