"""HTTP client for the claim desk API, shaped like ``ClaimEngine`` so the UI forms stay unchanged.

Refusals (4xx) raise :class:`DomainError`; an unreachable or failing API raises
:class:`ApiUnavailableError` (an ``OSError``), so the UI keeps the command key for a safe retry.
"""

from types import TracebackType
from typing import Any, Final, Self
from urllib.parse import quote

import httpx

from claims.domain.clock import Clock
from claims.domain.errors import DomainError, NotFoundError

DEFAULT_API_URL: Final = "http://127.0.0.1:8000"
API_URL_ENV: Final = "CLAIMS_API_URL"
TIMEOUT_SECONDS: Final = 30.0
DOCUMENT_TIMEOUT_SECONDS: Final = 180.0


class ApiUnavailableError(OSError):
    """The API could not be reached or failed; retrying the same command key is safe."""


class ApiClient:
    def __init__(
        self, base_url: str = DEFAULT_API_URL, clock: Clock | None = None, http: httpx.Client | None = None
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.clock = clock or Clock()
        self._http = http or httpx.Client(base_url=self.base_url, timeout=TIMEOUT_SECONDS)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None
    ) -> None:
        self._http.close()

    # ----- workspace and reference -----------------------------------------------------------

    def initialize(self, reset: bool = False) -> bool:
        result = self._call("POST", "/workspace/initialize", {"reset": reset, "confirm": reset})
        return bool(result["changed"])

    def database_path(self) -> str:
        return str(self._call("GET", "/workspace")["database"])

    def reference_data(self) -> dict[str, Any]:
        result: dict[str, Any] = self._call("GET", "/reference")
        return result

    def list_scenarios(self) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._call("GET", "/scenarios")
        return result

    # ----- cases -------------------------------------------------------------------------------

    def list_cases(self) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._call("GET", "/cases")
        return result

    def get(self, case_id: str) -> dict[str, Any]:
        result: dict[str, Any] = self._call("GET", f"/cases/{_segment(case_id)}")
        return result

    def history(self, case_id: str) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._call("GET", f"/cases/{_segment(case_id)}/history")
        return result

    def verify_replay(self, case_id: str) -> dict[str, Any]:
        result: dict[str, Any] = self._call("GET", f"/cases/{_segment(case_id)}/replay")
        return result

    def create(self, facts: dict[str, Any], actor: str, key: str) -> str:
        return str(self._call("POST", "/cases", {"facts": facts, **self._write(actor, key)})["case_id"])

    def execute(self, case_id: str, action: str, actor: str, key: str, **params: Any) -> Any:
        path = f"/cases/{_segment(case_id)}/commands/{_segment(action)}"
        return self._call("POST", path, {"params": params, **self._write(actor, key)})["result"]

    def upload_document(
        self, case_id: str, filename: str, content: bytes, actor: str, key: str
    ) -> dict[str, Any]:
        path = f"/cases/{_segment(case_id)}/documents"
        try:
            response = self._http.post(
                path,
                params={"filename": filename, "actor": actor, "key": key, "now": self.clock.now()},
                content=content,
                headers={"Content-Type": "application/octet-stream"},
                timeout=DOCUMENT_TIMEOUT_SECONDS,
            )
        except httpx.HTTPError as exc:
            raise ApiUnavailableError(f"Document upload failed at {self.base_url} ({exc}).") from exc
        result = self._decode(response)
        return result

    def retry_document_extraction(
        self, case_id: str, document_id: str, actor: str, key: str
    ) -> dict[str, Any]:
        path = f"/cases/{_segment(case_id)}/documents/{_segment(document_id)}/retry"
        try:
            response = self._http.post(
                path,
                params={"actor": actor, "key": key, "now": self.clock.now()},
                timeout=DOCUMENT_TIMEOUT_SECONDS,
            )
        except httpx.HTTPError as exc:
            raise ApiUnavailableError(f"Extraction retry failed at {self.base_url} ({exc}).") from exc
        result: dict[str, Any] = self._decode(response)
        return result

    def document_page(self, case_id: str, document_id: str, page: int) -> dict[str, Any]:
        path = f"/cases/{_segment(case_id)}/documents/{_segment(document_id)}/pages/{page}"
        result: dict[str, Any] = self._call("GET", path)
        return result

    def document_original(self, case_id: str, document_id: str) -> bytes:
        path = f"/cases/{_segment(case_id)}/documents/{_segment(document_id)}/original"
        try:
            response = self._http.get(path)
        except httpx.HTTPError as exc:
            raise ApiUnavailableError(f"Document download failed at {self.base_url} ({exc}).") from exc
        self._decode(response)
        return response.content

    # ----- transport ---------------------------------------------------------------------------

    def _write(self, actor: str, key: str) -> dict[str, Any]:
        return {"actor": actor, "key": key, "now": self.clock.now()}

    def _call(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        try:
            response = self._http.request(method, path, json=body)
        except httpx.HTTPError as exc:
            raise ApiUnavailableError(
                f"Claim desk API is not reachable at {self.base_url} ({exc}). "
                "Start it with: python -m claims.api"
            ) from exc
        return self._decode(response)

    @staticmethod
    def _decode(response: httpx.Response) -> Any:
        if response.status_code >= 500:
            raise ApiUnavailableError(_detail(response))
        if response.status_code == 404:
            raise NotFoundError(_detail(response))
        if response.status_code >= 400:
            raise DomainError(_detail(response))
        if response.headers.get("content-type", "").startswith("application/octet-stream"):
            return response.content
        if "application/json" not in response.headers.get("content-type", ""):
            return response.content
        return response.json()


def _segment(value: str) -> str:
    return quote(value, safe="")


def _detail(response: httpx.Response) -> str:
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        return f"API error {response.status_code}"
    if isinstance(detail, list):  # FastAPI body validation errors
        return "; ".join(
            f"{'.'.join(str(p) for p in item.get('loc', [])[1:])}: {item.get('msg')}" for item in detail
        )
    return str(detail or f"API error {response.status_code}")
