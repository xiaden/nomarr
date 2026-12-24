"""Research -> Moods API: shapes the UI relies on, and clear refusals.

A duel carries its kind, its mood, the seed only when seeded, and playable songs; a vote is one
answer or a skip; building the mood index leaves the section indexes alone.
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
from nomarr.interfaces.api.web.dependencies import get_mood_duel_service
from nomarr.interfaces.api.web.research_moods_if import router

if TYPE_CHECKING:
    from collections.abc import Iterator

SONG = SongIdentity(
    library=LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c"), normalized_path="a.flac"
)
BUILD = {"running": False, "backbone": None, "done": 0, "total": 0, "error": None}
STATE = {
    "experiment": {
        "id": "e1", "target_votes": 75, "started_at_ms": 1,
        "revealed": False, "votes": 2, "skipped": 0, "finished": False,
    },
    "open_duel_id": "d1",
    "result": None,
    "history": [],
}  # fmt: skip


@pytest.fixture
def service() -> MagicMock:
    s = MagicMock()
    s.state.return_value = STATE
    s.index_status.return_value = {"ready": True, "threshold": 0.55, "songs": 10, "built_at_ms": 1, "build": BUILD}
    return s


@pytest.fixture
def client(service: MagicMock) -> Iterator[TestClient]:
    app = FastAPI()
    app.include_router(router, prefix="/api/web")

    async def allow() -> None:
        return None

    app.dependency_overrides[verify_session] = allow
    app.dependency_overrides[get_mood_duel_service] = lambda: service
    yield TestClient(app)


@pytest.mark.spec("20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached")
@pytest.mark.unit
@pytest.mark.proves(
    "Neither the method behind a choice nor any tally is shown before the target number of counted votes"
)
def test_state_carries_the_mood_index_and_hides_the_result(client: TestClient) -> None:
    body = client.get("/api/web/research/moods").json()
    assert body["index"]["ready"] is True and body["result"] is None


@pytest.mark.spec("20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached")
@pytest.mark.unit
@pytest.mark.parametrize("seeded", [True, False])
@pytest.mark.proves(
    "Neither the method behind a choice nor any tally is shown before the target number of counted votes"
)
def test_a_duel_carries_kind_mood_and_the_seed_only_when_seeded(
    client: TestClient, service: MagicMock, seeded: bool
) -> None:
    card = {"song": SONG, "title": "T", "artist": "A", "album": "L"}
    service.next_duel.return_value = {
        "id": "d1", "kind": "seeded" if seeded else "unseeded", "mood": "happy",
        "seed": card if seeded else None, "a": card, "b": card,
    }  # fmt: skip
    body = client.get("/api/web/research/moods/duel").json()
    assert body["mood"] == "happy" and body["a"]["file_id"] == encode_song_locator(SONG)
    assert (body["seed"] is None) is not seeded


@pytest.mark.spec("20261221-073411-each-duel-question-is-answered-a-b-both-or-neither-tallied-by-method-and")
@pytest.mark.unit
@pytest.mark.proves("a, b, both fit or neither fits")
def test_votes_index_builds_and_refusals(client: TestClient, service: MagicMock) -> None:
    assert client.post("/api/web/research/moods/duel/d1/vote", json={"answer": "both"}).status_code == 200
    service.vote.assert_called_with("d1", "both", skip=False)
    assert client.post("/api/web/research/moods/duel/d1/vote", json={"answer": "same"}).status_code == 422
    service.start_index_build.return_value = True
    assert client.post("/api/web/research/moods/index").json() == {"started": True}
    service.next_duel.side_effect = ResearchUnavailableError("no index")
    assert client.get("/api/web/research/moods/duel").status_code == 409
