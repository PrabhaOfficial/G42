"""Inbound payer responses entered by a user and validated by the workflow engine."""

from datetime import timedelta
from typing import Any

from claims.application.context import CommandContext
from claims.domain.case_state import find_item, raise_issue, resolve
from claims.domain.clock import end_of_ist_day, ist_date
from claims.domain.constants import (
    ADVERSE_RESPONSES,
    AUTHORIZATION_RESPONSES,
    AWAITING_PAYER,
    DENIED_STATUS,
    PENDING_STATUS,
    QUERY_STATUS,
    RESPONSES_NEEDING_REASON,
    RESPONSES_WITH_AMOUNT,
    SETTLEMENT_RESPONSES,
    ClaimKind,
    ClaimStatus,
    DeadlineType,
    IssueCode,
    Party,
    RequestStatus,
    RequestType,
    ResponseType,
)
from claims.domain.deadlines import complete_deadlines, open_deadline
from claims.domain.errors import require
from claims.domain.hashing import digest
from claims.domain.types import CaseState, JsonObject, RuleSet
from claims.domain.validation import require_text, validate_identifier, validate_paise

RESPONSE_FIELDS = frozenset({"request_id", "external_ref", "type", "amount_paise", "reason"})
REQUIRED_RESPONSE_FIELDS = frozenset({"request_id", "external_ref", "type"})


def receive_response(ctx: CommandContext) -> dict[str, Any]:
    return apply_payer_response(ctx.state, ctx.params["response"], ctx.now, ctx.rule)


def apply_payer_response(state: CaseState, response: Any, now: str, rule: RuleSet) -> dict[str, Any]:
    _validate_shape(response)
    duplicate = next((r for r in state["responses"] if r["external_ref"] == response["external_ref"]), None)
    if duplicate:
        require(duplicate["input_hash"] == digest(response), "Conflicting duplicate payer response.")
        raise_issue(
            state, IssueCode.DUPLICATE, "Duplicate payer response ignored.", subject=response["external_ref"]
        )
        return {"status": "DUPLICATE"}

    request = find_item(state["requests"], "request_id", response["request_id"])
    require(request["status"] in AWAITING_PAYER, "Request is not awaiting a response.")
    claim = find_item(state["claims"], "claim_id", request["claim_id"])
    effective = request["effective_type"]
    require(
        claim["status"] == PENDING_STATUS[effective], "Payer response does not match current claim state."
    )
    kind = response["type"]
    allowed = SETTLEMENT_RESPONSES if effective == RequestType.CLAIM_SUBMISSION else AUTHORIZATION_RESPONSES
    require(kind in allowed, f"Response {kind} is invalid for {effective}.")
    if kind in RESPONSES_NEEDING_REASON:
        require_text(response.get("reason"), "Payer reason is required.")
    if kind in RESPONSES_WITH_AMOUNT:
        _validate_amount(response, request, claim)

    request["status"] = RequestStatus.RESPONDED
    state["responses"].append({**response, "received_at": now, "input_hash": digest(response)})
    for issue in state["issues"]:
        if issue["code"] == IssueCode.PAYER_TIMEOUT and issue["subject"] == request["request_id"]:
            resolve(issue, now, "Payer response reconciled")
    _transition_claim(state, claim, request, response, now, rule)
    return {"status": claim["status"]}


def _validate_shape(response: Any) -> None:
    require(isinstance(response, dict), "Payer response must be an object.")
    require(
        set(response) <= RESPONSE_FIELDS and response.keys() >= REQUIRED_RESPONSE_FIELDS,
        "Malformed payer response fields.",
    )
    validate_identifier(response["external_ref"])
    validate_identifier(response["request_id"])
    require(isinstance(response["type"], str), "Payer response type must be text.")


def _validate_amount(response: JsonObject, request: JsonObject, claim: JsonObject) -> None:
    """Approved/settled amounts may not exceed what was requested (or authorized for cashless)."""
    amount = validate_paise(response.get("amount_paise"))
    maximum = request["payload"]["amount_paise"]
    if request["effective_type"] == RequestType.CLAIM_SUBMISSION and claim["kind"] == ClaimKind.MAIN_CASHLESS:
        maximum = min(maximum, claim["approved_paise"])
    require(amount <= maximum, "Payer amount exceeds requested/authorized amount.")
    if response["type"].startswith("PARTIALLY"):
        require(amount < maximum, "Partial amount must be below the authorized/requested amount.")
    if response["type"] in {ResponseType.APPROVED, ResponseType.SETTLED}:
        require(amount == maximum, "Use a partial response for a lower amount.")


def _transition_claim(
    state: CaseState, claim: JsonObject, request: JsonObject, response: JsonObject, now: str, rule: RuleSet
) -> None:
    effective, kind = request["effective_type"], response["type"]
    if kind == ResponseType.QUERY:
        # A query does not complete or restart the original decision clock.
        claim["status"] = QUERY_STATUS[effective]
        open_deadline(
            state,
            DeadlineType.QUERY_RESPONSE,
            response["external_ref"],
            now,
            end_of_ist_day(ist_date(now) + timedelta(days=rule["query_days"])),
            Party.HOSPITAL,
            rule,
        )
        return
    complete_deadlines(
        state, request["root_request_id"], now, {DeadlineType.CASHLESS_DECISION, DeadlineType.DISCHARGE_AUTH}
    )
    if kind in {ResponseType.APPROVED, ResponseType.PARTIALLY_APPROVED}:
        claim["approved_paise"] = response["amount_paise"]
        claim["status"] = (
            ClaimStatus.FINAL_APPROVED
            if effective == RequestType.DISCHARGE_AUTH
            else ClaimStatus.PREAUTH_APPROVED
        )
    elif kind == ResponseType.DENIED:
        claim["status"] = DENIED_STATUS[effective]
    else:
        claim["status"] = ClaimStatus(kind)
        if kind in {ResponseType.SETTLED, ResponseType.PARTIALLY_SETTLED}:
            claim["settled_paise"] = response["amount_paise"]
            if claim["kind"] != ClaimKind.MAIN_CASHLESS:
                claim["approved_paise"] = response["amount_paise"]
    if kind in ADVERSE_RESPONSES:
        raise_issue(state, IssueCode.PAYER_REVIEW, response["reason"], subject=response["external_ref"])
