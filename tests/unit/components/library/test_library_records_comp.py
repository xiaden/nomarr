"""Tests for constructor-backed library record helpers."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.library.library_records_comp import (
    find_library_containing_path,
    find_ml_complete_libraries,
    list_library_records,
    list_watchable_library_records,
)
from nomarr.helpers.constants.pipeline_states import ML_IN_PROGRESS
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.library_domain_dataclasses import LibraryPipelineState
from nomarr.helpers.exceptions import FilesystemError


class TestListLibraryRecords:
    """Tests for ``list_library_records()``."""

    @staticmethod
    def _make_lib(**overrides: Any) -> Library:
        base: dict[str, Any] = {
            "name": "Test Library",
            "root_path": "/tmp",
            "is_enabled": True,
            "watch_mode": "off",
            "file_write_mode": "full",
            "library_auto_write": False,
            "created_at": 0,
            "updated_at": 0,
        }
        base.update(overrides)
        return Library(**base)

    @pytest.mark.spec("20261221-061019-library-scan-status-must-derive-from-canonical-pipeline-and-scan-state")
    @pytest.mark.unit
    def test_merges_scan_state_for_enabled_only_records(self) -> None:
        mock_db = MagicMock()
        enabled_docs = [self._make_lib(name="lib1", root_path="/m")]
        mock_db.library.list_libraries.return_value = enabled_docs

        with (
            patch(
                "nomarr.components.library.library_records_comp.get_scan_state",
                return_value=None,
            ),
            patch(
                "nomarr.components.library.library_records_comp.get_pipeline_state",
                return_value=LibraryPipelineState(scan_state="scanned", ml_state=ML_IN_PROGRESS),
            ),
            patch.object(mock_db.library, "get_latest_successful_scan", return_value=None),
        ):
            result = list_library_records(mock_db, enabled_only=True)

        assert isinstance(result, list)
        assert len(result) == 1
        assert result[0].name == "lib1"
        assert result[0].scan_status == "idle"
        mock_db.library.list_libraries.assert_called_once_with(enabled_only=True)


class TestListWatchableLibraryRecords:
    """Tests for ``list_watchable_library_records()``."""

    @pytest.mark.spec("20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging")
    @pytest.mark.spec("20261221-061019-library-automation-settings-have-explicit-watch-and-file-write-modes")
    @pytest.mark.unit
    def test_filters_off_modes_and_projects_watch_fields(self) -> None:
        mock_db = MagicMock()
        lib1 = Library(name="One", root_path="D:/Music", watch_mode="poll")
        lib2 = Library(name="Two", root_path="D:/Audiobooks", watch_mode="off")
        lib3 = Library(name="Three", root_path="D:/Podcasts", watch_mode="off")
        mock_db.library.list_libraries.return_value = [lib1, lib2, lib3]

        result = list_watchable_library_records(mock_db)

        assert len(result) == 1
        assert result[0].name == "One"
        assert result[0].root_path == "D:/Music"
        assert result[0].watch_mode == "poll"
        mock_db.library.list_libraries.assert_called_once_with(enabled_only=True)


class TestFindMlCompleteLibraries:
    """Tests for ``find_ml_complete_libraries()``."""

    @pytest.mark.spec("20261221-073411-idle-workers-find-libraries-whose-ml-tagging-has-finished")
    @pytest.mark.unit
    def test_excludes_library_with_untagged_files(self) -> None:
        mock_db = MagicMock()
        library = Library(name="lib-42", root_path="/m")
        mock_db.library.list_libraries.return_value = [library]
        mock_db.library.get_pipeline_state.return_value = LibraryPipelineState(
            scan_state="scanned",
            ml_state=ML_IN_PROGRESS,
            calibration_state="not_calibrated",
            tag_write_state="not_written",
        )

        with (
            patch(
                "nomarr.components.library.library_records_comp.count_untagged_files",
                return_value=5,
            ) as mock_count_untagged_files,
        ):
            result = find_ml_complete_libraries(mock_db, min_files=1)

        assert result == []
        mock_count_untagged_files.assert_called_once_with(mock_db, library)

    @pytest.mark.spec("20261221-073411-idle-workers-find-libraries-whose-ml-tagging-has-finished")
    @pytest.mark.unit
    def test_includes_fully_tagged_library(self) -> None:
        mock_db = MagicMock()
        library = Library(name="lib-42", root_path="/m")
        mock_db.library.list_libraries.return_value = [library]
        mock_db.library.count_songs_for_library.return_value = 12
        mock_db.library.get_pipeline_state.return_value = LibraryPipelineState(
            scan_state="scanned",
            ml_state=ML_IN_PROGRESS,
            calibration_state="not_calibrated",
            tag_write_state="not_written",
        )

        with (
            patch(
                "nomarr.components.library.library_records_comp.count_untagged_files",
                return_value=0,
            ) as mock_count_untagged_files,
        ):
            result = find_ml_complete_libraries(mock_db, min_files=99)

        assert result == [{"library": library, "tagged_count": 12}]
        mock_count_untagged_files.assert_called_once_with(mock_db, library)
        # Idle workers call this every poll: it counts, never loads song rows.
        mock_db.library.count_songs_for_library.assert_called_once_with(library)
        mock_db.library.list_songs.assert_not_called()

    @pytest.mark.spec("20261221-073411-idle-workers-find-libraries-whose-ml-tagging-has-finished")
    @pytest.mark.unit
    def test_returns_only_fully_tagged_libraries_when_state_docs_are_mixed(self) -> None:
        mock_db = MagicMock()
        lib7 = Library(name="lib-7", root_path="/m7")
        lib42 = Library(name="lib-42", root_path="/m42")
        mock_db.library.list_libraries.return_value = [lib7, lib42]
        mock_db.library.count_songs_for_library.return_value = 12
        mock_db.library.get_pipeline_state.side_effect = [
            LibraryPipelineState(
                scan_state="scanned",
                ml_state=ML_IN_PROGRESS,
                calibration_state="not_calibrated",
                tag_write_state="not_written",
            ),
            LibraryPipelineState(
                scan_state="scanned",
                ml_state=ML_IN_PROGRESS,
                calibration_state="not_calibrated",
                tag_write_state="not_written",
            ),
        ]

        with (
            patch(
                "nomarr.components.library.library_records_comp.count_untagged_files",
                side_effect=[4, 0],
            ) as mock_count_untagged_files,
        ):
            result = find_ml_complete_libraries(mock_db, min_files=2)

        assert result == [{"library": lib42, "tagged_count": 12}]
        mock_db.library.count_songs_for_library.assert_called_once_with(lib42)
        assert mock_count_untagged_files.call_args_list == [
            ((mock_db, lib7),),
            ((mock_db, lib42),),
        ]


class TestFindLibraryContainingPathCanonicalisation:
    """Part-B G2/D-B6: canonicalisation failure is a typed raise, not ``None``."""

    @pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
    @pytest.mark.unit
    def test_find_library_containing_path_canonicalisation_failure_raises_filesystem_error(self, tmp_path) -> None:
        """A symlink loop must raise ``FilesystemError`` with an ``invalid_path`` fact."""
        mock_db = MagicMock()
        mock_db.library.list_libraries.return_value = []
        loop = tmp_path / "loop.mp3"
        loop.symlink_to(loop)

        try:
            find_library_containing_path(mock_db, str(loop))
        except (OSError, RuntimeError, ValueError) as exc:
            assert isinstance(exc, FilesystemError)
            assert exc.fact.kind == "invalid_path"
        else:
            pytest.fail("a canonicalisation failure must raise FilesystemError, not return None")

    @pytest.mark.spec("20261221-061019-configured-library-roots-are-a-mandatory-non-overlapping-filesystem-boun")
    @pytest.mark.unit
    def test_find_library_containing_path_returns_none_only_for_a_contained_path_search(self, tmp_path) -> None:
        """``None`` means no configured root contains a successfully canonicalised path."""
        mock_db = MagicMock()
        mock_db.library.list_libraries.return_value = [Library(name="A", root_path=str(tmp_path / "libA"))]

        result = find_library_containing_path(mock_db, str(tmp_path / "libB" / "song.mp3"))

        assert result is None
