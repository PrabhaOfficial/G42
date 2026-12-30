"""Chat-completions client for any OpenAI-compatible endpoint: OpenAI, Azure OpenAI v1, Gemini, Ollama."""

import base64
import json
import urllib.error
import urllib.request
from http.client import HTTPMessage
from typing import IO, Any, Final

from claims.application.ports import ImageInput, LanguageModelError, ModelReply, ModelRequest
from claims.infrastructure.ai.images import IMAGE_TYPES
from claims.infrastructure.ai.settings import AiSettings, AuthMode, StructuredOutput

COMPLETIONS_PATH: Final = "/chat/completions"
ERROR_DETAIL_CHARS: Final = 300


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse redirects so an API key is never forwarded to another host."""

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        return None


class OpenAICompatibleModel:
    def __init__(self, settings: AiSettings, opener: urllib.request.OpenerDirector | None = None) -> None:
        self.settings = settings
        self._opener = opener or urllib.request.build_opener(_NoRedirect)

    def complete(self, request: ModelRequest) -> ModelReply:
        data = self._post(self._payload(request))
        text, finish_reason = _first_choice(data)
        if finish_reason == "length":
            raise LanguageModelError("The reply was cut off; raise max_tokens for this profile.")
        if request.json_schema is not None:
            text = _strip_code_fence(text)
            try:
                json.loads(text)
            except json.JSONDecodeError as exc:
                raise LanguageModelError("The model did not return valid JSON.") from exc
        usage = data.get("usage")
        return ModelReply(
            text=text,
            model=str(data.get("model") or self.settings.model),
            profile=self.settings.profile,
            usage=usage if isinstance(usage, dict) else {},
        )

    def _payload(self, request: ModelRequest) -> dict[str, Any]:
        settings = self.settings
        system = request.system
        if request.json_schema is not None and settings.structured_output != StructuredOutput.JSON_SCHEMA:
            system += "\n\nReply with JSON only, matching this JSON Schema:\n"
            system += json.dumps(request.json_schema)
        content: str | list[dict[str, Any]] = request.prompt
        if request.images:
            content = [{"type": "text", "text": request.prompt}, *map(_image_part, request.images)]
        payload: dict[str, Any] = {
            "model": settings.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}],
        }
        # Only send tuning values the profile sets; some models reject them.
        if settings.temperature is not None:
            payload["temperature"] = settings.temperature
        if settings.max_tokens is not None:
            payload["max_tokens"] = settings.max_tokens
        if request.json_schema is not None:
            if settings.structured_output == StructuredOutput.JSON_SCHEMA:
                payload["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": request.schema_name,
                        "schema": request.json_schema,
                        "strict": True,
                    },
                }
            elif settings.structured_output == StructuredOutput.JSON_OBJECT:
                payload["response_format"] = {"type": "json_object"}
        return payload

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        settings = self.settings
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        key = settings.api_key()
        if settings.auth == AuthMode.BEARER:
            headers["Authorization"] = f"Bearer {key}"
        elif settings.auth == AuthMode.API_KEY:
            headers["api-key"] = str(key)
        request = urllib.request.Request(
            settings.base_url + COMPLETIONS_PATH,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with self._opener.open(request, timeout=settings.timeout_seconds) as response:
                body = response.read()
        except urllib.error.HTTPError as exc:
            raise LanguageModelError(
                f"Profile '{settings.profile}' returned HTTP {exc.code}: {_error_detail(exc)}"
            ) from exc
        except OSError as exc:
            reason = getattr(exc, "reason", exc)
            raise LanguageModelError(f"Cannot reach {settings.base_url} ({reason}).") from exc
        try:
            data = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise LanguageModelError("The endpoint did not return JSON; check base_url.") from exc
        if not isinstance(data, dict):
            raise LanguageModelError("The endpoint returned an unexpected reply; check base_url.")
        return data


def _image_part(image: ImageInput) -> dict[str, Any]:
    if image.media_type not in IMAGE_TYPES.values():
        raise LanguageModelError(f"Unsupported image type: {image.media_type}")
    encoded = base64.b64encode(image.data).decode("ascii")
    return {"type": "image_url", "image_url": {"url": f"data:{image.media_type};base64,{encoded}"}}


def _first_choice(data: dict[str, Any]) -> tuple[str, Any]:
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise LanguageModelError("The reply contains no choices.")
    message = choices[0].get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        refusal = message.get("refusal") if isinstance(message, dict) else None
        raise LanguageModelError(f"The model returned no text{f': {refusal}' if refusal else '.'}")
    return content, choices[0].get("finish_reason")


def _strip_code_fence(text: str) -> str:
    """Local models sometimes wrap JSON in a Markdown code fence."""
    stripped = text.strip()
    if stripped.startswith("```") and stripped.endswith("```"):
        stripped = stripped.split("\n", 1)[1] if "\n" in stripped else ""
        stripped = stripped.rsplit("```", 1)[0]
    return stripped.strip()


def _error_detail(exc: urllib.error.HTTPError) -> str:
    try:
        raw = exc.read(ERROR_DETAIL_CHARS * 4).decode("utf-8", errors="replace")
    except OSError:
        return str(exc.reason)
    try:
        parsed = json.loads(raw)
        error = parsed.get("error") if isinstance(parsed, dict) else None
        if isinstance(error, dict) and error.get("message"):
            raw = str(error["message"])
        elif isinstance(error, str):
            raw = error
    except json.JSONDecodeError:
        pass
    return " ".join(raw.split())[:ERROR_DETAIL_CHARS] or str(exc.reason)
