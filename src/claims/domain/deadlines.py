"""Deadline creation, completion and explicit evaluation (there is no background scheduler)."""

from typing import Any

from claims.domain.case_state import raise_issue, resolve
from claims.domain.clock import parse_timestamp, shift
from claims.domain.constants import DeadlineStatus, DeadlineType, IssueCode, Party
from claims.domain.types import CaseState, RuleSet


def open_deadline(
    state: CaseState, kind: DeadlineType, subject: str, starts: str, due: str, owner: Party, rule: RuleSet
) -> None:
    """Add a deadline once per (type, subject); later calls never move an existing clock."""
    if any(d["type"] == kind and d["subject"] == subject for d in state["deadlines"]):
        return
    state["deadlines"].append(
        {
            "deadline_id": f"DL-{len(state['deadlines']) + 1:04d}",
            "type": kind,
            "subject": subject,
            "starts_at": starts,
            "due_at": due,
            "warn_at": shift(due, minutes=-rule["warning_minutes"]),
            "owner": owner,
            "status": DeadlineStatus.OPEN,
            "completed_at": None,
            "rule_set_id": state["rule_set_id"],
            "source": rule["source"],
        }
    )


def complete_deadlines(state: CaseState, subject: str, now: str, kinds: set[DeadlineType]) -> None:
    """Mark matching open deadlines done; completion after the due time stays ``BREACHED``."""
    for deadline in state["deadlines"]:
        if deadline["subject"] != subject or deadline["type"] not in kinds or deadline["completed_at"]:
            continue
        deadline["completed_at"] = now
        on_time = parse_timestamp(now) <= parse_timestamp(deadline["due_at"])
        deadline["status"] = DeadlineStatus.MET if on_time else DeadlineStatus.BREACHED
        if not on_time:
            raise_issue(
                state,
                IssueCode.DEADLINE_BREACHED,
                f"{deadline['type']} completed late.",
                subject=deadline["deadline_id"],
            )
        for issue in state["issues"]:
            if issue["subject"] == deadline["deadline_id"] and issue["code"] == IssueCode.DEADLINE_NEAR:
                resolve(issue, now, "Action completed")


def evaluate_deadlines(state: CaseState, now: str) -> list[dict[str, Any]]:
    """Raise warnings/breaches for open deadlines as of ``now``."""
    current = parse_timestamp(now)
    for deadline in state["deadlines"]:
        if deadline["completed_at"] is not None or deadline["status"] == DeadlineStatus.CANCELLED:
            continue
        if current > parse_timestamp(deadline["due_at"]):
            deadline["status"] = DeadlineStatus.BREACHED
            raise_issue(
                state,
                IssueCode.DEADLINE_BREACHED,
                f"{deadline['type']} deadline has passed.",
                subject=deadline["deadline_id"],
            )
        elif current >= parse_timestamp(deadline["warn_at"]):
            raise_issue(
                state,
                IssueCode.DEADLINE_NEAR,
                f"{deadline['type']} deadline is approaching.",
                subject=deadline["deadline_id"],
            )
    return [{"deadline_id": d["deadline_id"], "status": d["status"]} for d in state["deadlines"]]
