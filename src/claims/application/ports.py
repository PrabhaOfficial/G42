"""Interfaces the application needs from infrastructure (dependency inversion)."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from claims.domain.types import Database, JsonObject


class CaseStore(Protocol):
    path: Path

    def load(self) -> Database: ...

    def transaction(self) -> AbstractContextManager[Database]: ...

    def initialize(self, builder: Callable[[JsonObject], Database], reset: bool = False) -> bool: ...


class LanguageModelError(Exception):
    """The model is misconfigured, unreachable, or returned an unusable reply."""


@dataclass(frozen=True)
class ImageInput:
    media_type: str
    data: bytes


@dataclass(frozen=True)
class ModelRequest:
    """Trusted instructions in ``system``; document text/images are untrusted content."""

    system: str
    prompt: str
    images: tuple[ImageInput, ...] = ()
    json_schema: JsonObject | None = None
    schema_name: str = "result"


@dataclass(frozen=True)
class ModelReply:
    text: str
    model: str
    profile: str
    usage: JsonObject = field(default_factory=dict)


class LanguageModel(Protocol):
    def complete(self, request: ModelRequest) -> ModelReply: ...
