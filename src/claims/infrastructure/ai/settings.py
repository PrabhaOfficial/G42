"""Load the active AI connection profile from TOML. API keys come only from environment variables."""

import os
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Final, TypeVar
from urllib.parse import urlsplit

from claims.application.ports import LanguageModelError
from claims.config import AI_CONFIG_ENV, AI_CONFIG_FILE, AI_PROFILE_ENV


class AuthMode(StrEnum):
    NONE = "none"  # Local Ollama
    BEARER = "bearer"  # Authorization: Bearer <key> (OpenAI, Gemini)
    API_KEY = "api-key"  # api-key: <key> (Azure OpenAI)


class StructuredOutput(StrEnum):
    JSON_SCHEMA = "json_schema"  # The service enforces the schema
    JSON_OBJECT = "json_object"  # The service guarantees JSON; the schema goes in the instructions
    OFF = "off"  # Schema only in the instructions, for servers without response_format


TOP_LEVEL_FIELDS: Final = frozenset({"active", "profiles"})
REQUIRED_FIELDS: Final = frozenset({"base_url", "model", "auth"})
OPTIONAL_FIELDS: Final = frozenset(
    {"api_key_env", "timeout_seconds", "temperature", "max_tokens", "structured_output"}
)
LOCAL_HOSTS: Final = frozenset({"localhost", "127.0.0.1", "::1"})
PLACEHOLDER: Final = "YOUR-"
_ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
_Choice = TypeVar("_Choice", AuthMode, StructuredOutput)


class AiConfigError(LanguageModelError):
    """The AI settings file or environment is missing, incomplete or unsafe."""


@dataclass(frozen=True)
class AiSettings:
    profile: str
    base_url: str
    model: str
    auth: AuthMode
    api_key_env: str | None = None
    timeout_seconds: float = 120.0
    temperature: float | None = None
    max_tokens: int | None = None
    structured_output: StructuredOutput = StructuredOutput.JSON_SCHEMA
    source: str = ""

    def api_key(self, env: Mapping[str, str] = os.environ) -> str | None:
        if self.auth == AuthMode.NONE:
            return None
        key = env.get(self.api_key_env or "", "").strip()
        _check(bool(key), f"Set the {self.api_key_env} environment variable for profile '{self.profile}'.")
        return key

    def describe(self, env: Mapping[str, str] = os.environ) -> dict[str, Any]:
        """Settings that are safe to print: only whether the key is set, never its value."""
        return {
            "profile": self.profile,
            "source": self.source,
            "base_url": self.base_url,
            "model": self.model,
            "auth": self.auth.value,
            "api_key_env": self.api_key_env,
            "api_key_set": None if self.auth == AuthMode.NONE else bool(env.get(self.api_key_env or "")),
            "structured_output": self.structured_output.value,
            "timeout_seconds": self.timeout_seconds,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }


def load_ai_settings(
    path: Path | None = None, profile: str | None = None, env: Mapping[str, str] = os.environ
) -> AiSettings:
    """Read ``config\\ai.toml`` (or ``CLAIMS_AI_CONFIG``) and return the selected profile.

    Profile priority: the ``profile`` argument, then ``CLAIMS_AI_PROFILE``, then ``active`` in the file.
    """
    path = path or Path(env.get(AI_CONFIG_ENV) or AI_CONFIG_FILE)
    _check(
        path.is_file(),
        f"AI settings not found at {path}. Copy config\\ai.example.toml to config\\ai.toml and edit it.",
    )
    try:
        with path.open("rb") as handle:
            document = tomllib.load(handle)
    except tomllib.TOMLDecodeError as exc:
        raise AiConfigError(f"Invalid TOML in {path}: {exc}") from exc
    unknown = document.keys() - TOP_LEVEL_FIELDS
    _check(not unknown, f"Unknown top-level settings: {sorted(unknown)}")
    profiles = document.get("profiles")
    if not isinstance(profiles, dict) or not profiles:
        raise AiConfigError("Add at least one [profiles.<name>] table.")
    name = profile or env.get(AI_PROFILE_ENV) or document.get("active")
    _check(
        isinstance(name, str) and name in profiles,
        f"Unknown AI profile {name!r}; choose one of {sorted(profiles)}.",
    )
    return _parse_profile(str(name), profiles[name], str(path))


def _parse_profile(name: str, raw: Any, source: str) -> AiSettings:
    _check(isinstance(raw, dict), f"Profile '{name}' must be a table.")
    unknown = raw.keys() - REQUIRED_FIELDS - OPTIONAL_FIELDS
    _check(not unknown, f"Profile '{name}' has unknown settings: {sorted(unknown)}")
    missing = REQUIRED_FIELDS - raw.keys()
    _check(not missing, f"Profile '{name}' is missing: {sorted(missing)}")

    base_url = _text(raw["base_url"], name, "base_url").rstrip("/")
    model = _text(raw["model"], name, "model")
    _check(
        PLACEHOLDER not in base_url and PLACEHOLDER not in model,
        f"Profile '{name}': replace the {PLACEHOLDER}... placeholders.",
    )
    parts = urlsplit(base_url)
    _check(
        parts.scheme in {"http", "https"} and bool(parts.hostname),
        f"Profile '{name}': base_url must be an http(s) URL.",
    )
    auth = _choice(AuthMode, raw["auth"], name, "auth")
    _check(
        auth == AuthMode.NONE or parts.scheme == "https" or parts.hostname in LOCAL_HOSTS,
        f"Profile '{name}': API keys are only sent over https.",
    )
    api_key_env = raw.get("api_key_env")
    if auth != AuthMode.NONE:
        _check(
            isinstance(api_key_env, str) and bool(_ENV_NAME.fullmatch(api_key_env)),
            f"Profile '{name}': api_key_env must name an environment variable (e.g. OPENAI_API_KEY), "
            "not contain the key itself.",
        )
    return AiSettings(
        profile=name,
        base_url=base_url,
        model=model,
        auth=auth,
        api_key_env=api_key_env if auth != AuthMode.NONE else None,
        timeout_seconds=_number(raw.get("timeout_seconds", 120), name, "timeout_seconds", 1, 600),
        temperature=_optional_number(raw.get("temperature"), name, "temperature", 0, 2),
        max_tokens=_optional_int(raw.get("max_tokens"), name, "max_tokens", 1, 100_000),
        structured_output=_choice(
            StructuredOutput, raw.get("structured_output", "json_schema"), name, "structured_output"
        ),
        source=source,
    )


def _check(condition: bool, message: str) -> None:
    if not condition:
        raise AiConfigError(message)


def _text(value: Any, profile: str, key: str) -> str:
    _check(isinstance(value, str) and bool(value.strip()), f"Profile '{profile}': {key} must be text.")
    return str(value).strip()


def _choice(kind: type[_Choice], value: Any, profile: str, key: str) -> _Choice:
    allowed = [member.value for member in kind]
    _check(value in allowed, f"Profile '{profile}': {key} must be one of {allowed}.")
    return kind(value)


def _number(value: Any, profile: str, key: str, low: float, high: float) -> float:
    _check(
        isinstance(value, int | float) and not isinstance(value, bool) and low <= value <= high,
        f"Profile '{profile}': {key} must be a number from {low} to {high}.",
    )
    return float(value)


def _optional_number(value: Any, profile: str, key: str, low: float, high: float) -> float | None:
    return None if value is None else _number(value, profile, key, low, high)


def _optional_int(value: Any, profile: str, key: str, low: int, high: int) -> int | None:
    if value is None:
        return None
    _check(
        type(value) is int and low <= value <= high,
        f"Profile '{profile}': {key} must be a whole number from {low} to {high}.",
    )
    return int(value)
