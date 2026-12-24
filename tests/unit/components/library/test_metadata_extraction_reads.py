"""Reading a file's tags tells an unreadable file apart from a file that simply has no tags."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.library.metadata_extraction_comp import extract_metadata

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = [
    pytest.mark.unit,
    pytest.mark.spec("20261223-084721-the-tag-extraction-worker-hydrates-the-songs-it-extracted-together-in-bo"),
]


def _library_path(path: Path) -> MagicMock:
    library_path = MagicMock()
    library_path.is_valid.return_value = True
    library_path.absolute = path
    return library_path


@pytest.mark.spec("20261224-111039-a-file-that-cannot-be-read-is-an-error-never-a-song-without-tags")
@pytest.mark.proves("A file that cannot be read is an error for that song and is never stored as a song with no tags.")
def test_a_read_error_is_raised_not_reported_as_a_song_without_tags(tmp_path: Path) -> None:
    flac = tmp_path / "song.flac"
    flac.write_bytes(b"fLaC")

    with (
        patch("nomarr.components.library.metadata_extraction_comp.mutagen.File", side_effect=OSError("stale handle")),
        pytest.raises(OSError, match="stale handle"),
    ):
        extract_metadata(_library_path(flac))
