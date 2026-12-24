"""PostgreSQL tests for ``PipelineRepository.list_libraries_in_pipeline_state``."""

from __future__ import annotations

import uuid

import pytest

from nomarr.helpers.constants import PIPELINE_DEFAULTS
from nomarr.persistence.database.library_repo import LibraryRepository
from nomarr.persistence.database.pipeline_repo import PipelineRepository

_SCAN = "scan_state"
_DEFAULT = PIPELINE_DEFAULTS[_SCAN]
_OTHER = "scanned" if _DEFAULT != "scanned" else "scanning"


def _library(repo: LibraryRepository) -> int:
    token = uuid.uuid4().hex
    return repo.add_library(
        {
            "name": f"pipeline-{token}",
            "path": f"/music/{token}",
            "library_type": "music",
            "auto_curate": 0,
            "created_at": 1,
            "updated_at": 1,
        }
    )


@pytest.mark.unit
@pytest.mark.integration
@pytest.mark.requires_database
class TestListLibrariesInPipelineState:
    """The state comparison runs in SQL, with defaults for absent state."""

    @pytest.mark.spec("20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes")
    @pytest.mark.proves(
        "A library with no stored pipeline rows reads as the defaults (not scanned, not ML processed, not calibrated, not written)."
    )
    def test_matches_stored_state_and_applies_default_for_absent_state(self, pg_session) -> None:
        """Stored value matches by equality; a missing row or a row without "state" counts as the default."""
        libs = LibraryRepository(pg_session)
        repo = PipelineRepository(pg_session)
        stored_other = _library(libs)
        stored_default = _library(libs)
        no_row = _library(libs)
        no_state_key = _library(libs)
        repo.upsert_pipeline_state(stored_other, _SCAN, {"state": _OTHER})
        repo.upsert_pipeline_state(stored_default, _SCAN, {"state": _DEFAULT})
        repo.upsert_pipeline_state(no_state_key, _SCAN, {"unrelated": 1})

        in_default = set(repo.list_libraries_in_pipeline_state(_SCAN, _DEFAULT))
        in_other = set(repo.list_libraries_in_pipeline_state(_SCAN, _OTHER))

        assert {stored_default, no_row, no_state_key} <= in_default
        assert stored_other not in in_default
        assert stored_other in in_other
        assert not {stored_default, no_row, no_state_key} & in_other

    @pytest.mark.spec("20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes")
    @pytest.mark.proves("File processing status is represented by explicit, independently transitionable state axes")
    def test_other_axis_rows_do_not_affect_the_queried_axis(self, pg_session) -> None:
        """A row stored under a different state key leaves the queried axis at its default."""
        libs = LibraryRepository(pg_session)
        repo = PipelineRepository(pg_session)
        lib = _library(libs)
        repo.upsert_pipeline_state(lib, "ml_state", {"state": "processed"})

        assert lib in repo.list_libraries_in_pipeline_state(_SCAN, _DEFAULT)
        assert lib not in repo.list_libraries_in_pipeline_state(_SCAN, _OTHER)
