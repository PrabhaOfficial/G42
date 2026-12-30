"""Small helpers for reading and updating the JSON case-state document."""

from typing import Any

from claims.domain.constants import (
    AWAITING_PAYER,
    FINISHED_CLAIM_STATUSES,
    SUBMITTED_REQUEST_STATUSES,
    CaseStatus,
    ClaimId,
    ClaimKind,
    ClaimStatus,
    Severity,
)
from claims.domain.errors import DomainError
from claims.domain.types import CaseState, JsonObject, Reference, RuleSet


def find_item(items: list[JsonObject], key: str, value: Any) -> JsonObject:
    for item in items:
        if item[key] == value:
            return item
    raise DomainError(f"Unknown {key}: {value}")


def encounter_id(case_id: str) -> str:
    """One hospital stay per case (readmission is a new case), e.g. CASE-0001 -> ENC-0001."""
    return f"ENC-{case_id.removeprefix('CASE-')}"


def rule_for(state: CaseState, ref: Reference) -> RuleSet:
    rule: RuleSet = ref["rules"][ref["policies"][state["facts"]["policy_id"]]["rule_set_id"]]
    return rule


def new_claim(claim_id: ClaimId, kind: ClaimKind, status: ClaimStatus, **extra: Any) -> JsonObject:
    return {
        "claim_id": claim_id,
        "kind": kind,
        "status": status,
        "approved_paise": 0,
        "settled_paise": 0,
        **extra,
    }


def has_claim(state: CaseState, claim_id: str) -> bool:
    return any(c["claim_id"] == claim_id for c in state["claims"])


def has_submitted_request(state: CaseState, claim_ids: set[str]) -> bool:
    """True once any request for these claims has left the hospital (claim content is frozen)."""
    return any(
        r["claim_id"] in claim_ids and r["status"] in SUBMITTED_REQUEST_STATUSES for r in state["requests"]
    )


def assigned_total(state: CaseState, claim_id: str) -> int:
    return sum(e["amount_paise"] for e in state["expenses"] if e["claim_id"] == claim_id)


def raise_issue(
    state: CaseState, code: str, message: str, severity: Severity = Severity.WARNING, subject: str = ""
) -> None:
    """Open an issue unless an identical unresolved one already exists."""
    if any(i["code"] == code and i["subject"] == subject and not i["resolved"] for i in state["issues"]):
        return
    state["issues"].append(
        {
            "issue_id": f"ISS-{len(state['issues']) + 1:04d}",
            "code": code,
            "message": message,
            "severity": severity,
            "subject": subject,
            "resolved": False,
        }
    )


def resolve(issue: JsonObject, now: str, resolution: str, **extra: Any) -> None:
    issue.update(resolved=True, resolved_at=now, resolution=resolution, **extra)


def has_blocking_issue(state: CaseState) -> bool:
    return any(i["severity"] == Severity.BLOCKING and not i["resolved"] for i in state["issues"])


def summarize(state: CaseState) -> CaseStatus:
    if any(not i["resolved"] for i in state["issues"]):
        return CaseStatus.NEEDS_ATTENTION
    if state["claims"] and all(c["status"] in FINISHED_CLAIM_STATUSES for c in state["claims"]):
        return CaseStatus.CLOSED
    if any(r["status"] in AWAITING_PAYER for r in state["requests"]):
        return CaseStatus.WAITING_ON_PAYER
    return CaseStatus.OPEN
