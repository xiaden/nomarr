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
    @pytest.mark.proves("Each library shall persist and expose explicit watch_mode and file_write_mode settings")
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
    @pytest.mark.proves("file_write_mode is one of none, minimal, or full and defaults to full")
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

    @pytest.mark.spec("20261222-034755-a-library-name-is-unique")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("including when two creates race")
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
    """The component reaches the one persistence-owned reset and never hides its failure."""

    @pytest.mark.spec("20261221-073410-clearing-library-data-is-refused-when-its-preconditions-fail-and-never-r")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("a failed or partial clear never answers success")
    def test_a_failed_reset_propagates_instead_of_reporting_success(self) -> None:
        mock_db = MagicMock()
        mock_db.library.maintenance.reset_library_data.side_effect = RuntimeError("reset aborted mid-way")
        with pytest.raises(RuntimeError, match="reset aborted mid-way"):
            clear_library_data(db=mock_db)
        mock_db.library.maintenance.reset_library_data.assert_called_once_with()


class TestCreateLibraryStructuredRootFailure:
    """Part-B: the real resolution chain preserves the structured fact to the caller."""

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.unit
    @pytest.mark.proves("Failures carry presence (present, absent, unknown), kind and errno")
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
