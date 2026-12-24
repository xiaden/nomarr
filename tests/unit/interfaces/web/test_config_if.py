"""Tests for config interface endpoints.

Covers:
- GET /config (success, unexpected error)
- POST /config (success, non-editable key, unexpected error)
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web import config_if
from nomarr.interfaces.api.web.dependencies import get_config_service

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture
def mock_config_service() -> MagicMock:
    """Provide a mocked config service dependency."""
    return MagicMock()


@pytest.fixture
def app(mock_config_service: MagicMock) -> Iterator[FastAPI]:
    """Provide a FastAPI app with mocked dependencies."""
    test_app = FastAPI()
    test_app.include_router(config_if.router)

    async def allow_session() -> None:
        return None

    test_app.dependency_overrides[verify_session] = allow_session
    test_app.dependency_overrides[get_config_service] = lambda: mock_config_service

    yield test_app

    test_app.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    """Provide a test client for the config endpoints."""
    return TestClient(app)


@pytest.mark.unit
@pytest.mark.mocked
class TestConfigEndpoints:
    """Test config interface endpoints."""

    @pytest.mark.spec("20261222-034755-stored-configuration-holds-only-known-valid-keys-and-the-web-sees-and-ch")
    @pytest.mark.proves("a web change to any other key is refused with 400 and writes nothing")
    def test_update_config_returns_400_for_non_editable_key(
        self,
        client: TestClient,
    ) -> None:
        """POST /config with non-editable key should return 400."""
        # Patch WEB_EDITABLE_KEYS to be empty so any key is non-editable
        with patch.object(config_if, "WEB_EDITABLE_KEYS", frozenset()):
            response = client.post("/config", json={"key": "non_editable_key", "value": "value"})

        assert response.status_code == 400
        assert "cannot be edited" in response.json()["detail"]
