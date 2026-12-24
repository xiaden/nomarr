"""Deezer fetches stay on Deezer hosts: short-link redirects are checked hop by hop and ids must be numeric."""

from __future__ import annotations

from typing import Any

import pytest
import requests

from nomarr.components.playlist_import import deezer_fetcher_comp as deezer
from nomarr.helpers.constants import DEEZER_MAX_REDIRECTS

pytestmark = [pytest.mark.unit]


def _response(status: int, url: str, location: str | None = None) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response.url = url
    if location is not None:
        response.headers["location"] = location
    return response


def _redirects(monkeypatch: pytest.MonkeyPatch, chain: dict[str, str]) -> list[str]:
    """Serve HEAD requests from *chain* (url -> Location); any url not in it answers 200. Returns urls fetched."""
    fetched: list[str] = []

    def head(url: str, **kwargs: Any) -> requests.Response:
        assert kwargs.get("allow_redirects") is False
        fetched.append(url)
        return _response(302, url, chain[url]) if url in chain else _response(200, url)

    monkeypatch.setattr(deezer.requests, "head", head)
    return fetched


@pytest.mark.spec("20261222-014954-a-deezer-short-link-is-resolved-only-through-deezer-hosts")
@pytest.mark.proves("every hop must be deezer.com or a subdomain of it")
def test_short_link_follows_deezer_hops_to_a_numeric_playlist(monkeypatch: pytest.MonkeyPatch) -> None:
    """Spec: each hop is HTTPS on deezer.com or a subdomain, and the end URL yields its numeric playlist id.

    """
    fetched = _redirects(
        monkeypatch,
        {
            "https://link.deezer.com/s/abc": "https://www.deezer.com/us/playlist/908622995?utm=x",
        },
    )
    assert deezer.resolve_short_link("link.deezer.com/s/abc") == "908622995"
    assert fetched == ["https://link.deezer.com/s/abc", "https://www.deezer.com/us/playlist/908622995?utm=x"]


@pytest.mark.spec("20261222-014954-a-deezer-short-link-is-resolved-only-through-deezer-hosts")
@pytest.mark.parametrize(
    "target",
    [
        "http://169.254.169.254/latest/meta-data/",
        "https://deezer.com.evil.example/playlist/1",
        "https://evil.example/www.deezer.com/playlist/1",
        "http://www.deezer.com/playlist/1",
        "https://user@www.deezer.com/playlist/1",
        "https://www.deezer.com:8443/playlist/1",
    ],
)
@pytest.mark.proves("every hop must be deezer.com or a subdomain of it, with no credentials or port")
def test_short_link_redirect_outside_deezer_is_refused_unfetched(monkeypatch: pytest.MonkeyPatch, target: str) -> None:
    """Spec: a hop outside Deezer (other host, plain HTTP, credentials or port) is refused before it is fetched.

    """
    fetched = _redirects(monkeypatch, {"https://link.deezer.com/s/abc": target})
    with pytest.raises(deezer.DeezerFetchError):
        deezer.resolve_short_link("https://link.deezer.com/s/abc")
    assert fetched == ["https://link.deezer.com/s/abc"]


@pytest.mark.spec("20261222-014954-a-deezer-short-link-is-resolved-only-through-deezer-hosts")
@pytest.mark.proves("more redirects than DEEZER_MAX_REDIRECTS")
def test_short_link_redirect_loop_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Spec: more than the allowed number of redirects is refused.

    """
    fetched = _redirects(
        monkeypatch,
        {
            "https://link.deezer.com/s/a": "https://www.deezer.com/b",
            "https://www.deezer.com/b": "https://link.deezer.com/s/a",
        },
    )
    with pytest.raises(deezer.DeezerFetchError):
        deezer.resolve_short_link("https://link.deezer.com/s/a")
    assert len(fetched) == DEEZER_MAX_REDIRECTS + 1


@pytest.mark.spec("20261222-014954-a-deezer-short-link-is-resolved-only-through-deezer-hosts")
@pytest.mark.parametrize(
    "end",
    [
        "https://www.deezer.com/us/playlist/12ab",
        "https://www.deezer.com/soon",
        "https://www.deezer.com/us/playlist/\u0661\u0662\u0663",
    ],
)
@pytest.mark.proves("an end URL without a numeric playlist id is refused")
def test_short_link_without_numeric_playlist_id_is_refused(monkeypatch: pytest.MonkeyPatch, end: str) -> None:
    """Spec: an end URL without a numeric playlist id is refused.

    """
    _redirects(monkeypatch, {"https://link.deezer.com/s/abc": end})
    with pytest.raises(deezer.DeezerFetchError):
        deezer.resolve_short_link("https://link.deezer.com/s/abc")


@pytest.mark.spec("20261222-014946-nomarr-only-contacts-fixed-known-hosts-or-the-hosts-the-admin-configured")
@pytest.mark.parametrize("playlist_id", ["1/../../user/2", "12?x=1", "", "abc", "\u0661\u0662\u0663"])
@pytest.mark.proves(
    "Nothing a user submits (a playlist link, a tag value, a genre name) chooses the host a request goes to"
)
def test_non_numeric_playlist_id_is_refused_before_any_request(
    monkeypatch: pytest.MonkeyPatch, playlist_id: str
) -> None:
    """Spec: the playlist id in https://api.deezer.com/playlist/{id} must be all digits.

    """

    def get(*_args: Any, **_kwargs: Any) -> requests.Response:
        raise AssertionError("no request may be made")

    monkeypatch.setattr(deezer.requests, "get", get)
    with pytest.raises(deezer.DeezerFetchError):
        deezer.fetch_deezer_playlist(playlist_id)


@pytest.mark.spec("20261222-014946-nomarr-only-contacts-fixed-known-hosts-or-the-hosts-the-admin-configured")
@pytest.mark.proves("a redirect is followed only to a host the source allows.")
def test_api_redirect_is_not_followed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Spec: a redirect from the Deezer API is not followed.

    """
    calls: list[str] = []

    def get(url: str, **kwargs: Any) -> requests.Response:
        assert kwargs.get("allow_redirects") is False
        calls.append(url)
        return _response(302, url, "http://169.254.169.254/")

    monkeypatch.setattr(deezer.requests, "get", get)
    with pytest.raises(deezer.DeezerFetchError):
        deezer.fetch_deezer_playlist("123")
    assert calls == ["https://api.deezer.com/playlist/123"]
