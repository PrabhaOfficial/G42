"""Staff decisions on whole claims: close a finished claim, or convert denied cashless."""

from claims.application.context import CommandContext
from claims.domain.assessment import open_submission_deadline
from claims.domain.case_state import find_item, new_claim
from claims.domain.constants import (
    FINISHED_CLAIM_STATUSES,
    TERMINAL_CLAIM_STATUSES,
    ClaimId,
    ClaimKind,
    ClaimMode,
    ClaimStatus,
    DeadlineType,
)
from claims.domain.errors import require
from claims.domain.types import JsonObject
from claims.domain.validation import require_text


def _claim_with_reason(ctx: CommandContext) -> tuple[JsonObject, str]:
    claim = find_item(ctx.state["claims"], "claim_id", ctx.params["claim_id"])
    return claim, require_text(ctx.params.get("reason"), "Staff reason required.")


def close_claim(ctx: CommandContext) -> str:
    claim, reason = _claim_with_reason(ctx)
    require(
        claim["status"] in TERMINAL_CLAIM_STATUSES - FINISHED_CLAIM_STATUSES,
        "Only terminal claims can be closed.",
    )
    claim.update(status=ClaimStatus.CLOSED, closure_reason=reason)
    return ClaimStatus.CLOSED


def convert_to_reimbursement(ctx: CommandContext) -> str:
    """Keep the denied cashless claim for audit and open a linked reimbursement claim."""
    state = ctx.state
    claim, reason = _claim_with_reason(ctx)
    require(
        claim["kind"] == ClaimKind.MAIN_CASHLESS and claim["status"] == ClaimStatus.PREAUTH_DENIED,
        "Only denied cashless pre-auth can be converted by staff.",
    )
    require(
        not any(c["kind"] == ClaimKind.MAIN_REIMBURSEMENT for c in state["claims"]),
        "A reimbursement claim already exists.",
    )
    claim.update(status=ClaimStatus.CONVERTED_TO_REIMBURSEMENT, conversion_reason=reason)
    state["path"] = ClaimMode.REIMBURSEMENT
    state["facts"]["mode"] = ClaimMode.REIMBURSEMENT
    state["evidence_version"] += 1
    state["claims"].append(
        new_claim(
            ClaimId.REIMBURSEMENT,
            ClaimKind.MAIN_REIMBURSEMENT,
            ClaimStatus.COLLECTING,
            converted_from=claim["claim_id"],
        )
    )
    for expense in state["expenses"]:
        if expense["claim_id"] == claim["claim_id"]:
            expense["claim_id"] = ClaimId.REIMBURSEMENT
    if state["facts"].get("discharged_at"):
        open_submission_deadline(
            state,
            DeadlineType.REIMBURSEMENT_SUBMISSION,
            ClaimId.REIMBURSEMENT,
            state["facts"]["discharged_at"],
            ctx.rule,
        )
    return ClaimStatus.CONVERTED_TO_REIMBURSEMENT
