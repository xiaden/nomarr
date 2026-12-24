"""Tests for auth helper functions.

Covers:
- get_key_service (success, missing key service)
- verify_password (success, failure)
- get_admin_password_hash (success, missing password)
- create_session (success)
- invalidate_session (success)
- validate_session (success, failure)
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.interfaces.api import auth


@pytest.mark.unit
@pytest.mark.mocked
class TestVerifySession:
    """Spec: an expired or unknown web session answers 401, so the UI signs out and shows the login page.

    Regression: it answered 403, which the UI does not treat as signed out, so an expired
    session left every page retrying forever (2026-12-20).
    """

    @pytest.mark.spec("20261221-061019-web-ui-sessions-are-persisted-with-an-expiry-and-revoked-by-logout-or-pa")
    @pytest.mark.proves("An invalid session returns 401")
    def test_expired_session_is_401(self) -> None:
        # Spec: expired or unknown session -> 401 "Invalid or expired session".
        import asyncio

        from fastapi import HTTPException
        from fastapi.security import HTTPAuthorizationCredentials

        keys = MagicMock()
        keys.validate_session.return_value = False
        creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="expired-token")
        with patch.object(auth, "get_key_service", return_value=keys), pytest.raises(HTTPException) as refused:
            asyncio.run(auth.verify_session(creds))

        assert refused.value.status_code == 401
        assert refused.value.detail == "Invalid or expired session"


@pytest.mark.unit
@pytest.mark.mocked
class TestVerifyNavidromeAccess:
    """Spec: the Navidrome routes accept the API key or an enrolled plugin credential, nothing else."""

    @staticmethod
    def _run(token: str | None, *, client_ok: bool) -> MagicMock:
        import asyncio

        from fastapi.security import HTTPAuthorizationCredentials

        keys = MagicMock()
        keys.verify_api_key.side_effect = lambda presented: presented == "the-api-key"
        keys.verify_navidrome_client.return_value = client_ok
        creds = None if token is None else HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
        with patch.object(auth, "get_key_service", return_value=keys):
            asyncio.run(auth.verify_navidrome_access(creds))
        return keys

    @pytest.mark.spec("20261221-061019-integration-endpoints-require-the-api-key-bearer-while-the-health-check-")
    @pytest.mark.spec("20261221-061019-navidrome-plugin-enrolment-uses-a-short-lived-single-use-code-and-issues")
    @pytest.mark.proves("Later integration calls need that credential or the API key")
    def test_api_key_accepted(self) -> None:
        # Accepted on the API key alone: the plugin-credential check is never needed.
        keys = self._run("the-api-key", client_ok=False)
        keys.verify_navidrome_client.assert_not_called()

    @pytest.mark.spec("20261221-061019-integration-endpoints-require-the-api-key-bearer-while-the-health-check-")
    @pytest.mark.spec("20261221-061019-navidrome-plugin-enrolment-uses-a-short-lived-single-use-code-and-issues")
    @pytest.mark.proves("Later integration calls need that credential or the API key")
    def test_enrolled_credential_accepted(self) -> None:
        keys = self._run("nmc1.c1.secret", client_ok=True)
        keys.verify_navidrome_client.assert_called_once_with("nmc1.c1.secret")

    @pytest.mark.spec("20261221-061019-integration-endpoints-require-the-api-key-bearer-while-the-health-check-")
    @pytest.mark.spec("20261221-061019-navidrome-plugin-enrolment-uses-a-short-lived-single-use-code-and-issues")
    @pytest.mark.parametrize(
        ("token", "status"),
        [(None, 401), ("wrong", 403), ("nmc1.c1.secret", 403)],  # last: a credential that was revoked or unknown
    )
    @pytest.mark.proves("return an authentication error when the header is absent or the credential is wrong")
    def test_anything_else_refused(self, token: str | None, status: int) -> None:
        from fastapi import HTTPException

        with pytest.raises(HTTPException) as refused:
            self._run(token, client_ok=False)

        assert refused.value.status_code == status
