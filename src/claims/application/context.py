"""Everything a command handler may read or change, passed as one object."""

from dataclasses import dataclass
from typing import Any

from claims.domain.types import CaseState, JsonObject, Reference, RuleSet


@dataclass(slots=True)
class CommandContext:
    state: CaseState  # Working copy; discarded if the handler raises.
    reference: Reference
    scenarios: JsonObject
    rule: RuleSet  # Rule set in force when the command started.
    actor: str
    now: str
    params: dict[str, Any]
