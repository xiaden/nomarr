"""Unit tests for ``generate_static_playlist_wf``."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.workflows.navidrome import generate_static_playlist_wf as wf

pytestmark = [pytest.mark.unit, pytest.mark.mocked]

_LIB = LibraryIdentity(library_uuid="fe2223d4-9b05-47af-9714-e3f08a868b99", name="lib", root_path="/music")


def _token(name: str) -> str:
    return encode_song_locator(SongIdentity(library=_LIB, normalized_path=name))


@pytest.mark.spec("20261222-034755-a-generated-playlist-or-mix-lists-each-song-once-and-leaves-out-its-seed")
@pytest.mark.proves("A generated playlist or mix lists each song once and leaves out its seed")
def test_a_repeated_song_is_listed_once_and_counted_once() -> None:
    """[A, B, A] writes A, B and reports two tracks (#205).

    """
    a, b = _token("a.flac"), _token("b.flac")
    db = MagicMock()
    db.library.get_song.side_effect = lambda loc: SimpleNamespace(path=f"/music/{loc.normalized_path}")
    hydrated = [
        SimpleNamespace(
            song=SimpleNamespace(path=f"/music/{n}", duration_seconds=100), metadata={"title": n, "artist": "X"}
        )
        for n in ("a.flac", "b.flac")
    ]
    with (
        patch.object(wf, "hydrate_songs_with_metadata", return_value=hydrated),
        patch.object(wf, "build_library_path_from_db", return_value="/music/a.flac"),
        patch.object(wf, "get_library_root", return_value="/music"),
    ):
        result = wf.generate_static_playlist_workflow(db, [a, b, a])

    entries = [line for line in result.m3u_content.splitlines() if line and not line.startswith("#")]
    assert entries == ["a.flac", "b.flac"]
    assert result.track_count == 2
    assert result.missing_ids == []
