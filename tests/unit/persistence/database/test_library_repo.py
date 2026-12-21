"""Unit tests for LibraryRepository."""

from __future__ import annotations

import uuid

import pytest

from nomarr.helpers.exceptions import DatabaseStateError, DuplicateEntityError
from nomarr.persistence.database.library_repo import LibraryRepository


@pytest.mark.unit
@pytest.mark.integration
class TestLibraryRepository:
    """Tests for LibraryRepository CRUD and query methods."""

    @pytest.mark.spec("20261221-073410-a-library-name-is-unique")
    def test_add_library_duplicate_name_raises(self, pg_session) -> None:
        """A duplicate ``name`` insert is rejected by the UNIQUE constraint."""
        repo = LibraryRepository(pg_session)
        payload = {
            "name": "Dup Name",
            "path": "/music/dup",
            "library_type": "music",
            "auto_tag": 0,
            "auto_curate": 0,
            "created_at": 3100,
            "updated_at": 3100,
        }
        repo.add_library(payload)
        with pytest.raises((DuplicateEntityError, DatabaseStateError)):
            repo.add_library({**payload, "path": "/music/dup2"})
        # No duplicate row was created.
        names = [row["name"] for row in repo.list_libraries() if row["name"] == "Dup Name"]
        assert len(names) == 1

    @pytest.mark.spec("20261221-073410-listing-enabled-libraries-returns-every-library-whose-type-is-not-disabl")
    def test_list_libraries_enabled_only(self, pg_session) -> None:
        """list_libraries(enabled_only=True) should exclude disabled types."""
        repo = LibraryRepository(pg_session)
        repo.add_library(
            {
                "name": "Enabled Lib",
                "path": "/music/enabled",
                "library_type": "music",
                "auto_tag": 0,
                "auto_curate": 0,
                "created_at": 5000,
                "updated_at": 5000,
            }
        )
        repo.add_library(
            {
                "name": "Disabled Lib",
                "path": "/music/disabled",
                "library_type": "disabled",
                "auto_tag": 0,
                "auto_curate": 0,
                "created_at": 5001,
                "updated_at": 5001,
            }
        )
        result = repo.list_libraries(enabled_only=True)
        names = [lib["name"] for lib in result]
        assert "Enabled Lib" in names
        assert "Disabled Lib" not in names


def _add_library(repo: LibraryRepository, name: str, path: str, *, seed: int = 20000) -> int:
    return repo.add_library(
        {
            "name": name,
            "path": path,
            "library_type": "music",
            "auto_tag": 0,
            "auto_curate": 0,
            "created_at": seed,
            "updated_at": seed,
        }
    )


@pytest.mark.unit
@pytest.mark.integration
class TestLibraryUuidIdentity:
    """The repository round-trips an immutable minted library UUID."""

    @pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
    def test_add_library_mints_a_uuid(self, pg_session) -> None:
        repo = LibraryRepository(pg_session)
        lib_id = _add_library(repo, "Uuid Mint", "/music/uuid-mint")
        row = repo.get_library(lib_id)
        assert row is not None
        minted = row["library_uuid"]
        assert isinstance(minted, str) and minted
        uuid.UUID(minted)

    @pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
    def test_distinct_libraries_receive_distinct_uuids(self, pg_session) -> None:
        repo = LibraryRepository(pg_session)
        first = repo.get_library(_add_library(repo, "Uuid A", "/music/uuid-a", seed=20001))
        second = repo.get_library(_add_library(repo, "Uuid B", "/music/uuid-b", seed=20002))
        assert first is not None and second is not None
        assert first["library_uuid"] != second["library_uuid"]

    @pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
    def test_uuid_is_immutable_across_rename_and_root_path_update(self, pg_session) -> None:
        repo = LibraryRepository(pg_session)
        lib_id = _add_library(repo, "Immutable", "/music/immutable", seed=20003)
        before = repo.get_library(lib_id)
        assert before is not None
        repo.update_library(lib_id, {"name": "Renamed", "path": "/music/moved"})
        after = repo.get_library(lib_id)
        assert after is not None
        assert after["name"] == "Renamed"
        assert after["path"] == "/music/moved"
        assert after["library_uuid"] == before["library_uuid"]

    @pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
    def test_delete_recreate_mints_a_new_uuid(self, pg_session) -> None:
        repo = LibraryRepository(pg_session)
        first_id = _add_library(repo, "Recreate", "/music/recreate", seed=20004)
        first = repo.get_library(first_id)
        assert first is not None
        repo.delete_library(first_id)
        second_id = _add_library(repo, "Recreate", "/music/recreate", seed=20005)
        second = repo.get_library(second_id)
        assert second is not None
        assert second["library_uuid"] != first["library_uuid"]

    @pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
    def test_get_library_by_uuid_round_trips_and_rejects_unknown(self, pg_session) -> None:
        repo = LibraryRepository(pg_session)
        lib_id = _add_library(repo, "By Uuid", "/music/by-uuid", seed=20006)
        row = repo.get_library(lib_id)
        assert row is not None
        assert repo.get_library_by_uuid(row["library_uuid"]) is not None
        assert repo.get_library_by_uuid("00000000-0000-0000-0000-000000000000") is None
        # A malformed UUID fails the lookup deterministically; it never falls
        # back to name or integer identity.
        assert repo.get_library_by_uuid("not-a-uuid") is None
