"""Deezer playlist fetch: a failed later page is an error, never a shorter playlist."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import requests

from nomarr.components.playlist_import.deezer_fetcher_comp import DeezerFetchError, fetch_deezer_playlist

pytestmark = [pytest.mark.unit, pytest.mark.mocked]

_API = "https://api.deezer.com"


def _page(next_url: str | None) -> MagicMock:
    response = MagicMock()
    response.json.return_value = {
        "title": "Mix",
        "nb_tracks": 2,
        "tracks": {"data": [{"title": "One", "artist": {"name": "A"}, "album": {"title": "X"}}], "next": next_url},
    }
    return response


@pytest.mark.spec("20261221-061056-streaming-playlist-imports-produce-reviewable-library-scoped-m3u-playlis")
def test_failed_later_page_raises_instead_of_truncating() -> None:
    """A later-page request failure raises DeezerFetchError (#200).

    """
    responses = [_page(f"{_API}/playlist/1/tracks?index=1"), requests.ConnectionError("boom")]
    with (
        patch("nomarr.components.playlist_import.deezer_fetcher_comp.requests.get", side_effect=responses),
        pytest.raises(DeezerFetchError),
    ):
        fetch_deezer_playlist("1")


@pytest.mark.spec("20261222-014954-a-deezer-short-link-is-resolved-only-through-deezer-hosts")
def test_off_host_next_link_raises_instead_of_truncating() -> None:
    """A next-page link outside the Deezer API raises instead of returning a partial playlist (#200).

    """
    with (
        patch(
            "nomarr.components.playlist_import.deezer_fetcher_comp.requests.get",
            return_value=_page("https://evil.example/x"),
        ),
        pytest.raises(DeezerFetchError),
    ):
        fetch_deezer_playlist("1")


@pytest.mark.spec("20261221-061056-streaming-playlist-imports-produce-reviewable-library-scoped-m3u-playlis")
def test_error_body_on_later_page_raises_instead_of_truncating() -> None:
    """Deezer signals quota limits with HTTP 200 and an error body."""
    error_page = MagicMock()
    error_page.json.return_value = {"error": {"type": "Exception", "message": "Quota limit exceeded", "code": 4}}
    responses = [_page(f"{_API}/playlist/1/tracks?index=1"), error_page]
    with (
        patch("nomarr.components.playlist_import.deezer_fetcher_comp.requests.get", side_effect=responses),
        pytest.raises(DeezerFetchError),
    ):
        fetch_deezer_playlist("1")
