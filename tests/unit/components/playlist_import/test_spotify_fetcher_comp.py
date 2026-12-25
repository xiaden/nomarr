"""Spotify fetch: credential and network failures map to the import's own errors."""

from unittest.mock import MagicMock

import pytest
import requests
from spotipy.exceptions import SpotifyOauthError

from nomarr.components.playlist_import.spotify_fetcher_comp import (
    SpotifyCredentialsError,
    SpotifyFetchError,
    _fetch_all_tracks,
    fetch_spotify_playlist,
)


@pytest.mark.spec("20261221-101950-a-refused-or-failed-write-changes-nothing")
@pytest.mark.proves("No failure is silent")
def test_rejected_client_credentials_raise_credentials_error() -> None:
    client = MagicMock()
    client.playlist.side_effect = SpotifyOauthError("invalid_client", "bad secret")
    with pytest.raises(SpotifyCredentialsError):
        fetch_spotify_playlist(client, "abc")


@pytest.mark.spec("20261221-101950-a-refused-or-failed-write-changes-nothing")
@pytest.mark.proves("No failure is silent")
def test_network_failure_raises_fetch_error() -> None:
    client = MagicMock()
    client.playlist.side_effect = requests.ConnectionError("down")
    with pytest.raises(SpotifyFetchError):
        fetch_spotify_playlist(client, "abc")


@pytest.mark.spec("20261222-034755-imported-playlists-match-library-songs-on-canonical-song-data-in-any-fil")
@pytest.mark.proves("The result keeps the source order")
def test_positions_are_the_original_index_after_a_skipped_item() -> None:
    def item(name: str, *, local: bool = False) -> dict[str, object]:
        return {"track": {"name": name, "artists": [], "is_local": local}}

    client = MagicMock()
    client.playlist_tracks.side_effect = [
        {"items": [item("One"), item("Local", local=True), item("Three")], "next": "more"},
        {"items": [item("Four")], "next": None},
    ]

    tracks = _fetch_all_tracks(client, "abc")

    assert [(t.title, t.position) for t in tracks] == [("One", 0), ("Three", 2), ("Four", 3)]
