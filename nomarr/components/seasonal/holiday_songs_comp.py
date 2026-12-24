"""Well-known songs of each season, from the list in ``holiday_songs.json``.

The list is made by ``scripts/tools/build_holiday_songs.py`` from Wikipedia's categories of holiday songs and
albums (text under CC BY-SA 4.0) and a short list of radio staples. A song entry with an ``artist`` shares its
title with other songs, so it only counts for that artist; any recording of the other titles counts, covers
included. An album counts with its artist.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

_LIST = Path(__file__).with_name("holiday_songs.json")

_GUESTS = re.compile(r"[\(\[]?\s*\b(?:feat\.?|ft\.?|featuring)\s.*", re.IGNORECASE)
_BRACKETS = re.compile(r"\s*[\(\[][^\(\)\[\]]*[\)\]]")
_AFTER_DASH = re.compile(r"\s+[-\u2013\u2014/]\s.*")
_NOT_WORD = re.compile(r"[^\w]+", re.UNICODE)


@dataclass(frozen=True, slots=True)
class ListedSong:
    """The entry of the list a song matched."""

    season: str
    title: str
    #: Why it counts: ``title`` (any recording), ``artist`` (title and artist), ``album``, or ``shared_title``
    #: (the title is a listed song's, but so is another song's, and the artist differs).
    by: str


@dataclass(slots=True)
class _Index:
    titles: dict[str, tuple[str, str]] = field(default_factory=dict)
    by_artist: dict[str, list[tuple[str, str, str]]] = field(default_factory=dict)
    albums: dict[str, list[tuple[str, str, str]]] = field(default_factory=dict)


def _key(text: str) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).casefold()
    return _NOT_WORD.sub(" ", re.sub(r"['\u2018\u2019]", "", plain).replace("&", " and ")).strip()


def _title_keys(title: str) -> list[str]:
    """The title as written, then without bracketed words and without what follows a spaced dash."""
    whole = _GUESTS.sub("", title)
    bare = _AFTER_DASH.sub("", _BRACKETS.sub("", whole))
    return list(dict.fromkeys(k for k in (_key(whole), _key(bare)) if k))


def _artist_agrees(listed: str, artists: Iterable[str]) -> bool:
    """Whether one of the song's artists is the listed one, or one name contains the other ("Dan + Shay, Tori Kelly")."""
    want = f" {listed} "
    return any(want in f" {key} " or f" {key} " in want for key in map(_key, artists) if key)


@lru_cache(maxsize=1)
def _index() -> _Index:
    index = _Index()
    for season, parts in json.loads(_LIST.read_text(encoding="utf-8")).items():
        for song in parts["songs"]:
            key = _key(song["title"])
            if "artist" in song:
                index.by_artist.setdefault(key, []).append((_key(song["artist"]), season, song["title"]))
            else:
                index.titles.setdefault(key, (season, song["title"]))
        for album in parts["albums"]:
            index.albums.setdefault(_key(album["title"]), []).append((_key(album["artist"]), season, album["title"]))
    return index


def listed_song(title: str, artists: Iterable[str], album: str) -> ListedSong | None:
    """What the list says about a song, the surest match first; ``None`` when it says nothing."""
    index = _index()
    names = tuple(artists)
    keys = _title_keys(title)
    shared: ListedSong | None = None
    for key in keys:
        for artist, season, listed in index.by_artist.get(key, ()):
            if _artist_agrees(artist, names):
                return ListedSong(season, listed, "artist")
            shared = shared or ListedSong(season, listed, "shared_title")
    for key in _title_keys(album):
        for artist, season, listed in index.albums.get(key, ()):
            if _artist_agrees(artist, names):
                return ListedSong(season, listed, "album")
    for key in keys:
        if key in index.titles:
            season, listed = index.titles[key]
            return ListedSong(season, listed, "title")
    return shared
