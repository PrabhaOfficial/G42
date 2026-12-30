"""Request and response bodies. Domain rules stay in the engine; these only check shape."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

ID_PATTERN = r"^[A-Za-z0-9_-]+$"


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WriteRequest(Body):
    actor: str = Field(min_length=1, max_length=80, description="Demo role identity, e.g. desk")
    key: str = Field(
        min_length=1, max_length=80, pattern=ID_PATTERN, description="Idempotency key; reuse it to retry"
    )
    now: str | None = Field(
        default=None, description="Timezone-aware action time, e.g. 2026-03-10T03:00:00Z (default: now)"
    )


class CreateCaseRequest(WriteRequest):
    facts: dict[str, Any]


class CommandRequest(WriteRequest):
    params: dict[str, Any] = Field(default_factory=dict)


class DocumentReviewRequest(WriteRequest):
    accepted_fields: dict[str, Any] = Field(default_factory=dict)
    note: str | None = Field(default=None, max_length=500)
    doc_type: str | None = None


class InitializeRequest(Body):
    reset: bool = False
    confirm: bool = Field(default=False, description="Must be true when reset is true")


class InitializeResult(Body):
    changed: bool
    database: str


class Workspace(Body):
    database: str
    initialized: bool


class CaseSummary(Body):
    case_id: str
    path: str
    status: str


class Scenario(Body):
    case_id: str
    title: str
    now: str


class CreatedCase(Body):
    case_id: str


class ReplayResult(Body):
    status: str
    events: int


class CommandResult(Body):
    result: Any


class CommandInfo(Body):
    action: str
    required: list[str]
    optional: list[str]
    roles: list[str]
