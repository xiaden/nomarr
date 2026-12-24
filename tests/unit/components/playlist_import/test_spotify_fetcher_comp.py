"""Spotify fetch: credential and network failures map to the import's own errors."""

from unittest.mock import MagicMock

import pytest
import requests
from spotipy.exceptions import SpotifyOauthError

from nomarr.components.playlist_import.spotify_fetcher_comp import (
    SpotifyCredentialsError,
    SpotifyFetchError,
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
