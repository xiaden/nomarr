"""Unit tests for nomarr.components.library.work_status_comp module."""

from __future__ import annotations

from typing import Any

import pytest

from nomarr.components.library.work_status_comp import compute_work_status
from nomarr.helpers.dto.library_dto import LibraryDict, LibraryStatsResult


def _make_stats(total: int = 10, needs_tagging: int = 2) -> LibraryStatsResult:
    return LibraryStatsResult(
        total_files=total,
        total_artists=0,
        total_albums=0,
        total_duration=0,
        total_size=0,
        needs_tagging_count=needs_tagging,
    )


def _make_pipeline_state(
    scan: str = "scanned",
    ml: str = "ML_processed",
    cal: str = "calibrated",
    tw: str = "written",
) -> dict[str, str]:
    return {
        "scan_state": scan,
        "ml_state": ml,
        "calibration_state": cal,
        "tag_write_state": tw,
    }


def _make_library(**overrides: Any) -> LibraryDict:
    """Create a LibraryDict with sensible defaults, overriding specific fields."""
    defaults: dict[str, Any] = {
        "name": "Test Library",
        "root_path": "/music",
        "is_enabled": True,
        "library_auto_write": False,
        "scan_status": None,
        "scan_progress": None,
        "scan_total": None,
    }
    defaults.update(overrides)
    return LibraryDict(**defaults)


class TestComputeWorkStatus:
    """Tests for compute_work_status."""

    @pytest.mark.spec("20261224-131634-the-pipeline-moves-on-by-itself-a-step-starts-when-the-step-before-it-is")
    @pytest.mark.proves("Nomarr can always say which step a library is at and how much is left.")
    @pytest.mark.unit
    def test_pipeline_libraries_populated_from_pipeline_states(self) -> None:
        """Library in pipeline_states gets its state reflected in result."""
        libraries = [
            _make_library(name="Rock Library", library_auto_write=False),
        ]
        result = compute_work_status(
            libraries=libraries,
            stats=_make_stats(total=10, needs_tagging=0),
            recently_tagged_count=0,
            pipeline_states={"Rock Library": _make_pipeline_state(tw="not_written")},
        )
        assert len(result.pipeline_libraries) == 1
        assert result.pipeline_libraries[0].library_id == "Rock Library"
        assert result.pipeline_libraries[0].state == "write_ready"

    @pytest.mark.spec("20261224-131634-the-pipeline-moves-on-by-itself-a-step-starts-when-the-step-before-it-is")
    @pytest.mark.proves("Nomarr can always say which step a library is at and how much is left.")
    @pytest.mark.unit
    def test_pipeline_state_awaits_calibration_when_calibration_is_missing(self) -> None:
        """A completed scan and ML pass expose the calibration attention state."""
        libraries = [_make_library(name="Rock Library", library_auto_write=False)]
        result = compute_work_status(
            libraries=libraries,
            stats=_make_stats(total=10, needs_tagging=0),
            recently_tagged_count=0,
            pipeline_states={"Rock Library": _make_pipeline_state(cal="not_calibrated")},
        )

        assert result.pipeline_libraries[0].state == "awaiting_calibration"

    @pytest.mark.spec("20261224-131634-the-pipeline-moves-on-by-itself-a-step-starts-when-the-step-before-it-is")
    @pytest.mark.proves("Nomarr can always say which step a library is at and how much is left.")
    @pytest.mark.unit
    def test_pipeline_state_defaults_to_idle(self) -> None:
        """Library absent from pipeline_states gets state='idle' in result."""
        libraries = [
            _make_library(name="Jazz Library", library_auto_write=False),
        ]
        result = compute_work_status(
            libraries=libraries,
            stats=_make_stats(),
            recently_tagged_count=0,
            pipeline_states={},
        )
        assert result.pipeline_libraries[0].state == "idle"
        assert result.pipeline_libraries[0].library_id == "Jazz Library"

    @pytest.mark.spec("20261224-131634-the-pipeline-moves-on-by-itself-a-step-starts-when-the-step-before-it-is")
    @pytest.mark.proves("Nomarr can always say which step a library is at and how much is left.")
    @pytest.mark.unit
    def test_scanning_library_identified(self) -> None:
        """Pipeline state drives scanning even when the scan doc says otherwise."""
        libraries = [
            _make_library(
                name="Rock Library",
                scan_progress=50,
                scan_total=200,
                library_auto_write=False,
            ),
        ]
        result = compute_work_status(
            libraries=libraries,
            stats=_make_stats(),
            recently_tagged_count=0,
            pipeline_states={"Rock Library": _make_pipeline_state(scan="scanning")},
        )
        assert result.is_scanning
        assert len(result.scanning_libraries) == 1
        assert result.scanning_libraries[0].progress == 50
        assert result.scanning_libraries[0].total == 200

    @pytest.mark.spec("20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca")
    @pytest.mark.proves("Scan status comes from the library's pipeline state and its latest scan record.")
    @pytest.mark.unit
    def test_scan_status_ignored_without_scanning_pipeline_state(self) -> None:
        """scan_status alone does not mark a library as scanning."""
        libraries = [
            _make_library(
                name="Rock Library",
                scan_progress=50,
                scan_total=200,
                library_auto_write=False,
            ),
        ]
        result = compute_work_status(
            libraries=libraries,
            stats=_make_stats(),
            recently_tagged_count=0,
            pipeline_states={},
        )
        assert result.is_scanning is False
        assert result.scanning_libraries == []

    @pytest.mark.spec("20261224-131634-the-pipeline-moves-on-by-itself-a-step-starts-when-the-step-before-it-is")
    @pytest.mark.proves("Nomarr can always say which step a library is at and how much is left.")
    @pytest.mark.unit
    def test_velocity_calculation(self) -> None:
        """Velocity is computed from recently_tagged_count and window."""
        result = compute_work_status(
            libraries=[],
            stats=_make_stats(total=100, needs_tagging=80),
            recently_tagged_count=20,
            pipeline_states={},
            velocity_window_seconds=300,
        )
        assert result.files_per_minute == 4.0
        assert result.estimated_minutes_remaining == 20.0

    @pytest.mark.spec("20261224-131634-the-pipeline-moves-on-by-itself-a-step-starts-when-the-step-before-it-is")
    @pytest.mark.proves("Nomarr can always say which step a library is at and how much is left.")
    @pytest.mark.unit
    def test_no_files_per_minute_when_no_recently_tagged(self) -> None:
        """files_per_minute is 0 when no files were recently tagged."""
        result = compute_work_status(
            libraries=[],
            stats=_make_stats(total=100, needs_tagging=80),
            recently_tagged_count=0,
            pipeline_states={},
        )
        assert result.files_per_minute == 0.0
        assert result.estimated_minutes_remaining is None

    @pytest.mark.spec("20261224-131634-the-pipeline-moves-on-by-itself-a-step-starts-when-the-step-before-it-is")
    @pytest.mark.proves("Nomarr can always say which step a library is at and how much is left.")
    @pytest.mark.unit
    def test_is_busy_when_scanning_or_processing(self) -> None:
        """is_busy is True when scanning or processing."""
        libraries = [
            _make_library(name="Rock Library", library_auto_write=False),
        ]
        result = compute_work_status(
            libraries=libraries,
            stats=_make_stats(total=100, needs_tagging=50),
            recently_tagged_count=0,
            pipeline_states={"Rock Library": _make_pipeline_state(scan="scanning")},
        )
        assert result.is_busy is True

    @pytest.mark.spec("20261224-131634-the-pipeline-moves-on-by-itself-a-step-starts-when-the-step-before-it-is")
    @pytest.mark.proves("Nomarr can always say which step a library is at and how much is left.")
    @pytest.mark.unit
    def test_is_busy_when_ml_processing_active(self) -> None:
        """is_busy is True when ML processing is actively in progress."""
        libraries = [_make_library(name="Rock Library", library_auto_write=False)]
        result = compute_work_status(
            libraries=libraries,
            stats=_make_stats(total=100, needs_tagging=0),
            recently_tagged_count=0,
            pipeline_states={"Rock Library": _make_pipeline_state(ml="ML_processing")},
        )
        assert result.is_busy is True

    @pytest.mark.spec("20261224-131634-the-pipeline-moves-on-by-itself-a-step-starts-when-the-step-before-it-is")
    @pytest.mark.proves("Nomarr can always say which step a library is at and how much is left.")
    @pytest.mark.unit
    def test_is_busy_when_calibrating(self) -> None:
        """is_busy is True when calibration is actively in progress."""
        libraries = [_make_library(name="Rock Library", library_auto_write=False)]
        result = compute_work_status(
            libraries=libraries,
            stats=_make_stats(total=100, needs_tagging=0),
            recently_tagged_count=0,
            pipeline_states={"Rock Library": _make_pipeline_state(cal="calibrating")},
        )
        assert result.is_busy is True

    @pytest.mark.spec("20261224-131634-the-pipeline-moves-on-by-itself-a-step-starts-when-the-step-before-it-is")
    @pytest.mark.proves("Nomarr can always say which step a library is at and how much is left.")
    @pytest.mark.unit
    def test_is_busy_when_writing(self) -> None:
        """is_busy is True when tag writing is actively in progress."""
        libraries = [_make_library(name="Rock Library", library_auto_write=False)]
        result = compute_work_status(
            libraries=libraries,
            stats=_make_stats(total=100, needs_tagging=0),
            recently_tagged_count=0,
            pipeline_states={"Rock Library": _make_pipeline_state(tw="writing")},
        )
        assert result.is_busy is True

    @pytest.mark.spec("20261224-131634-the-pipeline-moves-on-by-itself-a-step-starts-when-the-step-before-it-is")
    @pytest.mark.proves("Nomarr can always say which step a library is at and how much is left.")
    @pytest.mark.unit
    def test_is_busy_false_when_all_axes_terminal(self) -> None:
        """is_busy is False when every pipeline axis is terminal and nothing is pending."""
        libraries = [_make_library(name="Rock Library", library_auto_write=False)]
        result = compute_work_status(
            libraries=libraries,
            stats=_make_stats(total=100, needs_tagging=0),
            recently_tagged_count=0,
            pipeline_states={"Rock Library": _make_pipeline_state()},
        )
        assert result.is_busy is False
