"""Web UI mood mix API: session auth, mood validation and the refusals the panel shows.

Proves that the /api/web/mood-mix routes need a session, take a song locator (``file_id``) and one of the six
moods, answer 503 while the index is unbuilt, 404 for a seed missing from it, and return ranked songs.

"""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.facades.mood_mix import MoodMixUnavailableError
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_library_service, get_mood_mix_service
from nomarr.interfaces.api.web.mood_mix_if import router

if TYPE_CHECKING:
    from collections.abc import Iterator

SONG = SongIdentity(
    library=LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c"), normalized_path="a.flac"
)
TOKEN = encode_song_locator(SONG)


@pytest.fixture
def service() -> MagicMock:
    return MagicMock()


def _app(service: MagicMock, *, authenticated: bool) -> FastAPI:
    app = FastAPI()
    app.include_router(router, prefix="/api/web")
    library = MagicMock()
    library.build_song_locator.return_value = SONG
    app.dependency_overrides[get_mood_mix_service] = lambda: service
    app.dependency_overrides[get_library_service] = lambda: library
    if authenticated:
        app.dependency_overrides[verify_session] = lambda: None
    return app


@pytest.fixture
def client(service: MagicMock) -> Iterator[TestClient]:
    with TestClient(_app(service, authenticated=True)) as c:
        yield c


@pytest.mark.unit
@pytest.mark.parametrize(("method", "path"), [("GET", "/api/web/mood-mix/status"), ("POST", "/api/web/mood-mix")])
def test_routes_need_a_session(service: MagicMock, method: str, path: str) -> None:
    with TestClient(_app(service, authenticated=False)) as c:
        response = c.request(method, path, json={"file_id": TOKEN, "mood": "happy"} if method == "POST" else None)

    assert response.status_code in (401, 403)


@pytest.mark.unit
def test_status_lists_the_six_moods(client: TestClient, service: MagicMock) -> None:
    service.ready.return_value = True
    service.moods = ("happy", "sad", "aggressive", "relaxed", "party", "danceable")

    body = client.get("/api/web/mood-mix/status").json()

    assert body == {"ready": True, "moods": list(service.moods)}


@pytest.mark.unit
def test_a_mix_is_ranked_songs_for_the_seed_locator(client: TestClient, service: MagicMock) -> None:
    service.mix_for_locator.return_value = [
        {"title": "T", "artist": "A", "album": "L", "nomarr_file_key": "tok", "score": 0.9}
    ]

    response = client.post("/api/web/mood-mix", json={"file_id": TOKEN, "mood": "sad", "count": 5})

    assert response.status_code == 200
    assert response.json() == {"songs": [{"file_id": "tok", "title": "T", "artist": "A", "album": "L", "score": 0.9}]}
    assert service.mix_for_locator.call_args.args == (SONG, "sad", 5)


@pytest.mark.unit
def test_an_unknown_mood_is_rejected(client: TestClient) -> None:
    assert client.post("/api/web/mood-mix", json={"file_id": TOKEN, "mood": "gloomy"}).status_code == 422


@pytest.mark.unit
def test_an_unbuilt_index_is_503(client: TestClient, service: MagicMock) -> None:
    service.mix_for_locator.side_effect = MoodMixUnavailableError("The mood mix index is not built yet.")

    response = client.post("/api/web/mood-mix", json={"file_id": TOKEN, "mood": "happy"})

    assert response.status_code == 503
    assert "not built" in response.json()["detail"]


@pytest.mark.unit
def test_a_seed_missing_from_the_index_is_404(client: TestClient, service: MagicMock) -> None:
    service.mix_for_locator.side_effect = ValueError("The seed has no mood subspace entry yet.")

    assert client.post("/api/web/mood-mix", json={"file_id": TOKEN, "mood": "happy"}).status_code == 404
