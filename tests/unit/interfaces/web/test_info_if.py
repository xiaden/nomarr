"""Tests for the info/health web interface (``nomarr.interfaces.api.web.info_if``).

Focus: the clean-break wire contract for ``/api/web/info``, ``/health``, and
``/health/gpu`` — the exact response field sets, the GPU degraded/available
fallback, and session-auth enforcement.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_info_service
from nomarr.interfaces.api.web.info_if import router as info_router

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture
def mock_info_service() -> MagicMock:
    """Provide a mocked info service dependency."""
    return MagicMock()


@pytest.fixture
def app(mock_info_service: MagicMock) -> Iterator[FastAPI]:
    """Build a minimal FastAPI app for info/health endpoints."""
    test_app = FastAPI()
    test_app.include_router(info_router, prefix="/api/web")

    async def allow_session() -> None:
        return None

    test_app.dependency_overrides[verify_session] = allow_session
    test_app.dependency_overrides[get_info_service] = lambda: mock_info_service

    yield test_app

    test_app.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """Create a TestClient for the minimal app."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.unit
@pytest.mark.mocked
class TestInfoRoutes:
    """Tests for the system-info routes."""

    @pytest.mark.spec("20261221-061056-gpu-health-probing-is-isolated-from-the-application-and-becomes-unknown-")
    def test_get_gpu_health_returns_degraded_when_monitor_unavailable(
        self,
        client: TestClient,
        mock_info_service: MagicMock,
    ) -> None:
        """A RuntimeError from the GPU monitor should project a degraded-but-200 response."""
        mock_info_service.get_gpu_health.side_effect = RuntimeError("monitor down")

        response = client.get("/api/web/health/gpu")

        assert response.status_code == 200
        assert response.json() == {
            "available": False,
            "error_summary": "GPU monitoring not available",
            "monitor_healthy": False,
        }

    @pytest.mark.spec("20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401")
    def test_requires_session_auth_without_override(self) -> None:
        """The info routes must reject an unauthenticated request with 401."""
        test_app = FastAPI()
        test_app.include_router(info_router, prefix="/api/web")

        with TestClient(test_app) as test_client:
            response = test_client.get("/api/web/info")

        assert response.status_code == 401
        assert response.json() == {"detail": "Missing Authorization header"}
