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


def test_an_mp3_without_an_id3_header_reads_as_empty_metadata(tmp_path: Path) -> None:
    mp3 = tmp_path / "bare.mp3"
    mp3.write_bytes((bytes([0xFF, 0xFB, 0x90, 0x00]) + bytes(413)) * 40)

    metadata = extract_metadata(_library_path(mp3))

    assert metadata["all_tags"] == {}
    assert metadata["title"] is None


def test_a_read_error_is_raised_not_reported_as_a_song_without_tags(tmp_path: Path) -> None:
    flac = tmp_path / "song.flac"
    flac.write_bytes(b"fLaC")

    with (
        patch("nomarr.components.library.metadata_extraction_comp.mutagen.File", side_effect=OSError("stale handle")),
        pytest.raises(OSError, match="stale handle"),
    ):
        extract_metadata(_library_path(flac))
