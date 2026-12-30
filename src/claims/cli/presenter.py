"""Output formatting. Only this boundary converts stored UTC timestamps to IST."""

import json
from typing import Any

from claims.domain.clock import to_ist_display
from claims.domain.errors import DomainError


def to_display(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: to_display(v) for k, v in value.items()}
    if isinstance(value, list):
        return [to_display(v) for v in value]
    if isinstance(value, str) and value.endswith("Z") and "T" in value:
        try:
            return to_ist_display(value)
        except DomainError:
            return value
    return value


def render(value: Any, raw: bool) -> str:
    return json.dumps(value if raw else to_display(value), indent=2)
