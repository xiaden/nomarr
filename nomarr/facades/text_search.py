"""Text search: songs whose sound matches a typed description ("rainy late-night jazz").

The description and every song live in one vector space made by the vibe model; a search embeds the
description and asks the vibe backbone's vector index for the nearest songs. It only reads. When
songs are still missing their vector, the answer says how far the backfill (``TextSearchService``) is;
the backfill is nudged, unless a person stopped it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from nomarr.components.ml.text_search.ml_talk_query_comp import asks_for_talk
from nomarr.components.navidrome.descriptor_match_comp import descriptors_for_locators
from nomarr.components.tagging.mood_gate_comp import songs_with_mood
from nomarr.helpers.constants.text_search import (
    TEXT_SEARCH_DEFAULT_LIMIT,
    TEXT_SEARCH_FILTER_OVERFETCH,
    TEXT_SEARCH_MAX_LIMIT,
    TEXT_SEARCH_MAX_QUERY_CHARS,
    VIBE_BACKBONE,
)
from nomarr.helpers.song_locator_codec import encode_song_locator

if TYPE_CHECKING:
    from nomarr.persistence.db import Database
    from nomarr.services.text_search_svc import TextSearchService


class TextSearchUnavailableError(RuntimeError):
    """A search cannot run now: the vibe model is not installed, or no song has a vector yet."""


def _no_vectors_message(status: dict[str, Any]) -> str:
    """Why no song can be found yet, true for the state the vector backfill is in."""
    build = status["build"]
    if build["mode"] == "stopped":
        return "Preparing songs for this search was stopped; continue it in Pipeline."
    if build["running"] and build["waiting_for_analysis"]:
        return (
            "No song has a text-search vector yet; making them waits for the analysis of songs to finish "
            "and goes on by itself."
        )
    if build["running"]:
        return "No song has a text-search vector yet; they are being made in the background."
    if build["gave_up"]:
        return f"Making the song vectors failed ({build['error']}); try again in Pipeline."
    if build["waiting_retry"]:
        return "Making the song vectors failed; Nomarr tries again by itself in a while."
    if status["missing"] > 0:
        return "No song has a text-search vector yet; they are being made in the background."
    if status["unreadable"] > 0:
        return (
            f"No song has a text-search vector: the {status['unreadable']} analysed songs could not be read. "
            "Check that the music library is available; Nomarr tries them again after a day."
        )
    return "No song has been analysed yet, so there is nothing to search."


class TextSearchFacade:
    """Finds songs by a description of how they sound."""

    def __init__(self, db: Database, service: TextSearchService) -> None:
        self._db = db
        self._service = service

    def status(self) -> dict[str, Any]:
        """Whether text search is installed and ready, and how far the vector backfill is.

        Starts the backfill if songs lack a vector, unless a person stopped it.
        """
        return self._service.status(nudge=True)

    def start_backfill(self) -> bool:
        """Make the missing song vectors now; False if the backfill is already running."""
        return self._service.start_backfill()

    def stop_backfill(self) -> None:
        """Stop a running backfill after the song it is on."""
        self._service.stop_by_person()

    def search(
        self,
        query: str,
        limit: int = TEXT_SEARCH_DEFAULT_LIMIT,
        mood: str | None = None,
    ) -> list[dict[str, Any]]:
        """The songs closest to *query*, best first, each with its title, artist, album, locator and score.

        *mood* keeps only songs that carry that mood (a filter on the tags Nomarr wrote). It is applied
        after the nearest-song read, which fetches ``TEXT_SEARCH_FILTER_OVERFETCH`` times *limit* songs
        (at most 2000): a rare mood can therefore return fewer songs than *limit* even when more exist.
        Songs that are talk (see ``TextSearchService.talk_songs``) are left out inside the query, unless the
        description asks for talk in its words (``asks_for_talk``).

        The mood is not filtered inside the vector query because the mood tags live in other tables
        than the vectors, and a join in the ordered nearest-neighbour query would defeat the index scan.

        Raises:
            ValueError: the query is blank or too long, *limit* is out of range, or the mood is unknown.
            TextSearchUnavailableError: the vibe model is not installed, or no song has a vector yet.

        """
        text = query.strip()
        if not text or len(text) > TEXT_SEARCH_MAX_QUERY_CHARS:
            msg = f"The description must be 1 to {TEXT_SEARCH_MAX_QUERY_CHARS} characters."
            raise ValueError(msg)
        if not 1 <= limit <= TEXT_SEARCH_MAX_LIMIT:
            msg = f"The number of results must be 1 to {TEXT_SEARCH_MAX_LIMIT}."
            raise ValueError(msg)
        installed, ready = self._service.readiness()
        if not installed:
            msg = "Text search is not available: the vibe model is not installed."
            raise TextSearchUnavailableError(msg)
        if not ready:
            raise TextSearchUnavailableError(_no_vectors_message(self._service.status(nudge=True)))
        carriers = None
        if mood is not None:
            carriers = songs_with_mood(self._db, mood)
            if carriers is None:
                msg = f"Unknown mood {mood!r}."
                raise ValueError(msg)
        vector = self._service.embed_query(text)
        fetch = limit if carriers is None else min(limit * TEXT_SEARCH_FILTER_OVERFETCH, 2000)
        matches = self._db.ml.search_similar_vectors(
            VIBE_BACKBONE,
            vector.tolist(),
            limit=fetch,
            min_score=-1.0,
            leave_out=frozenset() if asks_for_talk(text) else self._service.talk_songs(),
        )
        if carriers is not None:
            matches = tuple(m for m in matches if m.song in carriers)[:limit]
        descriptors = descriptors_for_locators(self._db, [m.song for m in matches])
        results: list[dict[str, Any]] = []
        for match in matches:
            key = encode_song_locator(match.song)
            descriptor = descriptors.get(match.song)
            if descriptor is None:
                continue
            results.append(
                {
                    "file_id": key,
                    "title": descriptor["title"],
                    "artist": descriptor["artist"],
                    "album": descriptor["album"],
                    "score": match.score,
                }
            )
        return results
