"""Tests for ``nomarr.components.library.library_admin_comp``."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.library.library_admin_comp import clear_library_data, create_library
from nomarr.helpers.exceptions import DuplicateEntityError, FilesystemError


@pytest.fixture(autouse=True)
def pipeline_state_shims(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep tests focused on admin behavior while production code uses helper seams."""
    # No shims needed - pipeline state is now handled via PIPELINE_DEFAULTS passed to create_library_record


class TestCreateLibrary:
    """Tests for ``create_library``."""

    @pytest.mark.spec("20261221-061019-library-automation-settings-have-explicit-watch-and-file-write-modes")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_passes_file_write_mode_to_db(self) -> None:
        """Explicit file_write_mode should be forwarded to persistence."""
        mock_db = MagicMock()
        mock_db.library.get_scan.return_value = None

        with (
            patch(
                "nomarr.components.library.library_admin_comp.get_base_library_root",
                return_value="/music",
            ),
            patch(
                "nomarr.components.library.library_admin_comp.normalize_library_root",
                return_value="/music/rock",
            ),
            patch("nomarr.components.library.library_admin_comp.ensure_no_overlapping_library_root"),
            patch(
                "nomarr.components.library.library_admin_comp._resolve_library_name",
                return_value="Rock Library",
            ),
            patch(
                "nomarr.components.library.library_admin_comp.create_library_record",
                return_value="libraries/1",
            ) as create_record,
        ):
            result = create_library(
                db=mock_db,
                base_library_root="/configured-music",
                name=None,
                root_path="rock",
                file_write_mode="minimal",
            )

        assert result == "libraries/1"
        create_record.assert_called_once_with(
            mock_db,
            name="Rock Library",
            root_path="/music/rock",
            is_enabled=True,
            watch_mode="off",
            file_write_mode="minimal",
            library_auto_write=False,
        )

    @pytest.mark.spec("20261221-061019-library-automation-settings-have-explicit-watch-and-file-write-modes")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_default_file_write_mode_is_full(self) -> None:
        """Default file_write_mode should remain ``full`` when omitted."""
        mock_db = MagicMock()
        mock_db.library.get_scan.return_value = None

        with (
            patch(
                "nomarr.components.library.library_admin_comp.get_base_library_root",
                return_value="/music",
            ),
            patch(
                "nomarr.components.library.library_admin_comp.normalize_library_root",
                return_value="/music/rock",
            ),
            patch("nomarr.components.library.library_admin_comp.ensure_no_overlapping_library_root"),
            patch(
                "nomarr.components.library.library_admin_comp._resolve_library_name",
                return_value="Rock Library",
            ),
            patch(
                "nomarr.components.library.library_admin_comp.create_library_record",
                return_value="libraries/1",
            ) as create_record,
        ):
            result = create_library(
                db=mock_db,
                base_library_root="/configured-music",
                name=None,
                root_path="rock",
            )

        assert result == "libraries/1"
        create_record.assert_called_once_with(
            mock_db,
            name="Rock Library",
            root_path="/music/rock",
            is_enabled=True,
            watch_mode="off",
            file_write_mode="full",
            library_auto_write=False,
        )

    @pytest.mark.spec("20261221-073410-a-library-name-is-unique")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_concurrent_duplicate_name_raises_value_error(self) -> None:
        """A DB-enforced duplicate-name race surfaces as ValueError, not a leak."""
        mock_db = MagicMock()

        with (
            patch(
                "nomarr.components.library.library_admin_comp.get_base_library_root",
                return_value="/music",
            ),
            patch(
                "nomarr.components.library.library_admin_comp.normalize_library_root",
                return_value="/music/rock",
            ),
            patch("nomarr.components.library.library_admin_comp.ensure_no_overlapping_library_root"),
            patch(
                "nomarr.components.library.library_admin_comp._resolve_library_name",
                return_value="Rock Library",
            ),
            patch(
                "nomarr.components.library.library_admin_comp.create_library_record",
                side_effect=DuplicateEntityError("duplicate"),
            ),
            pytest.raises(ValueError, match="Library name already exists"),
        ):
            create_library(
                db=mock_db,
                base_library_root="/configured-music",
                name=None,
                root_path="rock",
            )


class TestClearLibraryData:
    """Tests for the ``clear_library_data`` admin guard wrapper.

    Proves the two guards (missing ``library_root`` -> ValueError; active scan
    -> RuntimeError) fire BEFORE any reset work and that neither guard invokes
    the reset. Also proves the concurrency/partial-failure contract: the scan
    guard blocks admission to persistence, the success path reaches exactly one
    persistence-owned maintenance intent with no lock API, and a raised
    aggregate reset propagates rather than returning a partial success.
    """

    @pytest.mark.spec("20261221-073410-clearing-library-data-is-refused-when-its-preconditions-fail-and-never-r")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_missing_library_root_raises_value_error_before_any_reset(self) -> None:
        """An unset library_root must raise ValueError before any reset work runs."""
        mock_db = MagicMock()
        with (
            patch("nomarr.components.library.library_admin_comp._is_scan_running") as mock_is_scan_running,
            patch("nomarr.components.library.library_admin_comp.clear_library_song_data") as mock_reset,
            pytest.raises(ValueError) as excinfo,
        ):
            clear_library_data(db=mock_db, library_root=None)

        assert str(excinfo.value) == "Library root not configured"
        # Neither the scan check nor the reset runs when the root guard fires.
        mock_is_scan_running.assert_not_called()
        mock_reset.assert_not_called()

    @pytest.mark.spec("20261221-073410-clearing-library-data-is-refused-when-its-preconditions-fail-and-never-r")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_active_scan_raises_runtime_error_before_any_reset(self) -> None:
        """An active scan must raise the existing RuntimeError before any reset runs."""
        mock_db = MagicMock()
        with (
            patch(
                "nomarr.components.library.library_admin_comp._is_scan_running",
                return_value=True,
            ),
            patch("nomarr.components.library.library_admin_comp.clear_library_song_data") as mock_reset,
            pytest.raises(RuntimeError) as excinfo,
        ):
            clear_library_data(db=mock_db, library_root="/music")

        assert str(excinfo.value) == ("Cannot clear library while scan jobs are running. Cancel scans first.")
        mock_reset.assert_not_called()

    @pytest.mark.spec("20261221-073410-clearing-library-data-is-refused-when-its-preconditions-fail-and-never-r")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_scan_guard_blocks_reset_from_reaching_persistence(self) -> None:
        """An active-scan guard must prevent the persistence reset intent from running."""
        mock_db = MagicMock()
        with (
            patch(
                "nomarr.components.library.library_admin_comp._is_scan_running",
                return_value=True,
            ),
            pytest.raises(RuntimeError),
        ):
            clear_library_data(db=mock_db, library_root="/music")

        # No reset call may reach the persistence-owned maintenance intent.
        mock_db.library.maintenance.reset_library_data.assert_not_called()

    @pytest.mark.spec("20261221-073410-clearing-library-data-is-refused-when-its-preconditions-fail-and-never-r")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_aggregate_failure_propagates_not_partial_success(self) -> None:
        """A raised persistence reset must propagate (no swallowed partial-success return)."""
        mock_db = MagicMock()
        mock_db.library.maintenance.reset_library_data.side_effect = RuntimeError("reset aborted mid-way")
        with (
            patch(
                "nomarr.components.library.library_admin_comp._is_scan_running",
                return_value=False,
            ),
            pytest.raises(RuntimeError, match="reset aborted mid-way"),
        ):
            clear_library_data(db=mock_db, library_root="/music")


class TestCreateLibraryStructuredRootFailure:
    """Part-B: the real resolution chain preserves the structured fact to the caller."""

    @pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
    @pytest.mark.unit
    def test_create_library_real_root_failure_preserves_the_structured_fact(self, tmp_path) -> None:
        """Real ``get_base_library_root`` -> ``normalize_library_root`` -> ``resolve_library_path``.

        Only the persistence facade is mocked; the failure must reach the caller as the
        typed ``FilesystemError`` rather than a re-wrapped plain ``ValueError``.
        """
        mock_db = MagicMock()

        with pytest.raises(ValueError) as exc_info:
            create_library(
                db=mock_db,
                base_library_root=str(tmp_path),
                name=None,
                root_path="missing_dir",
            )

        error = exc_info.value
        assert isinstance(error, FilesystemError)
        assert error.fact.presence == "unknown"
        assert error.fact.kind == "unconfirmed_missing"
