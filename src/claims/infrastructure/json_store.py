"""Single-file JSON database with an exclusive lock and atomic replacement.

Educational, single-machine storage — not a production database.
"""

import os
import shutil
import tempfile
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path

from claims.config import (
    DATABASE_FILE_NAME,
    LOCK_FILE_NAME,
    MOCK_DIR,
    SCHEMA_VERSION,
    SEED_FILE_NAME,
    WORKING_DIR,
)
from claims.domain.errors import DomainError, require
from claims.domain.hashing import digest
from claims.domain.types import Database, JsonObject
from claims.domain.validation import validate_reference
from claims.infrastructure.json_codec import dump_json, read_json

DatabaseBuilder = Callable[[JsonObject], Database]


class JsonStore:
    """Static fixtures in ``source`` are read-only; all writes go to ``working``."""

    def __init__(self, working: Path = WORKING_DIR, source: Path = MOCK_DIR) -> None:
        self.working = working.resolve()
        self.source = source.resolve()
        require(
            self.working != self.source
            and self.source not in self.working.parents
            and self.working not in self.source.parents,
            "Working and mock directories must be separate, non-overlapping folders.",
        )
        self.path = self.working / DATABASE_FILE_NAME
        # The lock file guards against other processes; this queues writer threads in one process (API).
        self._thread_lock = threading.Lock()

    @contextmanager
    def lock(self) -> Iterator[None]:
        with self._thread_lock, self._file_lock():
            yield

    @contextmanager
    def _file_lock(self) -> Iterator[None]:
        self.working.mkdir(parents=True, exist_ok=True)
        path = self.working / LOCK_FILE_NAME
        try:
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError as exc:
            raise DomainError(
                f"Store is locked: {path}. Close the writer before retrying; "
                "after a crash, remove only this lock after checking no writer is running."
            ) from exc
        try:
            with os.fdopen(descriptor, "w") as handle:
                handle.write(str(os.getpid()))
            yield
        finally:
            path.unlink()

    def write(self, data: Database) -> None:
        """Write to a temporary file, fsync, then atomically replace the database."""
        payload = dump_json(data)
        name = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.working, prefix=".database-", suffix=".tmp", delete=False
            ) as handle:
                name = handle.name
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(name, self.path)
        finally:
            if name and Path(name).exists():
                Path(name).unlink()

    def load(self) -> Database:
        require(self.path.exists(), "Working data is not initialized. Run: python -m claims init")
        data = read_json(self.path)
        require(data.get("schema_version") == SCHEMA_VERSION, "Unsupported database schema.")
        validate_reference(data.get("reference"))
        require(
            data.get("reference_hash") == digest(data["reference"]),
            "Reference data changed outside initialization; edit mock fixtures and explicitly reset instead.",
        )
        require(
            isinstance(data.get("cases"), dict) and isinstance(data.get("scenarios"), dict),
            "Corrupt working database. Restore explicitly, not automatically.",
        )
        require(
            all(
                isinstance(record, dict)
                and isinstance(record.get("state"), dict)
                and isinstance(record.get("events"), list)
                for record in data["cases"].values()
            ),
            "Corrupt case records. Restore explicitly, not automatically.",
        )
        return data

    @contextmanager
    def transaction(self) -> Iterator[Database]:
        """Lock, load, yield for mutation, then persist — unless the block raises."""
        with self.lock():
            data = self.load()
            yield data
            self.write(data)

    def initialize(self, builder: DatabaseBuilder, reset: bool = False) -> bool:
        with self.lock():
            if self.path.exists() and not reset:
                self.load()
                return False
            fixture = read_json(self.source / SEED_FILE_NAME)
            require(fixture.get("schema_version") == SCHEMA_VERSION, "Unsupported seed schema.")
            validate_reference(fixture.get("reference"))
            # Build and validate the entire replacement before touching working data.
            data = builder(deepcopy(fixture))
            self.write(data)
            if reset:
                self._clear_document_originals()
            return True

    def _clear_document_originals(self) -> None:
        path = self.working / "documents"
        if not path.exists() and not path.is_symlink():
            return
        if path.is_symlink():
            path.unlink()
        elif path.is_dir():
            resolved = path.resolve()
            require(
                resolved.is_relative_to(self.working),
                "Document storage resolves outside working data; refusing reset cleanup.",
            )
            shutil.rmtree(resolved)
        else:
            path.unlink()
