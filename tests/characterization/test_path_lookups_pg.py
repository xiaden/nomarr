"""Path validation for one scanned or claimed file reads no library list (issues #179, #187).

Counted as real SQL statements on PostgreSQL. A scan or a song under processing already holds its
library, so the statement count must not grow with the number of files.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from sqlalchemy import event

from nomarr.components.library.file_batch_scanner_comp import scan_folder_files
from nomarr.components.library.library_scan_file_ops_comp import upsert_scanned_files
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.library_domain_dataclasses import LibraryUpdate
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.services.workers.tag_extraction_worker import _extract_hydrate_input
from nomarr.workflows.processing.process_file_wf import process_file_workflow

if TYPE_CHECKING:
    from pathlib import Path

    from nomarr.persistence.db import Database

pytestmark = [pytest.mark.integration, pytest.mark.requires_database]


class _Counter:
    def __init__(self, db: Database) -> None:
        self._engine = db._pg_engine
        self.statements: list[str] = []

    def _on(self, conn, cursor, statement, parameters, context, executemany) -> None:
        self.statements.append(statement)

    def __enter__(self) -> _Counter:
        event.listen(self._engine, "before_cursor_execute", self._on)
        return self

    def __exit__(self, *exc) -> None:
        event.remove(self._engine, "before_cursor_execute", self._on)


@pytest.fixture
def library(db: Database, tmp_path: Path):
    for existing in db.library.list_libraries():
        db.library.remove_library(existing)
    created = db.library.create_library(Library(name="PathLib", root_path=str(tmp_path)))
    yield created
    for existing in db.library.list_libraries():
        db.library.remove_library(existing)


def _folder(root: Path, count: int) -> Path:
    folder = root / f"f{count}"
    folder.mkdir()
    for i in range(count):
        (folder / f"{i}.mp3").write_bytes(b"x")
    return folder


def _validate_in_workflow(db: Database, path: str, song: SongIdentity | None) -> None:
    """Run ``process_file_workflow`` up to the point just after path validation."""
    cache = MagicMock()
    cache.warm = True
    cache.heads = {}
    with pytest.raises(RuntimeError, match="No head models"):
        process_file_workflow(path=path, config=MagicMock(models_dir="/none"), db=db, song=song, cache=cache)


@pytest.mark.spec("20261223-084721-validating-a-scanned-or-claimed-file-s-path-against-its-own-library-read")
@pytest.mark.proves("canonicalising that library's root once per folder")
def test_scan_statement_count_does_not_grow_with_files(db: Database, library: Library, tmp_path: Path) -> None:
    counts = []
    for n in (1, 25):
        folder = _folder(tmp_path, n)
        with _Counter(db) as counter:
            result = scan_folder_files(folder_path=folder, library_root=tmp_path, existing_files={}, library=library)
        assert len(result.file_entries) == n
        counts.append(len(counter.statements))
    assert counts == [0, 0]


@pytest.mark.spec("20261223-084721-validating-a-scanned-or-claimed-file-s-path-against-its-own-library-read")
@pytest.mark.proves("None of them reads the library list per file.")
def test_ml_validation_with_identity_reads_no_library_list(db: Database, library: Library, tmp_path: Path) -> None:
    identity = SongIdentity(
        library=LibraryIdentity(
            library_uuid=library.library_uuid or "", name=library.name, root_path=library.root_path
        ),
        normalized_path="a.mp3",
    )
    with _Counter(db) as counter:
        for _ in range(5):
            _validate_in_workflow(db, str(tmp_path / "a.mp3"), identity)
    assert len(counter.statements) == 0


@pytest.mark.spec("20261223-084721-validating-a-scanned-or-claimed-file-s-path-against-its-own-library-read")
@pytest.mark.proves("Only a song without an identity")
def test_ml_validation_without_identity_keeps_the_lookup(db: Database, library: Library, tmp_path: Path) -> None:
    with _Counter(db) as counter:
        _validate_in_workflow(db, str(tmp_path / "a.mp3"), None)
    assert len(counter.statements) == 1


@pytest.mark.spec("20261223-084721-validating-a-scanned-or-claimed-file-s-path-against-its-own-library-read")
@pytest.mark.proves("a path the identity's library does not contain, falls back to the full library lookup")
def test_library_moved_to_a_new_root_while_the_identity_is_stale_still_validates(
    db: Database, library: Library, tmp_path: Path
) -> None:
    """An identity read before a root change falls back to the lookup instead of failing the song."""
    new_root = tmp_path / "moved"
    new_root.mkdir()
    stale = SongIdentity(
        library=LibraryIdentity(
            library_uuid=library.library_uuid or "", name=library.name, root_path=library.root_path
        ),
        normalized_path="a.mp3",
    )
    db.library.update_library(library, LibraryUpdate(root_path=str(new_root)))

    _validate_in_workflow(db, str(new_root / "a.mp3"), stale)  # raises only after validation succeeded


@pytest.mark.spec("20261223-084721-validating-a-scanned-or-claimed-file-s-path-against-its-own-library-read")
@pytest.mark.proves("None of them reads the library list per file.")
def test_tag_extraction_reads_no_library_list(
    db: Database, library: Library, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _folder(tmp_path, 1)
    entries = scan_folder_files(folder_path=folder, library_root=tmp_path, existing_files={}, library=library)
    [song] = upsert_scanned_files(db, library, entries.file_entries)
    monkeypatch.setattr(
        "nomarr.components.library.metadata_extraction_comp.extract_metadata", lambda _path: {"duration": 1.0}
    )

    with _Counter(db) as counter:
        assert _extract_hydrate_input(db, song).duration_seconds == 1.0

    assert not [s for s in counter.statements if "FROM libraries" in s and "WHERE" not in s]
