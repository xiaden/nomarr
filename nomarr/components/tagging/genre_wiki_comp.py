"""What a genre is, from Wikipedia: Wikidata finds the article, Wikipedia's summary describes it.

A genre name is ambiguous on its own ("Rock" is also a stone), so Wikidata's
search picks the first result whose description says it is music (a genre,
style or kind of music), then its English Wikipedia article gives the one-line
description and the article's opening paragraph.

Network errors raise ``GenreWikiUnavailableError``; a genre with no matching article
returns ``None``. Callers cache both answers that are not errors.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import quote

import requests

from nomarr.helpers.checked_redirect_helper import RedirectRefusedError, get_within_hosts
from nomarr.helpers.constants import WIKI_HOSTS, WIKI_MAX_REDIRECTS

USER_AGENT = "Nomarr (self-hosted music tagger)"
_TIMEOUT = 6.0
_WIKIDATA = "https://www.wikidata.org/w/api.php"
_SUMMARY = "https://en.wikipedia.org/api/rest_v1/page/summary/"
_CANDIDATES = 7
# Wikidata descriptions of music genres: "popular music genre", "early style of rock and roll music",
# "subgenre of ...", "music associated with Christmas".
_MUSICAL = re.compile(r"\b(genre|subgenre|music|musical)\b", re.IGNORECASE)


class GenreWikiUnavailableError(Exception):
    """Wikipedia or Wikidata could not be reached or answered with an error."""


@dataclass(frozen=True, slots=True)
class GenreWiki:
    """A genre's Wikipedia article: its title, one-line description, opening paragraph and address."""

    title: str
    description: str
    extract: str
    url: str


def _get(session: requests.Session, url: str, params: dict[str, str] | None = None) -> dict:
    try:
        response = get_within_hosts(
            session.get,
            url,
            hosts=WIKI_HOSTS,
            max_redirects=WIKI_MAX_REDIRECTS,
            params=params,
            timeout=_TIMEOUT,
            headers={"User-Agent": USER_AGENT},
        )
    except (requests.RequestException, RedirectRefusedError) as e:
        raise GenreWikiUnavailableError(str(e)) from e
    if response.status_code == 404:
        return {}
    if response.status_code != 200:
        raise GenreWikiUnavailableError(f"{url} answered {response.status_code}")
    try:
        body = response.json()
    except ValueError as e:
        raise GenreWikiUnavailableError(f"{url} answered with something other than JSON") from e
    return body if isinstance(body, dict) else {}


def fetch_genre_wiki(name: str, session: requests.Session | None = None) -> GenreWiki | None:
    """The English Wikipedia article for genre *name*, or ``None`` when none is found.

    Searches *name*, then "*name* music" when nothing musical turns up ("Metal"
    finds the element first).
    """
    http = session or requests.Session()
    for query in (name, f"{name} music"):
        found = _lookup(http, query)
        if found is not None:
            return found
    return None


def _lookup(http: requests.Session, query: str) -> GenreWiki | None:
    found = _get(
        http,
        _WIKIDATA,
        {
            "action": "wbsearchentities",
            "search": query,
            "language": "en",
            "type": "item",
            "limit": str(_CANDIDATES),
            "format": "json",
        },
    )
    musical = [item for item in found.get("search", []) if _MUSICAL.search(str(item.get("description", "")))]
    if not musical:
        return None
    # One request for every candidate's English article, then the first that has one.
    entities = _get(
        http,
        _WIKIDATA,
        {
            "action": "wbgetentities",
            "ids": "|".join(str(item["id"]) for item in musical),
            "props": "sitelinks",
            "sitefilter": "enwiki",
            "format": "json",
        },
    ).get("entities", {})
    for item in musical:
        title = entities.get(str(item["id"]), {}).get("sitelinks", {}).get("enwiki", {}).get("title")
        if not title:
            continue
        page = quote(str(title).replace(" ", "_"), safe="")
        summary = _get(http, _SUMMARY + page)
        if not summary or summary.get("type") == "disambiguation" or not summary.get("extract"):
            continue
        return GenreWiki(
            title=str(summary.get("title") or title),
            description=str(summary.get("description") or item.get("description") or ""),
            extract=str(summary["extract"]),
            url=str(
                summary.get("content_urls", {}).get("desktop", {}).get("page")
                or f"https://en.wikipedia.org/wiki/{page}"
            ),
        )
    return None
