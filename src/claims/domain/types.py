"""Shared type aliases.

Case state is persisted as plain JSON objects; the aliases document intent without forcing
a second (dataclass) representation that would need mapping on every read and write.
"""

from typing import Any, TypeAlias

JsonObject: TypeAlias = dict[str, Any]
CaseState: TypeAlias = JsonObject
CaseRecord: TypeAlias = JsonObject
Reference: TypeAlias = JsonObject
RuleSet: TypeAlias = JsonObject
Facts: TypeAlias = JsonObject
Database: TypeAlias = JsonObject
