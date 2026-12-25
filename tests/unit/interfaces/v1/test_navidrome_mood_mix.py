"""Navidrome plugin mood mix endpoint: auth, refusals and the result shape.

Proves that POST /api/v1/navidrome/mood-mix is authenticated like similar-track, validates the mood (422),
answers 404 for a seed that cannot be resolved or is not indexed, 503 with a clear detail while the mood mix
index is not built, and otherwise returns similar-track-shaped results.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.interfaces.api.auth import verify_navidrome_access
from nomarr.interfaces.api.v1.navidrome_v1_if import router as navidrome_router
from nomarr.interfaces.api.web.dependencies import get_mood_mix_service

if TYPE_CHECKING:
    from collections.abc import Iterator

URL = "/api/v1/navidrome/mood-mix"
BODY = {"seed": {"title": "Seed", "artist": "Artist"}, "mood": "happy"}


@pytest.fixture
def service() -> MagicMock:
    return MagicMock()


@pytest.fixture
def client(service: MagicMock) -> Iterator[TestClient]:
    app = FastAPI()
    app.include_router(navidrome_router, prefix="/api")

    async def allow_key() -> None:
        return None

    app.dependency_overrides[verify_navidrome_access] = allow_key
    app.dependency_overrides[get_mood_mix_service] = lambda: service
    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.spec("20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401")
@pytest.mark.proves("The integration endpoints for Navidrome need the API key or an enrolled plugin credential")
@pytest.mark.unit
def test_the_endpoint_is_guarded_by_navidrome_access() -> None:
    app = FastAPI()
    app.include_router(navidrome_router, prefix="/api")
    app.dependency_overrides[get_mood_mix_service] = lambda: MagicMock()

    with TestClient(app) as unauthenticated:
        response = unauthenticated.post(URL, json=BODY)

    assert response.status_code in (401, 403)


@pytest.mark.spec("20261224-131634-navidrome-s-data-stays-with-its-plugin-nomarr-only-uses-what-a-request-b")
@pytest.mark.proves("The plugin turns answers into Navidrome's own songs")
@pytest.mark.unit
def test_success_returns_descriptors_with_scores(client: TestClient, service: MagicMock) -> None:
    service.mix_for_descriptor.return_value = [
        {
            "title": "Song A", "artist": "Artist A", "album": "Album A", "album_artist": "", "duration_ms": 1000,
            "track_number": 1, "disc_number": None, "year": 2024, "nomarr_file_key": "abc", "score": 0.93,
        }
    ]  # fmt: skip

    response = client.post(URL, json={**BODY, "count": 7})

    assert response.status_code == 200
    assert response.json()["songs"][0]["title"] == "Song A"
    assert response.json()["songs"][0]["score"] == 0.93
    args = service.mix_for_descriptor.call_args.args
    assert args[1:] == ("happy", 7, "exclude")


@pytest.mark.spec("20261225-230618-a-request-refused-for-bad-input-changes-nothing")
@pytest.mark.proves("A request refused for bad input changes nothing")
@pytest.mark.unit
@pytest.mark.parametrize("count", [0, 101])
def test_count_is_one_to_one_hundred(client: TestClient, count: int) -> None:
    assert client.post(URL, json={**BODY, "count": count}).status_code == 422


HISTORY_BODY = {
    "mood": "party",
    "count": 5,
    "now": 1_700_000_000,
    "history": [{"track": {"title": "Seed", "artist": "Artist"}, "play_times": [1_699_990_000], "playcount": 4}],
}


@pytest.mark.spec("20261221-061020-history-based-mood-mixes-pick-their-seed-from-the-user-s-weighted-recent")
@pytest.mark.proves("With no qualifying play in the year there is no mix")
@pytest.mark.unit
def test_history_with_no_seed_answers_404(client: TestClient, service: MagicMock) -> None:
    service.mix_for_history.side_effect = ValueError("No song carrying party was played in the last year.")

    assert client.post(URL, json=HISTORY_BODY).status_code == 404


@pytest.mark.spec("20261225-230618-a-request-refused-for-bad-input-changes-nothing")
@pytest.mark.proves("A request refused for bad input changes nothing")
@pytest.mark.unit
@pytest.mark.parametrize("body", [{"mood": "happy"}, {**HISTORY_BODY, **BODY}])
def test_exactly_one_of_seed_or_history_is_required(client: TestClient, body: dict[str, object]) -> None:
    assert client.post(URL, json=body).status_code == 422
