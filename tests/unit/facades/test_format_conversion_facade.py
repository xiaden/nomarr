"""Format conversion and tag clean replace or rewrite library files, so a no-write library refuses them."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.facades.format_conversion import FormatConversionFacade
from nomarr.helpers.dataclasses.library_dataclass import Library


@pytest.mark.spec("20261224-131930-a-conversion-writes-the-nomarr-tags-into-the-new-file-itself")
@pytest.mark.proves("A library that writes no tags is not converted.")
@pytest.mark.unit
@pytest.mark.mocked
@pytest.mark.parametrize("method", ["start", "clean_tags"])
def test_a_library_set_not_to_change_files_is_refused(method: str) -> None:
    pipeline = MagicMock()
    facade = FormatConversionFacade(MagicMock(), pipeline, MagicMock())

    with pytest.raises(ValueError, match="not to change files"):
        getattr(facade, method)(Library(name="music", root_path="/music", file_write_mode="none"))

    pipeline.start_format_conversion.assert_not_called()
    pipeline.start_container_tag_clean.assert_not_called()
