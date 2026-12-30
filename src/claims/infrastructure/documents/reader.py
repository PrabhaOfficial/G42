"""Size-limited text extraction; image-only PDFs are reported instead of silently OCR'd."""

import hashlib
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from claims.domain.errors import DomainError, require

MAX_DOCUMENT_BYTES = 8 * 1024 * 1024
MAX_DOCUMENT_PAGES = 30
MAX_EXTRACTED_TEXT_CHARS = 80_000


@dataclass(frozen=True, slots=True)
class ReadDocument:
    filename: str
    media_type: str
    checksum: str
    size_bytes: int
    pages: tuple[str, ...]
    status: str


def extract_pages(filename: str, content: bytes, checksum: str) -> ReadDocument:
    safe_name = Path(filename).name
    suffix = Path(safe_name).suffix.casefold()
    require(
        bool(safe_name)
        and len(safe_name) <= 180
        and not any(ord(character) < 32 or ord(character) == 127 for character in safe_name),
        "Filename is empty, too long or contains control characters.",
    )
    require(0 < len(content) <= MAX_DOCUMENT_BYTES, "Document must be between 1 byte and 8 MiB.")
    pages: tuple[str, ...]
    if suffix == ".txt":
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise DomainError("Text files must use UTF-8 encoding.") from exc
        pages = (text,)
        media_type = "text/plain"
    elif suffix == ".pdf":
        require(content.startswith(b"%PDF-"), "PDF file signature is invalid.")
        try:
            reader = PdfReader(BytesIO(content), strict=False)
            require(not reader.is_encrypted, "Encrypted PDFs are not supported.")
            require(0 < len(reader.pages) <= MAX_DOCUMENT_PAGES, "PDF must contain 1 to 30 pages.")
            pages = tuple(page.extract_text() or "" for page in reader.pages)
        except (PdfReadError, EOFError, ValueError) as exc:
            raise DomainError(f"PDF could not be read: {exc}") from exc
        media_type = "application/pdf"
    else:
        raise DomainError("Only UTF-8 .txt and text-layer .pdf files are supported.")
    require(
        sum(len(page) for page in pages) <= MAX_EXTRACTED_TEXT_CHARS,
        "Extracted text exceeds the 80,000-character limit; split the document before upload.",
    )
    status = "TEXT_READY" if any(page.strip() for page in pages) else "NO_TEXT_LAYER"
    return ReadDocument(safe_name, media_type, checksum, len(content), pages, status)


def store_original(working_dir: Path, case_id: str, document: ReadDocument, content: bytes) -> str:
    """Create an immutable checksum-addressed original and return its relative path."""
    relative = Path("documents") / case_id / f"{document.checksum}{Path(document.filename).suffix.casefold()}"
    root = working_dir.resolve()
    target = (root / relative).resolve()
    require(target.is_relative_to(root), "Document path escapes working storage.")
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with target.open("xb") as handle:
            handle.write(content)
    except FileExistsError as exc:
        if target.read_bytes() != content:
            raise OSError(
                f"Checksum-addressed document already exists with different content: {target}"
            ) from exc
    return relative.as_posix()


def read_stored_pages(working_dir: Path, relative_path: str, expected_checksum: str) -> tuple[str, ...]:
    root = working_dir.resolve()
    target = (root / relative_path).resolve()
    require(target.is_relative_to(root), "Stored document path escapes working storage.")
    content = target.read_bytes()
    checksum = hashlib.sha256(content).hexdigest()
    require(checksum == expected_checksum, "Stored document checksum changed; source evidence is untrusted.")
    return extract_pages(target.name, content, checksum).pages


def stored_file(working_dir: Path, relative_path: str, expected_checksum: str) -> Path:
    root = working_dir.resolve()
    target = (root / relative_path).resolve()
    require(target.is_relative_to(root), "Stored document path escapes working storage.")
    require(target.is_file(), "Stored document original is missing.")
    checksum = hashlib.sha256(target.read_bytes()).hexdigest()
    require(checksum == expected_checksum, "Stored document checksum changed; source evidence is untrusted.")
    return target
