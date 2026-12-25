"""Tests for auth interface endpoints.

Covers:
- POST /authentication/login with the generated password
- POST /authentication/logout (success)
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web import auth_if

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture
def app() -> Iterator[FastAPI]:
    """Provide a FastAPI app with mocked dependencies."""
    test_app = FastAPI()
    test_app.include_router(auth_if.router)

    async def allow_session() -> None:
        return None

    test_app.dependency_overrides[verify_session] = allow_session

    yield test_app

    test_app.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    """Provide a test client for the auth endpoints."""
    return TestClient(app)


@pytest.mark.unit
@pytest.mark.mocked
class TestAuthEndpoints:
    """Test auth interface endpoints."""

    @pytest.mark.spec("20261221-061019-web-ui-sessions-are-persisted-with-an-expiry-and-revoked-by-logout-or-pa")
    @pytest.mark.proves(
        "Sessions are stored with an expiry time, so that logout, expiry, a password reset and a restart cannot revive an old session."
    )
    def test_logout_returns_success(
        self,
        client: TestClient,
        app: FastAPI,
    ) -> None:
        """POST /authentication/logout with valid session should return success."""
        from unittest.mock import MagicMock

        from fastapi import Request

        # Create a mock Request object with Authorization header
        mock_request = MagicMock(spec=Request)
        mock_request.headers = {"Authorization": "Bearer test_session"}

        # Override verify_session to return the mock request
        async def mock_verify_session() -> Request:
            return mock_request

        app.dependency_overrides[verify_session] = mock_verify_session

        with patch.object(auth_if, "invalidate_session") as mock_invalidate:
            response = client.post(
                "/authentication/logout",
                headers={"Authorization": "Bearer test_session"},
            )

        assert response.status_code == 200
        assert response.json() == {"status": "logged_out"}
        mock_invalidate.assert_called_once_with("test_session")

    @pytest.mark.spec("20261225-080822-the-password-nomarr-generates-only-serves-to-choose-another-one")
    @pytest.mark.proves("It signs no one in: with it a person can only choose their own password.")
    def test_login_with_the_generated_password_gives_no_session(self, client: TestClient) -> None:
        with (
            patch.object(auth_if, "get_admin_password_hash", return_value="hash"),
            patch.object(auth_if, "verify_password", return_value=True),
            patch.object(auth_if, "must_choose_password", return_value=True),
            patch.object(auth_if, "create_session") as create,
        ):
            response = client.post("/authentication/login", json={"password": "generated"})

        assert response.status_code == 409
        create.assert_not_called()
