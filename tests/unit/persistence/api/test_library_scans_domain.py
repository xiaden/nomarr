"""Persistence facade tests for the domain ``LibraryScansDb`` surface.

These use repository doubles (``MagicMock``) — no real database — and prove the
hard domain boundary (ADR-032/041/043) for scan lifecycle intents:

- a ``Library`` natural ``(name, root_path)`` key is resolved to a storage
  library id *internally* and that id never crosses the facade boundary;
- storage ``LibraryScanRow`` values are mapped to domain ``LibraryScan``
  before returning — the generated scan ``id`` and ``library_id`` FK are
  dropped;
- stale-scan writes are rejected (``update_current_scan`` returning ``False``);
- ``start_scan`` returns a ``LibraryScan`` (not a generated id); ``add_scan``
  (the old row/dict-payload escape) is gone.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dto.repo_dto import LibraryRow, LibraryScanRow
from nomarr.persistence.api.library_scans import LibraryScansDb


def _library_row(**overrides: object) -> LibraryRow:
    base = {
        "id": 7,
        "library_uuid": "00000000-0000-0000-0000-000000000007",
        "name": "main",
        "path": "/music",
        "library_type": "music",
        "auto_curate": 0,
        "watch_mode": "off",
        "file_write_mode": "full",
        "created_at": 100,
        "updated_at": 200,
    }
    return LibraryRow(**{**base, **overrides})


def _scan_row(**overrides: object) -> LibraryScanRow:
    base = {
        "id": 41,
        "library_id": 7,
        "scan_type": "full",
        "status": "in_progress",
        "started_at": 1000,
        "heartbeat_at": 2000,
        "finished_at": None,
        "files_found": 5,
        "files_processed": 2,
        "error": None,
    }
    return LibraryScanRow(**{**base, **overrides})


def _make_scans(
    *,
    scan_repo: MagicMock | None = None,
    library_repo: MagicMock | None = None,
) -> tuple[LibraryScansDb, MagicMock, MagicMock]:
    scan_repo = scan_repo or MagicMock()
    library_repo = library_repo or MagicMock()
    scans = LibraryScansDb(
        session=MagicMock(),
        scan_repo=scan_repo,
        library_repo=library_repo,
    )
    return scans, scan_repo, library_repo


def _main_library() -> Library:
    return Library(
        name="main",
        root_path="/music",
        is_enabled=True,
        watch_mode="off",
        file_write_mode="full",
        library_auto_write=False,
        created_at=100,
        updated_at=200,
    )


# ── row → domain mapping (internal FK resolution, no id leaks) ─────────────


@pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
@pytest.mark.proves("it is refused or returns nothing")
@pytest.mark.unit
def test_get_scan_returns_none_when_no_record() -> None:
    scans, scan_repo, library_repo = _make_scans()
    library_repo.get_library_by_natural_key = MagicMock(return_value=_library_row())
    scan_repo.get_scan_record = MagicMock(return_value=None)

    assert scans.get_scan(_main_library()) is None


@pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
@pytest.mark.proves("it is refused or returns nothing")
@pytest.mark.unit
def test_scan_raises_when_library_unknown() -> None:
    scans, _, library_repo = _make_scans()
    library_repo.get_library_by_natural_key = MagicMock(return_value=None)

    with pytest.raises(LookupError):
        scans.get_scan(_main_library())


# ── record_scan_progress / complete_scan (typed writes, stale rejection) ───


@pytest.mark.spec("20261221-101950-a-refused-or-failed-write-changes-nothing")
@pytest.mark.proves("No failure is silent")
@pytest.mark.unit
def test_record_scan_progress_names_a_missing_scan_or_library() -> None:
    scans, scan_repo, library_repo = _make_scans()
    scan_repo.update_latest_scan_by_library_key = MagicMock(return_value=False)
    library_repo.get_library_by_natural_key = MagicMock(return_value=_library_row())
    scan_repo.get_scan_record = MagicMock(return_value=None)
    with pytest.raises(ValueError, match="no scan exists"):
        scans.record_scan_progress(_main_library(), heartbeat_at=3000)

    library_repo.get_library_by_natural_key = MagicMock(return_value=None)
    with pytest.raises(LookupError):
        scans.record_scan_progress(_main_library(), heartbeat_at=3000)


@pytest.mark.spec("20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca")
@pytest.mark.proves("A late write of an older scan changes nothing.")
@pytest.mark.unit
def test_complete_scan_rejects_stale_write() -> None:
    scans, scan_repo, library_repo = _make_scans()
    library_repo.get_library_by_natural_key = MagicMock(return_value=_library_row())
    scan_repo.get_scan_record = MagicMock(return_value=_scan_row())
    scan_repo.update_current_scan = MagicMock(return_value=False)

    with pytest.raises(ValueError, match="no longer current"):
        scans.complete_scan(_main_library(), 9000)


# ── remove_scan (no id, no payload leaks) ──────────────────────────────────


@pytest.mark.spec("20261224-131634-a-library-stays-the-same-library-when-it-is-renamed-or-moved")
@pytest.mark.proves(
    "A scan, a job or a page that started before the change goes on with the same library and reads its current name and folder."
)
@pytest.mark.unit
def test_a_scan_resolves_a_library_by_uuid_when_its_name_and_root_are_stale() -> None:
    """A library renamed or moved during a scan is still the library that scan belongs to."""
    scans, scan_repo, library_repo = _make_scans()
    library_repo.get_library_by_uuid = MagicMock(return_value=_library_row())
    scan_repo.get_scan_record = MagicMock(return_value=_scan_row())
    stale = Library(name="old name", root_path="/old/root", library_uuid="00000000-0000-0000-0000-000000000007")

    result = scans.get_scan(stale)

    assert result is not None
    library_repo.get_library_by_uuid.assert_called_once_with("00000000-0000-0000-0000-000000000007")
    library_repo.get_library_by_natural_key.assert_not_called()
    scan_repo.get_scan_record.assert_called_once_with(7)
