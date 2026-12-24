"""Tests for the vector search interface endpoints.

Covers the opaque ``nom1`` SongLocator wire contract:
- ``MissingSeedVectorError`` maps to 404 with guidance (track not processed).
- ``VectorIndexUnavailableError`` maps to 503.
- Successful searches echo opaque locator tokens, never generated ids.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.facades.vector_search import (
    MissingSeedVectorError,
    VectorIndexUnavailableError,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import VectorMatch
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_library_service, get_vector_search_service
from nomarr.interfaces.api.web.vectors_if import router as vectors_router

if TYPE_CHECKING:
    from collections.abc import Iterator

_LIBRARY = LibraryIdentity(
    library_uuid="6313b0d3-d270-47a8-9e0d-21e8255107e3",
    name="Music",
    root_path="/music",
)
_SEED = SongIdentity(library=_LIBRARY, normalized_path="songs/seed.mp3")
_SEED_TOKEN = encode_song_locator(_SEED)
_TARGET = SongIdentity(library=_LIBRARY, normalized_path="songs/target.mp3")
_TARGET_TOKEN = encode_song_locator(_TARGET)


@pytest.fixture
def mock_vector_search_service() -> MagicMock:
    """Provide a mocked vector search service dependency."""
    return MagicMock()


@pytest.fixture
def mock_library_service() -> MagicMock:
    """Provide a mocked library service that resolves tokens to the seed locator."""
    service = MagicMock()
    service.build_song_locator.return_value = _SEED
    return service


@pytest.fixture
def app(
    mock_vector_search_service: MagicMock,
    mock_library_service: MagicMock,
) -> Iterator[FastAPI]:
    """Build a minimal FastAPI app for the vector endpoints."""
    test_app = FastAPI()
    test_app.include_router(vectors_router)

    async def allow_session() -> None:
        return None

    test_app.dependency_overrides[verify_session] = allow_session
    test_app.dependency_overrides[get_vector_search_service] = lambda: mock_vector_search_service
    test_app.dependency_overrides[get_library_service] = lambda: mock_library_service

    yield test_app

    test_app.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    """Create a TestClient for the minimal app."""
    return TestClient(app)


_SEARCH_BODY = {
    "file_id": _SEED_TOKEN,
    "backbone_id": "effnet",
    "limit": 10,
    "min_score": 0.0,
}


@pytest.mark.unit
@pytest.mark.mocked
class TestVectorSearchContract:
    """Tests for the vector search error-to-HTTP mapping and opaque wire echo."""

    @pytest.mark.spec("20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is")
    @pytest.mark.proves("the answer is an explicit unavailable or misconfigured error carrying a reason")
    def test_missing_seed_vector_maps_to_404_with_guidance(
        self,
        client: TestClient,
        mock_vector_search_service: MagicMock,
    ) -> None:
        """A missing seed vector should map to 404 with process-guidance detail."""
        mock_vector_search_service.search_similar_tracks.side_effect = MissingSeedVectorError(
            "No vector found for backbone 'effnet'. Track may not have been processed yet."
        )

        response = client.post("/vector/search", json=_SEARCH_BODY)

        assert response.status_code == 404
        assert "No vector found for backbone 'effnet'" in response.json()["detail"]
        assert "not have been processed yet" in response.json()["detail"]

    @pytest.mark.spec("20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is")
    @pytest.mark.proves("the answer is an explicit unavailable or misconfigured error carrying a reason")
    def test_index_unavailable_maps_to_503(
        self,
        client: TestClient,
        mock_vector_search_service: MagicMock,
    ) -> None:
        """An unavailable vector index should map to 503."""
        mock_vector_search_service.search_similar_tracks.side_effect = VectorIndexUnavailableError(
            "No vector index available for backbone 'effnet'."
        )

        response = client.post("/vector/search", json=_SEARCH_BODY)

        assert response.status_code == 503
        assert "No vector index available" in response.json()["detail"]

    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.proves("Outside persistence a song is addressed only by an opaque token")
    def test_success_maps_results_to_opaque_locators(
        self,
        client: TestClient,
        mock_vector_search_service: MagicMock,
    ) -> None:
        """A successful search should echo opaque locator tokens, not integer ids."""
        mock_vector_search_service.search_similar_tracks.return_value = [
            VectorMatch(song=_TARGET, backbone="effnet", score=0.9, vector=(0.9, 0.1)),
        ]

        response = client.post("/vector/search", json=_SEARCH_BODY)

        assert response.status_code == 200
        assert response.json() == {
            "results": [
                {"file_id": _TARGET_TOKEN, "score": 0.9, "vector": [0.9, 0.1]},
            ]
        }
