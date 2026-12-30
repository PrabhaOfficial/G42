"""Encounter facts: correct before drafting; afterwards only record missing event times."""

from copy import deepcopy

from claims.application.context import CommandContext
from claims.domain.assessment import assess_case
from claims.domain.case_state import find_item, has_claim, has_submitted_request, resolve
from claims.domain.clock import parse_timestamp
from claims.domain.constants import REVIEW_TIMINGS, ClaimId, DeadlineType, ExpenseTiming, IssueCode
from claims.domain.deadlines import complete_deadlines
from claims.domain.errors import require
from claims.domain.routing import classify_path
from claims.domain.types import CaseState, Facts
from claims.domain.validation import ENCOUNTER_EVENT_FACTS, validate_facts

IMMUTABLE_FACTS = frozenset({"case_id", "patient_id"})


def update_facts(ctx: CommandContext) -> str:
    changes = ctx.params["changes"]
    require(isinstance(changes, dict), "changes must be an object.")
    require(not IMMUTABLE_FACTS & changes.keys(), "Case/patient identity is immutable.")
    facts = validate_facts({**ctx.state["facts"], **changes}, ctx.reference)
    if ctx.state["requests"]:
        _record_encounter_times(ctx, changes, facts)
    else:
        _correct_facts(ctx, facts)
    ctx.state["evidence_version"] += 1
    path: str = ctx.state["path"]
    return path


def _correct_facts(ctx: CommandContext, facts: Facts) -> None:
    """Before any draft, facts may change freely and everything derived is rebuilt."""
    state = ctx.state
    state["facts"] = facts
    for issue in state["issues"]:
        if issue["code"] in REVIEW_TIMINGS:
            resolve(issue, ctx.now, "Facts re-evaluated")
    assess_case(state, ctx.reference, ctx.now)


def _record_encounter_times(ctx: CommandContext, changes: dict[str, object], facts: Facts) -> None:
    """After drafting, add only previously missing past timestamps without moving submitted work."""
    state, now = ctx.state, ctx.now
    require(
        set(changes) <= ENCOUNTER_EVENT_FACTS,
        "After drafting, only missing admission/discharge/intimation times may be recorded.",
    )
    for field in changes:
        require(
            state["facts"].get(field) is None and facts[field] is not None,
            "Recorded dates cannot be overwritten after drafting.",
        )
        require(
            parse_timestamp(facts[field]) <= parse_timestamp(now), "Cannot record a future completed event."
        )
    path, problems = classify_path(facts, ctx.reference)
    require(not problems and path == state["path"], "New dates conflict with the existing claim path.")

    candidate = deepcopy(state)
    candidate["facts"] = facts
    assess_case(candidate, ctx.reference, now)
    _merge_expenses(state, candidate)
    state["facts"] = facts
    state["expenses"] = candidate["expenses"]
    for claim in candidate["claims"]:
        if not has_claim(state, claim["claim_id"]):
            state["claims"].append(claim)
    _merge_deadlines(state, candidate)
    if facts.get("intimated_at"):
        complete_deadlines(state, ClaimId.MAIN, facts["intimated_at"], {DeadlineType.INTIMATION})
    for issue in state["issues"]:
        if issue["code"] == IssueCode.UNDETERMINED and any(
            e["expense_id"] == issue["subject"] and e["timing"] != ExpenseTiming.UNDETERMINED
            for e in state["expenses"]
        ):
            resolve(issue, now, "Encounter dates recorded; expense still needs staff review.")


def _merge_expenses(state: CaseState, candidate: CaseState) -> None:
    """Keep review provenance where timing is unchanged; refuse to re-time submitted expenses."""
    for expense in candidate["expenses"]:
        old = find_item(state["expenses"], "expense_id", expense["expense_id"])
        if old["timing"] == expense["timing"]:
            expense.update(deepcopy(old))
        else:
            require(
                not old["claim_id"] or not has_submitted_request(state, {old["claim_id"]}),
                "Date update would change a submitted expense.",
            )


def _merge_deadlines(state: CaseState, candidate: CaseState) -> None:
    converted = has_claim(state, ClaimId.REIMBURSEMENT)
    for deadline in candidate["deadlines"]:
        if (
            converted
            and deadline["subject"] == ClaimId.MAIN
            and deadline["type"] == DeadlineType.REIMBURSEMENT_SUBMISSION
        ):
            deadline["subject"] = ClaimId.REIMBURSEMENT
        if not any(
            old["subject"] == deadline["subject"] and old["type"] == deadline["type"]
            for old in state["deadlines"]
        ):
            deadline["deadline_id"] = f"DL-{len(state['deadlines']) + 1:04d}"
            state["deadlines"].append(deadline)
