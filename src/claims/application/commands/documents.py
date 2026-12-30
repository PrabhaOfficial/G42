"""Document intake proposals and staff review decisions."""

from pathlib import PurePosixPath
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from claims.application.context import CommandContext
from claims.application.document_reading import (
    FIELDS_BY_TYPE,
    IDENTITY_FIELDS,
    LOW_CONFIDENCE_THRESHOLD,
    compare_reviewed_evidence,
    normalize_reviewed_value,
)
from claims.domain.case_state import find_item, raise_issue
from claims.domain.constants import DocumentType, IssueCode
from claims.domain.errors import DomainError, require
from claims.domain.validation import validate_identifier

DOCUMENT_FIELDS = frozenset(
    {
        "document_id",
        "doc_type",
        "checksum",
        "filename",
        "media_type",
        "size_bytes",
        "stored_path",
        "page_count",
        "text_status",
        "extraction",
        "extraction_error",
        "findings",
    }
)
REQUIRED_DOCUMENT_FIELDS = frozenset({"document_id", "doc_type", "checksum"})
_HEX = frozenset("0123456789abcdef")
UPLOADED_DOCUMENT_FIELDS = frozenset(
    {
        "filename",
        "media_type",
        "size_bytes",
        "stored_path",
        "page_count",
        "text_status",
        "extraction",
        "extraction_error",
        "findings",
    }
)
CROSS_DOCUMENT_RULES = frozenset({"identity-cross-document-v1", "duplicate-bill-number-v1"})


def add_document(ctx: CommandContext) -> str:
    state, doc = ctx.state, ctx.params["document"]
    require(
        isinstance(doc, dict) and doc.keys() >= REQUIRED_DOCUMENT_FIELDS and doc.keys() <= DOCUMENT_FIELDS,
        "Document needs document_id, doc_type and checksum; unknown metadata is not allowed.",
    )
    validate_identifier(doc["document_id"])
    require(
        isinstance(doc["doc_type"], str) and doc["doc_type"] in {kind.value for kind in DocumentType},
        "Unknown document type.",
    )
    require(
        isinstance(doc["checksum"], str) and len(doc["checksum"]) == 64 and set(doc["checksum"]) <= _HEX,
        "Expected lowercase SHA-256 checksum.",
    )
    if "stored_path" in doc:
        require(doc.keys() >= UPLOADED_DOCUMENT_FIELDS, "Uploaded document metadata is incomplete.")
        require(
            isinstance(doc["filename"], str)
            and len(doc["filename"]) <= 180
            and not any(
                character in "/\\" or ord(character) < 32 or ord(character) == 127
                for character in doc["filename"]
            )
            and isinstance(doc["stored_path"], str)
            and isinstance(doc["media_type"], str)
            and type(doc["size_bytes"]) is int
            and 0 < doc["size_bytes"] <= 8 * 1024 * 1024
            and type(doc["page_count"]) is int
            and 1 <= doc["page_count"] <= 30
            and isinstance(doc["text_status"], str)
            and doc["text_status"] in {"TEXT_READY", "NO_TEXT_LAYER"}
            and isinstance(doc["findings"], list),
            "Uploaded document metadata has invalid types.",
        )
        expected_media_type = {".txt": "text/plain", ".pdf": "application/pdf"}
        stored_path = PurePosixPath(doc["stored_path"])
        require(
            not stored_path.is_absolute()
            and len(stored_path.parts) == 3
            and stored_path.parts[:2] == ("documents", state["case_id"])
            and stored_path.name == f"{doc['checksum']}{stored_path.suffix}"
            and stored_path.suffix in expected_media_type
            and doc["media_type"] == expected_media_type[stored_path.suffix],
            "Uploaded document path must be its checksum-addressed case document.",
        )
        _validate_findings(doc["findings"])
        require(
            doc["text_status"] == "NO_TEXT_LAYER"
            or doc["extraction"] is not None
            or bool(doc["extraction_error"]),
            "Text-ready upload needs an extraction proposal or an explicit extraction error.",
        )
    if "extraction" in doc and doc["extraction"] is not None:
        _validate_extraction_shape(doc["extraction"])
    duplicate = next((d for d in state["documents"] if d["checksum"] == doc["checksum"]), None)
    if duplicate:
        raise_issue(state, IssueCode.DUPLICATE, "Duplicate document ignored.", subject=doc["checksum"])
        duplicate_id: str = duplicate["document_id"]
        return duplicate_id
    require(
        not any(d["document_id"] == doc["document_id"] for d in state["documents"]),
        "Document ID already exists.",
    )
    findings = doc.get("findings", [])
    if doc.get("extraction"):
        findings = [
            *[finding for finding in findings if finding.get("rule_id") not in CROSS_DOCUMENT_RULES],
            *compare_reviewed_evidence(doc["extraction"], state["documents"]),
        ]
    record: dict[str, Any] = {
        **doc,
        "findings": findings,
        "received_at": ctx.now,
        "status": "REGISTERED",
        "reviewed_fields": [],
        "reviewed_at": None,
        "reviewed_by": None,
        "doc_type_confirmed": "stored_path" not in doc,
    }
    if "extraction" in doc:
        record["suggested_doc_type"] = (
            doc["extraction"]["document_type"]["value"] if doc["extraction"] else None
        )
        record["status"] = _extraction_status(record)
    state["documents"].append(record)
    state["evidence_version"] += 1
    document_id: str = doc["document_id"]
    return document_id


def set_document_extraction(ctx: CommandContext) -> dict[str, str]:
    state = ctx.state
    document = find_item(state["documents"], "document_id", ctx.params["document_id"])
    require(
        document.get("status") != "NO_TEXT_LAYER", "Scanned PDFs need manual transcription, not AI retry."
    )
    require(not document.get("reviewed_fields"), "A reviewed document cannot be re-extracted.")
    _validate_extraction_shape(ctx.params["extraction"])
    _validate_findings(ctx.params["findings"])
    document["extraction"] = ctx.params["extraction"]
    document["findings"] = [
        *[
            finding
            for finding in ctx.params["findings"]
            if finding.get("rule_id") not in CROSS_DOCUMENT_RULES
        ],
        *compare_reviewed_evidence(
            ctx.params["extraction"],
            [item for item in state["documents"] if item["document_id"] != document["document_id"]],
        ),
    ]
    document["extraction_error"] = None
    document["suggested_doc_type"] = ctx.params["extraction"]["document_type"]["value"]
    document["status"] = _extraction_status(document)
    state["evidence_version"] += 1
    return {"document_id": document["document_id"], "status": document["status"]}


def review_document(ctx: CommandContext) -> dict[str, str]:
    state = ctx.state
    document = find_item(state["documents"], "document_id", ctx.params["document_id"])
    require(document.get("status") != "REVIEWED", "Document has already been reviewed.")
    if "doc_type" in ctx.params:
        require(
            ctx.params["doc_type"] in {kind.value for kind in DocumentType},
            "Unknown document type.",
        )
        document["doc_type"] = ctx.params["doc_type"]
        document["doc_type_confirmed"] = True
    require(document.get("doc_type_confirmed", False), "Confirm the document type before reviewing fields.")
    accepted = ctx.params["accepted_fields"]
    require(isinstance(accepted, dict), "Accepted fields must be an object.")
    require(all(isinstance(field, str) for field in accepted), "Accepted field names must be text.")
    allowed = FIELDS_BY_TYPE.get(document["doc_type"], frozenset())
    require(accepted.keys() <= allowed, f"Unknown fields: {sorted(accepted.keys() - allowed)}.")
    require(
        all(isinstance(value, (str, int, bool)) and str(value).strip() for value in accepted.values()),
        "Accepted values must be non-empty text, numbers or booleans.",
    )
    require(accepted or bool((ctx.params.get("note") or "").strip()), "Add a note when rejecting all fields.")
    proposals = {item["field"]: item for item in (document.get("extraction") or {}).get("fields", [])}
    reviewed_fields: list[dict[str, Any]] = []
    for field, submitted_value in accepted.items():
        value = normalize_reviewed_value(field, submitted_value)
        proposal = proposals.get(field)
        candidates = proposal.get("candidates", []) if proposal else []
        source = next(
            (
                candidate
                for candidate in candidates
                if candidate.get("status") in {"SUPPORTED", "LOW_CONFIDENCE"}
                and str(candidate.get("normalized_value")) == str(value)
            ),
            None,
        )
        evidence = source or next(
            (
                candidate
                for candidate in candidates
                if candidate.get("status") in {"SUPPORTED", "LOW_CONFIDENCE"}
                and candidate.get("source_page")
                and candidate.get("source_quote")
            ),
            None,
        )
        reviewed_fields.append(
            {
                "field": field,
                "value": value,
                "corrected": source is None,
                "source_page": evidence["source_page"] if evidence else None,
                "source_quote": evidence["source_quote"] if evidence else None,
                "source": ("DOCUMENT" if source else "STAFF_CORRECTED" if evidence else "STAFF_MANUAL"),
            }
        )
    rejected_fields = [
        {"field": field, "decision": "REJECTED"} for field in proposals if field not in accepted
    ]
    document["reviewed_fields"] = reviewed_fields
    document["review_decisions"] = [
        {
            "field": item["field"],
            "decision": "CORRECTED" if item["corrected"] else "ACCEPTED",
            "value": item["value"],
            "source_page": item["source_page"],
            "source_quote": item["source_quote"],
        }
        for item in reviewed_fields
    ] + rejected_fields
    document["reviewed_at"] = ctx.now
    document["reviewed_by"] = ctx.actor
    document["status"] = "REVIEWED" if accepted else "REJECTED"
    document["review_note"] = ctx.params.get("note")
    reviewed_proposal = {
        "fields": [
            {
                "field": item["field"],
                "status": "SUPPORTED",
                "candidates": [{"normalized_value": item["value"]}],
            }
            for item in reviewed_fields
            if item["field"] in IDENTITY_FIELDS or item["field"] == "bill_number"
        ]
    }
    document["findings"] = [
        *[
            finding
            for finding in document.get("findings", [])
            if finding.get("rule_id") not in CROSS_DOCUMENT_RULES
        ],
        *compare_reviewed_evidence(
            reviewed_proposal,
            [item for item in state["documents"] if item["document_id"] != document["document_id"]],
        ),
    ]
    state["evidence_version"] += 1
    return {"document_id": document["document_id"], "status": document["status"]}


def _extraction_status(document: dict[str, Any]) -> str:
    if document.get("text_status") == "NO_TEXT_LAYER":
        return "NO_TEXT_LAYER"
    if document.get("extraction_error"):
        return "EXTRACTION_FAILED"
    if not isinstance(document.get("extraction"), dict):
        return "EXTRACTION_FAILED"
    if (
        document.get("findings")
        or document["extraction"]["document_type"]["status"] != "SUPPORTED"
        or any(
            field["status"] != "SUPPORTED" for field in document["extraction"]["fields"]
        )
    ):
        return "NEEDS_REVIEW"
    return "READY_FOR_REVIEW"


def _validate_extraction_shape(extraction: Any) -> None:
    try:
        _ExtractionProposal.model_validate(extraction)
    except ValidationError as exc:
        raise DomainError(f"Malformed extraction proposal: {exc}") from exc


class _ExtractionCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    value: str | None = Field(max_length=1_000)
    source_page: int | None = Field(ge=1)
    source_quote: str | None = Field(max_length=500)
    confidence: float | None = Field(ge=0, le=1, strict=False)
    normalized_value: str | int | bool | None
    status: Literal[
        "SUPPORTED", "LOW_CONFIDENCE", "UNSUPPORTED_QUOTE", "INVALID", "MISSING"
    ]

    @model_validator(mode="after")
    def validate_supported_source(self) -> "_ExtractionCandidate":
        if self.status in {"SUPPORTED", "LOW_CONFIDENCE"} and (
            self.value is None
            or self.source_page is None
            or not self.source_quote
            or self.normalized_value is None
        ):
            raise ValueError("Supported candidate must include a value and source evidence.")
        if self.status == "SUPPORTED" and (
            self.confidence is not None and self.confidence < LOW_CONFIDENCE_THRESHOLD
        ):
            raise ValueError("Supported candidate has a low confidence score.")
        if self.status == "LOW_CONFIDENCE" and (
            self.confidence is None or self.confidence >= LOW_CONFIDENCE_THRESHOLD
        ):
            raise ValueError("Low-confidence candidate has an inconsistent confidence score.")
        return self


class _ExtractionField(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    field: str = Field(min_length=1, max_length=80)
    status: Literal[
        "SUPPORTED", "LOW_CONFIDENCE", "UNSUPPORTED_QUOTE", "INVALID", "AMBIGUOUS", "MISSING"
    ]
    candidates: list[_ExtractionCandidate] = Field(min_length=1, max_length=20)


class _ExtractionProposal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    document_type: _ExtractionCandidate
    fields: list[_ExtractionField] = Field(max_length=100)
    warnings: list[str] = Field(max_length=20)
    model: str = Field(max_length=100)
    profile: str = Field(max_length=100)
    usage: dict[str, Any] | None = Field(max_length=20)

    @model_validator(mode="after")
    def validate_proposal(self) -> "_ExtractionProposal":
        doc_type = self.document_type.value
        if (
            doc_type not in {kind.value for kind in DocumentType}
            or self.document_type.status not in {"SUPPORTED", "LOW_CONFIDENCE"}
            or self.document_type.source_page is None
            or not self.document_type.source_quote
        ):
            raise ValueError("Document type proposal needs a supported source quote.")
        field_names = [field.field for field in self.fields]
        if len(set(field_names)) != len(field_names) or not set(field_names) <= FIELDS_BY_TYPE[doc_type]:
            raise ValueError("Extraction fields must be unique and allowed for the proposed type.")
        for field in self.fields:
            if field.status != "AMBIGUOUS" and any(
                candidate.status != field.status for candidate in field.candidates
            ):
                raise ValueError("Field status does not match its candidates.")
            if field.status == "SUPPORTED" and any(
                candidate.status != "SUPPORTED" for candidate in field.candidates
            ):
                raise ValueError("Supported field contains a non-supported candidate.")
            if field.status == "LOW_CONFIDENCE" and any(
                candidate.status != "LOW_CONFIDENCE" for candidate in field.candidates
            ):
                raise ValueError("Low-confidence field has inconsistent candidates.")
            if field.status in {"SUPPORTED", "LOW_CONFIDENCE"} and len(
                {candidate.normalized_value for candidate in field.candidates}
            ) != 1:
                raise ValueError("Conflicting candidates must be marked ambiguous.")
        if any(len(warning) > 500 for warning in self.warnings):
            raise ValueError("Extraction warning exceeds the 500-character limit.")
        return self


def _validate_findings(findings: Any) -> None:
    require(
        isinstance(findings, list)
        and len(findings) <= 100
        and all(
            isinstance(finding, dict)
            and isinstance(finding.get("rule_id"), str)
            and 1 <= len(finding["rule_id"]) <= 100
            and isinstance(finding.get("status"), str)
            and 1 <= len(finding["status"]) <= 50
            and (
                "message" not in finding
                or (isinstance(finding["message"], str) and len(finding["message"]) <= 1_000)
            )
            for finding in findings
        ),
        "Document findings have an invalid shape.",
    )
