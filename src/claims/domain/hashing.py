"""Stable content hashing for approvals, idempotency and audit chains."""

import hashlib
import json


def digest(value: object) -> str:
    """SHA-256 of canonical JSON (sorted keys, no whitespace, no NaN)."""
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
