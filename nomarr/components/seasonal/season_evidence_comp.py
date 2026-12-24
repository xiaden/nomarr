"""Evidence that a song belongs to a season, from the song's own tags and a list of well-known holiday songs.

In order of trust: a seasonal genre tag backed by the title or album, then the list of well-known songs, then a
seasonal word in the title or album, and last a seasonal genre tag alone. (A person's own mark is stronger than
all of them and is not evidence: it is stored directly.) Everything here is a suggestion; nothing changes a mix
until the user accepts it. Sound is not evidence: of the 96 songs that sounded most like the marked Christmas
songs, none was on the list of Christmas songs, and it missed the carols in the library nobody had marked.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from nomarr.components.seasonal.holiday_songs_comp import listed_song
from nomarr.helpers.constants.seasons import SEASONS, SOURCE_GENRE_ONLY, SOURCE_LIST, SOURCE_TAG, SOURCE_TEXT
from nomarr.helpers.dataclasses.season_dataclass import SeasonSuggestion

if TYPE_CHECKING:
    from collections.abc import Mapping

    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity

#: Tags the evidence reads.
EVIDENCE_TAGS = ("genre", "title", "album", "artist", "album_artist")

#: Order of review lists: a backed tag, then a listed song or album by its artist, a listed title by anyone, a
#: word in the title, one in the album (a title names the song, an album its release), and a tag alone.
_TAG_SCORE = 1.0
_LIST_SCORES = {"artist": 0.95, "album": 0.95, "title": 0.9, "shared_title": 0.85}
_TITLE_SCORE = 0.8
_ALBUM_SCORE = 0.6
_GENRE_ONLY_SCORE = 0.0


def _phrases(words: tuple[str, ...]) -> re.Pattern[str]:
    longest_first = sorted(words, key=len, reverse=True)
    return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(w) for w in longest_first) + r")(?!\w)", re.IGNORECASE)


_GENRE = {key: _phrases(season.genre_words) for key, season in SEASONS.items()}
_TEXT = {key: _phrases(season.text_phrases) for key, season in SEASONS.items()}


def _straight(text: str) -> str:
    return text.replace("\u2019", "'")


def _genre_match(genres: tuple[str, ...], season: str) -> str | None:
    """The first genre tag that names *season*."""
    return next((g for g in genres if _GENRE[season].search(_straight(g))), None)


def _text_match(text: str) -> str | None:
    """The season of the earliest seasonal phrase in *text* (the earliest wins when several seasons match)."""
    found = [(match.start(), season) for season, p in _TEXT.items() if (match := p.search(_straight(text)))]
    return min(found, key=lambda hit: hit[0])[1] if found else None


def _suggest(song: SongIdentity, values: Mapping[str, tuple[str, ...]]) -> SeasonSuggestion | None:
    genres = tuple(v for v in values.get("genre", ()) if v)
    title, album = (next((v for v in values.get(field, ()) if v), "") for field in ("title", "album"))
    word: SeasonSuggestion | None = None
    for text, field, score in ((title, "title", _TITLE_SCORE), (album, "album", _ALBUM_SCORE)):
        season = _text_match(text) if text else None
        if season is None:
            continue
        reason = f'{field} "{text}"'
        tag = _genre_match(genres, season)
        if tag is not None:
            return SeasonSuggestion(song, season, SOURCE_TAG, f'genre "{tag}" and {reason}', _TAG_SCORE)
        word = SeasonSuggestion(song, season, SOURCE_TEXT, reason, score)
        break

    listed = listed_song(title, (*values.get("artist", ()), *values.get("album_artist", ())), album)
    if listed is not None:
        label = SEASONS[listed.season].label
        reason = f'well-known {label} {"album" if listed.by == "album" else "song"} "{listed.title}"'
        # Another song shares the title: only a genre tag of the season says which one this is.
        tag = _genre_match(genres, listed.season) if listed.by == "shared_title" else None
        if tag is not None:
            reason = f'genre "{tag}" and the title of the {reason}'
        if listed.by != "shared_title" or tag is not None:
            return SeasonSuggestion(song, listed.season, SOURCE_LIST, reason, _LIST_SCORES[listed.by])
    if word is not None:
        return word

    for season in SEASONS:
        tag = _genre_match(genres, season)
        if tag is not None:
            among = f"one of {len(genres)} genres" if len(genres) > 1 else "its only genre"
            reason = f'only the genre "{tag}" ({among}); not in the title or album'
            return SeasonSuggestion(song, season, SOURCE_GENRE_ONLY, reason, _GENRE_ONLY_SCORE)
    return None


def season_suggestions(
    values_by_song: Mapping[SongIdentity, Mapping[str, tuple[str, ...]]],
) -> list[SeasonSuggestion]:
    """One suggestion per song with evidence for a season, from the most trusted evidence found.

    A word in the title or album that a genre tag backs names the season; else the list does, then the word, then
    the genre.
    """
    return [found for song, values in values_by_song.items() if (found := _suggest(song, values)) is not None]
