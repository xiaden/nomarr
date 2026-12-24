"""Unit tests for ScanRepository."""

from __future__ import annotations

import pytest
from sqlalchemy import insert, select

from nomarr.persistence.database.scan_repo import ScanRepository
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.library_scan import LibraryScan


def _create_library(session) -> int:
    """Helper: insert a library row and return its id."""
    r = session.execute(
        insert(Library).values(
            name="Scan Lib",
            path="/scan/lib",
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
class TestScanRepository:
    """Tests for ScanRepository CRUD and query methods."""

    @pytest.mark.spec("20261221-073410-a-library-s-scan-status-is-read-from-its-most-recent-scan-record")
    def test_get_scan_record_returns_most_recent(self, pg_session) -> None:
        """get_scan_record should return the most recent scan when multiple exist."""
        lib_id = _create_library(pg_session)
        repo = ScanRepository(pg_session)
        repo.create_scan(
            {
                "library_id": lib_id,
                "scan_type": "full",
                "status": "completed",
                "started_at": 2000,
                "finished_at": 3000,
                "files_found": 50,
                "files_processed": 50,
                "error": None,
            }
        )
        repo.create_scan(
            {
                "library_id": lib_id,
                "scan_type": "incremental",
                "status": "completed",
                "started_at": 4000,
                "finished_at": 5000,
                "files_found": 10,
                "files_processed": 10,
                "error": None,
            }
        )
        result = repo.get_scan_record(lib_id)
        assert result is not None
        assert result["scan_type"] == "incremental"

    @pytest.mark.spec("20261221-061019-library-scans-enforce-one-active-scan-and-typed-scan-state")
    def test_update_scan(self, pg_session) -> None:
        """update_scan should modify specified fields."""
        lib_id = _create_library(pg_session)
        repo = ScanRepository(pg_session)
        scan_id = repo.create_scan(
            {
                "library_id": lib_id,
                "scan_type": "full",
                "status": "running",
                "started_at": 4000,
                "finished_at": None,
                "files_found": 0,
                "files_processed": 0,
                "error": None,
            }
        )
        repo.update_scan(scan_id, {"status": "completed", "files_processed": 50})
        result = repo.get_scan_record(lib_id)
        assert result is not None
        assert result["status"] == "completed"
        assert result["files_processed"] == 50
        assert result["scan_type"] == "full"  # unchanged

    @pytest.mark.spec("20261221-061019-library-scans-enforce-one-active-scan-and-typed-scan-state")
    def test_update_current_scan_does_not_mutate_an_older_scan(self, pg_session) -> None:
        """A stale operation must not update after a newer row is inserted."""
        lib_id = _create_library(pg_session)
        repo = ScanRepository(pg_session)
        old_scan_id = repo.create_scan(
            {
                "library_id": lib_id,
                "scan_type": "full",
                "status": "running",
                "started_at": 4000,
                "finished_at": None,
                "files_found": 0,
                "files_processed": 0,
                "error": None,
            }
        )
        new_scan_id = repo.create_scan(
            {
                "library_id": lib_id,
                "scan_type": "incremental",
                "status": "in_progress",
                "started_at": 6000,
                "finished_at": None,
                "files_found": 0,
                "files_processed": 0,
                "error": None,
            }
        )

        # Stale attempt to mark the older (non-current) scan completed is rejected.
        assert repo.update_current_scan(lib_id, old_scan_id, {"status": "completed"}) is False

        old_row = pg_session.execute(select(LibraryScan).where(LibraryScan.id == old_scan_id)).scalar_one()
        latest_row = pg_session.execute(select(LibraryScan).where(LibraryScan.id == new_scan_id)).scalar_one()
        # The distinguishing status proves the stale write was a no-op.
        assert old_row.status == "running"
        assert old_row.finished_at is None
        assert latest_row.status == "in_progress"

    @pytest.mark.spec("20261221-061019-library-scans-enforce-one-active-scan-and-typed-scan-state")
    def test_update_current_scan_updates_latest_scan(self, pg_session) -> None:
        """update_current_scan should update the latest scan and return True."""
        lib_id = _create_library(pg_session)
        repo = ScanRepository(pg_session)
        scan_id = repo.create_scan(
            {
                "library_id": lib_id,
                "scan_type": "full",
                "status": "running",
                "started_at": 4000,
                "finished_at": None,
                "files_found": 0,
                "files_processed": 0,
                "error": None,
            }
        )

        assert (
            repo.update_current_scan(
                lib_id, scan_id, {"status": "completed", "finished_at": 5000, "files_processed": 50}
            )
            is True
        )

        result = repo.get_scan_record(lib_id)
        assert result is not None
        assert result["status"] == "completed"
        assert result["finished_at"] == 5000
        assert result["files_processed"] == 50
        assert result["started_at"] == 4000  # unchanged


@pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
@pytest.mark.unit
@pytest.mark.integration
@pytest.mark.requires_database
@pytest.mark.proves("A library is resolved by its UUID even when the name or path it was given is stale.")
def test_progress_of_a_scan_reaches_a_library_renamed_while_it_ran(pg_session) -> None:
    lib_id = _create_library(pg_session)
    library_uuid = pg_session.execute(select(Library.library_uuid).where(Library.id == lib_id)).scalar_one()
    repo = ScanRepository(pg_session)
    repo.create_scan(
        {"library_id": lib_id, "scan_type": "full", "status": "in_progress", "started_at": 1, "heartbeat_at": 1}
    )
    pg_session.execute(Library.__table__.update().where(Library.id == lib_id).values(name="Renamed", path="/moved"))

    stale_key_only = repo.update_latest_scan_by_library_key("Scan Lib", "/scan/lib", {"files_processed": 4})
    by_uuid = repo.update_latest_scan_by_library_key(
        "Scan Lib", "/scan/lib", {"files_processed": 4}, library_uuid=library_uuid
    )

    assert stale_key_only is False
    assert by_uuid is True
    assert repo.get_scan_record(lib_id)["files_processed"] == 4
