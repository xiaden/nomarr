"""Research -> Compare API: shapes the UI relies on, and clear refusals.

Songs arrive as playable file ids; a finished experiment, an unknown trial and a bad vote each get
their own status.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.facades.research_compare import CompareUnavailableError
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_compare_service
from nomarr.interfaces.api.web.research_compare_if import router

if TYPE_CHECKING:
    from collections.abc import Iterator

SONG = SongIdentity(
    library=LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c"), normalized_path="a.flac"
)
STATE = {
    "experiment": {
        "id": "e1", "target_votes": 30, "length": 10, "started_at_ms": 1,
        "revealed": False, "votes": 3, "skipped": 0, "finished": False,
    },
    "open_trial_id": "t1",
    "result": None,
    "history": [],
}  # fmt: skip
INDEX = {
    "backbones": [
        {"backbone": "effnet", "threshold": 0.6, "ready": True, "songs": 10, "sections": 90, "built_at_ms": 1}
    ],
    "build": {"running": False, "backbone": None, "done": 0, "total": 0, "error": None},
}


@pytest.fixture
def service() -> MagicMock:
    s = MagicMock()
    s.state.return_value = STATE
    s.index_status.return_value = INDEX
    return s


@pytest.fixture
def client(service: MagicMock) -> Iterator[TestClient]:
    app = FastAPI()
    app.include_router(router, prefix="/api/web")

    async def allow() -> None:
        return None

    app.dependency_overrides[verify_session] = allow
    app.dependency_overrides[get_compare_service] = lambda: service
    yield TestClient(app)


@pytest.mark.spec("20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached")
@pytest.mark.unit
@pytest.mark.proves(
    "Neither the method behind a choice nor any tally is shown before the target number of counted votes"
)
def test_state_includes_the_index_and_hides_the_result_until_finished(client: TestClient) -> None:
    body = client.get("/api/web/research/compare").json()
    assert body["experiment"]["votes"] == 3 and body["result"] is None
    assert body["index"]["backbones"][0]["ready"] is True


@pytest.mark.spec("20261221-073411-a-blind-trial-offers-one-seed-and-two-playlists-whose-method-is-hidden")
@pytest.mark.unit
@pytest.mark.proves("which side is which method is kept server-side")
def test_a_trial_carries_playable_songs(client: TestClient, service: MagicMock) -> None:
    card = {"song": SONG, "title": "T", "artist": "A", "album": "L"}
    service.next_trial.return_value = {"id": "t1", "seed": card, "a": [card], "b": [card]}
    body = client.get("/api/web/research/compare/trial").json()
    assert body["seed"]["file_id"] == encode_song_locator(SONG)
    assert set(body) == {"id", "seed", "a", "b"}


@pytest.mark.spec("20261221-073411-trial-votes-and-settings-outside-their-allowed-values-are-refused")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("error", "status"),
    [(LookupError("no trial"), 404), (ValueError("bad"), 422), (RuntimeError("finished"), 409)],
)
@pytest.mark.proves("votes outside that set, an unknown trial id")
def test_a_refused_vote_says_why(client: TestClient, service: MagicMock, error: Exception, status: int) -> None:
    service.vote.side_effect = error
    assert client.post("/api/web/research/compare/trial/t1/vote", json={"choice": "a"}).status_code == status


@pytest.mark.spec("20261221-073411-trial-votes-and-settings-outside-their-allowed-values-are-refused")
@pytest.mark.unit
@pytest.mark.proves("votes outside that set, an unknown trial id")
def test_an_invalid_choice_never_reaches_the_service(client: TestClient, service: MagicMock) -> None:
    assert client.post("/api/web/research/compare/trial/t1/vote", json={"choice": "maybe"}).status_code == 422
    service.vote.assert_not_called()


@pytest.mark.spec("20261221-073411-a-blind-trial-offers-one-seed-and-two-playlists-whose-method-is-hidden")
@pytest.mark.unit
@pytest.mark.proves("without a section index there is nothing to compare (unavailable)")
def test_nothing_to_compare_yet_is_a_conflict_with_a_reason(client: TestClient, service: MagicMock) -> None:
    service.next_trial.side_effect = CompareUnavailableError("Build the section index first")
    response = client.get("/api/web/research/compare/trial")
    assert response.status_code == 409 and "section index" in response.json()["detail"]
