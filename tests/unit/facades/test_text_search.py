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


_TALK_SPEC = "20261225-100102-talk-is-left-out-of-every-playlist-mix-and-search-result-nomarr-makes"
_WORDS_SPEC = "20261225-100103-a-track-counts-as-talk-when-its-sound-is-closer-to-descriptions-of-talk-"


@pytest.mark.spec(_TALK_SPEC)
@pytest.mark.proves(
    "Nomarr leaves them out of personal playlists, mixes, similar songs, song paths and text search, and plays of them do not count toward a listener's taste."
)
@pytest.mark.unit
def test_a_search_leaves_talk_out_inside_the_query() -> None:
    facade, service, db = _facade()
    service.talk_songs.return_value = frozenset({_song(1)})
    facade.search("rainy jazz", 5)
    assert db.ml.search_similar_vectors.call_args.kwargs["leave_out"] == frozenset({_song(1)})


@pytest.mark.spec(_TALK_SPEC)
@pytest.mark.proves(
    "A starting track the person chose that is itself talk lifts this, and so does a text search that asks for talk in words."
)
@pytest.mark.unit
def test_a_search_that_asks_for_talk_in_words_leaves_nothing_out() -> None:
    facade, service, db = _facade()
    service.talk_songs.return_value = frozenset({_song(1)})
    facade.search("comedy skit", 5)
    assert not db.ml.search_similar_vectors.call_args.kwargs["leave_out"]


@pytest.mark.spec("20261225-230804-a-search-asks-for-talk-by-its-words")
@pytest.mark.proves(
    "Whether a search asks for talk is read from its words, not from its score: a joke can score as close to talk as a request for it does."
)
@pytest.mark.unit
@pytest.mark.parametrize(
    ("query", "asks"),
    [
        ("comedy skit", True),
        ("Spoken word", True),
        ("stand-up", True),
        ("Stand Up Comedian", True),
        ("voicemail", True),
        ("a PHONE CALL from mum", True),
        ("poetry reading", True),
        ("shitting from taco bell at 3am", False),
        ("wizard doing taxes", False),
        ("talkbox funk", False),
        ("rap with conversational flow", False),
        ("stand up for your rights", False),
        ("comedy songs", False),
    ],
)
def test_the_words_of_a_search_decide_whether_it_asks_for_talk(query: str, asks: bool) -> None:
    from nomarr.components.ml.text_search.ml_talk_query_comp import asks_for_talk

    assert asks_for_talk(query) is asks
