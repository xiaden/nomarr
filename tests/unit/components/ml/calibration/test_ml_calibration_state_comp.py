"""Tests for nomarr.components.ml.calibration.ml_calibration_state_comp module."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.ml.calibration.ml_calibration_state_comp import (
    clear_all_calibration_data,
    compute_reconciliation_info,
    load_calibration_lookup,
)
from nomarr.helpers.dataclasses.calibration_state_dataclass import CalibrationState
from nomarr.helpers.dto.library_dto import LibraryDict


class TestComputeReconciliationInfo:
    """Tests for compute_reconciliation_info."""

    @pytest.mark.spec("20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-")
    @pytest.mark.proves("What still waits to be written can always be seen.")
    @pytest.mark.unit
    def test_none_global_version_returns_no_reconciliation(self) -> None:
        mock_db = MagicMock()
        result = compute_reconciliation_info(mock_db, None)
        assert result["requires_reconciliation"] is False
        assert result["affected_libraries"] == []

    @pytest.mark.spec("20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-")
    @pytest.mark.proves("a separate step writes them, only where the library's write mode allows it")
    @pytest.mark.unit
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

    @pytest.mark.spec("20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-")
    @pytest.mark.proves("What still waits to be written can always be seen.")
    @pytest.mark.unit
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

    @pytest.mark.spec("20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-")
    @pytest.mark.proves("a separate step writes them, only where the library's write mode allows it")
    @pytest.mark.unit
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

    @pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
    @pytest.mark.proves("reports what it did as whole-number counts, never a yes/no flag or a message alone")
    @pytest.mark.unit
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

    @pytest.mark.spec("20261222-043633-a-head-score-is-the-head-output-s-calibrated-score-and-a-head-output-wit")
    @pytest.mark.proves("A head output without calibration gets no score tag")
    @pytest.mark.unit
    @pytest.mark.mocked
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
