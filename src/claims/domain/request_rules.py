"""Read-only request guards shared by command validation and UI guidance."""

from claims.domain.case_state import has_blocking_issue
from claims.domain.constants import (
    CASHLESS_REQUESTS,
    INACTIVE_REQUEST_STATUSES,
    SEND_STATES,
    ClaimKind,
    ExpenseRelation,
    RequestType,
)
from claims.domain.types import CaseState, JsonObject


def request_blocker(state: CaseState, claim: JsonObject, kind: RequestType) -> str | None:
    if has_blocking_issue(state):
        return "Case has blocking issues; correct them before proceeding."
    if claim["status"] not in SEND_STATES[kind]:
        return f"{kind} is invalid from {claim['status']}."
    if kind in CASHLESS_REQUESTS and claim["kind"] != ClaimKind.MAIN_CASHLESS:
        return "Cashless action requires a cashless claim."
    if (
        kind in {RequestType.DISCHARGE_AUTH, RequestType.CLAIM_SUBMISSION}
        and state["facts"].get("discharged_at") is None
    ):
        return "Discharge date is required."
    if kind == RequestType.CLAIM_SUBMISSION and claim["kind"] != ClaimKind.MAIN_CASHLESS:
        if any(
            not e["excluded"] and e["relation"] != ExpenseRelation.STAFF_CONFIRMED for e in state["expenses"]
        ):
            return "Review or exclude all expenses before reimbursement submission."
        if not any(e["claim_id"] == claim["claim_id"] for e in state["expenses"]):
            return "Claim has no assigned expenses."
    return None


def active_request(state: CaseState, claim: JsonObject) -> JsonObject | None:
    return next(
        (
            r
            for r in state["requests"]
            if r["claim_id"] == claim["claim_id"] and r["status"] not in INACTIVE_REQUEST_STATUSES
        ),
        None,
    )


def draft_blocker(state: CaseState, claim: JsonObject, kind: RequestType) -> str | None:
    reason = request_blocker(state, claim, kind)
    if reason:
        return reason
    if active_request(state, claim):
        return "Claim already has an active request."
    return None
