"""Claim-path routing and expense-window classification (deterministic, no guessing)."""

from datetime import timedelta
from typing import TypeAlias

from claims.domain.clock import ist_date, parse_date, parse_timestamp
from claims.domain.constants import ClaimMode, ExpenseTiming, IssueCode
from claims.domain.types import Facts, Reference, RuleSet

Problem: TypeAlias = tuple[IssueCode, str]


def classify_path(facts: Facts, ref: Reference) -> tuple[ClaimMode, list[Problem]]:
    """Return the requested path, or ``UNDETERMINED`` plus the blocking problems found."""
    problems: list[Problem] = []
    policy = ref["policies"][facts["policy_id"]]
    admission = facts.get("admitted_at") or facts.get("planned_admission_at")
    if not admission:
        problems.append(
            (
                IssueCode.MISSING_FACT,
                "Admission or planned admission date is missing; review OPD/unknown cases.",
            )
        )
    else:
        day = ist_date(admission)
        member_start = policy["members"].get(facts["patient_id"])
        covered = (
            parse_date(policy["start_date"]) <= day <= parse_date(policy["end_date"])
            and member_start
            and parse_date(member_start) <= day
        )
        if not covered:
            problems.append(
                (IssueCode.POLICY_INACTIVE, "Policy/member coverage is not active on the admission date.")
            )
        discharged = facts.get("discharged_at")
        if discharged and (
            not facts.get("admitted_at") or parse_timestamp(discharged) < parse_timestamp(admission)
        ):
            problems.append((IssueCode.DATE_CONFLICT, "Discharge must follow actual admission."))
        if facts.get("advised_on") and parse_date(facts["advised_on"]) > day:
            problems.append((IssueCode.DATE_CONFLICT, "Advice date follows admission."))
    if facts["mode"] == ClaimMode.UNDETERMINED:
        problems.append((IssueCode.PATH_UNCLEAR, "Staff must confirm cashless or reimbursement."))
    if facts["mode"] == ClaimMode.CASHLESS and facts["hospital_id"] not in policy["network"]:
        problems.append(
            (IssueCode.NOT_IN_NETWORK, "This mock policy allows cashless only at its listed hospitals.")
        )
    path = ClaimMode(facts["mode"]) if not problems else ClaimMode.UNDETERMINED
    return path, problems


def classify_expense_timing(facts: Facts, service_date: str, rule: RuleSet) -> ExpenseTiming:
    """Place an expense relative to the actual hospitalisation, using IST calendar days."""
    # A planned admission is not evidence that a hospitalisation actually happened.
    if not facts.get("admitted_at"):
        return ExpenseTiming.UNDETERMINED
    admission = ist_date(facts["admitted_at"])
    service = parse_date(service_date)
    if service < admission:
        in_window = service >= admission - timedelta(days=rule["pre_days"])
        return ExpenseTiming.PRE_HOSP if in_window else ExpenseTiming.OUTSIDE_WINDOW
    if not facts.get("discharged_at"):
        return ExpenseTiming.UNDETERMINED
    discharge = ist_date(facts["discharged_at"])
    if discharge < admission:
        return ExpenseTiming.UNDETERMINED
    if service <= discharge:
        return ExpenseTiming.INPATIENT
    in_window = service <= discharge + timedelta(days=rule["post_days"])
    return ExpenseTiming.POST_HOSP if in_window else ExpenseTiming.OUTSIDE_WINDOW
