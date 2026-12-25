"""Deezer playlist fetch: a failed later page is an error, never a shorter playlist."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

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


@pytest.mark.spec("20261222-014946-nomarr-only-contacts-fixed-known-hosts-or-the-hosts-the-admin-configured")
@pytest.mark.proves("Nomarr only contacts fixed known hosts or the hosts the admin configured")
def test_off_host_next_link_raises_instead_of_truncating() -> None:
    """A next-page link outside the Deezer API raises instead of returning a partial playlist (#200)."""
    with (
        patch(
            "nomarr.components.playlist_import.deezer_fetcher_comp.requests.get",
            return_value=_page("https://evil.example/x"),
        ),
        pytest.raises(DeezerFetchError),
    ):
        fetch_deezer_playlist("1")


@pytest.mark.spec("20261221-101950-a-refused-or-failed-write-changes-nothing")
@pytest.mark.proves("No failure is silent")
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


@pytest.mark.spec("20261222-034755-imported-playlists-match-library-songs-on-canonical-song-data-in-any-fil")
@pytest.mark.proves("The result keeps the source order")
def test_positions_run_on_across_pages_of_uneven_length() -> None:
    def track(title: str) -> dict[str, object]:
        return {"title": title, "artist": {"name": "A"}}

    first = MagicMock(is_redirect=False)
    first.json.return_value = {
        "tracks": {"data": [track("One"), track("Two")], "next": f"{_API}/playlist/1/tracks?index=2"},
    }
    second = MagicMock(is_redirect=False)
    second.json.return_value = {"data": [track("Three")], "next": None}

    with patch("nomarr.components.playlist_import.deezer_fetcher_comp.requests.get", side_effect=[first, second]):
        _, tracks = fetch_deezer_playlist("1")

    assert [(t.title, t.position) for t in tracks] == [("One", 0), ("Two", 1), ("Three", 2)]
