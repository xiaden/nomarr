"""Tests for tags interface endpoints.

Covers:
- GET /tag/show (success, invalid path, unexpected error)
- DELETE /tag/remove (success, invalid path, unexpected error)
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.helpers.dto.tagging_dto import FileTagsRemovalResult
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web import tags_if
from nomarr.interfaces.api.web.dependencies import get_tagging_service

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture
def mock_tagging_service() -> MagicMock:
    """Provide a mocked tagging service dependency."""
    return MagicMock()


@pytest.fixture
def app(mock_tagging_service: MagicMock) -> Iterator[FastAPI]:
    """Provide a FastAPI app with mocked dependencies."""
    test_app = FastAPI()
    test_app.include_router(tags_if.router)

    async def allow_session() -> None:
        return None

    test_app.dependency_overrides[verify_session] = allow_session
    test_app.dependency_overrides[get_tagging_service] = lambda: mock_tagging_service

    yield test_app

    test_app.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    """Provide a test client for the tags endpoints."""
    return TestClient(app)


@pytest.mark.unit
@pytest.mark.mocked
class TestTagsEndpoints:
    """Test tags interface endpoints."""

    @pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
    def test_show_tags_returns_400_for_invalid_path(
        self,
        client: TestClient,
        mock_tagging_service: MagicMock,
    ) -> None:
        """GET /tag/show should return 400 for invalid file path."""
        mock_tagging_service.namespace = "nomarr"
        mock_tagging_service.read_file_tags.side_effect = ValueError("invalid path")

        response = client.get("/tag/show", params={"path": "/invalid/path"})

        assert response.status_code == 400
        assert response.json() == {"detail": "Invalid file path"}

    @pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
    @pytest.mark.parametrize("removed", [3, 0])
    def test_remove_tags_reports_the_tags_removed(
        self,
        client: TestClient,
        mock_tagging_service: MagicMock,
        removed: int,
    ) -> None:
        """DELETE /tag/remove reports how many tags it took off the file, zero included."""
        mock_tagging_service.namespace = "nomarr"
        mock_tagging_service.remove_file_tags.return_value = FileTagsRemovalResult(removed_tags=removed)

        response = client.delete("/tag/remove", params={"path": "/music/a.flac"})

        assert response.status_code == 200
        assert response.json() == {"path": "/music/a.flac", "namespace": "nomarr", "removed_tags": removed}

    @pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
    def test_remove_tags_returns_400_for_invalid_path(
        self,
        client: TestClient,
        mock_tagging_service: MagicMock,
    ) -> None:
        """DELETE /tag/remove should return 400 for invalid file path."""
        mock_tagging_service.namespace = "nomarr"
        mock_tagging_service.remove_file_tags.side_effect = ValueError("invalid path")

        response = client.delete("/tag/remove", params={"path": "/invalid/path"})

        assert response.status_code == 400
        assert response.json() == {"detail": "Invalid file path"}
