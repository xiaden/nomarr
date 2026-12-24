from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.facades.navidrome import DescriptorResolution
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_navidrome_service
from nomarr.interfaces.api.web.navidrome_if import router as navidrome_router

if TYPE_CHECKING:
    from collections.abc import Iterator

_LIB = LibraryIdentity(library_uuid="123e4567-e89b-42d3-a456-426614174000")
_TOKEN_A = encode_song_locator(SongIdentity(library=_LIB, normalized_path="track-a.flac"))
_TOKEN_B = encode_song_locator(SongIdentity(library=_LIB, normalized_path="track-b.flac"))


@pytest.mark.unit
@pytest.mark.mocked
class TestNavidromePushPlaylistEndpoint:
    """playlist/push endpoint resolves file IDs to track descriptors."""

    @pytest.mark.spec("20261221-061057-nomarr-s-navidrome-api-exchanges-portable-track-descriptors-never-databa")
    @pytest.mark.proves("Nomarr's Navidrome-facing API identifies tracks by portable descriptors")
    def test_push_playlist_returns_descriptors(self, client: TestClient, mock_navidrome_service: MagicMock) -> None:
        mock_navidrome_service.resolve_files_to_descriptors.return_value = DescriptorResolution(
            missing_songs=0,
            refused_songs=0,
            descriptors={
                _TOKEN_A: {
                    "title": "Song A",
                    "artist": "Artist A",
                    "album": "Album A",
                    "album_artist": "Artist A",
                    "duration_ms": 200000,
                    "track_number": 1,
                    "disc_number": 1,
                    "year": 2020,
                    "nomarr_file_key": "f1",
                },
                _TOKEN_B: {
                    "title": "Song B",
                    "artist": "Artist B",
                    "album": "Album B",
                    "album_artist": "Artist B",
                    "duration_ms": None,
                    "track_number": None,
                    "disc_number": None,
                    "year": None,
                    "nomarr_file_key": "f2",
                },
            },
        )

        response = client.post(
            "/api/web/navidrome/playlist/push",
            json={
                "file_ids": [_TOKEN_A, _TOKEN_B],
                "playlist_name": "Test Playlist",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["playlist_name"] == "Test Playlist"
        assert data["track_count"] == 2
        assert len(data["songs"]) == 2
        assert data["songs"][0]["title"] == "Song A"
        assert data["songs"][0]["artist"] == "Artist A"

    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.proves("A malformed token is the caller's error (400) and changes nothing")
    def test_push_playlist_rejects_invalid_locator_token(
        self, client: TestClient, mock_navidrome_service: MagicMock
    ) -> None:
        """A non-``nom1`` token is rejected with 400 before service dispatch."""
        response = client.post(
            "/api/web/navidrome/playlist/push",
            json={"file_ids": ["1"], "playlist_name": "Test"},
        )

        assert response.status_code == 400
        mock_navidrome_service.resolve_files_to_descriptors.assert_not_called()


@pytest.fixture
def mock_navidrome_service() -> MagicMock:
    """Provide a mocked NavidromeFacade dependency."""
    return MagicMock()


@pytest.fixture
def app(mock_navidrome_service: MagicMock) -> Iterator[FastAPI]:
    """Build a minimal FastAPI app for Navidrome web endpoints."""
    test_app = FastAPI()
    test_app.include_router(navidrome_router, prefix="/api/web")

    async def allow_session() -> None:
        return None

    test_app.dependency_overrides[verify_session] = allow_session
    test_app.dependency_overrides[get_navidrome_service] = lambda: mock_navidrome_service

    yield test_app

    test_app.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """Create a TestClient for the minimal app."""
    with TestClient(app) as test_client:
        yield test_client
