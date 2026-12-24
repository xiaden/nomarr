"""Research -> Duels API: shapes the UI relies on, and clear refusals.

Songs arrive as playable file ids; a vote carries both answers or a skip; nothing to compare, a
finished experiment, an unknown duel and a bad answer each get their own status.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.facades.research_rankings import ResearchUnavailableError
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_duel_service
from nomarr.interfaces.api.web.research_duels_if import router

if TYPE_CHECKING:
    from collections.abc import Iterator

SONG = SongIdentity(
    library=LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c"), normalized_path="a.flac"
)
STATE = {
    "experiment": {
        "id": "e1", "target_votes": 75, "started_at_ms": 1,
        "revealed": False, "votes": 3, "skipped": 1, "finished": False,
    },
    "open_duel_id": "d1",
    "result": None,
    "history": [],
}  # fmt: skip


@pytest.fixture
def service() -> MagicMock:
    s = MagicMock()
    s.state.return_value = STATE
    return s


@pytest.fixture
def client(service: MagicMock) -> Iterator[TestClient]:
    app = FastAPI()
    app.include_router(router, prefix="/api/web")

    async def allow() -> None:
        return None

    app.dependency_overrides[verify_session] = allow
    app.dependency_overrides[get_duel_service] = lambda: service
    yield TestClient(app)


@pytest.mark.spec("20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached")
@pytest.mark.unit
@pytest.mark.proves(
    "Neither the method behind a choice nor any tally is shown before the target number of counted votes"
)
def test_state_hides_the_result_until_finished(client: TestClient) -> None:
    body = client.get("/api/web/research/duels").json()
    assert body["experiment"]["votes"] == 3 and body["result"] is None and body["open_duel_id"] == "d1"


@pytest.mark.spec("20261221-073411-a-duel-shows-a-seed-and-two-different-songs-one-from-each-method-with-th")
@pytest.mark.unit
@pytest.mark.proves("A duel shows a seed and two different songs")
def test_a_duel_carries_three_playable_songs(client: TestClient, service: MagicMock) -> None:
    card = {"song": SONG, "title": "T", "artist": "A", "album": "L"}
    service.next_duel.return_value = {"id": "d1", "seed": card, "a": card, "b": card}
    body = client.get("/api/web/research/duels/duel").json()
    assert set(body) == {"id", "seed", "a", "b"}
    assert body["a"]["file_id"] == encode_song_locator(SONG)


@pytest.mark.spec("20261221-073411-each-duel-question-is-answered-a-b-both-or-neither-tallied-by-method-and")
@pytest.mark.unit
@pytest.mark.proves("both must be answered unless skipped")
def test_a_vote_passes_both_answers_or_the_skip(client: TestClient, service: MagicMock) -> None:
    assert (
        client.post("/api/web/research/duels/duel/d1/vote", json={"closer": "a", "next": "neither"}).status_code == 200
    )
    service.vote.assert_called_with("d1", "a", "neither", skip=False)
    assert client.post("/api/web/research/duels/duel/d1/vote", json={"skip": True}).status_code == 200
    service.vote.assert_called_with("d1", None, None, skip=True)


@pytest.mark.spec("20261221-073411-the-trial-result-stays-hidden-until-the-target-of-counted-votes-or-an-ea")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("error", "status"), [(ResearchUnavailableError("no index"), 409), (RuntimeError("finished"), 409)]
)
@pytest.mark.proves("once the experiment is revealed it has ended and later votes and trials are refused")
def test_nothing_to_compare_or_a_finished_experiment_is_a_conflict(
    client: TestClient, service: MagicMock, error: Exception, status: int
) -> None:
    service.next_duel.side_effect = error
    assert client.get("/api/web/research/duels/duel").status_code == status


@pytest.mark.spec("20261221-073411-each-duel-question-is-answered-a-b-both-or-neither-tallied-by-method-and")
@pytest.mark.unit
@pytest.mark.proves("each answered a, b, both fit or neither fits, or the duel is skipped")
def test_bad_answers_and_unknown_duels_are_refused(client: TestClient, service: MagicMock) -> None:
    assert client.post("/api/web/research/duels/duel/d1/vote", json={"closer": "same", "next": "a"}).status_code == 422
    service.vote.side_effect = LookupError("No open duel x")
    assert client.post("/api/web/research/duels/duel/x/vote", json={"closer": "a", "next": "a"}).status_code == 404
