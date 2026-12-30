"""Confirm the configured language model answers with structured JSON. No case data is sent."""

import json
import time
from typing import Any, Final

from claims.application.ports import ImageInput, LanguageModel, LanguageModelError, ModelRequest

_STATUS: Final = {"status": {"type": "string", "enum": ["ok"]}}
TEXT_SCHEMA: Final = {
    "type": "object",
    "properties": _STATUS,
    "required": ["status"],
    "additionalProperties": False,
}
IMAGE_SCHEMA: Final = {
    "type": "object",
    "properties": {**_STATUS, "image_has_text": {"type": "boolean"}},
    "required": ["status", "image_has_text"],
    "additionalProperties": False,
}


def check_model(model: LanguageModel, image: ImageInput | None = None) -> dict[str, Any]:
    prompt = "Connection check: set status to ok."
    if image:
        prompt += " Set image_has_text to true only if the attached image contains readable text."
    request = ModelRequest(
        system="You answer connection checks with JSON only.",
        prompt=prompt,
        images=(image,) if image else (),
        json_schema=IMAGE_SCHEMA if image else TEXT_SCHEMA,
        schema_name="connection_check",
    )
    started = time.perf_counter()
    reply = model.complete(request)
    latency_ms = round((time.perf_counter() - started) * 1000)
    result = json.loads(reply.text)
    if not isinstance(result, dict) or result.get("status") != "ok":
        raise LanguageModelError("The model replied, but not with the expected check result.")
    outcome: dict[str, Any] = {
        "status": "CONNECTED",
        "profile": reply.profile,
        "model": reply.model,
        "latency_ms": latency_ms,
        "usage": reply.usage,
    }
    if image:
        outcome["image_has_text"] = result.get("image_has_text")
    return outcome
