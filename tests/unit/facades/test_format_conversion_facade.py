"""Format conversion and tag clean replace or rewrite library files, so a no-write library refuses them."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.facades.format_conversion import FormatConversionFacade
from nomarr.helpers.dataclasses.library_dataclass import Library

SPEC = "20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv"


@pytest.mark.spec(SPEC)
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


@pytest.mark.spec(SPEC)
@pytest.mark.unit
@pytest.mark.mocked
def test_a_library_that_writes_files_still_starts() -> None:
    pipeline = MagicMock()
    pipeline.start_container_tag_clean.return_value = "task-1"
    facade = FormatConversionFacade(MagicMock(), pipeline, MagicMock())

    assert facade.clean_tags(Library(name="music", root_path="/music", file_write_mode="full")) == "task-1"
