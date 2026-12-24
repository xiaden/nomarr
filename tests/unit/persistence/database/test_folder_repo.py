"""Unit tests for FolderRepository."""

from __future__ import annotations

import pytest
from sqlalchemy import insert

from nomarr.persistence.database.folder_repo import FolderRepository
from nomarr.persistence.models.library import Library


def _create_library(session) -> int:
    """Helper: insert a library row and return its id."""
    r = session.execute(
        insert(Library).values(
            name="Folder Lib",
            path="/folder/lib",
            library_type="music",
            auto_curate=0,
            created_at=1000,
            updated_at=1000,
        )
    )
    return r.inserted_primary_key[0]


@pytest.mark.unit
@pytest.mark.integration
@pytest.mark.requires_database
class TestFolderRepository:
    """Tests for FolderRepository CRUD and hierarchy query methods."""

    @pytest.mark.spec("20261221-061020-folder-scan-records-are-stored-per-library-path-and-stale-ones-are-remov")
    @pytest.mark.proves("holding modification time and file count")
    def test_add_library_folder(self, pg_session) -> None:
        """add_library_folder should create a folder linked to a library."""
        lib_id = _create_library(pg_session)
        repo = FolderRepository(pg_session)
        folder_id = repo.add_library_folder(
            lib_id,
            {
                "parent_id": None,
                "path": "/music/library1",
                "name": "library1",
                "mtime": 123,
                "file_count": 7,
                "last_scanned_at": 456,
            },
        )
        assert isinstance(folder_id, int)
        assert folder_id > 0
        result = repo.get_folder(folder_id)
        assert result is not None
        assert result.path == "/music/library1"
        assert result.name == "library1"
        assert result.mtime == 123
        assert result.file_count == 7
        assert result.last_scanned_at == 456

    @pytest.mark.spec("20261221-061020-folder-scan-records-are-stored-per-library-path-and-stale-ones-are-remov")
    @pytest.mark.proves("found by library and relative path")
    def test_get_folder_by_path(self, pg_session) -> None:
        """get_folder_by_path should find folder by library_id and path."""
        lib_id = _create_library(pg_session)
        repo = FolderRepository(pg_session)
        repo.add_folder(
            {
                "library_id": lib_id,
                "parent_id": None,
                "path": "/music/unique",
                "name": "unique",
            }
        )
        result = repo.get_folder_by_path(lib_id, "/music/unique")
        assert result is not None
        assert result.path == "/music/unique"
        assert result.name == "unique"

    @pytest.mark.spec("20261221-061020-folder-scan-records-are-stored-per-library-path-and-stale-ones-are-remov")
    @pytest.mark.proves("records for folders that no longer exist on disk are deleted")
    def test_replace_library_folders(self, pg_session) -> None:
        """replace_library_folders should reconcile the library's folders."""
        lib_id = _create_library(pg_session)
        repo = FolderRepository(pg_session)
        repo.add_folder(
            {
                "library_id": lib_id,
                "parent_id": None,
                "path": "/music/old1",
                "name": "old1",
            }
        )
        repo.add_folder(
            {
                "library_id": lib_id,
                "parent_id": None,
                "path": "/music/old2",
                "name": "old2",
            }
        )
        new_folders = [
            {"parent_id": None, "path": "/music/new1", "name": "new1"},
            {"parent_id": None, "path": "/music/new2", "name": "new2"},
        ]
        repo.replace_library_folders(lib_id, new_folders)
        result = repo.list_folders_for_library(lib_id)
        assert len(result) == 2
        paths = [f.path for f in result]
        assert "/music/new1" in paths
        assert "/music/new2" in paths
        assert "/music/old1" not in paths
