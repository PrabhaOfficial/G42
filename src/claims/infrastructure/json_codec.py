"""Strict JSON reading and canonical JSON writing."""

import json
from pathlib import Path
from typing import Any

from claims.domain.errors import DomainError, require
from claims.domain.types import JsonObject


def _unique_object(pairs: list[tuple[str, Any]]) -> JsonObject:
    result: JsonObject = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_constant(value: str) -> Any:
    raise DomainError(f"Non-finite JSON number is not allowed: {value}")


def read_json(path: Path) -> JsonObject:
    """Read a JSON object, refusing duplicate keys and NaN/Infinity."""
    try:
        value = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except (OSError, ValueError) as exc:
        raise DomainError(f"Cannot read {path}: {exc}. No automatic reset was performed.") from exc
    require(isinstance(value, dict), f"{path} must contain a JSON object.")
    result: JsonObject = value
    return result


def dump_json(data: Any) -> str:
    return json.dumps(data, indent=2, ensure_ascii=True, allow_nan=False) + "\n"
