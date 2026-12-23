"""API-level regression tests for natural metadata entity identities."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock, call

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_metadata_service
from nomarr.interfaces.api.web.metadata_if import router

if TYPE_CHECKING:
    from collections.abc import Iterator

_ENTITY_SONG_TOKEN = encode_song_locator(
    SongIdentity(
        library=LibraryIdentity(library_uuid="6313b0d3-d270-47a8-9e0d-21e8255107e3"),
        normalized_path="songs/track.flac",
    )
)


@pytest.fixture
def metadata_service() -> MagicMock:
    """Provide a metadata service double for endpoint tests."""
    return MagicMock()


@pytest.fixture
def client(metadata_service: MagicMock) -> Iterator[TestClient]:
    """Build a client with authentication and metadata dependencies overridden."""
    app = FastAPI()
    app.include_router(router, prefix="/api/web")

    async def allow_session() -> None:
        return None

    app.dependency_overrides[verify_session] = allow_session
    app.dependency_overrides[get_metadata_service] = lambda: metadata_service
    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.spec("20261221-061056-metadata-browsing-exposes-bounded-read-only-entity-and-relationship-navi")
@pytest.mark.unit
@pytest.mark.mocked
def test_artist_to_albums_to_tracks_round_trips_natural_ids(
    client: TestClient,
    metadata_service: MagicMock,
) -> None:
    """Non-numeric artist and album values must survive the complete browse journey."""
    metadata_service.get_entity.side_effect = lambda _collection, entity_id: {
        "id": entity_id,
        "display_name": entity_id,
        "song_count": 1,
    }
    metadata_service.list_albums_for_artist.return_value = [
        {"id": "Master of Puppets", "display_name": "Master of Puppets", "song_count": 1}
    ]
    metadata_service.list_songs_for_entity.return_value = {
        "song_ids": [_ENTITY_SONG_TOKEN],
        "total": 1,
        "limit": 100,
        "offset": 0,
    }

    entity_response = client.get("/api/web/metadata/artist/Metallica")
    numeric_entity_response = client.get("/api/web/metadata/artist/1999")
    albums_response = client.get("/api/web/metadata/artist/Metallica/album")
    tracks_response = client.get("/api/web/metadata/album/Master%20of%20Puppets/song")

    assert entity_response.status_code == 200
    assert entity_response.json()["entity_id"] == "Metallica"
    assert numeric_entity_response.status_code == 200
    assert numeric_entity_response.json()["entity_id"] == "1999"
    assert albums_response.status_code == 200
    assert albums_response.json()[0]["entity_id"] == "Master of Puppets"
    assert tracks_response.status_code == 200
    assert tracks_response.json()["song_ids"] == [_ENTITY_SONG_TOKEN]
    metadata_service.list_albums_for_artist.assert_called_once_with("Metallica", limit=100)
    metadata_service.list_artists_for_album.assert_not_called()
    metadata_service.list_songs_for_entity.assert_called_once_with("album", "Master of Puppets", limit=100, offset=0)
    assert metadata_service.get_entity.call_args_list == [
        call("artist", "Metallica"),
        call("artist", "1999"),
    ]


@pytest.mark.spec("20261221-061056-metadata-browsing-exposes-bounded-read-only-entity-and-relationship-navi")
@pytest.mark.unit
@pytest.mark.mocked
def test_ids_containing_a_slash_can_be_browsed(client: TestClient, metadata_service: MagicMock) -> None:
    """An artist such as AC/DC is a natural id too: lookup, songs and albums must all reach it."""
    metadata_service.get_entity.return_value = {"id": "AC/DC", "display_name": "AC/DC", "song_count": 1}
    metadata_service.list_songs_for_entity.return_value = {"song_ids": [], "total": 0, "limit": 100, "offset": 0}
    metadata_service.list_albums_for_artist.return_value = []
    metadata_service.list_artists_for_album.return_value = []

    assert client.get("/api/web/metadata/artist/AC%2FDC").json()["entity_id"] == "AC/DC"
    assert client.get("/api/web/metadata/artist/AC%2FDC/song").status_code == 200
    assert client.get("/api/web/metadata/artist/AC%2FDC/album").status_code == 200
    assert client.get("/api/web/metadata/album/Live%2FStudio/artist").status_code == 200

    metadata_service.get_entity.assert_called_once_with("artist", "AC/DC")
    metadata_service.list_songs_for_entity.assert_called_once_with("artist", "AC/DC", limit=100, offset=0)
    metadata_service.list_albums_for_artist.assert_called_once_with("AC/DC", limit=100)
    metadata_service.list_artists_for_album.assert_called_once_with("Live/Studio", limit=100)
