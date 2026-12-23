"""Evidence that a song belongs to a season, from what Nomarr already holds (no new models).

In order of trust: a seasonal genre tag in the file, then a seasonal word in the title or album, then
sound similarity to songs a person already marked. (A person's own mark is stronger than all three and
is not evidence: it is stored directly.) Everything here is a suggestion; nothing changes a mix until
the user accepts it.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import numpy as np

from nomarr.helpers.constants.seasons import (
    SEASON_GENRE_WORDS,
    SEASON_TEXT_PHRASES,
    SEASONS,
    SOUND_MIN_MARKED,
    SOUND_SEED_MAX,
    SOUND_SUGGESTIONS_PER_SEASON,
    SOURCE_SOUND,
    SOURCE_TAG,
    SOURCE_TEXT,
)
from nomarr.helpers.dataclasses.season_dataclass import SeasonSuggestion

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping

    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database

#: Tags the evidence reads.
EVIDENCE_TAGS = ("genre", "title", "album")

#: Order of review lists: a tag outranks a title, a title an album (a title names the song, an album its release).
_TAG_SCORE = 1.0
_TITLE_SCORE = 0.8
_ALBUM_SCORE = 0.6

_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)
_PHRASES = {
    season: re.compile(r"(?<!\w)(?:" + "|".join(re.escape(p) for p in phrases) + r")(?!\w)", re.IGNORECASE)
    for season, phrases in SEASON_TEXT_PHRASES.items()
}


def _genre_match(genres: tuple[str, ...]) -> tuple[str, str, str] | None:
    """``(season, genre, word)`` of the first genre tag with a seasonal word; seasons in listed order."""
    for season in SEASONS:
        words = set(SEASON_GENRE_WORDS[season])
        for genre in genres:
            found = next((w for w in _WORD.findall(genre.casefold()) if w in words), None)
            if found is not None:
                return season, genre, found
    return None


def _text_match(text: str) -> tuple[str, str] | None:
    """``(season, phrase)`` of the earliest seasonal phrase in *text* (the earliest wins when several seasons match)."""
    best: tuple[int, str, str] | None = None
    for season, pattern in _PHRASES.items():
        match = pattern.search(text)
        if match is not None and (best is None or match.start() < best[0]):
            best = (match.start(), season, match.group(0))
    return (best[1], best[2]) if best is not None else None


def tag_and_text_suggestions(
    values_by_song: Mapping[SongIdentity, Mapping[str, tuple[str, ...]]],
) -> list[SeasonSuggestion]:
    """Suggestions from genre tags, titles and albums; one per song, from the most trusted evidence found."""
    out: list[SeasonSuggestion] = []
    for song, values in values_by_song.items():
        genre = _genre_match(tuple(v for v in values.get("genre", ()) if v))
        if genre is not None:
            season, tag, _word = genre
            out.append(SeasonSuggestion(song, season, SOURCE_TAG, f'genre "{tag}"', _TAG_SCORE))
            continue
        title = next((v for v in values.get("title", ()) if v), "")
        hit = _text_match(title) if title else None
        if hit is not None:
            out.append(SeasonSuggestion(song, hit[0], SOURCE_TEXT, f'title "{title}"', _TITLE_SCORE))
            continue
        album = next((v for v in values.get("album", ()) if v), "")
        hit = _text_match(album) if album else None
        if hit is not None:
            out.append(SeasonSuggestion(song, hit[0], SOURCE_TEXT, f'album "{album}"', _ALBUM_SCORE))
    return out


def sound_suggestions(
    db: Database,
    *,
    season: str,
    marked: Collection[SongIdentity],
    backbone_id: str,
) -> list[SeasonSuggestion]:
    """Songs that sound like the songs marked for *season*: the nearest to their centre in the backbone's space.

    Nothing is suggested before ``SOUND_MIN_MARKED`` songs are marked (a few songs say too little about the
    season's sound). The score is the cosine to the centre; the same number of nearest songs is suggested
    whatever their scores, so no cut-off is chosen here.
    """
    if len(marked) < SOUND_MIN_MARKED:
        return []
    vectors = []
    for song in sorted(marked, key=lambda s: (s.library.library_uuid, s.normalized_path))[:SOUND_SEED_MAX]:
        stored = db.ml.get_song_vector(backbone_id, song)
        if stored is not None:
            vectors.append(np.asarray(stored.vector, dtype=np.float64))
    if len(vectors) < SOUND_MIN_MARKED:
        return []
    centre = np.mean(vectors, axis=0)
    norm = float(np.linalg.norm(centre))
    if norm == 0.0:
        return []
    matches = db.ml.search_similar_vectors(
        backbone_id,
        (centre / norm).tolist(),
        limit=3 * SOUND_SUGGESTIONS_PER_SEASON + len(marked),
    )
    skip = set(marked)
    chosen = [m for m in matches if m.song not in skip][:SOUND_SUGGESTIONS_PER_SEASON]
    return [
        SeasonSuggestion(
            m.song, season, SOURCE_SOUND, f"sounds like the {len(marked)} songs marked for {season}", m.score
        )
        for m in chosen
    ]
