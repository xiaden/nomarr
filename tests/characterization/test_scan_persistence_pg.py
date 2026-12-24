"""Scan persistence statement counts and folder lookup on real PostgreSQL (#173, #181, #210).

Counts the SQL statements a scan issues, with a SQLAlchemy cursor listener on the real engine, and
reads the plan Postgres chooses for the per-folder lookup.
"""

from __future__ import annotations

import math
from contextlib import contextmanager
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import event, func, select, text

from nomarr.components.library.library_scan_file_ops_comp import remove_deleted_files
from nomarr.helpers.constants.db_batches import SONG_DELETE_BATCH
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongScanUpdate,
    SongUpsertInput,
)
from nomarr.helpers.time_helper import now_ms
from nomarr.persistence.models.song import Song

if TYPE_CHECKING:
    from collections.abc import Iterator

    from nomarr.persistence.db import Database

pytestmark = [pytest.mark.characterization, pytest.mark.requires_database]

_FOLDER_SPEC = "20261222-023509-folder-listing-returns-a-folder-s-subtree-or-its-direct-members-scoped-t"


@contextmanager
def _statements(db: Database) -> Iterator[list[str]]:
    seen: list[str] = []

    def _on_execute(_conn, _cursor, statement, _params, _context, _many) -> None:
        seen.append(statement)

    engine = db._pg_engine
    event.listen(engine, "before_cursor_execute", _on_execute)
    try:
        yield seen
    finally:
        event.remove(engine, "before_cursor_execute", _on_execute)


def _kind(statement: str) -> str:
    return statement.lstrip().split(None, 1)[0].upper()


def _add_songs(db: Database, library: Library, normalized_paths: list[str]) -> None:
    assert library.library_uuid is not None
    identity = LibraryIdentity(library_uuid=library.library_uuid, name=library.name, root_path=library.root_path)
    stamp = now_ms().value
    for start in range(0, len(normalized_paths), 500):
        db.library.add_songs_to_library_batch(
            [
                SongUpsertInput(
                    library=identity,
                    path=f"{library.root_path}/{p}",
                    scan=SongScanUpdate(normalized_path=p, file_size=1, modified_time=stamp, duration_seconds=1.0),
                )
                for p in normalized_paths[start : start + 500]
            ]
        )


@pytest.fixture
def library(db: Database) -> Iterator[Library]:
    for existing in db.library.list_libraries():
        db.library.remove_library(existing)
    lib = db.library.create_library(Library(name="ScanPersist", root_path="/tmp/scan-persist"))
    yield lib
    for existing in db.library.list_libraries():
        db.library.remove_library(existing)


# ── #173: per-folder lookup ──────────────────────────────────────────────

_AWKWARD = [
    "100%_complete/a.mp3",
    "100%_complete/sub/deep.mp3",
    "100Xacomplete/b.mp3",
    "a\\b/c.mp3",
    "ab/c.mp3",
    "Mix/Disc 1/t1.mp3",
    "Mix/Disc 1/sub/t2.mp3",
    "Mix/Disc 10/t3.mp3",
    "Mix/Disc 1_/t4.mp3",
    "Mix/Disc 1/%/odd.mp3",
    "Mix0/x.mp3",
    "Mix/x.mp3",
    "Ünï/cödé.mp3",
    "Ünï/sub/z.mp3",
    "root.mp3",
]


def _expected_direct_members(paths: list[str], folder: str) -> set[str]:
    prefix = folder.rstrip("/") + "/"
    return {p for p in paths if p.startswith(prefix) and "/" not in p[len(prefix) :]}


@pytest.mark.spec(_FOLDER_SPEC)
@pytest.mark.proves("listing the exact folder returns only its direct members")
def test_exact_folder_lookup_returns_the_same_members_for_awkward_names(db: Database, library: Library) -> None:
    _add_songs(db, library, _AWKWARD)
    folders = {p.rsplit("/", 1)[0] for p in _AWKWARD if "/" in p}
    for folder in sorted(folders):
        got = {s.normalized_path for s in db.library.list_songs_in_exact_folder(library, folder)}
        assert got == _expected_direct_members(_AWKWARD, folder), folder
    assert {s.normalized_path for s in db.library.list_songs_in_exact_folder(library, "")} == {"root.mp3"}


@pytest.mark.spec("20261223-084721-a-folder-s-direct-members-are-read-through-a-path-prefix-index")
@pytest.mark.proves("so the anchored prefix LIKE that selects a folder's direct members is an index range scan")
def test_exact_folder_lookup_is_one_statement_served_by_the_prefix_index(db: Database, library: Library) -> None:
    paths = [f"Artist {a}/Album {b}/{t}.mp3" for a in range(40) for b in range(5) for t in range(4)]
    _add_songs(db, library, paths)
    with db._pg_engine.begin() as conn:
        conn.execute(text("ANALYZE songs"))
    with _statements(db) as seen:
        db.library.list_songs_in_exact_folder(library, "Artist 7/Album 3")
    songs_reads = [s for s in seen if "FROM songs" in s]
    assert len(songs_reads) == 1

    # Disable the sequential scan and the trigram bitmap path so the plan shows which index the
    # statement is able to use; the small table would otherwise pick a plan on cost alone.
    with db._pg_engine.begin() as conn:
        conn.execute(text("SET LOCAL enable_seqscan = off"))
        conn.execute(text("SET LOCAL enable_bitmapscan = off"))
        lib_id = conn.execute(text("SELECT id FROM libraries WHERE name = 'ScanPersist'")).scalar_one()
        plan = "\n".join(
            row[0]
            for row in conn.execute(
                text(
                    "EXPLAIN SELECT * FROM songs WHERE library_id = :lib "
                    "AND normalized_path LIKE :p ESCAPE '\\' AND normalized_path NOT LIKE :q ESCAPE '\\'"
                ),
                {"lib": lib_id, "p": "Artist 7/Album 3/%", "q": "Artist 7/Album 3/%/%"},
            )
        )
    assert "ix_songs_library_norm_path_prefix" in plan, plan
    assert "~>=~" in plan, plan  # the anchored LIKE became an index range


# ── #181: deletion of missing files ──────────────────────────────────────


@pytest.mark.spec("20261223-084721-a-scan-deletes-missing-songs-with-one-statement-per-bounded-chunk")
@pytest.mark.proves(
    "with one DELETE per chunk of SONG_DELETE_BATCH paths, after one library lookup per chunk and with no per-song read."
)
def test_removing_missing_files_is_one_delete_per_chunk_and_scoped_to_the_library(
    db: Database, library: Library
) -> None:
    other = db.library.create_library(Library(name="ScanPersistOther", root_path="/tmp/scan-persist"))
    count = SONG_DELETE_BATCH * 2 + 123
    names = [f"A/{i:05d}.mp3" for i in range(count)]
    _add_songs(db, library, [*names, "A/keep.mp3"])
    _add_songs(db, other, names[:10])  # same physical paths in another library
    dead = [f"{library.root_path}/{n}" for n in names] + [f"{library.root_path}/A/never-existed.mp3"]

    with _statements(db) as seen:
        removed = remove_deleted_files(db, library, dead)

    assert removed == count
    chunks = math.ceil(len(dead) / SONG_DELETE_BATCH)
    kinds = [_kind(s) for s in seen if _kind(s) not in {"SAVEPOINT", "RELEASE"}]
    assert kinds.count("DELETE") == chunks
    # The only other statement per chunk resolves the library; no song is read first.
    assert kinds.count("SELECT") == chunks
    assert not [s for s in seen if _kind(s) == "SELECT" and "FROM songs" in s]
    with db._pg_engine.connect() as conn:
        per_library = dict(conn.execute(select(Song.library_id, func.count()).group_by(Song.library_id)).all())
    assert sorted(per_library.values()) == [1, 10]  # "A/keep.mp3" survives; the other library is untouched


@pytest.mark.spec("20261223-084721-a-scan-deletes-missing-songs-with-one-statement-per-bounded-chunk")
@pytest.mark.proves("A library without a library_uuid is refused before any delete.")
def test_removing_missing_files_needs_a_library_uuid_and_accepts_no_paths(db: Database, library: Library) -> None:
    assert remove_deleted_files(db, library, []) == 0
    with pytest.raises(ValueError, match="no library_uuid"):
        remove_deleted_files(db, Library(name="x", root_path="/x"), ["/x/a.mp3"])


# ── #210: progress write ─────────────────────────────────────────────────


@pytest.mark.spec("20261223-084721-recording-scan-progress-is-one-guarded-statement")
@pytest.mark.proves("in a single UPDATE and a single commit")
def test_recording_scan_progress_is_one_statement_and_one_commit(db: Database, library: Library) -> None:
    db.library.start_scan(library, "full", 1000)
    commits: list[int] = []
    engine = db._pg_engine

    def _on_commit(_conn) -> None:
        commits.append(1)

    event.listen(engine, "commit", _on_commit)
    try:
        with _statements(db) as seen:
            db.library.record_scan_progress(library, heartbeat_at=2000, progress=7, total=9)
    finally:
        event.remove(engine, "commit", _on_commit)
    assert [_kind(s) for s in seen if _kind(s) not in {"SAVEPOINT", "RELEASE"}] == ["UPDATE"]
    assert len(commits) == 1
    scan = db.library.get_scan(library)
    assert scan is not None
    assert (scan.heartbeat_at, scan.files_processed, scan.files_found) == (2000, 7, 9)


@pytest.mark.spec("20261223-084721-recording-scan-progress-is-one-guarded-statement")
@pytest.mark.proves("It never changes an older scan.")
def test_recording_scan_progress_only_touches_the_latest_scan_and_keeps_its_errors(
    db: Database, library: Library
) -> None:
    with pytest.raises(ValueError, match="no scan exists"):
        db.library.record_scan_progress(library, heartbeat_at=1)
    with pytest.raises(LookupError):
        db.library.record_scan_progress(Library(name="Nope", root_path="/nope"), heartbeat_at=1)
    db.library.start_scan(library, "full", 1000)
    db.library.complete_scan(library, 1500)
    db.library.start_scan(library, "quick", 2000)
    db.library.record_scan_progress(library, heartbeat_at=2500, progress=3)
    with db._pg_engine.connect() as conn:
        rows = conn.execute(text("SELECT scan_type, files_processed FROM library_scans ORDER BY id")).all()
    assert [tuple(r) for r in rows] == [("full", 0), ("quick", 3)]
