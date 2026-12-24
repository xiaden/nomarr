"""Tests for ``nomarr.components.library.update_library_metadata_comp``."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.library.update_library_metadata_comp import (
    UpdateLibraryMetadataComp,
)
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.exceptions import DuplicateEntityError


class TestUpdateLibraryMetadataComp:
    """Tests for ``UpdateLibraryMetadataComp``."""

    @pytest.mark.spec("20261222-034755-a-library-name-is-unique")
    @pytest.mark.proves("renaming or updating a library onto an existing name is refused")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_update_duplicate_name_is_value_error(self) -> None:
        """Database name collisions are exposed as a client-facing validation error."""
        mock_db = MagicMock()
        component = UpdateLibraryMetadataComp(mock_db)
        library = Library(name="Current", root_path="/music/current")

        with (
            patch(
                "nomarr.components.library.update_library_metadata_comp.update_library_record",
                side_effect=DuplicateEntityError("duplicate"),
            ),
            pytest.raises(ValueError, match="Library name already exists: Existing"),
        ):
            component.update(library, name="Existing")
