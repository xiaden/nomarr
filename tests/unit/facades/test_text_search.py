"""Text search: the facade's rules and the endpoint's answers (422 and 503 included)."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from fastapi import HTTPException

from nomarr.facades.text_search import TextSearchFacade, TextSearchUnavailableError
from nomarr.helpers.constants.text_search import TEXT_SEARCH_FILTER_OVERFETCH, TEXT_SEARCH_MAX_LIMIT
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import VectorMatch
from nomarr.interfaces.api.types.text_search_types import TextSearchRequest
from nomarr.interfaces.api.web.text_search_if import text_search

LIB = LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c")


def _song(number: int) -> SongIdentity:
    return SongIdentity(library=LIB, normalized_path=f"{number}.flac")


def _facade(*, installed: bool = True, ready: bool = True) -> tuple[TextSearchFacade, MagicMock, MagicMock]:
    service, db = MagicMock(), MagicMock()
    service.readiness.return_value = (installed, ready)
    service.status.return_value = {
        "missing": 1,
        "unreadable": 0,
        "build": {
            "running": True,
            "waiting_for_analysis": False,
            "gave_up": False,
            "mode": "on",
            "waiting_retry": False,
            "error": None,
        },
    }
    service.embed_query.return_value = np.array([0.6, 0.8], dtype=np.float32)
    db.ml.search_similar_vectors.return_value = tuple(
        VectorMatch(song=_song(n), backbone="vibe", score=1.0 - n / 10) for n in range(4)
    )
    return TextSearchFacade(db, service), service, db


def _descriptors(_db: object, songs: list[SongIdentity]) -> dict[SongIdentity, Any]:
    return {
        s: {"title": f"t{s.normalized_path}", "artist": "a", "album": "b"} for s in songs[1:]
    }  # the first song has no tags: it is left out


@pytest.mark.spec("20261223-060106-post-api-web-text-search-returns-the-library-songs-closest-to-a-descript")
@pytest.mark.unit
def test_results_keep_the_nearest_first_order_and_leave_out_untagged_songs() -> None:
    """Songs come back in the order the index gave them, each with its score; a song with no tags is skipped."""
    facade, service, db = _facade()
    with patch("nomarr.facades.text_search.descriptors_for_locators", side_effect=_descriptors):
        results = facade.search("  rainy jazz ", 3)
    service.embed_query.assert_called_once_with("rainy jazz")
    assert [r["title"] for r in results] == ["t1.flac", "t2.flac", "t3.flac"]
    assert results[0]["score"] == pytest.approx(0.9)
    _, kwargs = db.ml.search_similar_vectors.call_args
    assert kwargs["limit"] == 3
    assert db.ml.search_similar_vectors.call_args.args[0] == "vibe"


@pytest.mark.spec("20261223-060106-post-api-web-text-search-returns-the-library-songs-closest-to-a-descript")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("query", "limit"), [("", 10), ("   ", 10), ("x" * 501, 10), ("ok", 0), ("ok", TEXT_SEARCH_MAX_LIMIT + 1)]
)
def test_a_bad_query_or_limit_is_refused(query: str, limit: int) -> None:
    """Blank and over-long descriptions and out-of-range limits are ``ValueError`` (the route answers 422)."""
    facade, service, _ = _facade()
    with pytest.raises(ValueError, match="must be"):
        facade.search(query, limit)
    service.embed_query.assert_not_called()


@pytest.mark.spec("20261223-060106-post-api-web-text-search-returns-the-library-songs-closest-to-a-descript")
@pytest.mark.unit
@pytest.mark.parametrize(("installed", "ready"), [(False, False), (True, False)])
def test_search_is_unavailable_without_the_model_or_without_vectors(installed: bool, ready: bool) -> None:
    """No model, or no song with a vector yet, is ``TextSearchUnavailableError`` (503), and the backfill is nudged."""
    facade, service, db = _facade(installed=installed, ready=ready)
    with pytest.raises(TextSearchUnavailableError):
        facade.search("rainy jazz", 5)
    service.embed_query.assert_not_called()
    db.ml.search_similar_vectors.assert_not_called()


@pytest.mark.spec("20261223-060106-post-api-web-text-search-returns-the-library-songs-closest-to-a-descript")
@pytest.mark.unit
def test_a_mood_filter_keeps_only_songs_that_carry_it_and_reads_more_candidates() -> None:
    """The index is asked for several times the limit, and only carriers of the mood remain."""
    facade, _, db = _facade()
    with (
        patch("nomarr.facades.text_search.songs_with_mood", return_value={_song(1), _song(3)}),
        patch(
            "nomarr.facades.text_search.descriptors_for_locators",
            side_effect=lambda db, songs: _descriptors(db, [_song(0), *songs]),
        ),
    ):
        results = facade.search("calm", 2, mood="relaxed")
    assert [r["title"] for r in results] == ["t1.flac", "t3.flac"]
    assert db.ml.search_similar_vectors.call_args.kwargs["limit"] == 2 * TEXT_SEARCH_FILTER_OVERFETCH
    with (
        patch("nomarr.facades.text_search.songs_with_mood", return_value=None),
        pytest.raises(ValueError, match="Unknown mood"),
    ):
        facade.search("calm", 2, mood="happy")


@pytest.mark.spec("20261223-060106-post-api-web-text-search-returns-the-library-songs-closest-to-a-descript")
@pytest.mark.unit
def test_the_route_maps_unavailable_to_503_and_bad_input_to_422() -> None:
    """The HTTP answers the endpoint spec names."""
    import asyncio

    service = MagicMock()
    body = TextSearchRequest(query="rainy jazz")
    service.search.side_effect = TextSearchUnavailableError("not ready")
    with pytest.raises(HTTPException) as unavailable:
        asyncio.run(text_search(body, service))
    assert unavailable.value.status_code == 503
    service.search.side_effect = ValueError("bad")
    with pytest.raises(HTTPException) as invalid:
        asyncio.run(text_search(body, service))
    assert invalid.value.status_code == 422
    service.search.side_effect = None
    service.search.return_value = [{"file_id": "x", "title": "t", "artist": "a", "album": "b", "score": 0.5}]
    assert asyncio.run(text_search(body, service)).songs[0].title == "t"


SPEC = "20261223-060106-post-api-web-text-search-returns-the-library-songs-closest-to-a-descript"


@pytest.mark.spec("20261223-060106-post-api-web-text-search-returns-the-library-songs-closest-to-a-descript")
@pytest.mark.unit
def test_status_counts_once_and_a_search_does_only_the_cheap_check() -> None:
    """The status call asks the service once (with the nudge); a search never asks for the missing count."""
    facade, service, _ = _facade()
    service.status.return_value = {"installed": True}
    facade.status()
    service.status.assert_called_once_with(nudge=True)
    service.ensure_fresh.assert_not_called()
    with patch("nomarr.facades.text_search.descriptors_for_locators", side_effect=_descriptors):
        facade.search("rainy jazz", 3)
    service.status.assert_called_once()  # the search did not call it again
    service.readiness.assert_called_once()


@pytest.mark.spec("20261223-060106-post-api-web-text-search-returns-the-library-songs-closest-to-a-descript")
@pytest.mark.unit
def test_the_stop_endpoint_stops_as_a_person() -> None:
    """Stop from the UI keeps automatic runs off (not the plain stop that app shutdown uses)."""
    facade, service, _ = _facade()
    facade.stop_backfill()
    service.stop_by_person.assert_called_once()
    service.stop.assert_not_called()
