"""Tests for nomarr.components.library.scan_lifecycle_comp module."""

from __future__ import annotations

from unittest.mock import MagicMock, call, patch

import pytest

from nomarr.components.library.library_scan_file_ops_comp import (
    _upsert_batch,
    bootstrap_file_state_edges,
    cleanup_stale_folders,
    remove_deleted_files,
)
from nomarr.components.library.scan_lifecycle_comp import (
    LibraryNotFoundError,
    check_interrupted_scan,
    is_library_scanning,
    is_scan_stale,
    on_scan_complete_pipeline_hook,
    resolve_library_for_scan,
)
from nomarr.helpers.constants.file_states import STATE_NOT_PROCESSED, STATE_PROCESSED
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
    LibraryFolder,
    LibraryPipelineState,
    LibraryScan,
)
from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongIdentity,
    SongRemoval,
)
from nomarr.helpers.dataclasses.song_dataclass import Song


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


def _song(**overrides: object) -> Song:
    base: dict = {
        "path": "/music/song.mp3",
        "normalized_path": "song.mp3",
        "file_size": 100,
        "modified_time": 1000,
        "duration_seconds": None,
        "chromaprint": None,
        "needs_tagging": False,
        "is_valid": True,
        "tagged": False,
        "calibration_hash": None,
        "write_claimed_by": None,
        "last_tagged_at": None,
        "scanned_at": None,
        "created_at": 1000,
    }
    base.update(overrides)
    return Song(**base)


def _identity(normalized_path: str = "song.mp3") -> SongIdentity:
    """Semantic song locator used for state-candidate test doubles."""
    return SongIdentity(
        library=LibraryIdentity(library_uuid="2621ebfb-71ff-5168-a812-5342ca310e8c", name="Main", root_path="/tmp"),
        normalized_path=normalized_path,
    )


class TestBootstrapFileStateEdges:
    """Tests for bootstrap_file_state_edges."""

    @pytest.mark.spec("20261221-061020-rescanning-a-library-never-resets-the-processing-state-of-songs-it-alrea")
    @pytest.mark.spec("20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes")
    @pytest.mark.unit
    def test_ml_tagged_type_creates_edge_via_transition(self) -> None:
        """A ``ml_tagged`` bootstrap transitions the song out of not-processed."""
        mock_db = MagicMock()
        bootstraps = [{"normalized_path": "/music/song.mp3", "type": "ml_tagged"}]
        identity = _identity("/music/song.mp3")
        song_by_path = {"/music/song.mp3": identity}

        result = bootstrap_file_state_edges(mock_db, bootstraps, song_by_path)

        assert result == 1
        mock_db.app.transition_song_states.assert_called_once_with([identity], STATE_NOT_PROCESSED, STATE_PROCESSED)


class TestGetLibraryScanHistories:
    """Tests for get_library_scan_histories."""

    @pytest.mark.spec("20261221-061019-library-scan-status-must-derive-from-canonical-pipeline-and-scan-state")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_true_when_pipeline_state_is_scanning(self) -> None:
        mock_db = MagicMock()
        library = _library()
        mock_db.library.get_pipeline_state.return_value = LibraryPipelineState(
            scan_state=SCAN_IN_PROGRESS,
            ml_state=ML_NOT_PROCESSED,
            calibration_state=CAL_NOT_CALIBRATED,
            tag_write_state=WRITE_NOT_WRITTEN,
        )

        result = is_library_scanning(mock_db, library)

        assert result is True
        mock_db.library.get_pipeline_state.assert_called_once_with(library)

    @pytest.mark.spec("20261221-061019-library-scan-status-must-derive-from-canonical-pipeline-and-scan-state")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_false_when_pipeline_state_is_not_scanning(self) -> None:
        mock_db = MagicMock()
        library = _library()
        mock_db.library.get_pipeline_state.return_value = LibraryPipelineState(
            scan_state="scanned",
            ml_state=ML_NOT_PROCESSED,
            calibration_state=CAL_NOT_CALIBRATED,
            tag_write_state=WRITE_NOT_WRITTEN,
        )

        result = is_library_scanning(mock_db, library)

        assert result is False
        mock_db.library.get_pipeline_state.assert_called_once_with(library)


class TestScanStateHelpers:
    """Tests for constructor-backed scan state orchestration helpers."""

    @pytest.mark.spec("20261221-073410-a-scanning-library-is-stale-when-its-scan-record-has-no-recent-heartbeat")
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

    @pytest.mark.spec("20261221-073410-a-scanning-library-is-stale-when-its-scan-record-has-no-recent-heartbeat")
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

    @pytest.mark.spec("20261221-073410-a-scan-left-in-progress-is-reported-as-interrupted-and-recovered-on-rest")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_check_interrupted_scan_delegates_to_database_facade(self) -> None:
        mock_db = MagicMock()
        library = _library()
        mock_db.library.get_scan.return_value = LibraryScan(scan_type="quick", status="in_progress", started_at=0)

        assert check_interrupted_scan(mock_db, library) == (True, "quick")
        mock_db.library.get_scan.assert_called_once_with(library)


class TestFolderCacheHelpers:
    """Tests for constructor-backed folder cache persistence helpers."""

    @pytest.mark.spec("20261221-061020-folder-scan-records-are-stored-per-library-path-and-stale-ones-are-remov")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_cleanup_stale_folders_deletes_only_missing_paths(self) -> None:
        mock_db = MagicMock()
        library = _library()

        with patch(
            "nomarr.components.library.library_scan_file_ops_comp.get_cached_folders",
            return_value={
                "Keep": LibraryFolder(path="Keep"),
                "Drop": LibraryFolder(path="Drop"),
            },
        ):
            cleanup_stale_folders(mock_db, library, {"Keep"})

        mock_db.library.remove_library_folder.assert_called_once_with(library, "Drop")


@pytest.mark.unit
@pytest.mark.mocked
class TestRemoveDeletedFiles:
    """Tests for remove_deleted_files."""

    @pytest.mark.spec("20261221-061020-a-scan-removes-songs-whose-files-are-no-longer-on-disk-only-within-the-s")
    def test_remove_deleted_files_delegates_cleanup_to_remove_file(self) -> None:
        """remove_deleted_files resolves file ids and delegates deletion to library.remove_song."""
        mock_db = MagicMock()
        library = _library()
        paths = ["/music/a.mp3", "/music/b.mp3", "/music/c.mp3"]
        mock_db.library.get_song_by_path.side_effect = [
            _song(normalized_path="a.mp3"),
            _song(normalized_path="b.mp3"),
            None,
        ]
        library_identity = LibraryIdentity(
            library_uuid="2621ebfb-71ff-5168-a812-5342ca310e8c", name="Main", root_path="/tmp"
        )

        result = remove_deleted_files(mock_db, library, paths)

        assert mock_db.library.remove_song.call_args_list == [
            call(SongRemoval(song_identity=SongIdentity(library=library_identity, normalized_path="a.mp3"))),
            call(SongRemoval(song_identity=SongIdentity(library=library_identity, normalized_path="b.mp3"))),
        ]
        assert mock_db.library.get_song_by_path.call_args_list == [
            call("/music/a.mp3", library),
            call("/music/b.mp3", library),
            call("/music/c.mp3", library),
        ]
        assert result == 2

    @pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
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

        mock_db.library.get_song_by_path.assert_not_called()
        mock_db.library.remove_song.assert_not_called()


@pytest.mark.unit
@pytest.mark.mocked
class TestUpsertBatch:
    """Tests for ``_upsert_batch`` -- one typed batch facade call for all docs.

    State preservation and create-only initialization are persistence-owned and
    pinned by the real boundary test
    ``tests/integration/test_song_upsert_state_boundary_pg.py``.
    """

    def _doc(self, path: str = "/music/song.mp3", **overrides: object) -> dict:
        base: dict = {
            "path": path,
            "normalized_path": path.lstrip("/"),
            "file_size": 123,
            "modified_time": 456,
            "duration_seconds": 12.5,
            "is_valid": True,
        }
        base.update(overrides)
        return base

    @pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
    def test_missing_library_uuid_raises_value_error(self) -> None:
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
            _upsert_batch(mock_db, library, [self._doc()])

        mock_db.library.add_songs_to_library_batch.assert_not_called()


@pytest.mark.unit
@pytest.mark.mocked
class TestResolveLibraryForScan:
    """Tests for library lookup before a scan starts."""

    @pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
    def test_lookup_follows_uuid_across_rename(self) -> None:
        """A scan started with a stale name still resolves the renamed library (issue #201)."""
        mock_db = MagicMock()
        stale = _library(name="Old Name")
        renamed = Library(name="New Name", root_path="/tmp", library_uuid=stale.library_uuid)
        mock_db.library.get_library_by_uuid.return_value = renamed

        assert resolve_library_for_scan(mock_db, stale).name == "New Name"

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_raises_library_not_found_when_lookup_returns_none(self) -> None:
        mock_db = MagicMock()
        library = _library(name="Missing")
        mock_db.library.get_library_by_uuid.return_value = None

        with pytest.raises(LibraryNotFoundError, match="Library 'Missing' not found"):
            resolve_library_for_scan(mock_db, library)


@pytest.mark.unit
@pytest.mark.mocked
class TestOnScanCompletePipelineHook:
    """Tests for post-scan pipeline state transitions."""

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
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

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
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
