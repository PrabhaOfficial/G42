"""Outbound requests: draft -> staff approval bound to exact content -> mock send."""

from typing import Any

from claims.application.context import CommandContext
from claims.domain.case_state import assigned_total, find_item
from claims.domain.clock import shift
from claims.domain.constants import (
    CASHLESS_REQUESTS,
    PENDING_STATUS,
    SEND_STATES,
    ApprovalDecision,
    Channel,
    ClaimKind,
    DeadlineType,
    Party,
    RequestStatus,
    RequestType,
    ResponseType,
)
from claims.domain.deadlines import complete_deadlines, open_deadline
from claims.domain.errors import DomainError, require
from claims.domain.hashing import digest
from claims.domain.request_rules import draft_blocker, request_blocker
from claims.domain.types import CaseState, JsonObject
from claims.domain.validation import validate_paise

_DECISION_TRANSITIONS: dict[ApprovalDecision, tuple[RequestStatus, RequestStatus]] = {
    # decision: (required current status, resulting status)
    ApprovalDecision.APPROVE: (RequestStatus.DRAFT, RequestStatus.APPROVED),
    ApprovalDecision.REJECT: (RequestStatus.DRAFT, RequestStatus.CANCELLED),
    ApprovalDecision.REVOKE: (RequestStatus.APPROVED, RequestStatus.DRAFT),
}


def ensure_ready(state: CaseState, claim: JsonObject, kind: str) -> None:
    """Workflow guard shared by draft, approve and send."""
    reason = request_blocker(state, claim, RequestType(kind))
    if reason is not None:
        raise DomainError(reason)


def draft_request(ctx: CommandContext) -> str:
    state, params = ctx.state, ctx.params
    claim = find_item(state["claims"], "claim_id", params["claim_id"])
    kind = params["request_type"]
    require(kind in SEND_STATES, "Unknown request type.")
    reason = draft_blocker(state, claim, RequestType(kind))
    if reason is not None:
        raise DomainError(reason)

    effective, root, query, parent = kind, None, None, None
    if kind == RequestType.QUERY_REPLY:
        parent, query = _query_being_answered(state, claim, params.get("reply_to"))
        effective, root = parent["effective_type"], parent["root_request_id"]

    amount = params.get("amount_paise")
    if amount is None:
        amount = _default_amount(state, claim, kind, parent)
    require(validate_paise(amount) > 0, "Requested amount must be positive.")
    if claim["kind"] != ClaimKind.MAIN_CASHLESS:
        require(
            amount == assigned_total(state, claim["claim_id"]),
            "Reimbursement amount must equal assigned expenses.",
        )
    channel = params.get("channel", Channel.MOCK_PORTAL)
    require(channel in Channel.__members__, "Only mock channels are supported.")

    request_id = f"REQ-{len(state['requests']) + 1:04d}"
    payload = {
        "amount_paise": amount,
        "note": params.get("note", ""),
        "channel": channel,
        "evidence_version": state["evidence_version"],
    }
    require(isinstance(payload["note"], str), "Request note must be text.")
    state["requests"].append(
        {
            "request_id": request_id,
            "claim_id": claim["claim_id"],
            "type": kind,
            "effective_type": effective,
            "root_request_id": root or request_id,
            "reply_to": query,
            "payload": payload,
            "content_version": 1,
            "content_hash": digest(payload),
            "status": RequestStatus.DRAFT,
            "created_at": ctx.now,
        }
    )
    return request_id


def _query_being_answered(state: CaseState, claim: JsonObject, reply_to: Any) -> tuple[JsonObject, str]:
    """A query reply must answer the latest payer query on the same claim."""
    require(isinstance(reply_to, str), "QUERY_REPLY needs reply_to response reference.")
    response = find_item(state["responses"], "external_ref", reply_to)
    parent = find_item(state["requests"], "request_id", response["request_id"])
    require(
        parent["claim_id"] == claim["claim_id"] and response["type"] == ResponseType.QUERY,
        "Reply must address a query on the same claim.",
    )
    latest = [
        r
        for r in state["responses"]
        if find_item(state["requests"], "request_id", r["request_id"])["claim_id"] == claim["claim_id"]
    ][-1]
    require(latest["external_ref"] == response["external_ref"], "Reply must address the latest query.")
    return parent, response["external_ref"]


def _default_amount(state: CaseState, claim: JsonObject, kind: str, parent: JsonObject | None) -> Any:
    if claim["kind"] != ClaimKind.MAIN_CASHLESS:
        return assigned_total(state, claim["claim_id"])
    if parent is not None:
        return parent["payload"]["amount_paise"]
    if kind in {RequestType.DISCHARGE_AUTH, RequestType.CLAIM_SUBMISSION}:
        return claim["approved_paise"]
    return state["facts"]["estimate_paise"]


def edit_request(ctx: CommandContext) -> int:
    """Editing changes content, so any earlier approval no longer applies."""
    state, params = ctx.state, ctx.params
    request = find_item(state["requests"], "request_id", params["request_id"])
    claim = find_item(state["claims"], "claim_id", request["claim_id"])
    require(
        request["status"] in {RequestStatus.DRAFT, RequestStatus.APPROVED},
        "Only unsent requests can be edited.",
    )
    require(isinstance(params.get("note"), str), "Replacement note is required.")
    request["payload"]["note"] = params["note"]
    if "amount_paise" in params:
        amount = validate_paise(params["amount_paise"])
        require(amount > 0, "Amount must be positive.")
        if claim["kind"] != ClaimKind.MAIN_CASHLESS:
            require(
                amount == assigned_total(state, claim["claim_id"]), "Amount must match assigned expenses."
            )
        request["payload"]["amount_paise"] = amount
    request["payload"]["evidence_version"] = state["evidence_version"]
    request["content_version"] += 1
    request["content_hash"] = digest(request["payload"])
    request["status"] = RequestStatus.DRAFT
    version: int = request["content_version"]
    return version


def approve_request(ctx: CommandContext) -> str:
    return _decide(ctx, ApprovalDecision.APPROVE)


def reject_request(ctx: CommandContext) -> str:
    return _decide(ctx, ApprovalDecision.REJECT)


def revoke_approval(ctx: CommandContext) -> str:
    return _decide(ctx, ApprovalDecision.REVOKE)


def _decide(ctx: CommandContext, decision: ApprovalDecision) -> str:
    state = ctx.state
    request = find_item(state["requests"], "request_id", ctx.params["request_id"])
    claim = find_item(state["claims"], "claim_id", request["claim_id"])
    required_status, next_status = _DECISION_TRANSITIONS[decision]
    require(request["status"] == required_status, "Invalid approval transition.")
    require(request["content_hash"] == digest(request["payload"]), "Draft content hash mismatch.")
    if decision == ApprovalDecision.APPROVE:
        require(
            request["payload"]["evidence_version"] == state["evidence_version"],
            "Evidence changed; edit the draft and review again.",
        )
        ensure_ready(state, claim, request["type"])
    state["approvals"].append(
        {
            "request_id": request["request_id"],
            "content_version": request["content_version"],
            "content_hash": request["content_hash"],
            "reviewer": ctx.actor,
            "decision": decision,
            "decided_at": ctx.now,
        }
    )
    request["status"] = next_status
    return next_status


def send_request(ctx: CommandContext) -> dict[str, Any]:
    """Record simulated receipt by the mock payer and start any payer decision clock."""
    state, now, rule = ctx.state, ctx.now, ctx.rule
    request = find_item(state["requests"], "request_id", ctx.params["request_id"])
    claim = find_item(state["claims"], "claim_id", request["claim_id"])
    require(request["status"] == RequestStatus.APPROVED, "Send requires an approved, unsent request.")
    ensure_ready(state, claim, request["type"])
    _require_matching_approval(state, request)

    request.update(
        status=RequestStatus.SENT,
        sent_at=now,
        idempotency_key=f"{state['case_id']}:{request['request_id']}:v{request['content_version']}",
    )
    effective = request["effective_type"]
    claim["status"] = PENDING_STATUS[effective]
    claim["requested_paise"] = request["payload"]["amount_paise"]
    if effective in CASHLESS_REQUESTS:
        discharge = effective == RequestType.DISCHARGE_AUTH
        kind = DeadlineType.DISCHARGE_AUTH if discharge else DeadlineType.CASHLESS_DECISION
        minutes = rule["discharge_minutes"] if discharge else rule["cashless_minutes"]
        open_deadline(
            state, kind, request["root_request_id"], now, shift(now, minutes=minutes), Party.PAYER, rule
        )
    if effective == RequestType.CLAIM_SUBMISSION:
        complete_deadlines(
            state,
            claim["claim_id"],
            now,
            {DeadlineType.REIMBURSEMENT_SUBMISSION, DeadlineType.PRE_POST_SUBMISSION},
        )
    if request["reply_to"]:
        complete_deadlines(state, request["reply_to"], now, {DeadlineType.QUERY_RESPONSE})
    return {"status": RequestStatus.SENT, "idempotency_key": request["idempotency_key"]}


def _require_matching_approval(state: CaseState, request: JsonObject) -> None:
    approvals = [a for a in state["approvals"] if a["request_id"] == request["request_id"]]
    require(
        bool(approvals)
        and approvals[-1]["decision"] == ApprovalDecision.APPROVE
        and approvals[-1]["content_version"] == request["content_version"]
        and approvals[-1]["content_hash"] == request["content_hash"] == digest(request["payload"]),
        "Approval does not match the current draft.",
    )
    require(
        request["payload"]["evidence_version"] == state["evidence_version"],
        "Evidence changed; edit the draft and review again.",
    )
