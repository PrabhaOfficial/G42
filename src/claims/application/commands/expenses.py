"""Bills and receipts: add, then have staff confirm or exclude each one."""

from copy import deepcopy

from claims.application.context import CommandContext
from claims.domain.assessment import expense_record, open_submission_deadline, supplementary_claim
from claims.domain.case_state import (
    encounter_id,
    find_item,
    has_claim,
    has_submitted_request,
    raise_issue,
    resolve,
)
from claims.domain.constants import (
    CLAIMABLE_TIMINGS,
    REVIEW_TIMINGS,
    WINDOW_TIMINGS,
    ClaimId,
    DeadlineType,
    ExpenseRelation,
    ReviewDecision,
)
from claims.domain.errors import require
from claims.domain.routing import classify_expense_timing
from claims.domain.types import CaseState
from claims.domain.validation import require_text, validate_facts


def target_claim(state: CaseState, timing: str) -> ClaimId:
    """Pre/post bills go to the supplementary claim; others to the (possibly converted) main claim."""
    if timing in WINDOW_TIMINGS:
        return ClaimId.PREPOST
    return ClaimId.REIMBURSEMENT if has_claim(state, ClaimId.REIMBURSEMENT) else ClaimId.MAIN


def add_expense(ctx: CommandContext) -> str:
    state = ctx.state
    facts = validate_facts(
        {**state["facts"], "expenses": [*state["facts"]["expenses"], ctx.params["expense"]]}, ctx.reference
    )
    expense = deepcopy(facts["expenses"][-1])
    timing = classify_expense_timing(facts, expense["service_date"], ctx.rule)
    target = target_claim(state, timing)
    require(
        not has_submitted_request(state, {target}), "Cannot add expenses to a previously submitted claim."
    )
    if target == ClaimId.PREPOST and not has_claim(state, target):
        state["claims"].append(supplementary_claim())
        if facts.get("discharged_at"):
            open_submission_deadline(
                state, DeadlineType.PRE_POST_SUBMISSION, target, facts["discharged_at"], ctx.rule
            )
    state["facts"] = facts
    state["expenses"].append(expense_record(expense, timing, state))
    if timing in REVIEW_TIMINGS:
        raise_issue(state, timing, "New expense requires staff review.", subject=expense["expense_id"])
    state["evidence_version"] += 1
    expense_id: str = expense["expense_id"]
    return expense_id


def review_expense(ctx: CommandContext) -> str:
    state, params = ctx.state, ctx.params
    expense = find_item(state["expenses"], "expense_id", params["expense_id"])
    target = target_claim(state, expense["timing"])
    require(
        not has_submitted_request(state, {target, expense["claim_id"]}),
        "Expense is frozen after its claim is sent.",
    )
    require(params["decision"] in ReviewDecision.__members__, "Choose CONFIRM or EXCLUDE.")
    reason = require_text(params.get("reason"), "Review reason required.")
    confirmed = params["decision"] == ReviewDecision.CONFIRM
    if confirmed:
        require(
            expense["timing"] in CLAIMABLE_TIMINGS,
            "Cannot confirm an outside-window or undetermined expense.",
        )
        find_item(state["claims"], "claim_id", target)
    expense.update(
        relation=ExpenseRelation.STAFF_CONFIRMED if confirmed else ExpenseRelation.STAFF_REJECTED,
        excluded=not confirmed,
        encounter_id=encounter_id(state["case_id"]) if confirmed else None,
        claim_id=target if confirmed else None,
        reviewer=ctx.actor,
        reason=reason,
    )
    state["evidence_version"] += 1
    for issue in state["issues"]:
        if issue["subject"] == expense["expense_id"]:
            resolve(issue, ctx.now, reason)
    expense_id: str = expense["expense_id"]
    return expense_id
