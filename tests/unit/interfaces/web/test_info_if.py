"""Tests for the info/health web interface (``nomarr.interfaces.api.web.info_if``).

Focus: the clean-break wire contract for ``/api/web/info``, ``/health``, and
``/health/gpu`` — the exact response field sets, the GPU degraded/available
fallback, and session-auth enforcement.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.interfaces.api.web.info_if import router as info_router


@pytest.mark.unit
@pytest.mark.mocked
class TestInfoRoutes:
    """Tests for the system-info routes."""

    @pytest.mark.spec("20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401")
    @pytest.mark.proves("answer 401 when no valid session credential is sent")
    def test_requires_session_auth_without_override(self) -> None:
        """The info routes must reject an unauthenticated request with 401."""
        test_app = FastAPI()
        test_app.include_router(info_router, prefix="/api/web")

        with TestClient(test_app) as test_client:
            response = test_client.get("/api/web/info")

        assert response.status_code == 401
        assert response.json() == {"detail": "Missing Authorization header"}
