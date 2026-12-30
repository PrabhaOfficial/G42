"""Time handling: persist UTC, calculate calendar days in IST, present IST at the edges."""

from datetime import UTC, date, datetime, time, timedelta, timezone

from claims.domain.errors import DomainError, require

UTC = UTC
# Fixed offset avoids depending on an OS/tzdata timezone database; India has no DST.
IST = timezone(timedelta(hours=5, minutes=30), "IST")


def parse_timestamp(value: str) -> datetime:
    """Parse an ISO-8601 timestamp that carries ``Z`` or an explicit offset; return it in UTC."""
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, TypeError, AttributeError) as exc:
        raise DomainError(f"Invalid timestamp: {value!r}") from exc
    require(result.tzinfo is not None, "Timestamps require Z or an explicit UTC offset.")
    return result.astimezone(UTC)


def format_utc(value: datetime) -> str:
    require(value.tzinfo is not None, "Clock must be timezone-aware.")
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def normalize_timestamp(value: str) -> str:
    return format_utc(parse_timestamp(value))


def shift(value: str, *, minutes: int = 0, hours: int = 0) -> str:
    return format_utc(parse_timestamp(value) + timedelta(minutes=minutes, hours=hours))


def parse_date(value: str) -> date:
    try:
        result = date.fromisoformat(value)
        require(result.isoformat() == value, "Dates must use YYYY-MM-DD.")
        return result
    except (ValueError, TypeError) as exc:
        raise DomainError(f"Invalid calendar date: {value!r}") from exc


def ist_date(value: str) -> date:
    """The Indian calendar date of a stored UTC timestamp."""
    return parse_timestamp(value).astimezone(IST).date()


def end_of_ist_day(day: date) -> str:
    """23:59:59 IST on ``day``, as a UTC timestamp."""
    return format_utc(datetime.combine(day, time(23, 59, 59), IST))


def to_ist_display(value: str) -> str:
    return parse_timestamp(value).astimezone(IST).strftime("%d %b %Y, %H:%M:%S IST")


class Clock:
    """Source of "now". A fixed value makes demos and tests reproducible."""

    def __init__(self, fixed: str | None = None) -> None:
        self._fixed = normalize_timestamp(fixed) if fixed else None

    def set(self, value: str) -> None:
        self._fixed = normalize_timestamp(value)

    def now(self) -> str:
        return self._fixed or format_utc(datetime.now(UTC))
