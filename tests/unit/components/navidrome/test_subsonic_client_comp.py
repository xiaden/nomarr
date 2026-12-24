"""Tests for subsonic_client_comp.py."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import requests

from nomarr.components.navidrome.subsonic_client_comp import SubsonicClient
from nomarr.helpers.exceptions import SubsonicApiError


def _error_response(code: int = 40, message: str = "Wrong credentials") -> dict:
    """Build a Subsonic error JSON response."""
    return {
        "subsonic-response": {
            "status": "failed",
            "version": "1.16.1",
            "error": {"code": code, "message": message},
        }
    }


def _mock_response(json_data: dict, status_code: int = 200) -> MagicMock:
    """Create a mock requests Response."""
    resp = MagicMock(spec=requests.Response)
    resp.status_code = status_code
    resp.json.return_value = json_data
    resp.raise_for_status.return_value = None
    resp.is_redirect = False
    return resp


@pytest.mark.unit
class TestSubsonicErrorHandling:
    """Verify Subsonic error response handling."""

    @pytest.mark.spec("20261221-101950-a-refused-or-failed-write-changes-nothing")
    @pytest.mark.proves("No failure is silent")
    @patch.object(requests.Session, "get")
    def test_subsonic_error_raises_exception(self, mock_get: MagicMock) -> None:
        """Non-ok Subsonic response raises SubsonicApiError."""
        mock_get.return_value = _mock_response(_error_response(code=40, message="Wrong username or password"))
        client = SubsonicClient("http://navidrome:4533", "admin", "wrong")

        with pytest.raises(SubsonicApiError) as exc_info:
            client.start_scan()

        assert exc_info.value.code == 40
        assert "Wrong username or password" in exc_info.value.message

    @pytest.mark.spec("20261221-101950-a-refused-or-failed-write-changes-nothing")
    @pytest.mark.proves("No failure is silent")
    @patch.object(requests.Session, "get")
    def test_http_error_propagates(self, mock_get: MagicMock) -> None:
        """HTTP-level errors (404, 500) are raised as requests exceptions."""
        mock_resp = MagicMock(spec=requests.Response)
        mock_resp.raise_for_status.side_effect = requests.HTTPError(
            "Server Error",
            response=mock_resp,
        )
        mock_get.return_value = mock_resp
        client = SubsonicClient("http://navidrome:4533", "admin", "secret")

        with pytest.raises(requests.HTTPError):
            client.start_scan()


@pytest.mark.spec("20261222-014946-nomarr-only-contacts-fixed-known-hosts-or-the-hosts-the-admin-configured")
@pytest.mark.proves("a redirect is followed only to a host the source allows.")
@pytest.mark.unit
def test_redirect_from_navidrome_is_refused_not_followed() -> None:
    """Spec: Subsonic calls go to the configured URL plus /rest/{endpoint}; a redirect does not move them."""
    client = SubsonicClient("http://navidrome.lan:4533", "u", "p")
    redirect = _mock_response({}, status_code=302)
    redirect.is_redirect = True
    with patch.object(client._http, "get", return_value=redirect) as get, pytest.raises(requests.HTTPError):
        client.start_scan()
    assert get.call_count == 1
    assert get.call_args.kwargs["allow_redirects"] is False
    assert get.call_args.args[0] == "http://navidrome.lan:4533/rest/startScan.view"
