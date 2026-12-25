"""Playlist URLs: a Deezer short link is recognised only on the real link.deezer.com host."""

from __future__ import annotations

import pytest

from nomarr.components.playlist_import.url_parser_comp import PlaylistUrlError, parse_playlist_url

pytestmark = [pytest.mark.unit]

_HOSTILE = [
    "http://169.254.169.254/latest/meta-data/?x=link.deezer.com/",
    "http://127.0.0.1:8080/link.deezer.com/s/abc",
    "https://link.deezer.com.evil.example/s/abc",
    "https://link.deezer.com@evil.example/s/abc",
    "https://evil.example/#https://link.deezer.com/s/abc",
]


@pytest.mark.spec("20261225-230746-a-link-is-a-deezer-short-link-only-when-its-host-is-exactly-link-deezer-")
@pytest.mark.proves("a URL that merely contains that text is refused")
@pytest.mark.parametrize("url", _HOSTILE)
def test_hostile_urls_are_not_short_links(url: str) -> None:
    """Spec: SECURITY (release review, SSRF): a URL that only contains the text link.deezer.com is rejected."""
    with pytest.raises(PlaylistUrlError):
        parse_playlist_url(url)


@pytest.mark.spec("20261225-230746-a-link-is-a-deezer-short-link-only-when-its-host-is-exactly-link-deezer-")
@pytest.mark.proves("only when its host is exactly link.deezer.com")
@pytest.mark.parametrize("url", ["https://link.deezer.com/s/32pxbZMVkKIxZyRZwEBEN", "link.deezer.com/s/abc"])
def test_real_short_links_still_parse(url: str) -> None:
    """Spec: the documented link.deezer.com short links keep working after the SSRF fix."""
    parsed = parse_playlist_url(url)
    assert parsed.is_short_link
    assert parsed.platform == "deezer"
