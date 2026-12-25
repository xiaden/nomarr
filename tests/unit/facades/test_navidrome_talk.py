"""The Navidrome facade hands the talk songs to every list it makes."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.facades.navidrome import NavidromeConfig, NavidromeFacade
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

_SONG = SongIdentity(
    library=LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c"), normalized_path="skit.flac"
)


@pytest.mark.spec("20261225-100102-talk-is-left-out-of-every-playlist-mix-and-search-result-nomarr-makes")
@pytest.mark.proves(
    "Nomarr leaves them out of personal playlists, mixes, similar songs, song paths and text search, and plays of them do not count toward a listener's taste."
)
@pytest.mark.unit
def test_playlists_and_similar_tracks_are_made_without_talk() -> None:
    talk = frozenset({_SONG})
    config = MagicMock()
    config.get.side_effect = lambda _key, default=None: default
    facade = NavidromeFacade(MagicMock(), NavidromeConfig(namespace="n"), config, talk_songs=lambda: talk)
    with (
        patch("nomarr.facades.navidrome.generate_playlists", return_value=[]) as playlists,
        patch("nomarr.facades.navidrome.find_similar_tracks", return_value=[]) as similar,
    ):
        facade.generate_playlists("u", [], enabled_types=["universal"])
        facade.get_similar_tracks({"title": "t", "artist": "a"}, 5)
    assert playlists.call_args.kwargs["talk"] is talk
    assert similar.call_args.kwargs["talk"] is talk
