"""UI formatting: exact INR amounts and IST inputs/display, never storage mutations."""

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import streamlit as st

from claims.domain.clock import IST, format_utc, parse_timestamp, to_ist_display
from claims.domain.errors import DomainError, require


def money(value: int) -> str:
    whole, fraction = divmod(value, 100)
    digits = str(whole)
    groups = [digits[-3:]]
    digits = digits[:-3]
    while digits:
        groups.insert(0, digits[-2:])
        digits = digits[:-2]
    return f"INR {','.join(groups)}.{fraction:02d}"


def paise_input(value: str) -> int:
    try:
        amount = Decimal(value.strip())
    except InvalidOperation as exc:
        raise DomainError("Enter a valid INR amount, for example 1250.50.") from exc
    require(amount.is_finite() and amount >= 0, "Amount must be finite and non-negative.")
    require(amount <= Decimal("999999999999.99"), "Amount exceeds the UI limit of INR 999999999999.99.")
    paise = amount * 100
    require(paise == paise.to_integral_value(), "Use at most two decimal places for INR.")
    return int(paise)


def amount_input(value: int) -> str:
    return f"{value // 100}.{value % 100:02d}"


def timestamp_input(value: str | None) -> str:
    return parse_timestamp(value).astimezone(IST).replace(tzinfo=None).isoformat(sep=" ") if value else ""


def timestamp_value(value: str) -> str | None:
    if not value.strip():
        return None
    try:
        pattern = "%Y-%m-%d %H:%M:%S.%f" if "." in value else "%Y-%m-%d %H:%M:%S"
        result = datetime.strptime(value.strip(), pattern)
    except ValueError as exc:
        raise DomainError(
            "Use YYYY-MM-DD HH:MM:SS for IST timestamps, or leave an unknown time blank."
        ) from exc
    return format_utc(result.replace(tzinfo=IST))


def label(value: str) -> str:
    return value.replace("_", " ").capitalize()


def named(directory: dict[str, Any], item_id: str) -> str:
    """Show a reference ID with its fictional display name, e.g. ``Surya (PAT-SURYA)``."""
    name = directory.get(item_id, {}).get("name")
    return f"{name} ({item_id})" if name else item_id


def cell(key: str, value: Any) -> str:
    if value is None:
        return "-"
    if key.endswith("_paise"):
        return money(value)
    if key.endswith("_at"):
        return to_ist_display(value)
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value)


def table(
    records: list[dict[str, Any]], fields: dict[str, str], empty: str = "Nothing recorded yet."
) -> None:
    if not records:
        st.caption(empty)
        return
    rows = [{title: cell(key, record.get(key)) for key, title in fields.items()} for record in records]
    st.dataframe(rows, hide_index=True, width="stretch", height=min(280, 38 + 34 * len(rows)))
