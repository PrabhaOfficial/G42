"""Hash-chained, snapshot-based event log per case.

Every event stores the full resulting state. That is verbose but simple to reason about
for a small teaching dataset; it is not a tamper-proof audit store.
"""

from copy import deepcopy
from typing import Any

from claims.domain.case_state import summarize
from claims.domain.errors import require
from claims.domain.hashing import digest
from claims.domain.types import CaseRecord, CaseState

EVENT_FIELDS = frozenset(
    {"snapshot", "hash", "previous_hash", "key", "command_hash", "result", "error", "occurred_at"}
)


def append_event(
    record: CaseRecord,
    state: CaseState,
    action: str,
    actor: str,
    now: str,
    key: str,
    command_hash: str,
    result: Any,
    error: str | None = None,
) -> None:
    state["version"] = len(record["events"]) + 1
    state["summary_status"] = summarize(state)
    event = {
        "event_id": f"EVT-{state['version']:06d}",
        "occurred_at": now,
        "actor": actor,
        "action": action,
        "key": key,
        "command_hash": command_hash,
        "result": result,
        "error": error,
        "previous_hash": record["events"][-1]["hash"] if record["events"] else None,
        "snapshot": deepcopy(state),
    }
    event["hash"] = digest(event)
    record["events"].append(event)
    record["state"] = state


def replay(record: CaseRecord) -> CaseState:
    """Verify the hash chain and version sequence, then return the reconstructed state."""
    require(isinstance(record, dict), "Case record must be an object.")
    require(isinstance(record.get("events"), list) and bool(record["events"]), "Missing case event log.")
    previous = None
    for version, event in enumerate(record["events"], 1):
        require(isinstance(event, dict) and event.keys() >= EVENT_FIELDS, "Malformed case event.")
        require(
            isinstance(event["snapshot"], dict) and "version" in event["snapshot"],
            "Malformed event snapshot.",
        )
        body = {k: v for k, v in event.items() if k != "hash"}
        require(
            event.get("hash") == digest(body) and event.get("previous_hash") == previous,
            "Event integrity check failed; working data was not changed.",
        )
        require(event["snapshot"]["version"] == version, "Invalid event sequence.")
        previous = event["hash"]
    state: CaseState = deepcopy(record["events"][-1]["snapshot"])
    return state


def verified_state(record: CaseRecord) -> CaseState:
    """Replay and require the stored projection to match the audit history."""
    state = replay(record)
    require(state == record["state"], "Current state differs from its audit history.")
    return state
