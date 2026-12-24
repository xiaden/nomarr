"""Tests for nomarr.components.library.scan_lifecycle_comp module."""

from __future__ import annotations

from unittest.mock import MagicMock, call, patch

import pytest

from nomarr.components.library.library_scan_file_ops_comp import (
    remove_deleted_files,
)
from nomarr.components.library.scan_lifecycle_comp import (
    check_interrupted_scan,
    is_scan_stale,
    on_scan_complete_pipeline_hook,
    resolve_library_for_scan,
)
from nomarr.helpers.constants.db_batches import SONG_DELETE_BATCH
from nomarr.helpers.constants.pipeline_states import (
    CAL_NOT_CALIBRATED,
    ML_IN_PROGRESS,
    ML_NOT_PROCESSED,
    ML_STATE_FIELD,
    SCAN_IN_PROGRESS,
    WRITE_NOT_WRITTEN,
)
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.library_domain_dataclasses import (
    LibraryPipelineState,
    LibraryScan,
)


def _library(name: str = "Main", root_path: str = "/tmp") -> Library:
    """Build a domain ``Library`` value (natural identity, no generated id)."""
    return Library(
        name=name,
        root_path=root_path,
        library_uuid="2621ebfb-71ff-5168-a812-5342ca310e8c",
        is_enabled=True,
        watch_mode="off",
        file_write_mode="full",
        library_auto_write=False,
        created_at=None,
        updated_at=None,
    )


class TestGetLibraryScanHistories:
    """Tests for get_library_scan_histories."""


class TestScanStateHelpers:
    """Tests for constructor-backed scan state orchestration helpers."""

    @pytest.mark.spec("20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca")
    @pytest.mark.proves("A library reads as scanning only while a scan is alive")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_is_scan_stale_uses_recent_heartbeat(self) -> None:
        mock_db = MagicMock()
        library = _library()
        mock_db.library.get_pipeline_state.return_value = LibraryPipelineState(
            scan_state=SCAN_IN_PROGRESS,
            ml_state=ML_NOT_PROCESSED,
            calibration_state=CAL_NOT_CALIBRATED,
            tag_write_state=WRITE_NOT_WRITTEN,
        )
        mock_db.library.get_scan.return_value = LibraryScan(
            scan_type="quick",
            status="in_progress",
            started_at=100,
            heartbeat_at=290_000,
        )

        with patch("nomarr.components.library.scan_lifecycle_comp.now_ms") as mock_now_ms:
            mock_now_ms.return_value.value = 300_000
            assert is_scan_stale(mock_db, library, timeout_ms=20_000) is False

    @pytest.mark.spec("20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca")
    @pytest.mark.proves(
        "A scan that dies, stalls or is cut off by a restart is reported as interrupted and the next scan can start"
    )
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_is_scan_stale_falls_back_to_started_at(self) -> None:
        mock_db = MagicMock()
        library = _library()
        mock_db.library.get_pipeline_state.return_value = LibraryPipelineState(
            scan_state=SCAN_IN_PROGRESS,
            ml_state=ML_NOT_PROCESSED,
            calibration_state=CAL_NOT_CALIBRATED,
            tag_write_state=WRITE_NOT_WRITTEN,
        )
        mock_db.library.get_scan.return_value = LibraryScan(
            scan_type="quick",
            status="in_progress",
            started_at=100,
        )

        with patch("nomarr.components.library.scan_lifecycle_comp.now_ms") as mock_now_ms:
            mock_now_ms.return_value.value = 301
            assert is_scan_stale(mock_db, library, timeout_ms=200) is True

    @pytest.mark.spec("20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca")
    @pytest.mark.proves(
        "A scan that dies, stalls or is cut off by a restart is reported as interrupted and the next scan can start"
    )
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_check_interrupted_scan_delegates_to_database_facade(self) -> None:
        mock_db = MagicMock()
        library = _library()
        mock_db.library.get_scan.return_value = LibraryScan(scan_type="quick", status="in_progress", started_at=0)

        assert check_interrupted_scan(mock_db, library) == (True, "quick")
        mock_db.library.get_scan.assert_called_once_with(library)


@pytest.mark.unit
@pytest.mark.mocked
class TestRemoveDeletedFiles:
    """Tests for remove_deleted_files."""

    @pytest.mark.spec("20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r")
    @pytest.mark.proves("Every database operation is split into batches small enough")
    def test_remove_deleted_files_deletes_the_library_paths_in_chunks(self) -> None:
        """remove_deleted_files hands the scanning library and its paths to one set-based delete per chunk."""
        mock_db = MagicMock()
        library = _library()
        paths = [f"/music/{i}.mp3" for i in range(SONG_DELETE_BATCH + 1)]
        mock_db.library.remove_songs_by_paths.side_effect = [SONG_DELETE_BATCH - 1, 1]

        result = remove_deleted_files(mock_db, library, paths)

        assert mock_db.library.remove_songs_by_paths.call_args_list == [
            call(library, paths[:SONG_DELETE_BATCH]),
            call(library, paths[SONG_DELETE_BATCH:]),
        ]
        assert result == SONG_DELETE_BATCH
        mock_db.library.get_song_by_path.assert_not_called()

    @pytest.mark.spec("20261221-101950-storage-identifiers-never-leave-persistence")
    @pytest.mark.proves("a song by its library UUID plus normalized path")
    def test_remove_deleted_files_raises_without_library_uuid(self) -> None:
        """A library with no ``library_uuid`` cannot form a locator: fail closed."""
        mock_db = MagicMock()
        library = Library(
            name="Main",
            root_path="/tmp",
            library_uuid=None,
            is_enabled=True,
            watch_mode="off",
            file_write_mode="full",
            library_auto_write=False,
            created_at=None,
            updated_at=None,
        )

        with pytest.raises(ValueError, match="has no library_uuid"):
            remove_deleted_files(mock_db, library, ["/music/a.mp3"])

        mock_db.library.remove_songs_by_paths.assert_not_called()


@pytest.mark.unit
@pytest.mark.mocked
class TestResolveLibraryForScan:
    """Tests for library lookup before a scan starts."""

    @pytest.mark.spec("20261224-131634-a-library-stays-the-same-library-when-it-is-renamed-or-moved")
    @pytest.mark.proves(
        "A scan, a job or a page that started before the change goes on with the same library and reads its current name and folder."
    )
    def test_lookup_follows_uuid_across_rename(self) -> None:
        """A scan started with a stale name still resolves the renamed library (issue #201)."""
        mock_db = MagicMock()
        stale = _library(name="Old Name")
        renamed = Library(name="New Name", root_path="/tmp", library_uuid=stale.library_uuid)
        mock_db.library.get_library_by_uuid.return_value = renamed

        assert resolve_library_for_scan(mock_db, stale).name == "New Name"


@pytest.mark.unit
@pytest.mark.mocked
class TestOnScanCompletePipelineHook:
    """Tests for post-scan pipeline state transitions."""

    @pytest.mark.spec("20261224-131634-the-pipeline-moves-on-by-itself-a-step-starts-when-the-step-before-it-is")
    @pytest.mark.proves("a step starts when the step before it is done")
    def test_transitions_ml_axis_when_files_exist(self) -> None:
        mock_db = MagicMock()
        library = _library()
        mock_db.library.count_songs_for_library.return_value = 2
        mock_db.library.get_pipeline_state.return_value = LibraryPipelineState(
            scan_state="scanned",
            ml_state=ML_NOT_PROCESSED,
            calibration_state=CAL_NOT_CALIBRATED,
            tag_write_state=WRITE_NOT_WRITTEN,
        )

        with patch(
            "nomarr.components.library.scan_lifecycle_comp.transition_pipeline_axis"
        ) as mock_transition_pipeline_axis:
            on_scan_complete_pipeline_hook(mock_db, library)

        mock_transition_pipeline_axis.assert_called_once_with(
            mock_db,
            library,
            ML_STATE_FIELD,
            ML_IN_PROGRESS,
        )

    @pytest.mark.spec("20261224-131634-the-pipeline-moves-on-by-itself-a-step-starts-when-the-step-before-it-is")
    @pytest.mark.proves("a step starts when the step before it is done")
    def test_transitions_ml_axis_when_no_files(self) -> None:
        mock_db = MagicMock()
        library = _library()
        mock_db.library.count_songs_for_library.return_value = 0
        mock_db.library.get_pipeline_state.return_value = LibraryPipelineState(
            scan_state="scanned",
            ml_state=ML_IN_PROGRESS,
            calibration_state=CAL_NOT_CALIBRATED,
            tag_write_state=WRITE_NOT_WRITTEN,
        )

        with patch(
            "nomarr.components.library.scan_lifecycle_comp.transition_pipeline_axis"
        ) as mock_transition_pipeline_axis:
            on_scan_complete_pipeline_hook(mock_db, library)

        mock_transition_pipeline_axis.assert_called_once_with(
            mock_db,
            library,
            ML_STATE_FIELD,
            ML_NOT_PROCESSED,
        )
