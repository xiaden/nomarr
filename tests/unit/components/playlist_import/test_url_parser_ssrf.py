"""Playlist URLs: a Deezer short link is recognised only on the real link.deezer.com host."""

from __future__ import annotations

import pytest

from nomarr.components.playlist_import.url_parser_comp import PlaylistUrlError, is_deezer_url, parse_playlist_url

pytestmark = [pytest.mark.unit]

_HOSTILE = [
    "http://169.254.169.254/latest/meta-data/?x=link.deezer.com/",
    "http://127.0.0.1:8080/link.deezer.com/s/abc",
    "https://link.deezer.com.evil.example/s/abc",
    "https://link.deezer.com@evil.example/s/abc",
    "https://evil.example/#https://link.deezer.com/s/abc",
]


@pytest.mark.spec("20261222-014954-a-deezer-short-link-is-resolved-only-through-deezer-hosts")
@pytest.mark.parametrize("url", _HOSTILE)
@pytest.mark.proves("a URL that merely contains that text is refused")
def test_hostile_urls_are_not_short_links(url: str) -> None:
    """Spec: SECURITY (release review, SSRF): a URL that only contains the text link.deezer.com is rejected."""
    assert not is_deezer_url(url)
    with pytest.raises(PlaylistUrlError):
        parse_playlist_url(url)


@pytest.mark.spec("20261221-061056-streaming-playlist-imports-produce-reviewable-library-scoped-m3u-playlis")
@pytest.mark.parametrize("url", ["https://link.deezer.com/s/32pxbZMVkKIxZyRZwEBEN", "link.deezer.com/s/abc"])
@pytest.mark.proves("a supported Deezer short link")
def test_real_short_links_still_parse(url: str) -> None:
    """Spec: the documented link.deezer.com short links keep working after the SSRF fix."""
    parsed = parse_playlist_url(url)
    assert parsed.is_short_link
    assert parsed.platform == "deezer"
