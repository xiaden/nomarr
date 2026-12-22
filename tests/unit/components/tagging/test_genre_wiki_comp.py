"""Tests for finding a genre's Wikipedia article through Wikidata."""

from __future__ import annotations

from typing import Any

import pytest

from nomarr.components.tagging.genre_wiki_comp import GenreWikiUnavailableError, fetch_genre_wiki
from nomarr.helpers.constants import WIKI_MAX_REDIRECTS


class _Response:
    def __init__(self, status: int, body: Any) -> None:
        self.status_code = status
        self._body = body
        self.is_redirect = False
        self.headers: dict[str, str] = {}

    def json(self) -> Any:
        return self._body


class _Session:
    """Answers Wikidata search, Wikidata entities and Wikipedia summaries from tables."""

    def __init__(self, search: dict[str, list[dict[str, str]]], titles: dict[str, str], status: int = 200) -> None:
        self.search = search
        self.titles = titles
        self.status = status
        self.searched: list[str] = []
        self.urls: list[str] = []

    def get(self, url: str, params: dict[str, str] | None = None, **_kwargs: Any) -> _Response:
        self.urls.append(url)
        if self.status != 200:
            return _Response(self.status, {})
        if params and params["action"] == "wbsearchentities":
            self.searched.append(params["search"])
            return _Response(200, {"search": self.search.get(params["search"], [])})
        if params and params["action"] == "wbgetentities":
            ids = params["ids"].split("|")
            return _Response(
                200,
                {
                    "entities": {
                        i: {"sitelinks": {"enwiki": {"title": self.titles[i]}}} for i in ids if i in self.titles
                    }
                },
            )
        title = url.rsplit("/", 1)[1].replace("_", " ")
        return _Response(
            200,
            {
                "type": "standard",
                "title": title,
                "description": f"{title} description",
                "extract": f"{title} is a genre.",
                "content_urls": {"desktop": {"page": f"https://en.wikipedia.org/wiki/{title}"}},
            },
        )


# Spec: a genre name is ambiguous ("Rock" is also a stone); the article is the first search
# result Wikidata describes as music.
@pytest.mark.spec("20261221-073412-a-genre-s-article-is-the-first-wikidata-result-described-as-music")
@pytest.mark.unit
def test_picks_the_first_result_described_as_music() -> None:
    session = _Session(
        {
            "Rock": [
                {"id": "Q22731", "description": "rock; building material"},
                {"id": "Q11399", "description": "popular music genre"},
            ]
        },
        {"Q22731": "Rock (geology)", "Q11399": "Rock music"},
    )

    wiki = fetch_genre_wiki("Rock", session)  # type: ignore[arg-type]

    assert wiki is not None
    assert (wiki.title, wiki.extract, wiki.url) == (
        "Rock music",
        "Rock music is a genre.",
        "https://en.wikipedia.org/wiki/Rock music",
    )


# Spec: when the bare name finds nothing musical ("Metal" finds the element), the lookup asks
# again for "<name> music"; with no musical result at all the answer is "no article".
@pytest.mark.spec("20261221-073412-a-genre-s-article-is-the-first-wikidata-result-described-as-music")
@pytest.mark.unit
def test_falls_back_to_name_music_then_to_no_article() -> None:
    session = _Session(
        {
            "Metal": [{"id": "Q11426", "description": "element with high electrical conductivity"}],
            "Metal music": [{"id": "Q38848", "description": "genre of rock music"}],
        },
        {"Q38848": "Heavy metal music"},
    )

    wiki = fetch_genre_wiki("Metal", session)  # type: ignore[arg-type]

    assert wiki is not None and wiki.title == "Heavy metal music"
    assert session.searched == ["Metal", "Metal music"]
    assert fetch_genre_wiki("Artcore", _Session({}, {})) is None  # type: ignore[arg-type]


# Spec: a rate limit or outage is not "no article": it raises so the caller can ask again later.
@pytest.mark.spec("20261221-073412-a-genre-s-article-is-the-first-wikidata-result-described-as-music")
@pytest.mark.unit
def test_rate_limit_raises_unavailable() -> None:
    with pytest.raises(GenreWikiUnavailableError):
        fetch_genre_wiki("House", _Session({}, {}, status=429))  # type: ignore[arg-type]


class _RedirectingSession:
    """Answers every URL in *chain* with a redirect to its value; any other URL with a 200 empty JSON body."""

    def __init__(self, chain: dict[str, str]) -> None:
        self.chain = chain
        self.urls: list[str] = []

    def get(self, url: str, **kwargs: Any) -> _Response:
        assert kwargs.get("allow_redirects") is False
        self.urls.append(url)
        response = _Response(302 if url in self.chain else 200, {})
        if url in self.chain:
            response.is_redirect = True
            response.headers["location"] = self.chain[url]
        return response


_WIKIDATA = "https://www.wikidata.org/w/api.php"


@pytest.mark.spec("20261222-014946-nomarr-only-contacts-fixed-known-hosts-or-the-hosts-the-admin-configured")
@pytest.mark.unit
@pytest.mark.parametrize(
    "target",
    [
        "http://169.254.169.254/latest/meta-data/",
        "https://www.wikidata.org.evil.example/w/api.php",
        "http://www.wikidata.org/w/api.php",
        "https://user@www.wikidata.org/w/api.php",
        "https://www.wikidata.org:8443/w/api.php",
        "https://fr.wikipedia.org/w/api.php",
    ],
)
def test_redirect_outside_the_wiki_hosts_is_refused_unfetched(target: str) -> None:
    """Spec: a redirect off www.wikidata.org / en.wikipedia.org (other host, HTTP, credentials, port) is refused unfetched."""
    session = _RedirectingSession({_WIKIDATA: target})
    with pytest.raises(GenreWikiUnavailableError):
        fetch_genre_wiki("Rock", session)  # type: ignore[arg-type]
    assert session.urls == [_WIKIDATA]


@pytest.mark.spec("20261222-014946-nomarr-only-contacts-fixed-known-hosts-or-the-hosts-the-admin-configured")
@pytest.mark.unit
def test_redirect_loop_is_bounded() -> None:
    """Spec: redirects are followed by hand, a bounded number of hops."""
    other = "https://www.wikidata.org/w/other"
    session = _RedirectingSession({_WIKIDATA: other, other: _WIKIDATA})
    with pytest.raises(GenreWikiUnavailableError):
        fetch_genre_wiki("Rock", session)  # type: ignore[arg-type]
    assert len(session.urls) == WIKI_MAX_REDIRECTS + 1


@pytest.mark.spec("20261222-014946-nomarr-only-contacts-fixed-known-hosts-or-the-hosts-the-admin-configured")
@pytest.mark.unit
def test_redirect_within_the_wiki_hosts_is_followed() -> None:
    """Spec: a redirect to the other allowed host is followed."""
    moved = "https://en.wikipedia.org/w/moved"
    session = _RedirectingSession({_WIKIDATA: moved})
    assert fetch_genre_wiki("Rock", session) is None  # type: ignore[arg-type]
    assert session.urls[:2] == [_WIKIDATA, moved]
