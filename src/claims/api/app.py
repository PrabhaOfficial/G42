"""FastAPI composition root: HTTP routes over :class:`ClaimEngine`.

Local learning API: ``actor`` simulates a demo role; there is no authentication. Bind to loopback only.
Refused input -> 400, unknown case -> 404, malformed body -> 422, storage failure -> 503 (retry same key).
"""

import hashlib
from pathlib import Path
from typing import Any, Final
from uuid import uuid4

from fastapi import Body, FastAPI, Query, Request
from fastapi.responses import FileResponse, JSONResponse

from claims.api.schemas import (
    CaseSummary,
    CommandInfo,
    CommandRequest,
    CommandResult,
    CreateCaseRequest,
    CreatedCase,
    DocumentReviewRequest,
    InitializeRequest,
    InitializeResult,
    ReplayResult,
    Scenario,
    Workspace,
)
from claims.application.commands import COMMANDS
from claims.application.document_reading import deterministic_findings, extract_proposal
from claims.application.engine import ClaimEngine
from claims.application.ports import LanguageModelError
from claims.config import WORKING_DIR
from claims.domain.clock import Clock
from claims.domain.constants import STAFF_ROLES
from claims.domain.errors import DomainError, NotFoundError, require
from claims.infrastructure.ai.openai_compatible import OpenAICompatibleModel
from claims.infrastructure.ai.settings import load_ai_settings
from claims.infrastructure.documents.reader import (
    extract_pages,
    read_stored_pages,
    store_original,
    stored_file,
)
from claims.infrastructure.json_store import JsonStore

RESERVED_PARAMS: Final = frozenset({"case_id", "action", "actor", "key"})


def create_app(working_dir: Path = WORKING_DIR) -> FastAPI:
    store = JsonStore(working_dir)
    app = FastAPI(
        title="Claim desk API",
        version="0.1.0",
        description="Fictional India health-claims case engine. Local demo only; no authentication.",
    )

    def engine(now: str | None = None) -> ClaimEngine:
        return ClaimEngine(store, Clock(now))

    @app.exception_handler(NotFoundError)
    def not_found(_: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(DomainError)
    def refused(_: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(OSError)
    def storage_failed(_: Request, exc: OSError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": f"Storage error: {exc}"})

    @app.get("/health", tags=["workspace"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/workspace", response_model=Workspace, tags=["workspace"])
    def workspace() -> Workspace:
        return Workspace(database=str(store.path), initialized=store.path.exists())

    @app.post("/workspace/initialize", response_model=InitializeResult, tags=["workspace"])
    def initialize(body: InitializeRequest) -> InitializeResult:
        """Load mock fixtures on first use; ``reset`` + ``confirm`` replaces working data."""
        require(not body.reset or body.confirm, "Reset discards working changes; send confirm=true.")
        return InitializeResult(changed=engine().initialize(body.reset), database=str(store.path))

    @app.get("/reference", tags=["reference"])
    def reference() -> dict[str, Any]:
        return engine().reference_data()

    @app.get("/scenarios", response_model=list[Scenario], tags=["reference"])
    def scenarios() -> list[dict[str, Any]]:
        return engine().list_scenarios()

    @app.get("/commands", response_model=list[CommandInfo], tags=["reference"])
    def commands() -> list[CommandInfo]:
        return [
            CommandInfo(
                action=name,
                required=sorted(spec.required),
                optional=sorted(spec.optional),
                roles=sorted(spec.roles),
            )
            for name, spec in COMMANDS.items()
        ]

    @app.get("/cases", response_model=list[CaseSummary], tags=["cases"])
    def list_cases() -> list[dict[str, Any]]:
        return engine().list_cases()

    @app.post("/cases", response_model=CreatedCase, status_code=201, tags=["cases"])
    def create_case(body: CreateCaseRequest) -> CreatedCase:
        return CreatedCase(case_id=engine(body.now).create(body.facts, body.actor, body.key))

    @app.get("/cases/{case_id}", tags=["cases"])
    def get_case(case_id: str) -> dict[str, Any]:
        return engine().get(case_id)

    @app.get("/cases/{case_id}/history", tags=["cases"])
    def history(case_id: str) -> list[dict[str, Any]]:
        return engine().history(case_id)

    @app.get("/cases/{case_id}/replay", response_model=ReplayResult, tags=["cases"])
    def replay(case_id: str) -> dict[str, Any]:
        return engine().verify_replay(case_id)

    @app.post("/cases/{case_id}/commands/{action}", response_model=CommandResult, tags=["cases"])
    def execute(case_id: str, action: str, body: CommandRequest) -> CommandResult:
        """Run one workflow command. See ``GET /commands`` for parameters and permitted roles."""
        require(not body.params.keys() & RESERVED_PARAMS, f"params cannot include {sorted(RESERVED_PARAMS)}.")
        result = engine(body.now).execute(case_id, action, body.actor, body.key, **body.params)
        return CommandResult(result=result)

    @app.post("/cases/{case_id}/documents", tags=["documents"])
    def upload_document(
        case_id: str,
        content: bytes = Body(..., media_type="application/octet-stream"),
        filename: str = Query(..., min_length=1, max_length=180),
        actor: str = Query(..., min_length=1, max_length=80),
        key: str = Query(..., min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$"),
        now: str | None = Query(default=None),
    ) -> dict[str, Any]:
        """Store an original and create a source-cited extraction proposal; never writes case facts."""
        claim_engine = engine(now)
        claim_engine.get(case_id)
        reference_data = claim_engine.reference_data()
        require(reference_data["users"].get(actor) in STAFF_ROLES, "Only staff can upload documents.")
        checksum = hashlib.sha256(content).hexdigest()
        document_id = f"DOC-{hashlib.sha256(f'{case_id}:{key}'.encode()).hexdigest()[:24]}"
        current_state = claim_engine.get(case_id)
        prior = next((doc for doc in current_state["documents"] if doc["document_id"] == document_id), None)
        if prior:
            require(
                prior["checksum"] == checksum, "Upload idempotency key reused with different file content."
            )
            return {"document": prior}
        duplicate = next((doc for doc in current_state["documents"] if doc["checksum"] == checksum), None)
        if duplicate:
            result = claim_engine.execute(
                case_id,
                "add_document",
                actor,
                key,
                document={
                    "document_id": document_id,
                    "doc_type": duplicate["doc_type"],
                    "checksum": checksum,
                },
            )
            return {"document_id": result, "status": "DUPLICATE"}

        extracted = extract_pages(filename, content, checksum)
        stored_path = store_original(store.working, case_id, extracted, content)

        proposal: dict[str, Any] | None = None
        findings: list[dict[str, Any]] = []
        extraction_error: str | None = None
        doc_type = "OTHER"
        if extracted.status == "TEXT_READY":
            try:
                model = OpenAICompatibleModel(load_ai_settings())
                proposal = extract_proposal(extracted.pages, model)
                findings = deterministic_findings(proposal, extracted.pages, current_state["documents"])
                findings.extend(
                    {
                        "rule_id": "model-warning-v1",
                        "status": "WARNING",
                        "message": warning,
                    }
                    for warning in proposal["warnings"]
                )
            except LanguageModelError as exc:
                extraction_error = str(exc)
        document = {
            "document_id": document_id,
            "doc_type": doc_type,
            "checksum": checksum,
            "filename": extracted.filename,
            "media_type": extracted.media_type,
            "size_bytes": extracted.size_bytes,
            "stored_path": stored_path,
            "page_count": len(extracted.pages),
            "text_status": extracted.status,
            "extraction": proposal,
            "extraction_error": extraction_error,
            "findings": findings,
        }
        saved_id = claim_engine.execute(case_id, "add_document", actor, key, document=document)
        if saved_id != document_id:
            return {"document_id": saved_id, "status": "DUPLICATE"}
        saved = claim_engine.get(case_id)
        saved_document = next(item for item in saved["documents"] if item["document_id"] == document_id)
        return {"document": saved_document}

    @app.post("/cases/{case_id}/documents/{document_id}/retry", tags=["documents"])
    def retry_document_extraction(
        case_id: str,
        document_id: str,
        actor: str = Query(..., min_length=1, max_length=80),
        key: str = Query(default_factory=lambda: uuid4().hex, min_length=1, max_length=80),
        now: str | None = Query(default=None),
    ) -> dict[str, Any]:
        claim_engine = engine(now)
        state = claim_engine.get(case_id)
        reference_data = claim_engine.reference_data()
        require(reference_data["users"].get(actor) in STAFF_ROLES, "Only staff can retry extraction.")
        document = next((item for item in state["documents"] if item["document_id"] == document_id), None)
        if document is None:
            raise NotFoundError(f"Unknown document: {document_id}")
        if document.get("status") != "EXTRACTION_FAILED":
            return document
        pages = read_stored_pages(store.working, document["stored_path"], document["checksum"])
        proposal = extract_proposal(pages, OpenAICompatibleModel(load_ai_settings()))
        findings = deterministic_findings(
            proposal, pages, [item for item in state["documents"] if item["document_id"] != document_id]
        )
        findings.extend(
            {
                "rule_id": "model-warning-v1",
                "status": "WARNING",
                "message": warning,
            }
            for warning in proposal["warnings"]
        )
        claim_engine.execute(
            case_id,
            "set_document_extraction",
            actor,
            key,
            document_id=document_id,
            extraction=proposal,
            findings=findings,
        )
        updated = claim_engine.get(case_id)
        return next(item for item in updated["documents"] if item["document_id"] == document_id)

    @app.post("/cases/{case_id}/documents/{document_id}/review", tags=["documents"])
    def review_document(case_id: str, document_id: str, body: DocumentReviewRequest) -> CommandResult:
        parameters: dict[str, Any] = {
            "document_id": document_id,
            "accepted_fields": body.accepted_fields,
        }
        if body.note is not None:
            parameters["note"] = body.note
        if body.doc_type:
            parameters["doc_type"] = body.doc_type
        result = engine(body.now).execute(
            case_id,
            "review_document",
            body.actor,
            body.key,
            **parameters,
        )
        return CommandResult(result=result)

    @app.get("/cases/{case_id}/documents/{document_id}/pages/{page_number}", tags=["documents"])
    def document_page(case_id: str, document_id: str, page_number: int) -> dict[str, Any]:
        state = engine().get(case_id)
        document = next((item for item in state["documents"] if item["document_id"] == document_id), None)
        if document is None:
            raise NotFoundError(f"Unknown document: {document_id}")
        require(
            bool(document.get("stored_path")), "This document was registered without an uploaded original."
        )
        pages = read_stored_pages(store.working, document["stored_path"], document["checksum"])
        require(1 <= page_number <= len(pages), f"Page number must be between 1 and {len(pages)}.")
        return {"document_id": document_id, "page": page_number, "text": pages[page_number - 1]}

    @app.get("/cases/{case_id}/documents/{document_id}/original", tags=["documents"])
    def document_original(case_id: str, document_id: str) -> FileResponse:
        state = engine().get(case_id)
        document = next((item for item in state["documents"] if item["document_id"] == document_id), None)
        if document is None:
            raise NotFoundError(f"Unknown document: {document_id}")
        require(
            bool(document.get("stored_path")), "This document was registered without an uploaded original."
        )
        path = stored_file(store.working, document["stored_path"], document["checksum"])
        return FileResponse(path, media_type=document["media_type"], filename=document["filename"])

    return app
