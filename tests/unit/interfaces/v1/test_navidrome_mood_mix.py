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

from nomarr.facades.mood_mix import MoodMixUnavailableError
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


@pytest.mark.unit
def test_the_endpoint_is_guarded_by_navidrome_access() -> None:
    app = FastAPI()
    app.include_router(navidrome_router, prefix="/api")
    app.dependency_overrides[get_mood_mix_service] = lambda: MagicMock()

    with TestClient(app) as unauthenticated:
        response = unauthenticated.post(URL, json=BODY)

    assert response.status_code in (401, 403)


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
    assert args[1:] == ("happy", 7)


@pytest.mark.unit
@pytest.mark.parametrize("mood", ["gloomy", "", "Happy", "vocals"])
def test_an_unknown_mood_is_rejected(client: TestClient, service: MagicMock, mood: str) -> None:
    response = client.post(URL, json={**BODY, "mood": mood})

    assert response.status_code == 422
    service.mix_for_descriptor.assert_not_called()


@pytest.mark.unit
@pytest.mark.parametrize("count", [0, 101])
def test_count_is_one_to_one_hundred(client: TestClient, count: int) -> None:
    assert client.post(URL, json={**BODY, "count": count}).status_code == 422


@pytest.mark.unit
def test_an_unresolvable_seed_is_404(client: TestClient, service: MagicMock) -> None:
    service.mix_for_descriptor.side_effect = ValueError(
        "Seed descriptor could not be resolved to an analyzed Nomarr track."
    )

    response = client.post(URL, json=BODY)

    assert response.status_code == 404
    assert "could not be resolved" in response.json()["detail"]


@pytest.mark.unit
def test_an_unbuilt_index_is_503_with_a_clear_detail(client: TestClient, service: MagicMock) -> None:
    service.mix_for_descriptor.side_effect = MoodMixUnavailableError("The mood mix index is not built yet.")

    response = client.post(URL, json=BODY)

    assert response.status_code == 503
    assert "not built" in response.json()["detail"]


HISTORY_BODY = {
    "mood": "party",
    "count": 5,
    "now": 1_700_000_000,
    "history": [{"track": {"title": "Seed", "artist": "Artist"}, "play_times": [1_699_990_000], "playcount": 4}],
}


@pytest.mark.unit
def test_history_body_returns_the_mix_with_its_seed_and_window(client: TestClient, service: MagicMock) -> None:
    """Requirement: a history-seeded mix answers with the chosen seed and window (plugin logs why a mix looks so).

    """
    song = {
        "title": "Song A", "artist": "Artist A", "album": "", "album_artist": "", "duration_ms": None,
        "track_number": None, "disc_number": None, "year": None, "nomarr_file_key": "abc",
    }  # fmt: skip
    service.mix_for_history.return_value = {"songs": [{**song, "score": 0.9}], "seed": song, "window_days": 14}

    response = client.post(URL, json=HISTORY_BODY)

    assert response.status_code == 200
    assert response.json()["seed"]["title"] == "Song A"
    assert response.json()["window_days"] == 14
    history, mood, count, now = service.mix_for_history.call_args.args
    assert (mood, count, now) == ("party", 5, 1_700_000_000)
    assert history == [
        {
            "track": {**{k: v for k, v in song.items() if k != "nomarr_file_key"}, "title": "Seed", "artist": "Artist",
                      "album": "", "nomarr_file_key": None},
            "play_times": [1_699_990_000],
            "playcount": 4,
        }
    ]  # fmt: skip


@pytest.mark.unit
def test_history_with_no_seed_answers_404(client: TestClient, service: MagicMock) -> None:
    service.mix_for_history.side_effect = ValueError("No song carrying party was played in the last year.")

    assert client.post(URL, json=HISTORY_BODY).status_code == 404


@pytest.mark.unit
@pytest.mark.parametrize("body", [{"mood": "happy"}, {**HISTORY_BODY, **BODY}])
def test_exactly_one_of_seed_or_history_is_required(client: TestClient, body: dict[str, object]) -> None:
    assert client.post(URL, json=body).status_code == 422
