"""Tests for nomarr.components.ml.calibration.ml_calibration_state_comp module."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.ml.calibration.ml_calibration_state_comp import (
    clear_all_calibration_data,
    compute_reconciliation_info,
    load_calibration_lookup,
    update_file_calibration_hash,
    update_file_calibration_hashes_batch,
)
from nomarr.helpers.constants.file_states import STATE_CALIBRATED, STATE_NOT_CALIBRATED
from nomarr.helpers.dataclasses.calibration_state_dataclass import CalibrationState
from nomarr.helpers.dto.library_dto import LibraryDict

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity


class TestUpdateFileCalibrationHash:
    """Tests for locator-addressed update_file_calibration_hash delegation."""

    @pytest.mark.spec("20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s")
    @pytest.mark.spec("20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes")
    @pytest.mark.unit
    @pytest.mark.proves("scans and downstream workers transition the axis of the step they finish")
    def test_updates_hash_then_transitions_located_song(self) -> None:
        mock_db = MagicMock()
        mock_db.library.update_song_calibration_hash.return_value = True
        song = MagicMock()
        with patch(
            "nomarr.components.ml.calibration.ml_calibration_state_comp.transition_song_state"
        ) as mock_transition:
            result = update_file_calibration_hash(mock_db, song, "hash-1")

        assert result is True
        mock_db.library.update_song_calibration_hash.assert_called_once_with(song, "hash-1")
        mock_transition.assert_called_once_with(
            mock_db,
            [song],
            STATE_NOT_CALIBRATED,
            STATE_CALIBRATED,
        )


class TestUpdateFileCalibrationHashesBatch:
    """Tests for locator-addressed update_file_calibration_hashes_batch delegation."""

    @pytest.mark.spec("20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s")
    @pytest.mark.spec("20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes")
    @pytest.mark.unit
    @pytest.mark.proves("scans and downstream workers transition the axis of the step they finish")
    def test_batch_updates_and_transitions_located_songs_once(self) -> None:
        mock_db = MagicMock()
        mock_db.library.update_song_calibration_hashes.return_value = 3
        songs = [MagicMock(), MagicMock(), MagicMock()]
        updates: list[tuple[SongIdentity, str]] = [(cast("SongIdentity", song), "hash") for song in songs]
        with patch(
            "nomarr.components.ml.calibration.ml_calibration_state_comp.transition_song_state"
        ) as mock_transition:
            result = update_file_calibration_hashes_batch(mock_db, updates)

        assert result == 3
        mock_db.library.update_song_calibration_hashes.assert_called_once_with(updates)
        mock_transition.assert_called_once_with(mock_db, songs, STATE_NOT_CALIBRATED, STATE_CALIBRATED)


class TestComputeReconciliationInfo:
    """Tests for compute_reconciliation_info."""

    @pytest.mark.spec("20261221-073411-the-calibration-reconciliation-report-lists-libraries-with-a-writable-mo")
    @pytest.mark.unit
    @pytest.mark.proves("with no stored calibration version nothing needs reconciliation")
    def test_none_global_version_returns_no_reconciliation(self) -> None:
        mock_db = MagicMock()
        result = compute_reconciliation_info(mock_db, None)
        assert result["requires_reconciliation"] is False
        assert result["affected_libraries"] == []

    @pytest.mark.spec("20261221-073411-the-calibration-reconciliation-report-lists-libraries-with-a-writable-mo")
    @pytest.mark.unit
    @pytest.mark.proves("libraries with write mode none or no outdated files are not listed")
    def test_no_writable_libraries_returns_no_reconciliation(self) -> None:
        mock_db = MagicMock()
        libraries = [
            LibraryDict(
                id=None,
                name="L1",
                root_path="/p1",
                is_enabled=True,
                scan_status="complete",
                file_write_mode="none",
            ),
            LibraryDict(
                id=None,
                name="L2",
                root_path="/p2",
                is_enabled=True,
                scan_status="complete",
                file_write_mode="none",
            ),
        ]
        with patch(
            "nomarr.components.ml.calibration.ml_calibration_state_comp.list_library_records",
            return_value=libraries,
        ):
            result = compute_reconciliation_info(mock_db, "v1")
        assert result["requires_reconciliation"] is False
        assert result["affected_libraries"] == []

    @pytest.mark.spec("20261221-073411-the-calibration-reconciliation-report-lists-libraries-with-a-writable-mo")
    @pytest.mark.unit
    @pytest.mark.proves("with name, outdated-file count and write mode")
    def test_writable_library_with_outdated_files_returns_affected(self) -> None:
        mock_db = MagicMock()
        libraries = [
            LibraryDict(
                id=None,
                name="Music",
                root_path="/music",
                is_enabled=True,
                scan_status="complete",
                file_write_mode="full",
            ),
        ]
        calibration_status = [
            {"library_id": "Music", "not_calibrated_count": 5},
        ]
        with (
            patch(
                "nomarr.components.ml.calibration.ml_calibration_state_comp.list_library_records",
                return_value=libraries,
            ),
            patch(
                "nomarr.components.ml.calibration.ml_calibration_state_comp.get_calibration_status_by_library",
                return_value=calibration_status,
            ),
        ):
            result = compute_reconciliation_info(mock_db, "v1")
        assert result["requires_reconciliation"] is True
        assert len(result["affected_libraries"]) == 1
        affected = result["affected_libraries"][0]
        assert affected["library_id"] == "Music"
        assert affected["name"] == "Music"
        assert affected["outdated_files"] == 5
        assert affected["file_write_mode"] == "full"

    @pytest.mark.spec("20261221-073411-the-calibration-reconciliation-report-lists-libraries-with-a-writable-mo")
    @pytest.mark.unit
    @pytest.mark.proves("libraries with write mode none or no outdated files are not listed")
    def test_mix_of_writable_and_nonwritable_filters_correctly(self) -> None:
        mock_db = MagicMock()
        libraries = [
            LibraryDict(
                id=None,
                name="Writable",
                root_path="/p1",
                is_enabled=True,
                scan_status="complete",
                file_write_mode="minimal",
            ),
            LibraryDict(
                id=None,
                name="ReadOnly",
                root_path="/p2",
                is_enabled=True,
                scan_status="complete",
                file_write_mode="none",
            ),
            LibraryDict(
                id=None,
                name="AlsoWritable",
                root_path="/p3",
                is_enabled=True,
                scan_status="complete",
                file_write_mode="full",
            ),
        ]
        calibration_status = [
            {"library_id": "Writable", "not_calibrated_count": 3},
            {"library_id": "ReadOnly", "not_calibrated_count": 10},
            {"library_id": "AlsoWritable", "not_calibrated_count": 0},
        ]
        with (
            patch(
                "nomarr.components.ml.calibration.ml_calibration_state_comp.list_library_records",
                return_value=libraries,
            ),
            patch(
                "nomarr.components.ml.calibration.ml_calibration_state_comp.get_calibration_status_by_library",
                return_value=calibration_status,
            ),
        ):
            result = compute_reconciliation_info(mock_db, "v1")
        assert result["requires_reconciliation"] is True
        assert len(result["affected_libraries"]) == 1
        assert result["affected_libraries"][0]["library_id"] == "Writable"


class TestClearAllCalibrationData:
    """Tests for clear_all_calibration_data."""

    @pytest.mark.spec("20261221-073411-clearing-all-calibration-data-resets-every-song-to-not-calibrated")
    @pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
    @pytest.mark.unit
    @pytest.mark.proves("removes every calibration state and history snapshot")
    def test_truncates_collections_and_clears_states(self) -> None:
        mock_db = MagicMock()
        mock_db.app.clear_calibration_metadata.return_value = 2
        with (
            patch(
                "nomarr.components.ml.calibration.ml_calibration_state_comp.bulk_set_not_calibrated",
                return_value=10,
            ) as mock_bulk_set_not_calibrated,
        ):
            result = clear_all_calibration_data(mock_db)

        mock_db.ml.maintenance.truncate_calibration_states.assert_called_once_with()
        mock_db.ml.maintenance.truncate_calibration_history.assert_called_once_with()
        mock_bulk_set_not_calibrated.assert_called_once_with(mock_db)
        assert result["changed_songs"] == 10
        assert result["bookkeeping_values_cleared"] == 2

    @pytest.mark.spec("20261221-073411-clearing-all-calibration-data-resets-every-song-to-not-calibrated")
    @pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
    @pytest.mark.unit
    @pytest.mark.proves("reports how many songs and bookkeeping values changed")
    def test_clears_bookkeeping_values_atomically(self) -> None:
        """The calibration bookkeeping clear is delegated to one atomic clear and its count is returned."""
        mock_db = MagicMock()
        mock_db.app.clear_calibration_metadata.return_value = 1
        with (
            patch(
                "nomarr.components.ml.calibration.ml_calibration_state_comp.bulk_set_not_calibrated",
                return_value=0,
            ),
        ):
            result = clear_all_calibration_data(mock_db)

        assert result == {"changed_songs": 0, "bookkeeping_values_cleared": 1}
        mock_db.app.clear_calibration_metadata.assert_called_once_with()


class TestLoadCalibrationLookup:
    """Tests for lookup reconstruction from calibration states."""

    @pytest.mark.spec("20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves(
        "Only calibration states carrying both p5 and p95 are used; the lookup is keyed by head and label"
    )
    def test_filters_invalid_states_and_returns_valid_lookup_entries(self) -> None:
        mock_db = MagicMock()
        states = [
            CalibrationState(
                model_id="m", head_name="h", label="happy", p5=0.1, p95=0.9, calibration_def_hash="hash-happy"
            ),
            CalibrationState(
                model_id="m", head_name="h", label="sad", p5=None, p95=0.7, calibration_def_hash="hash-missing-p5"
            ),
            CalibrationState(
                model_id="m", head_name="h", label="angry", p5=0.3, p95=None, calibration_def_hash="hash-missing-p95"
            ),
            CalibrationState(
                model_id="m", head_name="h", label="calm", p5=0.25, p95=0.75, calibration_def_hash="hash-calm"
            ),
        ]

        with patch(
            "nomarr.components.ml.calibration.ml_calibration_state_comp.load_all_calibration_states",
            return_value=states,
        ) as mock_load_all:
            result = load_calibration_lookup(mock_db)

        assert result == {
            ("h", "happy"): {"p5": 0.1, "p95": 0.9, "calibration_def_hash": "hash-happy"},
            ("h", "calm"): {"p5": 0.25, "p95": 0.75, "calibration_def_hash": "hash-calm"},
        }
        mock_load_all.assert_called_once_with(mock_db)
