"""Tests for nomarr.components.ml.calibration.ml_calibration_state_comp module."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.ml.calibration.ml_calibration_state_comp import (
    clear_all_calibration_data,
    compute_reconciliation_info,
    count_recent_calibration_states,
    create_calibration_history_snapshot,
    delete_calibration_state,
    delete_old_calibration_history_snapshots,
    get_calibration_last_run,
    get_calibration_version,
    get_latest_calibration_history_snapshot,
    get_latest_calibration_state_updated_at,
    load_all_calibration_states,
    load_calibration_lookup,
    load_calibration_state,
    save_calibration_state,
    set_calibration_last_run,
    set_calibration_version,
    update_file_calibration_hash,
    update_file_calibration_hashes_batch,
)
from nomarr.helpers.constants.file_states import STATE_CALIBRATED, STATE_NOT_CALIBRATED
from nomarr.helpers.dataclasses.calibration_history_dataclass import CalibrationHistorySnapshot
from nomarr.helpers.dataclasses.calibration_state_dataclass import CalibrationState
from nomarr.helpers.dto.library_dto import LibraryDict

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity


class TestUpdateFileCalibrationHash:
    """Tests for locator-addressed update_file_calibration_hash delegation."""

    @pytest.mark.unit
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

    @pytest.mark.unit
    def test_missing_locator_skips_transition(self) -> None:
        mock_db = MagicMock()
        mock_db.library.update_song_calibration_hash.return_value = False
        song = MagicMock()
        with patch(
            "nomarr.components.ml.calibration.ml_calibration_state_comp.transition_song_state"
        ) as mock_transition:
            result = update_file_calibration_hash(mock_db, song, "hash-1")

        assert result is False
        mock_transition.assert_not_called()


class TestUpdateFileCalibrationHashesBatch:
    """Tests for locator-addressed update_file_calibration_hashes_batch delegation."""

    @pytest.mark.unit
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

    @pytest.mark.unit
    def test_no_rows_updated_skips_transition(self) -> None:
        mock_db = MagicMock()
        mock_db.library.update_song_calibration_hashes.return_value = 0
        updates: list[tuple[SongIdentity, str]] = [(cast("SongIdentity", MagicMock()), "hash")]
        with patch(
            "nomarr.components.ml.calibration.ml_calibration_state_comp.transition_song_state"
        ) as mock_transition:
            result = update_file_calibration_hashes_batch(mock_db, updates)

        assert result == 0
        mock_transition.assert_not_called()

    @pytest.mark.unit
    def test_empty_list_makes_no_calls(self) -> None:
        mock_db = MagicMock()
        with patch(
            "nomarr.components.ml.calibration.ml_calibration_state_comp.transition_song_state"
        ) as mock_transition:
            result = update_file_calibration_hashes_batch(mock_db, [])

        assert result == 0
        mock_db.library.update_song_calibration_hashes.assert_not_called()
        mock_transition.assert_not_called()


class TestComputeReconciliationInfo:
    """Tests for compute_reconciliation_info."""

    @pytest.mark.unit
    def test_none_global_version_returns_no_reconciliation(self) -> None:
        mock_db = MagicMock()
        result = compute_reconciliation_info(mock_db, None)
        assert result["requires_reconciliation"] is False
        assert result["affected_libraries"] == []

    @pytest.mark.unit
    def test_no_writable_libraries_returns_no_reconciliation(self) -> None:
        mock_db = MagicMock()
        libraries = [
            LibraryDict(
                id=1,
                name="L1",
                root_path="/p1",
                is_enabled=True,
                scan_status="complete",
                file_write_mode="none",
            ),
            LibraryDict(
                id=2,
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

    @pytest.mark.unit
    def test_writable_library_with_outdated_files_returns_affected(self) -> None:
        mock_db = MagicMock()
        libraries = [
            LibraryDict(
                id=1,
                name="Music",
                root_path="/music",
                is_enabled=True,
                scan_status="complete",
                file_write_mode="full",
            ),
        ]
        calibration_status = [
            {"library_id": 1, "not_calibrated_count": 5},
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
        assert affected["library_id"] == 1
        assert affected["name"] == "Music"
        assert affected["outdated_files"] == 5
        assert affected["file_write_mode"] == "full"

    @pytest.mark.unit
    def test_mix_of_writable_and_nonwritable_filters_correctly(self) -> None:
        mock_db = MagicMock()
        libraries = [
            LibraryDict(
                id=1,
                name="Writable",
                root_path="/p1",
                is_enabled=True,
                scan_status="complete",
                file_write_mode="minimal",
            ),
            LibraryDict(
                id=2,
                name="ReadOnly",
                root_path="/p2",
                is_enabled=True,
                scan_status="complete",
                file_write_mode="none",
            ),
            LibraryDict(
                id=3,
                name="AlsoWritable",
                root_path="/p3",
                is_enabled=True,
                scan_status="complete",
                file_write_mode="full",
            ),
        ]
        calibration_status = [
            {"library_id": 1, "not_calibrated_count": 3},
            {"library_id": 2, "not_calibrated_count": 10},
            {"library_id": 3, "not_calibrated_count": 0},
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
        assert result["affected_libraries"][0]["library_id"] == 1


class TestCalibrationStateQueries:
    """Tests for constructor-backed calibration_state query helpers."""

    @pytest.mark.unit
    def test_count_recent_uses_updated_at_range_lookup(self) -> None:
        mock_db = MagicMock()
        mock_db.ml.list_calibration_states.return_value = [
            CalibrationState(model_id="m", head_name="h", label="a", updated_at=1_000),
            CalibrationState(model_id="m", head_name="h", label="b", updated_at=2_000),
            CalibrationState(model_id="m", head_name="h", label="c", updated_at=999),
        ]

        result = count_recent_calibration_states(mock_db, 1_000)

        assert result == 2
        mock_db.ml.list_calibration_states.assert_called_once_with()

    @pytest.mark.unit
    def test_latest_updated_at_returns_max_timestamp(self) -> None:
        mock_db = MagicMock()
        mock_db.ml.list_calibration_states.return_value = [
            CalibrationState(model_id="m", head_name="h", label="a", updated_at=1_000),
            CalibrationState(model_id="m", head_name="h", label="b", updated_at=2_500),
            CalibrationState(model_id="m", head_name="h", label="c", updated_at=1_750),
        ]

        result = get_latest_calibration_state_updated_at(mock_db)

        assert result == 2_500
        mock_db.ml.list_calibration_states.assert_called_once_with()


class TestCalibrationStateCrud:
    """Tests for constructor-backed calibration state CRUD helpers."""

    @pytest.mark.unit
    def test_save_uses_constructor_upserts_for_state_and_edge(self) -> None:
        mock_db = MagicMock()

        with patch(
            "nomarr.components.ml.calibration.ml_calibration_state_comp.now_ms",
            return_value=MagicMock(value=123_456),
        ):
            save_calibration_state(
                mock_db,
                model_id="ml_models/model-1",
                head_name="mood_happy",
                label="happy",
                calibration_def_hash="hash-1",
                histogram_spec={"lo": 0.0, "hi": 1.0, "bins": 10, "bin_width": 0.1},
                p5=0.1,
                p95=0.9,
                sample_count=42,
                underflow_count=1,
                overflow_count=2,
                histogram_bins=[{"val": 0.1, "count": 4}],
            )

        mock_db.ml.replace_calibration_state.assert_called_once_with(
            CalibrationState(
                model_id="ml_models/model-1",
                head_name="mood_happy",
                label="happy",
                calibration_def_hash="hash-1",
                histogram={"lo": 0.0, "hi": 1.0, "bins": 10, "bin_width": 0.1},
                histogram_bins=[{"val": 0.1, "count": 4}],
                p5=0.1,
                p95=0.9,
                sample_count=42,
                underflow_count=1,
                overflow_count=2,
                updated_at=123_456,
            )
        )

    @pytest.mark.unit
    def test_load_all_enriches_from_constructor_edge_and_model_lookups(self) -> None:
        mock_db = MagicMock()
        state = CalibrationState(
            model_id="model-1",
            head_name="mood_happy",
            label="happy",
            calibration_def_hash="hash-1",
            p5=0.1,
            p95=0.9,
        )
        mock_db.ml.list_calibration_states_with_models.return_value = [(state, MagicMock())]

        result = load_all_calibration_states(mock_db)

        assert result == [state]
        mock_db.ml.list_calibration_states_with_models.assert_called_once_with()

    @pytest.mark.unit
    def test_delete_removes_edge_and_state_by_constructor_ids(self) -> None:
        mock_db = MagicMock()
        state = CalibrationState(model_id="model-1", head_name="mood_happy", label="happy")
        mock_db.ml.get_calibration_state_view.return_value = state

        delete_calibration_state(mock_db, "model-1", "mood_happy", "happy")

        mock_db.ml.get_calibration_state_view.assert_called_once_with("model-1", "mood_happy", "happy")
        mock_db.ml.remove_calibration_state.assert_called_once_with(state)


class TestClearAllCalibrationData:
    """Tests for clear_all_calibration_data."""

    @pytest.mark.unit
    def test_truncates_collections_and_clears_states(self) -> None:
        mock_db = MagicMock()
        mock_db.app.clear_calibration_metadata.return_value = 2
        with (
            patch(
                "nomarr.components.ml.calibration.ml_calibration_state_comp.bulk_set_not_calibrated",
                return_value=10,
            ) as mock_bulk_set_not_calibrated,
            patch(
                "nomarr.components.ml.calibration.ml_calibration_state_comp.bulk_set_not_vectors_extracted",
            ) as mock_bulk_set_not_vectors_extracted,
        ):
            result = clear_all_calibration_data(mock_db)

        mock_db.ml.maintenance.truncate_calibration_states.assert_called_once_with()
        mock_db.ml.maintenance.truncate_calibration_history.assert_called_once_with()
        mock_bulk_set_not_calibrated.assert_called_once_with(mock_db)
        mock_bulk_set_not_vectors_extracted.assert_called_once_with(mock_db)
        assert result["files_updated"] == 10
        assert result["bookkeeping_values_cleared"] == 2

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
            patch("nomarr.components.ml.calibration.ml_calibration_state_comp.bulk_set_not_vectors_extracted"),
        ):
            result = clear_all_calibration_data(mock_db)

        assert result["bookkeeping_values_cleared"] == 1
        mock_db.app.clear_calibration_metadata.assert_called_once_with()


class TestLoadCalibrationState:
    """Tests for ``load_calibration_state``."""

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_doc_when_found(self) -> None:
        mock_db = MagicMock()
        expected = CalibrationState(model_id="model-1", head_name="mood_happy", label="happy")
        mock_db.ml.get_calibration_state_view.return_value = expected

        result = load_calibration_state(mock_db, "model-1", "mood_happy", "happy")

        assert result == expected
        mock_db.ml.get_calibration_state_view.assert_called_once_with("model-1", "mood_happy", "happy")

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_none_when_not_found(self) -> None:
        mock_db = MagicMock()
        mock_db.ml.get_calibration_state_view.return_value = None

        result = load_calibration_state(mock_db, "model-1", "mood_happy", "happy")

        assert result is None
        mock_db.ml.get_calibration_state_view.assert_called_once_with("model-1", "mood_happy", "happy")


class TestCreateCalibrationHistorySnapshot:
    """Tests for ``create_calibration_history_snapshot``."""

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_inserts_snapshot_and_returns_none(self) -> None:
        mock_db = MagicMock()

        with patch(
            "nomarr.components.ml.calibration.ml_calibration_state_comp.now_ms",
            return_value=MagicMock(value=123_456),
        ):
            # The component builds a domain snapshot and delegates to
            # add_calibration_history, which returns None (no row id surfaced).
            create_calibration_history_snapshot(
                mock_db,
                model_id="model-1",
                head_name="mood_happy",
                label="happy",
                p5=0.1,
                p95=0.9,
                sample_count=100,
                underflow_count=2,
                overflow_count=3,
                p5_delta=0.01,
                p95_delta=0.02,
                n_delta=10,
            )
        mock_db.ml.add_calibration_history.assert_called_once_with(
            CalibrationHistorySnapshot(
                model_id="model-1",
                head_name="mood_happy",
                label="happy",
                snapshot_at=123_456,
                p5=0.1,
                p95=0.9,
                sample_count=100,
                underflow_count=2,
                overflow_count=3,
                p5_delta=0.01,
                p95_delta=0.02,
                n_delta=10,
            )
        )


class TestGetLatestCalibrationHistorySnapshot:
    """Tests for ``get_latest_calibration_history_snapshot``."""

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_none_when_no_snapshots(self) -> None:
        mock_db = MagicMock()
        mock_db.ml.get_latest_calibration_history_snapshot.return_value = None

        result = get_latest_calibration_history_snapshot(mock_db, "model-1", "mood_happy", "happy")

        assert result is None
        mock_db.ml.get_latest_calibration_history_snapshot.assert_called_once_with("model-1", "mood_happy", "happy")

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_snapshot_with_highest_snapshot_at(self) -> None:
        mock_db = MagicMock()
        newer = CalibrationHistorySnapshot(
            model_id="model-1",
            head_name="mood_happy",
            label="happy",
            snapshot_at=20,
            p5=0.1,
            p95=0.9,
            sample_count=5,
            underflow_count=0,
            overflow_count=0,
        )
        mock_db.ml.get_latest_calibration_history_snapshot.return_value = newer

        result = get_latest_calibration_history_snapshot(mock_db, "model-1", "mood_happy", "happy")

        assert result == newer
        mock_db.ml.get_latest_calibration_history_snapshot.assert_called_once_with("model-1", "mood_happy", "happy")


class TestDeleteOldCalibrationHistorySnapshots:
    """Tests for ``delete_old_calibration_history_snapshots``."""

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_zero_when_count_within_limit(self) -> None:
        mock_db = MagicMock()
        mock_db.ml.remove_calibration_history.return_value = 0

        result = delete_old_calibration_history_snapshots(mock_db, "model-1", "mood_happy", "happy", keep_count=10)

        assert result == 0
        mock_db.ml.remove_calibration_history.assert_called_once_with("model-1", "mood_happy", "happy", 10)

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_deletes_oldest_snapshots_beyond_limit(self) -> None:
        mock_db = MagicMock()
        mock_db.ml.remove_calibration_history.return_value = 2

        result = delete_old_calibration_history_snapshots(mock_db, "model-1", "mood_happy", "happy", keep_count=3)

        assert result == 2
        mock_db.ml.remove_calibration_history.assert_called_once_with("model-1", "mood_happy", "happy", 3)


class TestLoadCalibrationLookup:
    """Tests for lookup reconstruction from calibration states."""

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_empty_dict_when_no_calibration_states_exist(self) -> None:
        mock_db = MagicMock()

        with patch(
            "nomarr.components.ml.calibration.ml_calibration_state_comp.load_all_calibration_states",
            return_value=[],
        ) as mock_load_all:
            result = load_calibration_lookup(mock_db)

        assert result == {}
        mock_load_all.assert_called_once_with(mock_db)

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


class TestCalibrationVersionMeta:
    """Tests for calibration version metadata helpers."""

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_get_calibration_version_returns_none_when_doc_missing(self) -> None:
        mock_db = MagicMock()
        mock_db.app.get_calibration_version.return_value = None

        result = get_calibration_version(mock_db)

        assert result is None
        mock_db.app.get_calibration_version.assert_called_once_with()

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_get_calibration_version_returns_value_from_doc(self) -> None:
        mock_db = MagicMock()
        mock_db.app.get_calibration_version.return_value = "hash-123"

        result = get_calibration_version(mock_db)

        assert result == "hash-123"
        mock_db.app.get_calibration_version.assert_called_once_with()

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_get_calibration_last_run_returns_none_when_doc_missing(self) -> None:
        mock_db = MagicMock()
        mock_db.app.get_calibration_last_run.return_value = None

        result = get_calibration_last_run(mock_db)

        assert result is None
        mock_db.app.get_calibration_last_run.assert_called_once_with()

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_get_calibration_last_run_returns_value_from_doc(self) -> None:
        mock_db = MagicMock()
        mock_db.app.get_calibration_last_run.return_value = 1712345678901

        result = get_calibration_last_run(mock_db)

        assert result == 1712345678901
        mock_db.app.get_calibration_last_run.assert_called_once_with()

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_set_calibration_version_delegates(self) -> None:
        mock_db = MagicMock()

        set_calibration_version(mock_db, "hash-123")

        mock_db.app.set_calibration_version.assert_called_once_with("hash-123")

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_set_calibration_last_run_delegates(self) -> None:
        mock_db = MagicMock()

        set_calibration_last_run(mock_db, "2026-04-13T12:00:00Z")

        mock_db.app.set_calibration_last_run.assert_called_once_with("2026-04-13T12:00:00Z")
