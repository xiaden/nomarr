"""The folder cache's compare-and-set moves only a row that still holds the expected values."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import insert, select

from nomarr.persistence.database.folder_repo import FolderRepository
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.library_folder import LibraryFolder

pytestmark = pytest.mark.requires_database


def _library_with_folder(session) -> int:
    library_id = session.execute(
        insert(Library).values(
            name=f"Folder CAS {uuid.uuid4().hex[:8]}",
            path="/cas/lib",
            library_type="music",
            auto_curate=0,
            created_at=1000,
            updated_at=1000,
        )
    ).inserted_primary_key[0]
    session.execute(insert(LibraryFolder).values(library_id=library_id, path="A/B", name="B", mtime=100, file_count=12))
    session.commit()
    return int(library_id)


def _mtime(session, library_id: int) -> int:
    return session.execute(
        select(LibraryFolder.mtime).where(LibraryFolder.library_id == library_id, LibraryFolder.path == "A/B")
    ).scalar_one()


@pytest.mark.spec("20261222-071505-a-folder-that-only-nomarr-s-own-tag-writes-changed-keeps-its-quick-scan-")
@pytest.mark.proves("only when the cache still holds the before values and the file count is unchanged")
def test_compare_and_set_moves_only_an_unchanged_row(pg_session) -> None:
    library_id = _library_with_folder(pg_session)
    repo = FolderRepository(pg_session)

    assert repo.advance_folder_mtime(library_id, "A/B", expected_mtime=99, file_count=12, new_mtime=300) is False
    assert repo.advance_folder_mtime(library_id, "A/B", expected_mtime=100, file_count=11, new_mtime=300) is False
    assert _mtime(pg_session, library_id) == 100

    assert repo.advance_folder_mtime(library_id, "A/B", expected_mtime=100, file_count=12, new_mtime=300) is True
    assert _mtime(pg_session, library_id) == 300
