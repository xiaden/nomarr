"""Tests for nomarr.components.library.library_song_mutation_comp."""

from __future__ import annotations

from unittest.mock import MagicMock, call

import pytest

from nomarr.components.library.library_song_mutation_comp import (
    bulk_delete_songs,
    delete_library_song,
    upsert_library_song,
)
from nomarr.helpers.dataclasses.library_dataclass import Library


class TestDeleteLibraryFile:
    """Tests for single-file deletion cleanup."""

    @pytest.mark.spec("20261221-061020-a-scan-removes-songs-whose-files-are-no-longer-on-disk-only-within-the-s")
    @pytest.mark.unit
    def test_deletes_song_by_natural_path_and_library_identity(self) -> None:
        mock_db = MagicMock()
        library = Library(name="music", root_path="C:/music", library_uuid="d385dfdd-5f4d-5bdc-a60e-00ca1994ba7d")

        delete_library_song(mock_db, "C:/music/song.mp3", library)

        mock_db.library.remove_song_by_path.assert_called_once_with("C:/music/song.mp3", library)
        mock_db.library.remove_song.assert_not_called()

    @pytest.mark.spec("20261221-061020-a-scan-removes-songs-whose-files-are-no-longer-on-disk-only-within-the-s")
    @pytest.mark.unit
    def test_numeric_looking_path_is_treated_as_path_not_id(self) -> None:
        mock_db = MagicMock()
        library = Library(name="music", root_path="C:/music", library_uuid="d385dfdd-5f4d-5bdc-a60e-00ca1994ba7d")

        delete_library_song(mock_db, "12345", library)

        mock_db.library.remove_song_by_path.assert_called_once_with("12345", library)
        mock_db.library.remove_song.assert_not_called()


class TestBulkDeleteFiles:
    """Tests for bulk deletion cleanup."""

    @pytest.mark.spec("20261221-061020-a-scan-removes-songs-whose-files-are-no-longer-on-disk-only-within-the-s")
    @pytest.mark.unit
    def test_bulk_delete_resolves_paths_and_removes_each_found_file_once(self) -> None:
        mock_db = MagicMock()
        library = Library(name="music", root_path="C:/music", library_uuid="d385dfdd-5f4d-5bdc-a60e-00ca1994ba7d")
        mock_db.library.get_song_by_path.side_effect = [object(), None, object()]

        result = bulk_delete_songs(
            mock_db,
            ["C:/music/a.mp3", "C:/music/missing.mp3", "C:/music/c.mp3"],
            library,
        )

        assert result == 2
        assert mock_db.library.get_song_by_path.call_args_list == [
            call("C:/music/a.mp3", library),
            call("C:/music/missing.mp3", library),
            call("C:/music/c.mp3", library),
        ]
        assert mock_db.library.remove_song_by_path.call_args_list == [
            call("C:/music/a.mp3", library),
            call("C:/music/c.mp3", library),
        ]

    @pytest.mark.spec("20261221-061020-a-scan-removes-songs-whose-files-are-no-longer-on-disk-only-within-the-s")
    @pytest.mark.unit
    def test_bulk_delete_returns_zero_when_no_paths_match(self) -> None:
        mock_db = MagicMock()
        library = Library(name="music", root_path="C:/music", library_uuid="d385dfdd-5f4d-5bdc-a60e-00ca1994ba7d")
        mock_db.library.get_song_by_path.return_value = None

        result = bulk_delete_songs(mock_db, ["C:/music/missing.mp3"], library)

        assert result == 0
        mock_db.library.remove_song_by_path.assert_not_called()


class TestUpsertLibraryFile:
    """Tests for single-file insert/update writes."""

    @staticmethod
    def _make_path(relative: str = "relative/song.mp3", absolute: str = "C:/music/song.mp3") -> MagicMock:
        mock_path = MagicMock()
        mock_path.is_valid.return_value = True
        mock_path.relative = relative
        mock_path.absolute = absolute
        return mock_path

    @pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
    @pytest.mark.unit
    def test_raises_value_error_for_invalid_path(self) -> None:
        """An invalid path short-circuits before the facade is called."""
        mock_db = MagicMock()
        library = Library(name="music", root_path="C:/music", library_uuid="d385dfdd-5f4d-5bdc-a60e-00ca1994ba7d")
        mock_path = MagicMock()
        mock_path.is_valid.return_value = False
        mock_path.status = "invalid"
        mock_path.reason = "bad path"

        with pytest.raises(ValueError, match=r"Cannot upsert invalid path \(invalid\): bad path"):
            upsert_library_song(
                mock_db,
                mock_path,
                library,
                file_size=1234,
                modified_time=5678,
            )

        mock_db.library.add_song_to_library.assert_not_called()
