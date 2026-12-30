"""Derive claims, expense timing and deadlines from case facts."""

from datetime import timedelta
from typing import Any

from claims.domain.case_state import encounter_id, new_claim, raise_issue, resolve, rule_for
from claims.domain.clock import end_of_ist_day, ist_date, normalize_timestamp, shift
from claims.domain.constants import (
    REVIEW_TIMINGS,
    WINDOW_TIMINGS,
    AdmissionType,
    ClaimId,
    ClaimKind,
    ClaimMode,
    ClaimStatus,
    DeadlineType,
    ExpenseRelation,
    ExpenseTiming,
    Party,
    Severity,
)
from claims.domain.deadlines import complete_deadlines, open_deadline
from claims.domain.routing import classify_expense_timing, classify_path
from claims.domain.types import CaseState, Facts, JsonObject, Reference, RuleSet
from claims.domain.validation import validate_facts

FACTS_SUBJECT = "facts"


def new_case_state(facts: Facts, ref: Reference, now: str) -> CaseState:
    now = normalize_timestamp(now)
    facts = validate_facts(facts, ref)
    state: CaseState = {
        "case_id": facts["case_id"],
        "facts": facts,
        "claims": [],
        "expenses": [],
        "requests": [],
        "responses": [],
        "approvals": [],
        "documents": [],
        "deadlines": [],
        "issues": [],
        "evidence_version": 1,
        "created_at": now,
        "version": 0,
    }
    assess_case(state, ref, now)
    return state


def expense_record(expense: JsonObject, timing: ExpenseTiming, state: CaseState) -> JsonObject:
    return {
        **expense,
        "encounter_id": encounter_id(state["case_id"]),
        "timing": timing,
        "relation": ExpenseRelation.PROPOSED,
        "excluded": False,
        "claim_id": None,
        "rule_set_id": state["rule_set_id"],
    }


def supplementary_claim() -> JsonObject:
    return new_claim(ClaimId.PREPOST, ClaimKind.SUPPLEMENTARY_PRE_POST, ClaimStatus.COLLECTING)


def open_submission_deadline(
    state: CaseState, kind: DeadlineType, claim_id: str, discharged_at: str, rule: RuleSet
) -> None:
    """Patient submission window counted in IST calendar days from discharge."""
    days = (
        rule["submission_days"]
        if kind == DeadlineType.REIMBURSEMENT_SUBMISSION
        else rule["post_days"] + rule["supplementary_days"]
    )
    due = end_of_ist_day(ist_date(discharged_at) + timedelta(days=days))
    open_deadline(state, kind, claim_id, discharged_at, due, Party.PATIENT, rule)


def assess_case(state: CaseState, ref: Reference, now: str) -> None:
    """Rebuild the derived parts of a not-yet-submitted case from its facts."""
    facts = state["facts"]
    path, problems = classify_path(facts, ref)
    state["path"] = path
    # Re-derive fact issues on every assessment, keeping resolved ones for history.
    for old in state["issues"]:
        if old["subject"] == FACTS_SUBJECT:
            resolve(old, now, "Re-evaluated facts")
    for code, message in problems:
        raise_issue(state, code, message, Severity.BLOCKING, FACTS_SUBJECT)

    rule = rule_for(state, ref)
    state["rule_set_id"] = ref["policies"][facts["policy_id"]]["rule_set_id"]
    state["rule_source"] = rule["source"]
    state["claims"] = _main_claims(path)
    state["expenses"] = []
    for expense in facts["expenses"]:
        timing = classify_expense_timing(facts, expense["service_date"], rule)
        state["expenses"].append(expense_record(expense, timing, state))
        if timing in REVIEW_TIMINGS:
            raise_issue(
                state,
                timing,
                f"Expense {expense['expense_id']} needs staff review.",
                subject=expense["expense_id"],
            )
    if any(e["timing"] in WINDOW_TIMINGS for e in state["expenses"]):
        state["claims"].append(supplementary_claim())

    state["deadlines"] = []
    if problems:
        return
    if facts.get("discharged_at"):
        _open_claim_submission_deadlines(state, facts["discharged_at"], rule)
    admission = facts.get("admitted_at") or facts.get("planned_admission_at")
    if admission:
        _open_intimation_deadline(state, facts, admission, now, rule)


def _main_claims(path: ClaimMode) -> list[Any]:
    if path == ClaimMode.CASHLESS:
        return [new_claim(ClaimId.MAIN, ClaimKind.MAIN_CASHLESS, ClaimStatus.PREAUTH_DRAFT)]
    if path == ClaimMode.REIMBURSEMENT:
        return [new_claim(ClaimId.MAIN, ClaimKind.MAIN_REIMBURSEMENT, ClaimStatus.COLLECTING)]
    return []


def _open_claim_submission_deadlines(state: CaseState, discharged_at: str, rule: RuleSet) -> None:
    for claim in state["claims"]:
        if claim["kind"] == ClaimKind.MAIN_REIMBURSEMENT:
            open_submission_deadline(
                state, DeadlineType.REIMBURSEMENT_SUBMISSION, claim["claim_id"], discharged_at, rule
            )
        elif claim["kind"] == ClaimKind.SUPPLEMENTARY_PRE_POST:
            open_submission_deadline(
                state, DeadlineType.PRE_POST_SUBMISSION, claim["claim_id"], discharged_at, rule
            )


def _open_intimation_deadline(
    state: CaseState, facts: Facts, admission: str, now: str, rule: RuleSet
) -> None:
    # Planned admissions are intimated before admission; emergencies within hours after.
    hours = (
        -rule["planned_notice_hours"]
        if facts["admission_type"] == AdmissionType.PLANNED
        else rule["emergency_notice_hours"]
    )
    open_deadline(
        state, DeadlineType.INTIMATION, ClaimId.MAIN, now, shift(admission, hours=hours), Party.PATIENT, rule
    )
    if facts.get("intimated_at"):
        complete_deadlines(state, ClaimId.MAIN, facts["intimated_at"], {DeadlineType.INTIMATION})
