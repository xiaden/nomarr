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

_SPEC = "20261221-061056-streaming-playlist-imports-produce-reviewable-library-scoped-m3u-playlis"


@pytest.mark.spec(_SPEC)
@pytest.mark.proves("Spotify import requires configured client credentials")
def test_rejected_client_credentials_raise_credentials_error() -> None:
    client = MagicMock()
    client.playlist.side_effect = SpotifyOauthError("invalid_client", "bad secret")
    with pytest.raises(SpotifyCredentialsError):
        fetch_spotify_playlist(client, "abc")


@pytest.mark.spec(_SPEC)
@pytest.mark.proves("failed fetch, or conversion error must be reported rather than yielding a misleading playlist.")
def test_network_failure_raises_fetch_error() -> None:
    client = MagicMock()
    client.playlist.side_effect = requests.ConnectionError("down")
    with pytest.raises(SpotifyFetchError):
        fetch_spotify_playlist(client, "abc")
