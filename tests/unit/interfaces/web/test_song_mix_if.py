"""Web song path and song alchemy routes: session, tokens, bounds and the refusals the panel shows."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.facades.song_mix import SearchableBackbone, SongMixSeedError, SongMixUnavailableError
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_library_service, get_song_mix_service
from nomarr.interfaces.api.web.song_mix_if import router

if TYPE_CHECKING:
    from collections.abc import Iterator

SONG = SongIdentity(
    library=LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c"), normalized_path="a.flac"
)
TOKEN = encode_song_locator(SONG)
RESULT = {
    "title": "T",
    "artist": "A",
    "album": "Al",
    "album_artist": "A",
    "duration_ms": 1,
    "track_number": None,
    "disc_number": None,
    "year": None,
    "nomarr_file_key": TOKEN,
    "score": 0.5,
}


@pytest.fixture
def service() -> MagicMock:
    mock = MagicMock()
    mock.default_backbone.return_value = "effnet"
    return mock


def _app(service: MagicMock, *, authenticated: bool) -> FastAPI:
    app = FastAPI()
    app.include_router(router, prefix="/api/web")
    library = MagicMock()
    library.build_song_locator.return_value = SONG
    app.dependency_overrides[get_song_mix_service] = lambda: service
    app.dependency_overrides[get_library_service] = lambda: library
    if authenticated:
        app.dependency_overrides[verify_session] = lambda: None
    return app


@pytest.fixture
def client(service: MagicMock) -> Iterator[TestClient]:
    with TestClient(_app(service, authenticated=True)) as c:
        yield c


PATH = {"start_file_id": TOKEN, "end_file_id": TOKEN, "length": 10}
ALCHEMY = {"add": [{"file_id": TOKEN, "weight": 2}], "subtract": [{"file_id": TOKEN}], "count": 20}


@pytest.mark.spec("20261223-055551-the-song-path-and-song-alchemy-web-routes-take-song-locator-tokens-and-r")
@pytest.mark.unit
@pytest.mark.proves("POST /api/web/song-mix/path and POST /api/web/song-mix/alchemy require a session")
def test_every_route_needs_a_session(service: MagicMock) -> None:
    with TestClient(_app(service, authenticated=False)) as anonymous:
        assert anonymous.post("/api/web/song-mix/path", json=PATH).status_code in (401, 403)
        assert anonymous.post("/api/web/song-mix/alchemy", json=ALCHEMY).status_code in (401, 403)
        assert anonymous.get("/api/web/song-mix/backbones").status_code in (401, 403)


@pytest.mark.spec("20261223-055551-the-song-path-and-song-alchemy-web-routes-take-song-locator-tokens-and-r")
@pytest.mark.unit
@pytest.mark.proves("answer the ordered songs (locator token, title, artist, album, and a score")
def test_a_path_and_a_mix_answer_the_songs_in_order(client: TestClient, service: MagicMock) -> None:
    service.path.return_value = [RESULT, {**RESULT, "score": 0.9}]
    service.alchemy.return_value = [RESULT]
    path = client.post("/api/web/song-mix/path", json=PATH).json()
    mix = client.post("/api/web/song-mix/alchemy", json=ALCHEMY).json()
    assert [s["score"] for s in path["songs"]] == [0.5, 0.9]
    assert path["songs"][0]["file_id"] == TOKEN
    assert path["backbone_id"] == "effnet"
    assert len(mix["songs"]) == 1
    assert service.alchemy.call_args.args[0] == [(SONG, 2.0)]
    assert service.alchemy.call_args.args[1] == [(SONG, 1.0)]


@pytest.mark.spec("20261223-055551-the-song-path-and-song-alchemy-web-routes-take-song-locator-tokens-and-r")
@pytest.mark.unit
@pytest.mark.proves("GET /api/web/song-mix/backbones lists the backbones that have a searchable index and the default.")
def test_the_backbones_are_listed_with_the_default(client: TestClient, service: MagicMock) -> None:
    service.backbones.return_value = [SearchableBackbone(backbone_id="effnet", songs=46500)]
    body = client.get("/api/web/song-mix/backbones").json()
    assert body == {"backbones": [{"backbone_id": "effnet", "songs": 46500}], "default": "effnet"}


@pytest.mark.spec("20261223-055551-the-song-path-and-song-alchemy-web-routes-take-song-locator-tokens-and-r")
@pytest.mark.unit
@pytest.mark.proves("A refused request answers 400, an unknown song 404 and a missing vector index 503.")
def test_refusals_map_to_400_404_and_503(client: TestClient, service: MagicMock) -> None:
    service.path.side_effect = ValueError("same song")
    assert client.post("/api/web/song-mix/path", json=PATH).status_code == 400
    service.path.side_effect = SongMixSeedError("no vector")
    assert client.post("/api/web/song-mix/path", json=PATH).status_code == 404
    service.alchemy.side_effect = SongMixUnavailableError("no index")
    assert client.post("/api/web/song-mix/alchemy", json=ALCHEMY).status_code == 503


@pytest.mark.spec("20261223-055921-a-song-path-or-alchemy-mix-is-refused-when-its-songs-backbone-or-length-")
@pytest.mark.unit
@pytest.mark.proves("when a weight is outside its range")
def test_out_of_range_input_is_rejected_before_the_facade(client: TestClient, service: MagicMock) -> None:
    for length in (2, 201):
        assert client.post("/api/web/song-mix/path", json={**PATH, "length": length}).status_code == 422
    assert client.post("/api/web/song-mix/alchemy", json={**ALCHEMY, "add": []}).status_code == 422
    too_heavy = {**ALCHEMY, "add": [{"file_id": TOKEN, "weight": 11}]}
    assert client.post("/api/web/song-mix/alchemy", json=too_heavy).status_code == 422
    assert client.post("/api/web/song-mix/alchemy", json={**ALCHEMY, "count": 0}).status_code == 422
    assert client.post("/api/web/song-mix/path", json={**PATH, "start_file_id": "nonsense"}).status_code == 400
    service.path.assert_not_called()
