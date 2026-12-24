"""Real PostgreSQL evidence that the per-file tag-write guard holds no lock.

A guard that takes ``SELECT ... FOR UPDATE`` on the library row and keeps it until the write's
commit makes every other writer wait behind one that sits idle in a transaction while it writes a
file, so a job's concurrent writers run one at a time. These run in the ``database-tests`` CI tier;
locally they require ``NOMARR_TEST_DATABASE_URL`` (or the testcontainer fallback).
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import text

from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.exceptions import LibraryOperationConflict

if TYPE_CHECKING:
    from nomarr.persistence.db import Database

pytestmark = [pytest.mark.characterization, pytest.mark.requires_database]


def _library(db: Database) -> Library:
    suffix = uuid.uuid4().hex[:10]
    return db.library.create_library(Library(name=f"Guard-{suffix}", root_path=f"/tmp/guard-{suffix}"))


@pytest.mark.spec("20261222-030522-a-per-file-tag-write-reads-the-scan-state-without-taking-a-lock")
@pytest.mark.proves("it holds no lock on the library or its pipeline-state rows while the file is written")
def test_the_guard_leaves_no_transaction_and_no_lock_behind(db: Database, pg_engine) -> None:
    library = _library(db)
    db.library.assert_physical_write_allowed(library)
    try:
        assert not db._scoped().in_transaction()
        with pg_engine.connect() as other:
            # NOWAIT fails at once (55P03) if any session still holds the row.
            other.execute(text("SET lock_timeout = 0"))
            locked = other.execute(
                text("SELECT id FROM libraries WHERE name = :name FOR UPDATE NOWAIT"), {"name": library.name}
            ).scalar_one()
            assert locked is not None
            other.rollback()
    finally:
        db.release_thread_session()


@pytest.mark.spec("20261222-030522-a-per-file-tag-write-reads-the-scan-state-without-taking-a-lock")
@pytest.mark.proves(
    "Before writing one file, a tag write checks that its library is not scanning with a plain read that ends its own transaction"
)
def test_the_guard_still_refuses_a_write_while_the_library_scans(db: Database) -> None:
    library = _library(db)
    db.library.regions.admit_scan(library)
    try:
        with pytest.raises(LibraryOperationConflict):
            db.library.assert_physical_write_allowed(library)
        assert not db._scoped().in_transaction()
    finally:
        db.release_thread_session()
