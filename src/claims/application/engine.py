"""Application facade used by the CLI, UI and later by agents and an API.

Each mutating command runs inside one locked JSON transaction:
verify history -> idempotency check -> permission check -> handler -> append audit event.
"""

from copy import deepcopy
from typing import Any

from claims.application.audit import append_event, replay, verified_state
from claims.application.commands import COMMANDS
from claims.application.context import CommandContext
from claims.application.ports import CaseStore
from claims.application.seeding import build_working_database
from claims.domain.assessment import new_case_state
from claims.domain.case_state import raise_issue, rule_for
from claims.domain.clock import Clock, parse_timestamp
from claims.domain.constants import STAFF_ROLES, IssueCode
from claims.domain.errors import DomainError, NotFoundError, require
from claims.domain.hashing import digest
from claims.domain.types import CaseRecord, CaseState, Database
from claims.domain.validation import validate_facts, validate_identifier

CASE_CREATED = "CASE_CREATED"
COMMAND_REJECTED = "COMMAND_REJECTED"


class ClaimEngine:
    def __init__(self, store: CaseStore, clock: Clock | None = None) -> None:
        self.store = store
        self.clock = clock or Clock()

    # ----- lifecycle -------------------------------------------------------------------------

    def initialize(self, reset: bool = False) -> bool:
        """Create working data from fixtures; preserve existing data unless ``reset``."""
        return self.store.initialize(build_working_database, reset)

    def create(self, facts: dict[str, Any], actor: str, key: str) -> str:
        validate_identifier(key)
        with self.store.transaction() as data:
            require(data["reference"]["users"].get(actor) in STAFF_ROLES, "Only staff can create cases.")
            facts = validate_facts(facts, data["reference"])
            case_id: str = facts["case_id"]
            if case_id in data["cases"]:
                existing = data["cases"][case_id]
                verified_state(existing)
                first = existing["events"][0]
                require(
                    first["key"] == key and first["command_hash"] == digest(facts),
                    "Case already exists with different creation input/key.",
                )
                return case_id
            now = self.clock.now()
            state = new_case_state(facts, data["reference"], now)
            record: CaseRecord = {"events": [], "state": {}}
            append_event(record, state, CASE_CREATED, actor, now, key, digest(facts), case_id)
            data["cases"][case_id] = record
        return case_id

    # ----- queries ---------------------------------------------------------------------------

    def get(self, case_id: str) -> CaseState:
        return deepcopy(verified_state(self._record(self.store.load(), case_id)))

    def list_cases(self) -> list[dict[str, Any]]:
        cases = []
        for case_id in self.store.load()["cases"]:
            state = self.get(case_id)
            cases.append({"case_id": case_id, "path": state["path"], "status": state["summary_status"]})
        return cases

    def list_scenarios(self) -> list[dict[str, Any]]:
        scenarios = self.store.load()["scenarios"]
        return [{"case_id": k, "title": v["title"], "now": v["now"]} for k, v in scenarios.items()]

    def reference_data(self) -> dict[str, Any]:
        """Read-only copy for presentation of demo users, policies and rule sets."""
        return deepcopy(self.store.load()["reference"])

    def history(self, case_id: str) -> list[dict[str, Any]]:
        self.get(case_id)
        events = self._record(self.store.load(), case_id)["events"]
        return [{k: v for k, v in event.items() if k != "snapshot"} for event in events]

    def verify_replay(self, case_id: str) -> dict[str, Any]:
        record = self._record(self.store.load(), case_id)
        require(replay(record) == record["state"], "Replay differs from stored state.")
        return {"status": "MATCH", "events": len(record["events"])}

    # ----- commands --------------------------------------------------------------------------

    def execute(self, case_id: str, action: str, actor: str, key: str, **params: Any) -> Any:
        """Run one command idempotently. Refusals are audited, then re-raised."""
        validate_identifier(key)
        require(action in COMMANDS, f"Unknown command: {action}")
        spec = COMMANDS[action]
        command_hash = digest({"action": action, "actor": actor, "params": params})
        error: str | None = None
        result: Any = None
        with self.store.transaction() as data:
            record = self._record(data, case_id)
            original = verified_state(record)
            prior = next((e for e in record["events"] if e["key"] == key), None)
            if prior:
                require(prior["command_hash"] == command_hash, "Idempotency key reused with different input.")
                if prior["error"]:
                    raise DomainError(prior["error"])
                return deepcopy(prior["result"])
            now = self.clock.now()
            require(
                parse_timestamp(now) >= parse_timestamp(record["events"][-1]["occurred_at"]),
                "Clock cannot move backwards within a case.",
            )
            state = deepcopy(original)
            try:
                require(
                    data["reference"]["users"].get(actor) in spec.roles, f"Role not permitted for {action}."
                )
                spec.validate(action, params)
                context = CommandContext(
                    state=state,
                    reference=data["reference"],
                    scenarios=data["scenarios"],
                    rule=rule_for(state, data["reference"]),
                    actor=actor,
                    now=now,
                    params=params,
                )
                result = spec.handler(context)
            except DomainError as exc:
                error = str(exc)
                state = original
                raise_issue(state, IssueCode.COMMAND_REJECTED, f"{action}: {error}", subject=key)
            append_event(
                record,
                state,
                action if not error else COMMAND_REJECTED,
                actor,
                now,
                key,
                command_hash,
                result,
                error,
            )
        if error:
            raise DomainError(error)
        return result

    @staticmethod
    def _record(data: Database, case_id: str) -> CaseRecord:
        if case_id not in data["cases"]:
            raise NotFoundError(f"Unknown case: {case_id}")
        record: CaseRecord = data["cases"][case_id]
        return record
