"""Tests for constructor-backed library record helpers."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.library.library_records_comp import (
    find_library_containing_path,
    find_ml_complete_libraries,
    list_library_records,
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

    @pytest.mark.spec("20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca")
    @pytest.mark.proves("Scan status comes from the library's pipeline state and its latest scan record.")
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


class TestFindMlCompleteLibraries:
    """Tests for ``find_ml_complete_libraries()``."""

    @pytest.mark.spec("20261224-131634-the-pipeline-moves-on-by-itself-a-step-starts-when-the-step-before-it-is")
    @pytest.mark.proves("a step starts when the step before it is done")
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
            result = find_ml_complete_libraries(mock_db)

        assert result == []
        mock_count_untagged_files.assert_called_once_with(mock_db, library)

    @pytest.mark.spec("20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded")
    @pytest.mark.proves("Counts and statistics are computed by the database")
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
            result = find_ml_complete_libraries(mock_db)

        assert result == [{"library": library, "tagged_count": 12}]
        mock_count_untagged_files.assert_called_once_with(mock_db, library)
        # Idle workers call this every poll: it counts, never loads song rows.
        mock_db.library.count_songs_for_library.assert_called_once_with(library)
        mock_db.library.list_songs.assert_not_called()


class TestFindLibraryContainingPathCanonicalisation:
    """Part-B G2/D-B6: canonicalisation failure is a typed raise, not ``None``."""

    @pytest.mark.spec("20261222-023510-an-oserror-is-classified-by-errno-alone")
    @pytest.mark.proves("errors are classified by errno alone")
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

    @pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
    @pytest.mark.proves("must lie inside a configured library root, or the operation is refused and nothing is touched")
    @pytest.mark.unit
    def test_find_library_containing_path_returns_none_only_for_a_contained_path_search(self, tmp_path) -> None:
        """``None`` means no configured root contains a successfully canonicalised path."""
        mock_db = MagicMock()
        mock_db.library.list_libraries.return_value = [Library(name="A", root_path=str(tmp_path / "libA"))]

        result = find_library_containing_path(mock_db, str(tmp_path / "libB" / "song.mp3"))

        assert result is None
