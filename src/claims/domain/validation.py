"""Input validation for reference data, case facts and primitive values."""

from typing import Any, Final

from claims.domain.clock import normalize_timestamp, parse_date
from claims.domain.constants import AdmissionType, ClaimMode, Role
from claims.domain.errors import require
from claims.domain.types import Facts, Reference

_ID_CHARS: Final = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")

RULE_FIELDS: Final = (
    "pre_days",
    "post_days",
    "submission_days",
    "supplementary_days",
    "cashless_minutes",
    "discharge_minutes",
    "warning_minutes",
    "query_days",
    "planned_notice_hours",
    "emergency_notice_hours",
)
POLICY_FIELDS: Final = frozenset({"rule_set_id", "start_date", "end_date", "members", "network"})
IDENTITY_FACTS: Final = ("case_id", "patient_id", "policy_id", "hospital_id")
TIMESTAMP_FACTS: Final = ("planned_admission_at", "admitted_at", "discharged_at", "intimated_at")
ENCOUNTER_EVENT_FACTS: Final = frozenset({"admitted_at", "discharged_at", "intimated_at"})
FACT_FIELDS: Final = frozenset(
    {
        *IDENTITY_FACTS,
        *TIMESTAMP_FACTS,
        "mode",
        "admission_type",
        "advised_on",
        "estimate_paise",
        "expenses",
    }
)
EXPENSE_FIELDS: Final = frozenset({"expense_id", "service_date", "amount_paise", "description"})


def validate_identifier(value: Any) -> str:
    require(
        isinstance(value, str) and 1 <= len(value) <= 80 and set(value) <= _ID_CHARS,
        "IDs must contain 1-80 letters, digits, underscores or hyphens.",
    )
    return value


def validate_paise(value: Any) -> int:
    """Money is always a non-negative integer count of paise (never float rupees)."""
    require(type(value) is int and value >= 0, "Money must be a non-negative integer in paise.")
    return value


def require_text(value: Any, message: str) -> str:
    require(isinstance(value, str) and bool(value.strip()), message)
    return value


def validate_reference(ref: Any) -> None:
    require(isinstance(ref, dict), "Reference data must be an object.")
    for key in ("users", "policies", "hospitals", "rules"):
        require(isinstance(ref.get(key), dict) and bool(ref[key]), f"Missing reference {key}.")
    for role in ref["users"].values():
        require(isinstance(role, str) and role in Role.__members__, "Unknown user role.")
    for rule in ref["rules"].values():
        require(isinstance(rule, dict), "Rule set must be an object.")
        for key in RULE_FIELDS:
            require(type(rule.get(key)) is int and rule[key] >= 0, f"Invalid rule: {key}")
        require(isinstance(rule.get("source"), str) and bool(rule["source"]), "Rules need a source.")
    patients = ref.get("patients", {})
    require(isinstance(patients, dict), "Reference patients must be an object.")
    for directory in (patients, ref["hospitals"]):
        for entry in directory.values():
            require(
                isinstance(entry, dict) and isinstance(entry.get("name"), str) and bool(entry["name"]),
                "Patients and hospitals need a display name.",
            )
    for policy in ref["policies"].values():
        _validate_policy(policy, ref)


def _validate_policy(policy: Any, ref: Reference) -> None:
    require(isinstance(policy, dict), "Policy must be an object.")
    require(
        policy.keys() >= POLICY_FIELDS, "Policy requires rule_set_id, start_date, end_date, members, network."
    )
    require(
        isinstance(policy["rule_set_id"], str) and policy["rule_set_id"] in ref["rules"],
        "Unknown policy rule set.",
    )
    require(parse_date(policy["start_date"]) <= parse_date(policy["end_date"]), "Policy dates are reversed.")
    require(isinstance(policy.get("members"), dict), "Policy members must be an object.")
    for start in policy["members"].values():
        parse_date(start)
    require(isinstance(policy.get("network"), list), "Policy network must be a list.")
    require(
        all(isinstance(h, str) and h in ref["hospitals"] for h in policy["network"]),
        "Unknown network hospital.",
    )


def validate_facts(facts: Any, ref: Reference) -> Facts:
    """Return a copy of ``facts`` with timestamps normalized to UTC; refuse anything ambiguous."""
    require(isinstance(facts, dict), "Case facts must be a JSON object.")
    unknown = facts.keys() - FACT_FIELDS
    require(not unknown, f"Unknown facts: {sorted(unknown)}")
    for key in IDENTITY_FACTS:
        require(key in facts, f"Missing {key}")
        validate_identifier(facts[key])
    require(facts["policy_id"] in ref["policies"], "Unknown policy.")
    require(facts["hospital_id"] in ref["hospitals"], "Unknown hospital.")
    require(
        isinstance(facts.get("mode"), str) and facts["mode"] in ClaimMode.__members__, "Unknown claim mode."
    )
    require(
        isinstance(facts.get("admission_type"), str) and facts["admission_type"] in AdmissionType.__members__,
        "Unknown admission type.",
    )
    validate_paise(facts.get("estimate_paise"))
    result = dict(facts)
    for key in TIMESTAMP_FACTS:
        result[key] = normalize_timestamp(facts[key]) if facts.get(key) is not None else None
    if facts.get("advised_on") is not None:
        parse_date(facts["advised_on"])
    result["expenses"] = _validate_expenses(facts.get("expenses", []))
    return result


def _validate_expenses(expenses: Any) -> list[Any]:
    require(isinstance(expenses, list), "Expenses must be a list.")
    seen: set[str] = set()
    for expense in expenses:
        require(isinstance(expense, dict), "Expense must be an object.")
        require(
            set(expense) == EXPENSE_FIELDS,
            "Expense needs expense_id, service_date, amount_paise and description only.",
        )
        validate_identifier(expense["expense_id"])
        require(expense["expense_id"] not in seen, "Duplicate expense ID.")
        seen.add(expense["expense_id"])
        parse_date(expense["service_date"])
        require(validate_paise(expense["amount_paise"]) > 0, "Expense must be positive.")
        require_text(expense["description"], "Expense description is required.")
    return expenses
