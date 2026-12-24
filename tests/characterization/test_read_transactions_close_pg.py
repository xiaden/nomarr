"""Reads never leave a pooled connection idle in a transaction.

Spec: request threads keep their thread-local session between requests, so a
transaction left open by a read holds its pool connection until the process
restarts. On 2026-12-20 production ran out of all 15 pool connections this way
(every one "idle in transaction", the oldest for 1 h 38 min). Each test below
runs one read on a session with no transaction and requires that no transaction
is left open afterwards, except where the caller needs it held (locking reads).
"""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING, Any

import pytest
from sqlalchemy import func, select, text

from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
from nomarr.helpers.dataclasses.song_tag_dataclass import TagRef
from nomarr.helpers.exceptions import EntityNotFoundError
from nomarr.persistence.models.library import Library as LibraryModel
from nomarr.persistence.sql.exceptions import map_persistence_exceptions

if TYPE_CHECKING:
    from collections.abc import Callable

    from nomarr.persistence.db import Database

pytestmark = pytest.mark.requires_database


def _left_open(db: Database, read: Callable[[], Any]) -> bool:
    """Run *read* on a session with no transaction; report whether one is left open."""
    session = db._scoped()
    session.rollback()
    with contextlib.suppress(EntityNotFoundError):
        read()
    left_open = session.in_transaction()
    session.rollback()
    return left_open


@pytest.mark.spec("20261222-034800-persistence-is-synchronous-with-one-session-per-thread-and-translates-st")
@pytest.mark.proves("every read closes the transaction it opened")
def test_song_lookup_by_identity_closes_its_transaction(db: Database, seed_data: dict[str, Any]) -> None:
    """Spec: GET /library/{lib}/errored-file leaked through song_repo.get_song_ids_by_normalized_paths."""
    song = seed_data["song_identities"][0]
    assert not _left_open(db, lambda: db.library.list_songs_by_identity([song]))


@pytest.mark.spec("20261222-034800-persistence-is-synchronous-with-one-session-per-thread-and-translates-st")
@pytest.mark.proves("every read closes the transaction it opened")
def test_song_tags_for_unpinned_song_close_their_transaction(db: Database, seed_data: dict[str, Any]) -> None:
    """Spec: GET /analytics/tag-frequencies leaked resolving songs that had no cached storage id."""
    library = seed_data["song_identities"][0].library
    unpinned = SongIdentity(library=library, normalized_path="never/cached.flac")
    assert not _left_open(db, lambda: db.library.list_song_tags_for_songs([unpinned]))


@pytest.mark.spec("20261222-034800-persistence-is-synchronous-with-one-session-per-thread-and-translates-st")
@pytest.mark.proves("every read closes the transaction it opened")
def test_missing_tag_lookup_closes_its_transaction(db: Database, seed_data: dict[str, Any]) -> None:
    """Spec: GET /metadata/artist/<unknown> leaked through tag_repo.get_tag_ids_by_identities."""
    assert not _left_open(db, lambda: db.library.get_tag(TagRef(name="artist", value="no such artist")))


@pytest.mark.spec("20261222-034800-persistence-is-synchronous-with-one-session-per-thread-and-translates-st")
@pytest.mark.proves("every read closes the transaction it opened")
def test_read_that_raises_closes_its_transaction(db: Database) -> None:
    """Spec: a not-found error inside a wrapped read must not abandon the transaction."""
    session = db._scoped()

    def read() -> None:
        with map_persistence_exceptions(session):
            session.execute(select(LibraryModel.id).where(LibraryModel.id == -1)).one()

    assert not _left_open(db, read)


@pytest.mark.spec("20261222-034800-persistence-is-synchronous-with-one-session-per-thread-and-translates-st")
@pytest.mark.proves("every read closes the transaction it opened")
def test_read_followed_by_a_non_database_error_closes_its_transaction(db: Database) -> None:
    """Spec: code that fails after its read inside the wrapper must not abandon the transaction."""
    session = db._scoped()

    def read() -> None:
        with map_persistence_exceptions(session):
            session.execute(select(func.count()).select_from(LibraryModel)).all()
            raise EntityNotFoundError("checked after the read")

    assert not _left_open(db, read)


@pytest.mark.spec("20261222-034800-persistence-is-synchronous-with-one-session-per-thread-and-translates-st")
@pytest.mark.proves("every read closes the transaction it opened")
def test_raw_sql_read_with_set_local_closes_its_transaction(db: Database) -> None:
    """Spec: vector search runs SET LOCAL then a select as raw SQL; that is a read, not a write."""
    session = db._scoped()

    def read() -> None:
        with map_persistence_exceptions(session):
            session.execute(text("SET LOCAL hnsw.ef_search = 40"))
            session.execute(text("SELECT EXISTS (SELECT 1 FROM pg_indexes WHERE indexname = 'none')")).scalar()

    assert not _left_open(db, read)


@pytest.mark.spec("20261221-102010-mood-replacements-for-the-same-song-serialize-on-the-song-row")
@pytest.mark.proves("an overlapping write for the same song waits and then replaces the result completely")
def test_locking_read_keeps_its_transaction_for_the_caller(db: Database, seed_data: dict[str, Any]) -> None:
    """Spec: SELECT ... FOR UPDATE holds row locks until its caller commits; closing it early drops them."""
    session = db._scoped()

    def read() -> None:
        with map_persistence_exceptions(session):
            session.execute(select(LibraryModel.id).with_for_update()).all()

    assert _left_open(db, read)
