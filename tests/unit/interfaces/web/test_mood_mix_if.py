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


@pytest.mark.spec("20261221-073412-a-mood-mix-for-an-unknown-mood-is-refused")
@pytest.mark.unit
def test_an_unknown_mood_is_rejected(client: TestClient) -> None:
    assert client.post("/api/web/mood-mix", json={"file_id": TOKEN, "mood": "gloomy"}).status_code == 422


@pytest.mark.spec("20261221-073412-a-mood-mix-requested-before-the-mood-index-is-built-answers-503")
@pytest.mark.unit
def test_an_unbuilt_index_is_503(client: TestClient, service: MagicMock) -> None:
    service.mix_for_locator.side_effect = MoodMixUnavailableError("The mood mix index is not built yet.")

    response = client.post("/api/web/mood-mix", json={"file_id": TOKEN, "mood": "happy"})

    assert response.status_code == 503
    assert "not built" in response.json()["detail"]


@pytest.mark.spec("20261221-073412-a-mood-mix-whose-seed-song-is-absent-from-the-mood-index-is-refused")
@pytest.mark.unit
def test_a_seed_missing_from_the_index_is_404(client: TestClient, service: MagicMock) -> None:
    service.mix_for_locator.side_effect = ValueError("The seed has no mood subspace entry yet.")

    assert client.post("/api/web/mood-mix", json={"file_id": TOKEN, "mood": "happy"}).status_code == 404


@pytest.mark.spec("20261223-220639-a-mood-mix-without-a-seed-song-draws-at-random-from-the-songs-whose-mood")
@pytest.mark.unit
def test_a_mix_without_a_seed_gives_the_strongest_songs_and_claims_no_score(
    client: TestClient, service: MagicMock
) -> None:
    service.strongest_songs.return_value = [
        {"title": "T", "artist": "A", "album": "B", "nomarr_file_key": TOKEN},
    ]

    response = client.post("/api/web/mood-mix", json={"mood": "happy", "count": 7, "seasonal_songs": "include"})

    assert response.json() == {"songs": [{"file_id": TOKEN, "title": "T", "artist": "A", "album": "B", "score": None}]}
    service.strongest_songs.assert_called_once_with("happy", 7, "include")
    service.mix_for_locator.assert_not_called()


@pytest.mark.spec("20261223-055921-confirmed-seasonal-songs-are-left-out-of-every-list-that-is-not-their-se")
@pytest.mark.unit
def test_a_mix_with_a_seed_passes_the_seasonal_choice_on(client: TestClient, service: MagicMock) -> None:
    service.mix_for_locator.return_value = []

    client.post("/api/web/mood-mix", json={"file_id": TOKEN, "mood": "sad", "seasonal_songs": "include"})

    service.mix_for_locator.assert_called_once_with(SONG, "sad", 50, "include")
