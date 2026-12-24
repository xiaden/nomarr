"""Navidrome plugin song path and song alchemy endpoints: auth, descriptors and refusals."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.facades.song_mix import SongMixUnavailableError, SongNotFoundError
from nomarr.interfaces.api.auth import verify_navidrome_access
from nomarr.interfaces.api.v1.navidrome_v1_if import router as navidrome_router
from nomarr.interfaces.api.web.dependencies import get_song_mix_service

if TYPE_CHECKING:
    from collections.abc import Iterator

TRACK = {"title": "Seed", "artist": "Artist"}
PATH = {"start": TRACK, "end": {"title": "End", "artist": "Other"}, "length": 8}
ALCHEMY = {"add": [{"track": TRACK, "weight": 2}], "subtract": [{"track": {"title": "No", "artist": "Way"}}]}
RESULT = {
    "title": "T",
    "artist": "A",
    "album": "",
    "album_artist": "A",
    "duration_ms": None,
    "track_number": None,
    "disc_number": None,
    "year": None,
    "nomarr_file_key": "nom1xyz",
    "score": 0.7,
}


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
    app.dependency_overrides[get_song_mix_service] = lambda: service
    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.spec("20261223-055551-the-navidrome-plugin-routes-for-song-path-and-song-alchemy-exchange-port")
@pytest.mark.unit
@pytest.mark.proves("require the integration API key")
def test_both_endpoints_are_guarded_by_navidrome_access() -> None:
    app = FastAPI()
    app.include_router(navidrome_router, prefix="/api")
    app.dependency_overrides[get_song_mix_service] = lambda: MagicMock()
    with TestClient(app) as unauthenticated:
        assert unauthenticated.post("/api/v1/navidrome/song-path", json=PATH).status_code in (401, 403)
        assert unauthenticated.post("/api/v1/navidrome/song-alchemy", json=ALCHEMY).status_code in (401, 403)


@pytest.mark.spec("20261223-055551-the-navidrome-plugin-routes-for-song-path-and-song-alchemy-exchange-port")
@pytest.mark.unit
@pytest.mark.proves(
    "take portable track descriptors for their songs, and answer portable descriptors with an opaque song locator token"
)
def test_descriptors_go_in_and_descriptors_with_a_locator_token_come_out(
    client: TestClient, service: MagicMock
) -> None:
    service.path_for_descriptors.return_value = [RESULT]
    service.alchemy_for_descriptors.return_value = [RESULT, RESULT]
    path = client.post("/api/v1/navidrome/song-path", json=PATH).json()
    mix = client.post("/api/v1/navidrome/song-alchemy", json=ALCHEMY).json()
    assert path["songs"][0]["nomarr_file_key"] == "nom1xyz"
    assert len(mix["songs"]) == 2
    added, subtracted = service.alchemy_for_descriptors.call_args.args[:2]
    assert added[0][1] == 2.0
    assert added[0][0]["title"] == "Seed"
    assert subtracted[0][1] == 1.0


@pytest.mark.spec("20261223-055551-the-navidrome-plugin-routes-for-song-path-and-song-alchemy-exchange-port")
@pytest.mark.unit
@pytest.mark.proves("A descriptor that resolves to no analysed song answers 404.")
def test_an_unresolvable_descriptor_is_404_and_a_missing_index_503(client: TestClient, service: MagicMock) -> None:
    service.path_for_descriptors.side_effect = SongNotFoundError("not analysed")
    assert client.post("/api/v1/navidrome/song-path", json=PATH).status_code == 404
    service.alchemy_for_descriptors.side_effect = SongMixUnavailableError("no index")
    assert client.post("/api/v1/navidrome/song-alchemy", json=ALCHEMY).status_code == 503
    service.alchemy_for_descriptors.side_effect = ValueError("cancel")
    assert client.post("/api/v1/navidrome/song-alchemy", json=ALCHEMY).status_code == 400
    assert client.post("/api/v1/navidrome/song-alchemy", json={"add": []}).status_code == 422
