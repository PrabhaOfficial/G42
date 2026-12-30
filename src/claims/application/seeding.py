"""Build the working database from the static mock fixture (copy plus derivation)."""

from typing import Any

from claims.application.audit import append_event
from claims.config import SCHEMA_VERSION
from claims.domain.assessment import new_case_state
from claims.domain.clock import normalize_timestamp
from claims.domain.constants import Role
from claims.domain.errors import require
from claims.domain.hashing import digest
from claims.domain.types import Database, JsonObject

SCENARIO_FIELDS = frozenset({"facts", "now", "title"})
SEED_KEY = "seed"


def build_working_database(fixture: JsonObject) -> Database:
    require(isinstance(fixture.get("scenarios"), dict), "Seed scenarios must be an object.")
    reference = fixture["reference"]
    data: Database = {
        "schema_version": SCHEMA_VERSION,
        "reference": reference,
        "reference_hash": digest(reference),
        "scenarios": fixture["scenarios"],
        "cases": {},
    }
    for case_id, scenario in fixture["scenarios"].items():
        _validate_scenario(case_id, scenario)
        state = new_case_state(scenario["facts"], reference, scenario["now"])
        record: JsonObject = {"events": [], "state": {}}
        append_event(
            record,
            state,
            "CASE_CREATED",
            Role.SYSTEM,
            normalize_timestamp(scenario["now"]),
            SEED_KEY,
            digest(scenario["facts"]),
            case_id,
        )
        data["cases"][case_id] = record
    return data


def _validate_scenario(case_id: str, scenario: Any) -> None:
    require(
        isinstance(scenario, dict) and scenario.keys() == SCENARIO_FIELDS, f"Malformed scenario: {case_id}"
    )
    require(
        isinstance(scenario["facts"], dict) and "case_id" in scenario["facts"],
        f"Missing scenario facts: {case_id}",
    )
    require(scenario["facts"]["case_id"] == case_id, "Scenario ID mismatch.")
