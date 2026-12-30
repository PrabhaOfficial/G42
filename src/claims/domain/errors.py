"""The single error type used for refused input and refused workflow transitions."""


class DomainError(ValueError):
    """An invalid input or refused workflow operation."""


class NotFoundError(DomainError):
    """The requested case does not exist."""


def require(condition: bool, message: str) -> None:
    """Raise :class:`DomainError` with ``message`` unless ``condition`` holds."""
    if not condition:
        raise DomainError(message)
