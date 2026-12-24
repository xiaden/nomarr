"""Persistence facade tests for the domain ``LibraryRegionsDb`` surface.

These use repository doubles (``MagicMock``) — no real database — and prove the
hard domain boundary (ADR-032/041/043):

- rows are mapped to domain ``Library`` values before returning;
- generated primary-key ids never cross the facade boundary;
- arbitrary storage dictionaries are rejected (``update_library`` takes a typed
  ``LibraryUpdate`` command, not a ``fields`` dict);
- natural-key ``(name, root_path)`` lookup is deterministic;
- pipeline state is row-backed inside persistence without leaking row payloads.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.helpers.constants.pipeline_states import ML_AXIS, SCAN_AXIS
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.library_domain_dataclasses import LibraryPipelineState, LibraryUpdate
from nomarr.helpers.dto.repo_dto import LibraryRow
from nomarr.persistence.api.library_regions import LibraryRegionsDb


def _row(**overrides: object) -> LibraryRow:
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


def _make_regions(
    *,
    library_repo: MagicMock | None = None,
    pipeline_repo: MagicMock | None = None,
) -> tuple[LibraryRegionsDb, MagicMock, MagicMock]:
    library_repo = library_repo or MagicMock()
    pipeline_repo = pipeline_repo or MagicMock()
    regions = LibraryRegionsDb(
        session=MagicMock(),
        library_repo=library_repo,
        song_state_repo=MagicMock(),
        pipeline_repo=pipeline_repo,
    )
    return regions, library_repo, pipeline_repo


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


# ── create / update (typed commands, timestamps) ──────────────────────────


@pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
@pytest.mark.proves("it is refused or returns nothing")
@pytest.mark.unit
def test_update_library_raises_when_natural_key_missing() -> None:
    regions, library_repo, _ = _make_regions()
    library_repo.get_library_by_natural_key = MagicMock(return_value=None)

    with pytest.raises(LookupError):
        regions.update_library(_main_library(), LibraryUpdate(name="x"))


# ── pipeline state (row-backed, no payload leak) ──────────────────────────


@pytest.mark.spec("20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes")
@pytest.mark.proves("A change is checked to stay within its own state and leaves the others alone.")
@pytest.mark.unit
def test_set_pipeline_axis_validates_and_returns_state() -> None:
    regions, library_repo, pipeline_repo = _make_regions()
    library_repo.get_library_by_natural_key = MagicMock(return_value=_row())
    library_repo.get_pipeline_state = MagicMock(
        return_value={
            "scan_state": SCAN_AXIS[1],
            "ml_state": ML_AXIS[2],
            "calibration_state": "calibrated",
            "tag_write_state": "written",
        }
    )

    result = regions.set_pipeline_axis(_main_library(), "scan_state", SCAN_AXIS[1])

    pipeline_repo.upsert_pipeline_state.assert_called_once_with(7, "scan_state", {"state": SCAN_AXIS[1]})
    assert isinstance(result, LibraryPipelineState)
    assert result.scan_state == SCAN_AXIS[1]


@pytest.mark.spec("20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes")
@pytest.mark.proves("A change is checked to stay within its own state and leaves the others alone.")
@pytest.mark.unit
def test_set_pipeline_axis_rejects_unknown_axis() -> None:
    regions, *_ = _make_regions()

    with pytest.raises(ValueError, match="pipeline axis"):
        regions.set_pipeline_axis(_main_library(), "bogus_axis", SCAN_AXIS[1])


@pytest.mark.spec("20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes")
@pytest.mark.proves("A change is checked to stay within its own state and leaves the others alone.")
@pytest.mark.unit
def test_set_pipeline_axis_rejects_invalid_state() -> None:
    regions, *_ = _make_regions()

    with pytest.raises(ValueError, match="Invalid state"):
        regions.set_pipeline_axis(_main_library(), "scan_state", "not-a-pole")


@pytest.mark.spec("20261221-101950-a-refused-or-failed-write-changes-nothing")
@pytest.mark.proves("A request refused for bad input changes nothing.")
@pytest.mark.unit
def test_change_write_mode_rejects_unknown_mode_before_persistence() -> None:
    regions, library_repo, pipeline_repo = _make_regions()
    library_repo.get_library_by_natural_key = MagicMock(return_value=_row())

    with pytest.raises(ValueError, match="Invalid file_write_mode"):
        regions.change_write_mode(_main_library(), "ultra")

    pipeline_repo.change_write_mode.assert_not_called()


@pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
@pytest.mark.proves("it is refused or returns nothing")
@pytest.mark.unit
def test_change_write_mode_raises_when_natural_key_missing() -> None:
    regions, library_repo, _ = _make_regions()
    library_repo.get_library_by_natural_key = MagicMock(return_value=None)

    with pytest.raises(LookupError):
        regions.change_write_mode(_main_library(), "minimal")


# ── no caller-managed transactions (UoW lives inside persistence) ──────────


@pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
@pytest.mark.proves("Nothing outside persistence sees rows, ids, columns, sessions, transactions or SQL")
@pytest.mark.unit
def test_regions_facade_exposes_no_transaction_or_session_surface() -> None:
    """Callers manage no transactions: the facade never surfaces a ``session``,
    ``commit``, ``rollback``, ``begin`` or transaction context. Unit-of-work
    (flush/commit) is owned by the persistence layer internally.
    """
    forbidden = {
        "session",
        "transaction",
        "begin",
        "begin_transaction",
        "commit",
        "rollback",
        "flush",
        "require_transaction",
    }
    assert not any(name in dir(LibraryRegionsDb) for name in forbidden), (
        f"LibraryRegionsDb must not expose a transaction/session surface to callers "
        f"(found one of {sorted(forbidden & set(dir(LibraryRegionsDb)))})."
    )


@pytest.mark.spec("20261221-101950-storage-identifiers-never-leave-persistence")
@pytest.mark.proves(
    "Generated database identifiers (row ids, primary and foreign keys, edge ids, storage-key encodings) and raw rows stay inside the persistence layer"
)
@pytest.mark.unit
def test_get_libraries_in_axis_state_maps_ids_to_domain() -> None:
    regions, library_repo, pipeline_repo = _make_regions()
    pipeline_repo.list_libraries_in_pipeline_state = MagicMock(return_value=[7, 8])
    library_repo.get_library = MagicMock(side_effect=[_row(), _row(id=8, name="alt", path="/alt")])

    result = regions.get_libraries_in_axis_state("scan_state", SCAN_AXIS[1])

    assert [lib.name for lib in result] == ["main", "alt"]
    assert all(isinstance(lib, Library) for lib in result)
    pipeline_repo.list_libraries_in_pipeline_state.assert_called_once_with("scan_state", SCAN_AXIS[1])
    # resolved ids stay internal — only Library values cross the boundary
    assert all(not hasattr(lib, "id") for lib in result)
