"""Text search: the facade's rules and the endpoint's answers (422 and 503 included)."""

from __future__ import annotations

from unittest.mock import MagicMock

import numpy as np
import pytest
from fastapi import HTTPException

from nomarr.facades.text_search import TextSearchFacade, TextSearchUnavailableError
from nomarr.helpers.constants.text_search import TEXT_SEARCH_MAX_LIMIT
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


@pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
@pytest.mark.proves("Text a person types is taken literally and within bounds")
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


@pytest.mark.spec("20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is")
@pytest.mark.proves("the answer is an explicit unavailable or misconfigured error carrying a reason")
@pytest.mark.unit
@pytest.mark.parametrize(("installed", "ready"), [(False, False), (True, False)])
def test_search_is_unavailable_without_the_model_or_without_vectors(installed: bool, ready: bool) -> None:
    """No model, or no song with a vector yet, is ``TextSearchUnavailableError`` (503), and the backfill is nudged."""
    facade, service, db = _facade(installed=installed, ready=ready)
    with pytest.raises(TextSearchUnavailableError):
        facade.search("rainy jazz", 5)
    service.embed_query.assert_not_called()
    db.ml.search_similar_vectors.assert_not_called()


@pytest.mark.spec("20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is")
@pytest.mark.proves("the answer is an explicit unavailable or misconfigured error carrying a reason")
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
