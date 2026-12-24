"""Tests for nomarr.components.library.library_song_mutation_comp."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.components.library.library_song_mutation_comp import (
    upsert_library_song,
)
from nomarr.helpers.dataclasses.library_dataclass import Library


class TestUpsertLibraryFile:
    """Tests for single-file insert/update writes."""

    @pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
    @pytest.mark.unit
    @pytest.mark.proves("must lie inside a configured library root, or the operation is refused and nothing is touched")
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
